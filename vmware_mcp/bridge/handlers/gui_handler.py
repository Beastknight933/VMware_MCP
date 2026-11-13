"""
GUI Subsystem Bridge Handler: Window inspection, Screen capture, HID Input, Clipboard.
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
from vmware_mcp.exceptions import VMwareSessionZeroError, VMwareMCPError
from vmware_mcp.logging import logger


class GUIBridgeHandler:
    """Dispatches GUI and Display operations on the interactive Windows host."""

    def __init__(self):
        self.window_controller = VMWindowController
        self.screenshot_engine = ScreenshotEngine
        self.input_injector = InputInjector
        self.display_controller = DisplayController
        self.clipboard_controller = ClipboardController

    def _assert_interactive_session(self, operation: str) -> None:
        """Verify that the bridge is running in an interactive session (Session 1+), not Session 0."""
        sid = get_current_session_id()
        if sid == 0:
            raise VMwareSessionZeroError(operation=operation, session_id=sid)

    async def list_windows(self, include_child_windows: bool = False) -> List[Dict[str, Any]]:
        """List all VMware-related top-level windows."""
        self._assert_interactive_session("list_windows")
        windows = self.window_controller.find_all_vmware_windows()
        return [w.model_dump() for w in windows]

    async def find_window_for_vm(self, vmx_path: str, title_fragment: Optional[str] = None) -> Optional[Dict[str, Any]]:
        """Find the exact window handle associated with a virtual machine."""
        self._assert_interactive_session("find_window_for_vm")
        win = self.window_controller.find_vm_window(Path(vmx_path), display_name=title_fragment)
        return win.model_dump() if win else None

    async def focus_window(self, hwnd: int) -> bool:
        """Bring window to foreground and set input focus."""
        self._assert_interactive_session("focus_window")
        return self.window_controller.bring_to_foreground(hwnd)

    async def capture_screen(
        self,
        vmx_path: str,
        output_path: Optional[str] = None,
        prefer_mks: bool = True,
        include_base64: bool = True,
    ) -> Dict[str, Any]:
        """Capture screenshot via direct MKS or Win32 desktop window grab."""
        self._assert_interactive_session("capture_screen")
        dest = Path(output_path) if output_path else None
        backend = "mks" if prefer_mks else "auto"
        result = await self.screenshot_engine.capture(
            vmx_path=Path(vmx_path),
            output_path=dest,
            backend=backend,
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
        """Inject keyboard input via vmcli MKS or Win32 SendInput."""
        self._assert_interactive_session("send_keys")
        if hwnd:
            self.window_controller.bring_to_foreground(hwnd)

        p = Path(vmx_path)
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
        """Inject mouse events into the virtual machine viewport."""
        self._assert_interactive_session("send_mouse")
        if hwnd:
            self.window_controller.bring_to_foreground(hwnd)

        p = Path(vmx_path)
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
        """Read current text from Windows host clipboard."""
        self._assert_interactive_session("clipboard_read")
        content = self.clipboard_controller.get_text()
        return {"content": content, "has_text": content is not None}

    async def clipboard_write(self, text: str) -> Dict[str, Any]:
        """Write text to Windows host clipboard."""
        self._assert_interactive_session("clipboard_write")
        success = self.clipboard_controller.set_text(text)
        return {"success": success, "bytes_written": len(text.encode("utf-8"))}

    async def get_display_state(self, vmx_path: str) -> Dict[str, Any]:
        """Query display state and active window metrics."""
        self._assert_interactive_session("get_display_state")
        state = await self.display_controller.get_display_state(Path(vmx_path))
        return state.model_dump()
