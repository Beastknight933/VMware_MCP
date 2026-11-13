"""
Display State Inspector, Resolution Configurator, VNC Server Setup, and Windowing Mode Controller.
"""

from pathlib import Path
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.gui.models import DisplayStateInfo
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.config_engine import VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class DisplayController:
    """Manages virtual machine display states, resolution, VNC RFB endpoints, and window display modes."""

    @classmethod
    async def get_display_state(cls, vmx_path: Path) -> DisplayStateInfo:
        """
        Inspect complete display, windowing, and frame buffer state of a VM.
        Determines which screenshot and GUI interaction mechanisms are currently viable.
        """
        norm_vmx = vmx_path.resolve()
        entries = VMXParser.parse_file(norm_vmx)
        display_name = entries.get("displayName", norm_vmx.stem)

        state = await StateInspector.inspect(norm_vmx)
        is_running = state.power_state == "on"

        # Check Win32 GUI window
        window_info = VMWindowController.find_vm_window(norm_vmx, display_name)
        has_gui_window = window_info is not None

        # Check VNC configuration in VMX
        vnc_enabled = entries.get("remotedisplay.vnc.enabled", "FALSE").upper() == "TRUE"
        vnc_port_str = entries.get("remotedisplay.vnc.port")
        vnc_port = int(vnc_port_str) if vnc_port_str and vnc_port_str.isdigit() else None

        # Determine available capture backends
        backends: List[str] = []
        if is_running:
            env = EnvironmentDetector.detect()
            if env.capabilities.get("vmcli_available"):
                backends.append("mks")
            if state.tools_status == "running":
                backends.append("tools")
            if has_gui_window:
                backends.append("win32")
            if vnc_enabled and vnc_port:
                backends.append("vnc")

        rec_backend = "mks" if "mks" in backends else ("tools" if "tools" in backends else "none")

        return DisplayStateInfo(
            vmx_path=str(norm_vmx),
            display_name=display_name,
            is_running=is_running,
            has_gui_window=has_gui_window,
            window=window_info,
            is_fullscreen=False,
            current_resolution=None,
            vnc_enabled=vnc_enabled,
            vnc_port=vnc_port,
            supported_screenshot_backends=backends,
            recommended_screenshot_backend=rec_backend,
        )

    @classmethod
    async def set_guest_resolution(cls, vmx_path: Path, width: int, height: int) -> Dict[str, Any]:
        """
        Set virtual machine display resolution via vmcli MKS SetGuestResolution.

        Args:
            vmx_path: Target .vmx file.
            width: Horizontal resolution (e.g. 1920, 1280, 1024).
            height: Vertical resolution (e.g. 1080, 720, 768).
        """
        if width < 320 or width > 7680 or height < 200 or height > 4320:
            raise VMwareMCPError(
                message=f"Invalid resolution {width}x{height}. Supported bounds: 320x200 to 7680x4320.",
                code="ERR_INVALID_RESOLUTION",
                category="CONFIGURATION",
            )

        norm_vmx = vmx_path.resolve()
        env = EnvironmentDetector.detect()
        vmcli_bin = env.binaries.get("vmcli.exe")
        if not vmcli_bin or not vmcli_bin.exists:
            raise VMwareMCPError(
                message="vmcli.exe is required to change guest display resolution.",
                code="ERR_VMCLI_NOT_FOUND",
                category="DISCOVERY",
            )

        cmd = [
            str(vmcli_bin.path),
            str(norm_vmx),
            "MKS",
            "SetGuestResolution",
            str(width),
            str(height),
        ]

        res = await process_runner.run(cmd, timeout=15.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to set guest resolution: {res.stderr or res.stdout}",
                code="ERR_SET_RESOLUTION_FAILED",
                category="EXECUTION",
            )

        return {
            "vmx_path": str(norm_vmx),
            "width": width,
            "height": height,
            "success": True,
        }

    @classmethod
    async def configure_vnc(
        cls,
        vmx_path: Path,
        enabled: bool = True,
        port: int = 5900,
        password: Optional[str] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Configure VMware Workstation embedded headless VNC server in the VMX.
        Allows direct RFB framebuffer streaming and remote mouse/keyboard interaction.
        """
        norm_vmx = vmx_path.resolve()
        changes: dict[str, Optional[str]] = {
            "remotedisplay.vnc.enabled": "TRUE" if enabled else "FALSE",
            "remotedisplay.vnc.port": str(port) if enabled else None,
        }

        if password:
            changes["remotedisplay.vnc.password"] = password

        preview = await VMXConfigEngine.apply_changes(norm_vmx, changes, dry_run=dry_run)
        return {
            "vmx_path": str(norm_vmx),
            "vnc_enabled": enabled,
            "vnc_port": port if enabled else None,
            "dry_run": dry_run,
            "applied": preview.applied,
        }

    @classmethod
    async def set_window_mode(cls, vmx_path: Path, mode: str) -> Dict[str, Any]:
        """
        Toggle between 'fullscreen' and 'windowed' display modes in VMware Workstation.
        Requires the VM GUI window to be open.
        """
        norm_vmx = vmx_path.resolve()
        win = VMWindowController.find_vm_window(norm_vmx)
        if not win:
            raise VMwareMCPError(
                message="Cannot toggle display mode: VMware Workstation GUI window is not open.",
                code="ERR_GUI_WINDOW_NOT_FOUND",
                category="STATE",
                remediation="Open the VM console window using 'vm_open_gui'.",
            )

        m = mode.lower().strip()
        if m == "fullscreen":
            VMWindowController.set_fullscreen(win.hwnd, True)
        elif m == "windowed":
            VMWindowController.set_fullscreen(win.hwnd, False)
        else:
            raise VMwareMCPError(
                message=f"Invalid window mode '{mode}'. Supported: 'fullscreen', 'windowed'.",
                code="ERR_INVALID_WINDOW_MODE",
                category="CONFIGURATION",
            )

        return {"vmx_path": str(norm_vmx), "mode": m, "success": True}
