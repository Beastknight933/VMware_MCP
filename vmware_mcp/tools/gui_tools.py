"""
MCP Tools for VMware GUI, Display Inspection, Screenshot Capture, and Input Automation.
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.gui.clipboard import ClipboardController
from vmware_mcp.gui.display import DisplayController
from vmware_mcp.gui.input import InputInjector
from vmware_mcp.gui.models import MouseButton
from vmware_mcp.gui.screenshot import ScreenshotEngine
from vmware_mcp.vm.resolver import VMResolver


def register_gui_tools(server: Any) -> None:
    """Register GUI, Display, Screen Capture, Keyboard, and Mouse interaction tools."""

    @server.tool(
        name="gui_capture_screenshot",
        description="Capture the current virtual machine display frame buffer as a PNG image with multimodal base64 content for agent vision.",
    )
    async def gui_capture_screenshot(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        output_path: Optional[str] = Field(default=None, description="Optional host path to save PNG file (default: auto in VM folder)"),
        backend: str = Field(default="auto", description="Capture backend: 'auto', 'mks' (headless framebuffer), or 'tools'"),
        include_base64: bool = Field(default=True, description="Whether to include base64-encoded PNG image data for agent visual reasoning"),
    ) -> Dict[str, Any]:
        """Capture VM screen."""
        start = time.perf_counter()
        params = {"identifier": identifier, "backend": backend, "include_base64": include_base64}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            dest = Path(output_path) if output_path else None
            res = await ScreenshotEngine.capture(
                vmx_path=vmx_path,
                output_path=dest,
                backend=backend,
                include_base64=include_base64,
            )
            duration = (time.perf_counter() - start) * 1000
            res_dict = res.to_dict()
            # In audit logger, don't record the gigantic base64 string
            audit_meta = {k: v for k, v in res_dict.items() if k not in ("image_base64", "content")}
            audit_logger.record_event("gui_capture_screenshot", params, duration, True, audit_meta)
            return res_dict
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_capture_screenshot", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_get_display_state",
        description="Inspect current display parameters, open VMware Workstation GUI window handles, VNC configuration, and capture backends.",
    )
    async def gui_get_display_state(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect display and windowing state."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await DisplayController.get_display_state(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_get_display_state", {"identifier": identifier}, duration, True, res.model_dump())
            return res.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_get_display_state", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_send_key",
        description="Send an individual keyboard key press to the virtual machine (works at BIOS/UEFI, GRUB, and OS boot).",
    )
    async def gui_send_key(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        key: str = Field(description="Key name: 'enter', 'tab', 'esc', 'f1'-'f12', 'up', 'down', 'left', 'right', 'space', letters, numbers"),
        modifier: Optional[str] = Field(default=None, description="Optional modifier key: 'ctrl', 'shift', 'alt', 'gui'"),
    ) -> Dict[str, Any]:
        """Send single key event."""
        start = time.perf_counter()
        params = {"identifier": identifier, "key": key, "modifier": modifier}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.send_key(vmx_path, key, modifier)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_send_key", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_send_key", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_send_key_combination",
        description="Send a key combination (e.g. ['ctrl', 'alt', 'del'], ['alt', 'f4'], ['ctrl', 'c']) to the virtual machine.",
    )
    async def gui_send_key_combination(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        keys: List[str] = Field(description="List of keys in combination, e.g. ['ctrl', 'alt', 'del'] or ['alt', 'tab']"),
    ) -> Dict[str, Any]:
        """Send key combination."""
        start = time.perf_counter()
        params = {"identifier": identifier, "keys": keys}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.send_key_combination(vmx_path, keys)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_send_key_combination", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_send_key_combination", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_type_text",
        description="Type a sequence of characters or text directly into the virtual machine display.",
    )
    async def gui_type_text(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        text: str = Field(description="Text string to type into the VM"),
        backend: str = Field(default="auto", description="Backend: 'auto', 'mks' (hypervisor HID), or 'tools'"),
    ) -> Dict[str, Any]:
        """Type text into VM."""
        start = time.perf_counter()
        params = {"identifier": identifier, "text_length": len(text), "backend": backend}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.type_text(vmx_path, text, backend=backend)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_type_text", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_type_text", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_move_mouse",
        description="Move the mouse pointer to (x, y) coordinates within the VMware Workstation VM viewport.",
    )
    async def gui_move_mouse(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        x: int = Field(description="Horizontal pixel coordinate (0 to viewport width)"),
        y: int = Field(description="Vertical pixel coordinate (0 to viewport height)"),
    ) -> Dict[str, Any]:
        """Move mouse in VM viewport."""
        start = time.perf_counter()
        params = {"identifier": identifier, "x": x, "y": y}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.move_mouse(vmx_path, x, y)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_move_mouse", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_move_mouse", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_click",
        description="Click the mouse at specified (x, y) coordinates within the VMware Workstation VM viewport.",
    )
    async def gui_click(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        x: int = Field(description="Horizontal pixel coordinate"),
        y: int = Field(description="Vertical pixel coordinate"),
        button: str = Field(default="left", description="Mouse button: 'left', 'right', or 'middle'"),
    ) -> Dict[str, Any]:
        """Click mouse in VM viewport."""
        start = time.perf_counter()
        params = {"identifier": identifier, "x": x, "y": y, "button": button}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            btn = MouseButton(button.lower().strip())
            res = await InputInjector.click(vmx_path, x, y, button=btn)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_click", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_click", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_double_click",
        description="Double-click the left mouse button at (x, y) coordinates within the VM viewport.",
    )
    async def gui_double_click(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        x: int = Field(description="Horizontal pixel coordinate"),
        y: int = Field(description="Vertical pixel coordinate"),
    ) -> Dict[str, Any]:
        """Double-click mouse in VM viewport."""
        start = time.perf_counter()
        params = {"identifier": identifier, "x": x, "y": y}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.double_click(vmx_path, x, y)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_double_click", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_double_click", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_scroll",
        description="Scroll the mouse wheel at (x, y) coordinates within the VM viewport (positive delta = up, negative = down).",
    )
    async def gui_scroll(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        delta: int = Field(description="Scroll amount: positive for scroll up, negative for scroll down (e.g. +3, -3)"),
        x: Optional[int] = Field(default=None, description="Optional horizontal coordinate (default: viewport center)"),
        y: Optional[int] = Field(default=None, description="Optional vertical coordinate (default: viewport center)"),
    ) -> Dict[str, Any]:
        """Scroll mouse wheel in VM viewport."""
        start = time.perf_counter()
        params = {"identifier": identifier, "delta": delta, "x": x, "y": y}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await InputInjector.scroll(vmx_path, delta, x, y)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_scroll", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_scroll", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_set_resolution",
        description="Set the virtual display resolution for the virtual machine (e.g. 1920x1080, 1280x720).",
    )
    async def gui_set_resolution(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        width: int = Field(description="Width in pixels (e.g. 1920, 1280, 1024)"),
        height: int = Field(description="Height in pixels (e.g. 1080, 720, 768)"),
    ) -> Dict[str, Any]:
        """Set guest display resolution."""
        start = time.perf_counter()
        params = {"identifier": identifier, "width": width, "height": height}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await DisplayController.set_guest_resolution(vmx_path, width, height)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_resolution", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_resolution", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_set_window_mode",
        description="Toggle VMware Workstation between 'fullscreen' and 'windowed' display modes.",
    )
    async def gui_set_window_mode(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        mode: str = Field(default="fullscreen", description="Display mode: 'fullscreen' or 'windowed'"),
    ) -> Dict[str, Any]:
        """Set window display mode."""
        start = time.perf_counter()
        params = {"identifier": identifier, "mode": mode}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await DisplayController.set_window_mode(vmx_path, mode)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_window_mode", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_window_mode", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_get_clipboard",
        description="Read current text content from the clipboard (synchronized with the guest VM when VMware Tools is active).",
    )
    async def gui_get_clipboard() -> Dict[str, Any]:
        """Read clipboard text."""
        start = time.perf_counter()
        try:
            res = ClipboardController.get_clipboard_text()
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_get_clipboard", {}, duration, True, {"length": res.get("length")})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_get_clipboard", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_set_clipboard",
        description="Copy text onto the clipboard so it can be pasted into the virtual machine.",
    )
    async def gui_set_clipboard(
        text: str = Field(description="Text string to place on the clipboard"),
    ) -> Dict[str, Any]:
        """Set clipboard text."""
        start = time.perf_counter()
        params = {"length": len(text)}
        try:
            res = ClipboardController.set_clipboard_text(text)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_clipboard", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_set_clipboard", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="gui_configure_vnc",
        description="Enable or configure VMware Workstation's native headless VNC server in the VMX for direct RFB protocol access.",
    )
    async def gui_configure_vnc(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        enabled: bool = Field(default=True, description="Enable or disable headless VNC server"),
        port: int = Field(default=5900, description="VNC RFB listening port (default 5900)"),
        password: Optional[str] = Field(default=None, description="Optional VNC access password"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
    ) -> Dict[str, Any]:
        """Configure VNC server."""
        start = time.perf_counter()
        params = {"identifier": identifier, "enabled": enabled, "port": port, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await DisplayController.configure_vnc(vmx_path, enabled, port, password, dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_configure_vnc", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("gui_configure_vnc", params, duration, False, error={"message": str(e)})
            raise
