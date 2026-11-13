"""
Win32 Window Discovery, Viewport Targeting, and Window State Management for VMware Workstation.
"""

import ctypes
from pathlib import Path
from typing import Any, List, Optional, Tuple

try:
    import win32con
    import win32gui
    import win32process
    HAS_WIN32_WINDOW = True
except ImportError:
    win32con = None
    win32gui = None
    win32process = None
    HAS_WIN32_WINDOW = False

from vmware_mcp.exceptions import VMwareMCPError, VMwareUnsupportedCapabilityError
from vmware_mcp.gui.models import WindowInfo
from vmware_mcp.logging import logger
from vmware_mcp.vmx.parser import VMXParser


class VMWindowController:
    """Discovers, focuses, and manipulates VMware Workstation desktop GUI windows and viewports."""

    VMWARE_WINDOW_CLASSES = {"VMUIFrame", "VMPlayerFrame", "VMwareWorkstation"}
    MKS_VIEWPORT_CLASSES = {"MKSEmbedded", "MKSWindow", "ViewPort"}

    @classmethod
    def get_window_info(cls, hwnd: int) -> WindowInfo:
        """Inspect and return structured details of a window handle."""
        try:
            title = win32gui.GetWindowText(hwnd)
        except Exception:
            title = ""
        try:
            class_name = win32gui.GetClassName(hwnd)
        except Exception:
            class_name = ""
        try:
            _, pid = win32process.GetWindowThreadProcessId(hwnd)
        except Exception:
            pid = 0
        try:
            is_visible = win32gui.IsWindowVisible(hwnd) != 0
        except Exception:
            is_visible = False
        try:
            is_foreground = win32gui.GetForegroundWindow() == hwnd
        except Exception:
            is_foreground = False

        try:
            rect = win32gui.GetWindowRect(hwnd)
        except Exception:
            rect = (0, 0, 0, 0)
        try:
            client_rect = win32gui.GetClientRect(hwnd)
        except Exception:
            client_rect = (0, 0, 0, 0)

        return WindowInfo(
            hwnd=hwnd,
            title=title,
            class_name=class_name,
            pid=pid,
            is_visible=is_visible,
            is_foreground=is_foreground,
            rect={"left": rect[0], "top": rect[1], "right": rect[2], "bottom": rect[3]},
            client_rect={"width": client_rect[2], "height": client_rect[3]},
        )

    @classmethod
    def find_all_vmware_windows(cls) -> List[WindowInfo]:
        """Enumerate all active VMware Workstation top-level windows."""
        found: List[WindowInfo] = []

        def _enum_handler(hwnd: int, extra: Any) -> bool:
            try:
                if not win32gui.IsWindowVisible(hwnd):
                    return True

                class_name = win32gui.GetClassName(hwnd)
                # Check class name first to avoid sending WM_GETTEXT to unrelated or hung windows
                if class_name in cls.VMWARE_WINDOW_CLASSES:
                    found.append(cls.get_window_info(hwnd))
                else:
                    title = win32gui.GetWindowText(hwnd)
                    if "VMware Workstation" in title or "VMware Player" in title:
                        found.append(cls.get_window_info(hwnd))
            except Exception:
                pass
            return True

        try:
            win32gui.EnumWindows(_enum_handler, None)
        except Exception as e:
            logger.debug(f"EnumWindows encountered non-fatal error: {e}")
        return found

    @classmethod
    def find_vm_window(cls, vmx_path: Path, display_name: Optional[str] = None) -> Optional[WindowInfo]:
        """
        Locate the specific VMware Workstation window hosting the target virtual machine.
        Matches by VM display name in the window title.
        """
        target_name = display_name
        if not target_name:
            entries = VMXParser.parse_file(vmx_path)
            target_name = entries.get("displayName", vmx_path.stem)

        target_name_lower = target_name.lower()
        windows = cls.find_all_vmware_windows()

        # First pass: title contains VM display name
        for win in windows:
            if target_name_lower in win.title.lower():
                return win

        # Second pass: if only one VMware window exists and it is visible
        if len(windows) == 1:
            return windows[0]

        return None

    @classmethod
    def find_mks_viewport(cls, parent_hwnd: int) -> Optional[int]:
        """
        Search child windows of the VMware Workstation frame to find the embedded MKS viewport handle.
        Direct mouse/keyboard input should target this viewport.
        """
        viewport_hwnd: Optional[int] = None

        def _child_enum(hwnd: int, extra: Any) -> bool:
            nonlocal viewport_hwnd
            c_name = win32gui.GetClassName(hwnd)
            if any(mks_cls.lower() in c_name.lower() for mks_cls in cls.MKS_VIEWPORT_CLASSES):
                viewport_hwnd = hwnd
                return False  # stop enumeration
            return True

        try:
            win32gui.EnumChildWindows(parent_hwnd, _child_enum, None)
        except Exception:
            pass

        return viewport_hwnd or parent_hwnd

    @classmethod
    def bring_to_foreground(cls, hwnd: int) -> bool:
        """Bring window to foreground and set active input focus."""
        try:
            # Restore if minimized
            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            else:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

            # Bypass Windows SetForegroundWindow restrictions using Alt key trick
            ctypes.windll.user32.keybd_event(win32con.VK_MENU, 0, 0, 0)
            ctypes.windll.user32.SetForegroundWindow(hwnd)
            ctypes.windll.user32.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
            return True
        except Exception as e:
            logger.warning(f"Could not bring window {hwnd} to foreground: {e}")
            return False

    @classmethod
    def set_fullscreen(cls, hwnd: int, fullscreen: bool = True) -> bool:
        """
        Toggle VMware Workstation fullscreen display mode.
        Sends Ctrl+Alt+Enter (VMware default fullscreen shortcut).
        """
        cls.bring_to_foreground(hwnd)
        # Send Ctrl+Alt+Enter
        VK_CONTROL = 0x11
        VK_MENU = 0x12  # Alt
        VK_RETURN = 0x0D

        # Key down
        ctypes.windll.user32.keybd_event(VK_CONTROL, 0, 0, 0)
        ctypes.windll.user32.keybd_event(VK_MENU, 0, 0, 0)
        ctypes.windll.user32.keybd_event(VK_RETURN, 0, 0, 0)

        # Key up
        ctypes.windll.user32.keybd_event(VK_RETURN, 0, win32con.KEYEVENTF_KEYUP, 0)
        ctypes.windll.user32.keybd_event(VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)
        ctypes.windll.user32.keybd_event(VK_CONTROL, 0, win32con.KEYEVENTF_KEYUP, 0)
        return True

    # Method aliases for host bridge and standard controller interface
    @classmethod
    def find_vmware_windows(cls) -> List[WindowInfo]:
        """Alias for find_all_vmware_windows."""
        return cls.find_all_vmware_windows()

    @classmethod
    def find_window_for_vm(cls, vmx_path: str, vm_name: Optional[str] = None) -> Optional[WindowInfo]:
        """Alias for find_vm_window taking string vmx_path."""
        return cls.find_vm_window(Path(vmx_path), display_name=vm_name)

    @classmethod
    def focus_window(cls, hwnd: int) -> bool:
        """Alias for bring_to_foreground."""
        return cls.bring_to_foreground(hwnd)
