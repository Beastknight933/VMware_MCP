"""
GUI Subsystem Bridge Handler: Multi-VM Window Discovery, Viewport Targeting,
Screen Capture, HID Input, Clipboard Integration, and Session 0 Isolation Enforcement.
"""

import os
import ctypes
from pathlib import Path
from typing import Any, Dict, List, Optional

from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.gui.clipboard import ClipboardController
from vmware_mcp.gui.display import DisplayController
from vmware_mcp.gui.input import InputInjector
from vmware_mcp.gui.models import MouseButton
from vmware_mcp.gui.screenshot import ScreenshotEngine
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.exceptions import (
    VMwareDesktopLockedError,
    VMwareMCPError,
    VMwareSessionZeroError,
)
from vmware_mcp.logging import logger
from vmware_mcp.vm.resolver import VMResolver


class GUIBridgeHandler:
    """Dispatches GUI and Display operations on the interactive Windows host."""

    def __init__(self):
        self.window_controller = VMWindowController
        self.screenshot_engine = ScreenshotEngine
        self.input_injector = InputInjector
        self.display_controller = DisplayController
        self.clipboard_controller = ClipboardController

    def _assert_interactive_session(self, operation: str, allow_locked: bool = True) -> None:
        """Verify that the bridge is running in an interactive session (Session 1+), not Session 0, and not locked if required."""
        sid = get_current_session_id()
        if sid == 0:
            raise VMwareSessionZeroError(operation=operation, session_id=sid)
        if not allow_locked and self.window_controller.is_desktop_locked():
            raise VMwareDesktopLockedError(operation=operation)

    async def list_windows(self, include_child_windows: bool = False) -> List[Dict[str, Any]]:
        """List all VMware-related top-level windows."""
        self._assert_interactive_session("list_windows")
        windows = self.window_controller.find_all_vmware_windows()
        return [w.model_dump() for w in windows]

    async def resolve_vm_surface(self, identifier: str) -> Optional[Dict[str, Any]]:
        """
        Identify the exact window, tab, and MKS guest display viewport surface for a target VM.
        Supports multiple open VMware windows and multi-tab VMware frames.
        """
        self._assert_interactive_session("resolve_vm_surface")
        vmx_path = VMResolver.resolve_vmx(identifier)
        surface = self.window_controller.resolve_vm_surface(vmx_path)
        return surface.model_dump() if surface else None

    async def find_window_for_vm(self, vmx_path: str, title_fragment: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Find the window handle associated with a virtual machine."""
        self._assert_interactive_session("find_window_for_vm")
        win = self.window_controller.find_vm_window(Path(vmx_path), display_name=title_fragment)
        return win.model_dump() if win else None

    async def focus_window(self, hwnd: int) -> bool:
        """Bring window to foreground and set active input focus."""
        self._assert_interactive_session("focus_window")
        return self.window_controller.bring_to_foreground(hwnd)

    async def focus_vm(self, identifier: str) -> Dict[str, Any]:
        """
        Identify which window hosts the specified VM and bring it to the foreground,
        focusing the guest MKS display viewport.
        """
        self._assert_interactive_session("focus_vm")
        vmx_path = VMResolver.resolve_vmx(identifier)
        surface = self.window_controller.resolve_vm_surface(vmx_path)
        if not surface:
            raise VMwareMCPError(
                f"No open VMware GUI window found for VM '{identifier}'. Open the window using vm_open_gui.",
                code="ERR_WINDOW_NOT_FOUND",
            )

        success = self.window_controller.bring_to_foreground(surface.main_window_hwnd, surface.viewport_hwnd)
        return {
            "success": success,
            "main_hwnd": surface.main_window_hwnd,
            "viewport_hwnd": surface.viewport_hwnd,
            "display_name": surface.display_name,
        }

    async def set_window_state(self, hwnd: int, state: str) -> Dict[str, Any]:
        """
        Configure window state: 'restore', 'minimize', 'maximize', 'fullscreen', 'show', 'hide'.
        """
        self._assert_interactive_session("set_window_state")
        import win32gui
        import win32con

        st = state.lower().strip()
        cmd_map = {
            "restore": win32con.SW_RESTORE,
            "minimize": win32con.SW_MINIMIZE,
            "maximize": win32con.SW_MAXIMIZE,
            "show": win32con.SW_SHOW,
            "hide": win32con.SW_HIDE,
        }

        if st == "fullscreen":
            success = self.window_controller.set_fullscreen(hwnd, True)
            return {"hwnd": hwnd, "state": "fullscreen", "success": success}

        cmd = cmd_map.get(st)
        if cmd is None:
            raise VMwareMCPError(f"Unsupported window state '{state}'. Supported: restore, minimize, maximize, fullscreen, show, hide.")

        win32gui.ShowWindow(hwnd, cmd)
        return {"hwnd": hwnd, "state": st, "success": True}

    async def capture_screen(
        self,
        vmx_path: str,
        output_path: Optional[str] = None,
        backend: str = "auto",
        prefer_mks: bool = True,
        include_base64: bool = True,
    ) -> Dict[str, Any]:
        """
        Capture screenshot via direct MKS hypervisor framebuffer, Win32 window grab, or VMware Tools.
        Automatically identifies the target VM's guest display surface.
        """
        self._assert_interactive_session("capture_screen")
        dest = Path(output_path) if output_path else None
        chosen_backend = backend
        if chosen_backend == "auto" and not prefer_mks:
            chosen_backend = "win32"

        result = await self.screenshot_engine.capture(
            vmx_path=Path(vmx_path),
            output_path=dest,
            backend=chosen_backend,
            include_base64=include_base64,
        )
        return result.model_dump()

    async def send_keys(
        self,
        vmx_path: str,
        text: Optional[str] = None,
        keys: Optional[List[str]] = None,
        hwnd: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Inject keyboard input via vmcli MKS or Win32 SendInput.
        Targets the specific VM surface.
        """
        self._assert_interactive_session("send_keys", allow_locked=False)
        p = Path(vmx_path)

        # If HWND not specified, attempt to bring VM window to foreground
        if hwnd:
            self.window_controller.bring_to_foreground(hwnd)
        else:
            surface = self.window_controller.resolve_vm_surface(p)
            if surface:
                self.window_controller.bring_to_foreground(surface.main_window_hwnd, surface.viewport_hwnd)

        if text:
            return await self.input_injector.type_text(p, text)
        elif keys:
            return await self.input_injector.send_key_combination(p, keys)
        else:
            raise VMwareMCPError("Either 'text' or 'keys' must be provided for send_keys.")

    async def send_mouse(
        self,
        vmx_path: str,
        action: str,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        scroll_delta: int = 0,
        hwnd: Optional[int] = None,
    ) -> Dict[str, Any]:
        """
        Inject mouse events into the virtual machine guest display viewport.
        Coordinates (x, y) are relative to the guest viewport display surface.
        """
        self._assert_interactive_session("send_mouse", allow_locked=False)
        p = Path(vmx_path)

        if hwnd:
            self.window_controller.bring_to_foreground(hwnd)
        else:
            surface = self.window_controller.resolve_vm_surface(p)
            if surface:
                self.window_controller.bring_to_foreground(surface.main_window_hwnd, surface.viewport_hwnd)

        btn = MouseButton(button.lower()) if button else MouseButton.LEFT
        act = action.lower()

        if act == "move":
            if x is None or y is None:
                raise VMwareMCPError("Coordinates 'x' and 'y' required for mouse move.")
            return await self.input_injector.move_mouse(p, x=x, y=y)
        elif act == "click":
            if x is None or y is None:
                raise VMwareMCPError("Coordinates 'x' and 'y' required for mouse click.")
            return await self.input_injector.click(p, x=x, y=y, button=btn)
        elif act == "double_click":
            if x is None or y is None:
                raise VMwareMCPError("Coordinates 'x' and 'y' required for double-click.")
            return await self.input_injector.double_click(p, x=x, y=y)
        elif act == "scroll":
            return await self.input_injector.scroll(p, delta=scroll_delta, x=x, y=y)
        else:
            raise VMwareMCPError(f"Unsupported mouse action '{action}'.")

    async def clipboard_read(self) -> Dict[str, Any]:
        """Read current text from Windows host clipboard with retry loop."""
        self._assert_interactive_session("clipboard_read")
        content = self.clipboard_controller.get_text()
        return {"content": content, "has_text": content is not None}

    async def clipboard_write(self, text: str) -> Dict[str, Any]:
        """Write text to Windows host clipboard with retry loop."""
        self._assert_interactive_session("clipboard_write")
        success = self.clipboard_controller.set_text(text)
        return {"success": success, "bytes_written": len(text.encode("utf-8"))}

    async def clipboard_clear(self) -> Dict[str, Any]:
        """Clear all contents from Windows host clipboard."""
        self._assert_interactive_session("clipboard_clear")
        import win32clipboard
        try:
            win32clipboard.OpenClipboard()
            win32clipboard.EmptyClipboard()
            win32clipboard.CloseClipboard()
            return {"success": True}
        except Exception as e:
            return {"success": False, "error": str(e)}

    async def get_display_state(self, vmx_path: str) -> Dict[str, Any]:
        """Query display state, surface geometry, and active window metrics."""
        self._assert_interactive_session("get_display_state")
        state = await self.display_controller.get_display_state(Path(vmx_path))
        return state.model_dump()
