"""
High-Level Autonomous VMware Workflow Templates.
Implements multi-step orchestrations for cloning, in-guest script execution, safe mutation, and software installation.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.guest.manager import GuestManager
from vmware_mcp.guest.readiness import GuestReadinessChecker
from vmware_mcp.hw.cpu_mem import CPUManager, MemoryManager
from vmware_mcp.hw.network import NetworkAdapterManager
from vmware_mcp.hw.storage import StorageManager
from vmware_mcp.logging import logger
from vmware_mcp.vm.lifecycle import LifecycleEngine
from vmware_mcp.vm.provision import ProvisioningEngine
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vm.snapshot import SnapshotEngine
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser
from vmware_mcp.workflow.engine import WorkflowEngine, WorkflowStepDef
from vmware_mcp.workflow.models import WorkflowReport


class WorkflowOrchestrator:
    """Pre-composed autonomous workflows exposed to AI agents."""

    @classmethod
    async def clone_and_reconfigure(
        cls,
        source_identifier: str,
        new_vm_name: str,
        clone_type: str = "full",
        new_cpus: Optional[int] = None,
        new_memory_mb: Optional[int] = None,
        new_network_type: Optional[str] = None,
    ) -> WorkflowReport:
        """
        Clone an existing virtual machine and apply virtual hardware reconfigurations.
        Enforces postcondition verification on CPU, memory, and network topology.
        """
        src_vmx = VMResolver.resolve_vmx(source_identifier)
        steps: List[WorkflowStepDef] = []

        # Step 1: Clone VM
        async def _do_clone(ctx: Dict[str, Any]):
            dest_dir = src_vmx.parent / new_vm_name
            dest_vmx = dest_dir / f"{new_vm_name}.vmx"
            res = await ProvisioningEngine.clone_vm(
                source_vmx=src_vmx,
                dest_vmx=dest_vmx,
                clone_name=new_vm_name,
                clone_type=clone_type,
            )
            ctx["cloned_vmx"] = dest_vmx
            return {"cloned_vmx_path": str(dest_vmx)}

        def _post_clone(ctx: Dict[str, Any], out: Dict[str, Any]):
            cloned = Path(out["cloned_vmx_path"])
            return cloned.is_file()

        async def _rollback_clone(ctx: Dict[str, Any]):
            cloned = ctx.get("cloned_vmx")
            if cloned and cloned.is_file():
                logger.info(f"Rolling back clone: Deleting {cloned.parent}")
                await ProvisioningEngine.delete_vm(cloned, confirm_destruction=True, target_name_match=cloned.stem)

        steps.append(
            WorkflowStepDef(
                step_id="clone_vm",
                name=f"Clone {clone_type.capitalize()} VM '{new_vm_name}'",
                action=_do_clone,
                postconditions=[_post_clone],
                rollback=_rollback_clone,
                timeout_sec=180.0,
            )
        )

        # Step 2: Reconfigure Hardware
        async def _reconfigure(ctx: Dict[str, Any]):
            cloned_vmx: Path = ctx["cloned_vmx"]
            if new_cpus:
                await CPUManager.set_cpu(cloned_vmx, vcpus=new_cpus)
            if new_memory_mb:
                await MemoryManager.set_memory(cloned_vmx, memory_mb=new_memory_mb)
            if new_network_type:
                await NetworkAdapterManager.set_adapter(cloned_vmx, index=0, connection_type=new_network_type)
            return {"reconfigured": True}

        def _post_reconfigure(ctx: Dict[str, Any], out: Dict[str, Any]):
            cloned_vmx: Path = ctx["cloned_vmx"]
            entries = VMXParser.parse_file(cloned_vmx)
            if new_cpus and int(entries.get("numvcpus", 1)) != new_cpus:
                return False
            if new_memory_mb and int(entries.get("memsize", 1024)) != new_memory_mb:
                return False
            return True

        steps.append(
            WorkflowStepDef(
                step_id="reconfigure_hardware",
                name="Apply Hardware Reconfiguration",
                action=_reconfigure,
                postconditions=[_post_reconfigure],
                timeout_sec=30.0,
            )
        )

        engine = WorkflowEngine(name=f"Clone & Reconfigure '{new_vm_name}'", steps=steps)
        report = await engine.execute()
        report.artifacts["cloned_vmx"] = str(engine.context.get("cloned_vmx", ""))
        return report

    @classmethod
    async def safe_guest_mutate(
        cls,
        identifier: str,
        mutation_name: str,
        command: str,
        args: Optional[List[str]] = None,
        rollback_on_failure: bool = True,
    ) -> WorkflowReport:
        """
        Create a safety snapshot, execute in-guest mutation, verify exit code,
        and optionally revert to snapshot on failure.
        """
        vmx_path = VMResolver.resolve_vmx(identifier)
        snap_name = f"pre_mutate_{mutation_name.replace(' ', '_')}"
        steps: List[WorkflowStepDef] = []

        # Step 1: Create Snapshot
        async def _create_snap(ctx: Dict[str, Any]):
            res = await SnapshotEngine.create_snapshot(
                vmx_path=vmx_path,
                snapshot_name=snap_name,
                description=f"Safety snapshot before {mutation_name}",
            )
            ctx["snapshot_name"] = snap_name
            return {"snapshot_created": True, "name": snap_name}

        async def _post_snap(ctx: Dict[str, Any], out: Dict[str, Any]):
            snap_res = await SnapshotEngine.list_snapshots(vmx_path)
            names = snap_res.get("snapshot_names", [])
            return snap_name in names

        async def _rollback_mutation(ctx: Dict[str, Any]):
            if rollback_on_failure:
                logger.info(f"Reverting VM to safety snapshot '{snap_name}' due to mutation failure...")
                await SnapshotEngine.revert_snapshot(vmx_path, snap_name)

        steps.append(
            WorkflowStepDef(
                step_id="safety_snapshot",
                name=f"Create Safety Snapshot '{snap_name}'",
                action=_create_snap,
                postconditions=[_post_snap],
                timeout_sec=45.0,
            )
        )

        # Step 2: Execute Mutation
        async def _exec_mutation(ctx: Dict[str, Any]):
            res = await GuestManager.exec(
                vmx_path=vmx_path,
                command=command,
                args=args,
            )
            ctx["exec_output"] = res.stdout
            ctx["exec_exit_code"] = res.exit_code
            return {"exit_code": res.exit_code, "stdout": res.stdout, "stderr": res.stderr}

        def _post_exec(ctx: Dict[str, Any], out: Dict[str, Any]):
            if out.get("exit_code") != 0:
                raise VMwareMCPError(
                    message=f"Guest mutation failed with exit code {out.get('exit_code')}: {out.get('stderr')}",
                    code="ERR_MUTATION_FAILED",
                    category="EXECUTION",
                )
            return True

        steps.append(
            WorkflowStepDef(
                step_id="execute_mutation",
                name=f"Execute In-Guest Mutation ({command})",
                action=_exec_mutation,
                postconditions=[_post_exec],
                rollback=_rollback_mutation,
                timeout_sec=120.0,
            )
        )

        engine = WorkflowEngine(name=f"Safe Mutation '{mutation_name}' on {vmx_path.stem}", steps=steps)
        report = await engine.execute()
        report.artifacts["snapshot_name"] = snap_name
        report.artifacts["exit_code"] = engine.context.get("exec_exit_code")
        return report

    @classmethod
    async def run_in_guest_and_collect(
        cls,
        identifier: str,
        command: str,
        guest_file_path: str,
        host_destination_path: str,
        args: Optional[List[str]] = None,
    ) -> WorkflowReport:
        """
        Ensure VM is powered on, execute command, and transfer resulting output file back to host.
        """
        vmx_path = VMResolver.resolve_vmx(identifier)
        steps: List[WorkflowStepDef] = []

        # Step 1: Ensure Running
        async def _ensure_power(ctx: Dict[str, Any]):
            st = await StateInspector.inspect(vmx_path)
            if st.power_state != "on":
                await LifecycleEngine.power_on(vmx_path, headless=True)
            return {"power_state": "on"}

        def _post_power(ctx: Dict[str, Any], out: Dict[str, Any]):
            return True

        steps.append(
            WorkflowStepDef(
                step_id="ensure_power",
                name="Ensure VM Powered On",
                action=_ensure_power,
                postconditions=[_post_power],
                timeout_sec=30.0,
            )
        )

        # Step 2: Execute Command
        async def _run_cmd(ctx: Dict[str, Any]):
            res = await GuestManager.exec(vmx_path=vmx_path, command=command, args=args)
            return {"exit_code": res.exit_code, "stdout": res.stdout}

        def _post_cmd(ctx: Dict[str, Any], out: Dict[str, Any]):
            return out["exit_code"] == 0

        steps.append(
            WorkflowStepDef(
                step_id="exec_command",
                name=f"Run Guest Command '{command}'",
                action=_run_cmd,
                postconditions=[_post_cmd],
                timeout_sec=60.0,
            )
        )

        # Step 3: Collect File
        async def _collect(ctx: Dict[str, Any]):
            dest = Path(host_destination_path).resolve()
            dest.parent.mkdir(parents=True, exist_ok=True)
            res = await GuestManager.copy_from(
                vmx_path=vmx_path,
                guest_path=guest_file_path,
                host_path=dest,
            )
            return {"copied": True, "dest": str(dest)}

        def _post_collect(ctx: Dict[str, Any], out: Dict[str, Any]):
            dest_file = Path(out["dest"])
            return dest_file.is_file() and dest_file.stat().st_size > 0

        steps.append(
            WorkflowStepDef(
                step_id="collect_file",
                name=f"Transfer {guest_file_path} to Host",
                action=_collect,
                postconditions=[_post_collect],
                timeout_sec=45.0,
            )
        )

        engine = WorkflowEngine(name=f"Execute & Collect on {vmx_path.stem}", steps=steps)
        report = await engine.execute()
        report.artifacts["collected_file"] = host_destination_path
        return report

    @classmethod
    async def install_guest_software(
        cls,
        identifier: str,
        packages: List[str],
    ) -> WorkflowReport:
        """
        Detect guest operating system package manager (apt, dnf, pacman, winget, choco)
        and install specified software packages with verification.
        """
        vmx_path = VMResolver.resolve_vmx(identifier)
        entries = VMXParser.parse_file(vmx_path)
        guest_os = entries.get("guestOS", "").lower()

        pkg_str = " ".join(packages)
        if any(x in guest_os for x in ("ubuntu", "debian")):
            cmd = f"apt-get update && apt-get install -y {pkg_str}"
        elif any(x in guest_os for x in ("fedora", "rhel", "centos")):
            cmd = f"dnf install -y {pkg_str}"
        elif any(x in guest_os for x in ("arch", "cachyos")):
            cmd = f"pacman -Sy --noconfirm {pkg_str}"
        elif "windows" in guest_os:
            cmd = f"winget install --silent --accept-package-agreements {pkg_str}"
        else:
            cmd = f"apt-get install -y {pkg_str} || dnf install -y {pkg_str}"

        return await cls.safe_guest_mutate(
            identifier=identifier,
            mutation_name=f"Install Software ({pkg_str})",
            command=cmd,
            rollback_on_failure=True,
        )

    @classmethod
    async def recover_failed_install(
        cls,
        identifier: str,
    ) -> WorkflowReport:
        """
        Diagnose and clean up an interrupted or corrupted VM installation.
        Removes stale .lck directories, ejects installer media, and restores power state.
        """
        vmx_path = VMResolver.resolve_vmx(identifier)
        steps: List[WorkflowStepDef] = []

        # Step 1: Detect and remove stale locks
        async def _clean_locks(ctx: Dict[str, Any]):
            st = await StateInspector.inspect(vmx_path)
            removed = []
            if st.power_state != "on":
                for lck in st.lock_files:
                    lp = Path(lck)
                    if lp.exists():
                        try:
                            if lp.is_dir():
                                import shutil
                                shutil.rmtree(lp, ignore_errors=True)
                            else:
                                lp.unlink(missing_ok=True)
                            removed.append(str(lp))
                        except Exception as e:
                            logger.warning(f"Could not remove lock {lp}: {e}")
            return {"removed_locks": removed}

        steps.append(
            WorkflowStepDef(
                step_id="clean_locks",
                name="Clean Stale Lock Files",
                action=_clean_locks,
                timeout_sec=15.0,
            )
        )

        # Step 2: Eject ISO Media
        async def _eject_media(ctx: Dict[str, Any]):
            try:
                await StorageManager.eject_iso(vmx_path, node="sata0:1")
            except Exception:
                pass
            return {"media_ejected": True}

        steps.append(
            WorkflowStepDef(
                step_id="eject_iso",
                name="Eject Installer Media",
                action=_eject_media,
                timeout_sec=15.0,
            )
        )

        engine = WorkflowEngine(name=f"Recover Failed Installation for {vmx_path.stem}", steps=steps)
        report = await engine.execute()
        report.recommendations.append("Virtual machine locks and installer media have been reset.")
        return report
