"""
Virtual Machine Lifecycle and Power State Execution Engine.
"""

import asyncio
from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareExecutionError, VMwareMCPError, VMwareSecurityError, VMwareTimeoutError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector


class LifecycleEngine:
    """Orchestrates power operations, graceful shutdowns, resets, and GUI visibility."""

    @classmethod
    def _require_vmrun(cls) -> Path:
        env = EnvironmentDetector.detect()
        bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if not bin_info or not bin_info.exists:
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp_p = get_hypervisor_adapter().get_binary_path("vmrun")
            if hyp_p and hyp_p.is_file():
                return hyp_p
            raise VMwareMCPError(
                message="vmrun is required for VM power operations but was not found.",
                code="ERR_VMRUN_MISSING",
                category="DEPENDENCY",
            )
        return bin_info.path

    @classmethod
    def _build_cmd(cls, subcommand: str, vmx_path: Path, *args: str) -> List[str]:
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        vmrun_bin = cls._require_vmrun()
        cmd = [str(vmrun_bin), "-T", target_flag, subcommand, str(vmx_path)]
        cmd.extend(args)
        return cmd

    @classmethod
    async def power_on(cls, vmx_path: Path, headless: bool = True) -> Dict[str, Any]:
        """Power on virtual machine with pre-flight lock checks and state verification."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("power_on", OperationType.MUTATE)

        norm_path = vmx_path.resolve()

        # Architecture compatibility validation (e.g. Apple Silicon vs x86 guest)
        from vmware_mcp.hypervisor.architecture import ArchitectureValidator
        ArchitectureValidator.validate_compatibility(norm_path)

        # 1. Pre-flight state inspection
        state = await StateInspector.inspect(norm_path)
        if state.power_state == "on":
            return {
                "success": True,
                "vmx_path": str(norm_path),
                "previous_state": "on",
                "current_state": "on",
                "message": f"Virtual machine '{state.display_name}' is already powered on.",
                "verified": True,
            }

        # Check for active locks
        if state.lock_info.is_locked and not state.lock_info.is_stale:
            raise VMwareSecurityError(
                message=f"Virtual machine '{state.display_name}' cannot be started because it is locked by active process PID {state.lock_info.active_processes}.",
                code="ERR_VM_LOCKED",
                details=state.lock_info.__dict__,
                remediation="Ensure no other user or instance of VMware Workstation is currently running this VM.",
            )

        # 2. Execution
        mode_flag = "nogui" if headless else "gui"
        cmd = cls._build_cmd("start", norm_path, mode_flag)
        res = await process_runner.run(cmd, timeout=30.0, vmx_lock_target=str(norm_path))
        if not res.success:
            raise VMwareExecutionError(
                command=res.command_str,
                exit_code=res.exit_code,
                stdout=res.stdout,
                stderr=res.stderr,
                remediation="Check vmware.log for hypervisor initialization errors or lock contentions.",
            )

        # 3. Post-execution verification (poll until 'on')
        verified = False
        for _ in range(15):
            await asyncio.sleep(1.0)
            new_state = await StateInspector.inspect(norm_path)
            if new_state.power_state == "on":
                verified = True
                break

        if not verified:
            raise VMwareTimeoutError(
                command=f"Verify power_on for {norm_path.name}",
                timeout_sec=15.0,
                remediation="Hypervisor accepted start command, but VM did not transition to 'on' state in time.",
            )

        logger.info(f"Successfully powered on VM '{state.display_name}' (headless={headless})")
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "previous_state": state.power_state,
            "current_state": "on",
            "headless": headless,
            "method_used": "vmrun_start_nogui" if headless else "vmrun_start_gui",
            "verified": True,
        }

    @classmethod
    async def power_off(
        cls,
        vmx_path: Path,
        mode: str = "soft",
        timeout_sec: float = 60.0,
    ) -> Dict[str, Any]:
        """Power off virtual machine (graceful soft shutdown or forced hard power-cut)."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("power_off", OperationType.MUTATE)

        vmrun_bin = cls._require_vmrun()
        norm_path = vmx_path.resolve()

        state = await StateInspector.inspect(norm_path)
        if state.power_state == "off":
            return {
                "success": True,
                "vmx_path": str(norm_path),
                "previous_state": "off",
                "current_state": "off",
                "message": f"Virtual machine '{state.display_name}' is already powered off.",
                "verified": True,
            }

        stop_mode = "soft" if mode.lower() == "soft" else "hard"
        cmd = cls._build_cmd("stop", norm_path, stop_mode)

        res = await process_runner.run(cmd, timeout=timeout_sec, vmx_lock_target=str(norm_path))
        if not res.success:
            raise VMwareExecutionError(
                command=res.command_str,
                exit_code=res.exit_code,
                stdout=res.stdout,
                stderr=res.stderr,
                remediation="If soft shutdown fails, verify VMware Tools or execute with mode='hard'.",
            )

        # Verification polling
        verified = False
        deadline = time.time() + timeout_sec
        while time.time() < deadline:
            await asyncio.sleep(1.0)
            new_state = await StateInspector.inspect(norm_path)
            if new_state.power_state == "off":
                verified = True
                break

        if not verified:
            raise VMwareTimeoutError(
                command=f"Verify power_off for {norm_path.name}",
                timeout_sec=timeout_sec,
                remediation="Virtual machine did not finish shutting down within timeout period.",
            )

        logger.info(f"Successfully stopped VM '{state.display_name}' (mode={stop_mode})")
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "previous_state": state.power_state,
            "current_state": "off",
            "mode": stop_mode,
            "method_used": f"vmrun_stop_{stop_mode}",
            "verified": True,
        }

    @classmethod
    async def restart(cls, vmx_path: Path, mode: str = "soft") -> Dict[str, Any]:
        """Reboot the virtual machine."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("restart", OperationType.MUTATE)

        norm_path = vmx_path.resolve()
        reset_mode = "soft" if mode.lower() == "soft" else "hard"

        cmd = cls._build_cmd("reset", norm_path, reset_mode)
        res = await process_runner.run(cmd, timeout=30.0, vmx_lock_target=str(norm_path), check=True)

        return {
            "success": True,
            "vmx_path": str(norm_path),
            "mode": reset_mode,
            "method_used": f"vmrun_reset_{reset_mode}",
            "verified": res.success,
        }

    @classmethod
    async def suspend(cls, vmx_path: Path, mode: str = "soft") -> Dict[str, Any]:
        """Suspend virtual machine execution state to disk."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("suspend", OperationType.MUTATE)

        norm_path = vmx_path.resolve()
        suspend_mode = "soft" if mode.lower() == "soft" else "hard"

        cmd = cls._build_cmd("suspend", norm_path, suspend_mode)
        res = await process_runner.run(cmd, timeout=45.0, vmx_lock_target=str(norm_path), check=True)

        # Verification
        new_state = await StateInspector.inspect(norm_path)
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "current_state": new_state.power_state,
            "method_used": f"vmrun_suspend_{suspend_mode}",
            "verified": new_state.power_state in ("suspended", "off"),
        }

    @classmethod
    async def pause(cls, vmx_path: Path) -> Dict[str, Any]:
        """Pause vCPU execution in memory."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("pause", OperationType.MUTATE)

        norm_path = vmx_path.resolve()

        state = await StateInspector.inspect(norm_path)
        if state.power_state != "on":
            raise VMwareMCPError(
                message=f"Cannot pause VM in state '{state.power_state}'. Must be 'on'.",
                code="ERR_INVALID_STATE_FOR_PAUSE",
                category="STATE",
            )

        cmd = cls._build_cmd("pause", norm_path)
        await process_runner.run(cmd, timeout=15.0, vmx_lock_target=str(norm_path), check=True)

        new_state = await StateInspector.inspect(norm_path)
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "current_state": new_state.power_state,
            "method_used": "vmrun_pause",
            "verified": new_state.power_state == "paused",
        }

    @classmethod
    async def unpause(cls, vmx_path: Path) -> Dict[str, Any]:
        """Resume paused vCPU execution."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("unpause", OperationType.MUTATE)

        norm_path = vmx_path.resolve()

        state = await StateInspector.inspect(norm_path)
        if state.power_state != "paused":
            raise VMwareMCPError(
                message=f"Cannot unpause VM in state '{state.power_state}'. Must be 'paused'.",
                code="ERR_INVALID_STATE_FOR_UNPAUSE",
                category="STATE",
            )

        cmd = cls._build_cmd("unpause", norm_path)
        await process_runner.run(cmd, timeout=15.0, vmx_lock_target=str(norm_path), check=True)

        new_state = await StateInspector.inspect(norm_path)
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "current_state": new_state.power_state,
            "method_used": "vmrun_unpause",
            "verified": new_state.power_state == "on",
        }

    @classmethod
    async def open_gui(cls, vmx_path: Path) -> Dict[str, Any]:
        """Launch the VMware graphical desktop window for target VM."""
        import sys
        norm_path = vmx_path.resolve()
        if sys.platform.startswith("darwin"):
            await asyncio.create_subprocess_exec("open", "-a", "VMware Fusion", str(norm_path))
            return {
                "success": True,
                "vmx_path": str(norm_path),
                "message": f"Launched VMware Fusion GUI window for {norm_path.name}",
                "method_used": "macos_open_app",
            }

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        vmware_bin = get_hypervisor_adapter().get_binary_path("vmware")
        if not vmware_bin or not vmware_bin.is_file():
            raise VMwareMCPError("VMware GUI binary not found on host.", code="ERR_VMWARE_GUI_MISSING")

        # Non-blocking GUI launch
        await asyncio.create_subprocess_exec(str(vmware_bin), str(norm_path))
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "message": f"Launched VMware GUI window for {norm_path.name}",
            "method_used": "vmware_gui_spawn",
        }

    @classmethod
    async def close_gui(cls, vmx_path: Path) -> Dict[str, Any]:
        """Request closure of target VM tab in VMware GUI."""
        import sys
        norm_path = vmx_path.resolve()
        if sys.platform.startswith("darwin"):
            script = f'tell application "System Events" to tell process "VMware Fusion" to click (first button of (first window whose name contains "{norm_path.stem}") whose subrole is "AXCloseButton")'
            await process_runner.run(["osascript", "-e", script], timeout=5.0)
            return {
                "success": True,
                "vmx_path": str(norm_path),
                "message": f"Requested GUI close for {norm_path.name}",
                "method_used": "macos_close_window",
            }

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        vmware_bin = get_hypervisor_adapter().get_binary_path("vmware")
        if not vmware_bin or not vmware_bin.is_file():
            raise VMwareMCPError("VMware GUI binary not found on host.", code="ERR_VMWARE_GUI_MISSING")

        await process_runner.run([str(vmware_bin), "-q", str(norm_path)], timeout=10.0)
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "message": f"Requested GUI close for {norm_path.name}",
            "method_used": "vmware_gui_close",
        }
