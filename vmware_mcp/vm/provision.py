"""
Virtual Machine Creation, Cloning, and Safe Deletion Engine.
"""

from pathlib import Path
import shutil
from typing import Any, Dict, Optional

from vmware_mcp.config import get_config
from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError, VMwareSecurityError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.dict_tool import dict_tool
from vmware_mcp.vmx.inventory import inventory_manager
from vmware_mcp.vmx.parser import VMXParser


class ProvisioningEngine:
    """Manages creation, full/linked cloning, and protected deletion of VMs."""

    @classmethod
    async def create_vm(
        cls,
        name: str,
        guest_os: str = "ubuntu-64",
        target_dir: Optional[Path] = None,
        vcpus: int = 2,
        memory_mb: int = 2048,
        disk_size_gb: int = 20,
        firmware: str = "efi",
    ) -> Dict[str, Any]:
        """Create a new virtual machine using native VMware 25H2 tooling."""
        config = get_config()
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("create_vm", OperationType.MUTATE)

        clean_name = name.strip()

        # Architecture validation for Apple Silicon
        from vmware_mcp.host import get_host_adapter
        from vmware_mcp.hypervisor.architecture import ArchitectureValidator
        host = get_host_adapter()
        if host.platform_name == "darwin" and host.cpu_architecture == "arm64":
            if not any(sub in guest_os.lower() for sub in ArchitectureValidator.ARM_GUEST_SUBSTRINGS):
                from vmware_mcp.exceptions import VMwareArchitectureIncompatibleError
                raise VMwareArchitectureIncompatibleError(
                    vmx_path=f"{clean_name}.vmx",
                    vm_arch="x86_64",
                    host_arch="arm64",
                    remediation="Apple Silicon (ARM64) requires an ARM64-compatible guest OS (e.g. 'ubuntu-arm64', 'windows11-arm64').",
                )

        dest_dir = target_dir or (config.default_vms_dir / clean_name)
        dest_dir = dest_dir.resolve()
        dest_dir.mkdir(parents=True, exist_ok=True)

        target_vmx = dest_dir / f"{clean_name}.vmx"
        if target_vmx.is_file():
            raise VMwareMCPError(
                message=f"A virtual machine already exists at {target_vmx}",
                code="ERR_VM_ALREADY_EXISTS",
                category="PROVISIONING",
            )

        env = EnvironmentDetector.detect()

        # Preferred method: vmcli VM Create
        if env.capabilities.get("vmcli_available"):
            vmcli_bin = env.install_path / "vmcli.exe"
            cmd = [
                str(vmcli_bin),
                "VM",
                "Create",
                "-n",
                clean_name,
                "-d",
                str(dest_dir),
                "-c",
                guest_os,
            ]
            res = await process_runner.run(cmd, timeout=30.0, check=True)
            logger.info(f"vmcli VM Create output: {res.stdout.strip()}")
        else:
            # Fallback: Author baseline VMX
            entries = {
                ".encoding": "UTF-8",
                "config.version": "8",
                "virtualHW.version": "22",
                "guestOS": guest_os,
                "displayName": clean_name,
                "numvcpus": str(vcpus),
                "memsize": str(memory_mb),
                "firmware": firmware.lower(),
                "nvram": f"{clean_name}.nvram",
                "pciBridge0.present": "TRUE",
                "vmci0.present": "TRUE",
                "hpet0.present": "TRUE",
                "mks.enable3d": "TRUE",
                "ethernet0.present": "TRUE",
                "ethernet0.connectionType": "nat",
                "ethernet0.addressType": "generated",
            }
            VMXParser.write_file(target_vmx, entries)

        # Fine-tune hardware parameters using dictTool or in-memory parser
        if target_vmx.is_file():
            if dict_tool.is_available:
                await dict_tool.set(target_vmx, "numvcpus", str(vcpus))
                await dict_tool.set(target_vmx, "memsize", str(memory_mb))
                await dict_tool.set(target_vmx, "firmware", firmware.lower())
                await dict_tool.set(target_vmx, "displayName", clean_name)
            else:
                entries = VMXParser.parse_file(target_vmx)
                entries["numvcpus"] = str(vcpus)
                entries["memsize"] = str(memory_mb)
                entries["firmware"] = firmware.lower()
                entries["displayName"] = clean_name
                VMXParser.write_file(target_vmx, entries)

        # Register in GUI inventory
        inventory_manager.register_vm(target_vmx, display_name=clean_name)

        return {
            "success": True,
            "display_name": clean_name,
            "vmx_path": str(target_vmx),
            "guest_os": guest_os,
            "vcpus": vcpus,
            "memory_mb": memory_mb,
            "firmware": firmware,
            "hardware_version": "22",
            "registered": True,
            "method_used": "vmcli_create_and_dicttool" if (env.capabilities.get("vmcli_available") and dict_tool.is_available) else "vmcli_create_and_vmxparser",
        }

    @classmethod
    async def clone_vm(
        cls,
        source_vmx: Path,
        dest_vmx: Path,
        clone_type: str = "full",
        snapshot_name: Optional[str] = None,
        clone_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Clone an existing VM (full or linked clone via vmrun clone)."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("clone_vm", OperationType.MUTATE)

        env = EnvironmentDetector.detect()
        bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        vmrun_bin = bin_info.path if bin_info and bin_info.exists else (env.install_path / "vmrun.exe" if env.install_path else None)
        if not vmrun_bin or not Path(vmrun_bin).is_file():
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            vmrun_bin = get_hypervisor_adapter().get_binary_path("vmrun")
        if not vmrun_bin or not Path(vmrun_bin).is_file():
            raise VMwareMCPError("vmrun is required for cloning operations.", code="ERR_VMRUN_MISSING")

        norm_src = source_vmx.resolve()
        norm_dst = dest_vmx.resolve()

        if not norm_src.is_file():
            raise FileNotFoundError(f"Source VMX does not exist: {norm_src}")

        if norm_dst.is_file():
            raise VMwareMCPError(f"Target VMX already exists: {norm_dst}", code="ERR_TARGET_EXISTS")

        norm_dst.parent.mkdir(parents=True, exist_ok=True)

        mode = clone_type.lower()
        if mode not in ("full", "linked"):
            raise ValueError("clone_type must be either 'full' or 'linked'.")

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        cmd = [str(vmrun_bin), "-T", target_flag, "clone", str(norm_src), str(norm_dst), mode]

        if mode == "linked":
            if not snapshot_name:
                raise VMwareMCPError("Linked clones require a designated 'snapshot_name' base.", code="ERR_SNAPSHOT_REQUIRED")
            cmd.append(f"-snapshot={snapshot_name}")

        display_name = clone_name or norm_dst.stem
        cmd.append(f"-cloneName={display_name}")

        logger.info(f"Starting {mode} clone of {norm_src.name} to {norm_dst.name}...")
        res = await process_runner.run(cmd, timeout=180.0, vmx_lock_target=str(norm_src), check=True)

        # Register cloned VM in inventory
        inventory_manager.register_vm(norm_dst, display_name=display_name)

        return {
            "success": True,
            "source_vmx": str(norm_src),
            "dest_vmx": str(norm_dst),
            "clone_type": mode,
            "clone_name": display_name,
            "snapshot_base": snapshot_name if mode == "linked" else None,
            "method_used": f"vmrun_clone_{mode}",
            "verified": norm_dst.is_file(),
        }

    @classmethod
    async def delete_vm(
        cls,
        vmx_path: Path,
        confirm_destruction: bool = False,
        target_name_match: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Safely delete virtual machine files with verification and inventory cleanup."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission(
            "delete_vm",
            OperationType.DESTRUCTIVE,
            confirmation_token="CONFIRM_DELETE" if confirm_destruction else None,
        )

        norm_path = vmx_path.resolve()
        vm_dir = norm_path.parent

        # Critical security check: Never delete protected system or user roots
        critical_roots = {
            Path("C:/").resolve(),
            Path("C:/Windows").resolve(),
            Path("C:/Program Files").resolve(),
            Path("C:/Program Files (x86)").resolve(),
            Path("/").resolve(),
            Path("/System").resolve(),
            Path("/Library").resolve(),
            Path("/Applications").resolve(),
            Path("/usr").resolve(),
            Path("/bin").resolve(),
            Path("/etc").resolve(),
            Path.home().resolve(),
            (Path.home() / "Documents").resolve(),
            (Path.home() / "Desktop").resolve(),
        }
        if vm_dir.resolve() in critical_roots:
            raise VMwareSecurityError(
                message=f"Safety violation: Refusing to delete protected root directory '{vm_dir}'.",
                code="ERR_PROTECTED_ROOT_DELETION",
            )

        # Guardrails: Explicit confirmation token required
        if not confirm_destruction:
            raise VMwareSecurityError(
                message="VM deletion aborted: 'confirm_destruction' must be explicitly set to True.",
                code="ERR_DELETION_CONFIRMATION_REQUIRED",
                remediation="Pass confirm_destruction=True and target_name_match=<VM name> to confirm intent.",
            )

        state = await StateInspector.inspect(norm_path)
        if target_name_match:
            clean_match = target_name_match.strip().lower()
            if clean_match not in (state.display_name.lower(), norm_path.stem.lower()):
                raise VMwareSecurityError(
                    message=f"Target name match verification failed. Expected '{state.display_name}', received '{target_name_match}'.",
                    code="ERR_NAME_MISMATCH",
                )

        # Cannot delete running VM
        if state.power_state != "off":
            raise VMwareMCPError(
                message=f"Cannot delete VM in state '{state.power_state}'. Power off the VM first.",
                code="ERR_CANNOT_DELETE_RUNNING_VM",
            )

        if state.lock_info.is_locked and not state.lock_info.is_stale:
            raise VMwareSecurityError(
                message="Cannot delete VM because its files are locked by another process.",
                code="ERR_VM_LOCKED",
            )

        # 1. Unregister from inventory
        inventory_manager.unregister_vm(norm_path)

        # 2. Invoke vmrun deleteVM or remove directory
        env = EnvironmentDetector.detect()
        deleted_via_vmrun = False
        if env.capabilities.get("vmrun_available"):
            bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
            vmrun_bin = bin_info.path if bin_info and bin_info.exists else (env.install_path / "vmrun.exe" if env.install_path else Path("vmrun"))
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp = get_hypervisor_adapter()
            target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
            try:
                res = await process_runner.run([str(vmrun_bin), "-T", target_flag, "deleteVM", str(norm_path)], timeout=30.0)
                deleted_via_vmrun = res.success
            except Exception as e:
                logger.warning(f"vmrun deleteVM fallback to filesystem deletion: {e}")

        if not deleted_via_vmrun and vm_dir.is_dir():
            shutil.rmtree(vm_dir, ignore_errors=True)

        is_deleted = not norm_path.is_file()
        logger.info(f"Deleted virtual machine {state.display_name} ({norm_path})")

        return {
            "success": True,
            "display_name": state.display_name,
            "vmx_path": str(norm_path),
            "directory_deleted": str(vm_dir),
            "method_used": "vmrun_deleteVM" if deleted_via_vmrun else "filesystem_rmtree",
            "verified": is_deleted,
        }
