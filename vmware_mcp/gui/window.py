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
from vmware_mcp.gui.models import VMDisplaySurfaceInfo, WindowInfo
from vmware_mcp.logging import logger
from vmware_mcp.vmx.parser import VMXParser


class VMWindowController:
    """Discovers, focuses, and manipulates VMware Workstation desktop GUI windows and viewports."""

    VMWARE_WINDOW_CLASSES = {"VMUIFrame", "VMPlayerFrame", "VMwareWorkstation"}
    MKS_VIEWPORT_CLASSES = {"MKSEmbedded", "MKSWindow", "ViewPort", "VMUIView", "VMViewPortFrame"}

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
        """Enumerate all active VMware top-level windows across Windows, Linux, and macOS."""
        import sys
        if sys.platform.startswith("darwin"):
            import asyncio
            from vmware_mcp.gui.macos_gui import MacOSGUIController
            try:
                return asyncio.run(MacOSGUIController.list_vmware_windows())
            except Exception:
                return []
        elif sys.platform.startswith("linux"):
            import asyncio
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            try:
                return asyncio.run(LinuxGUIController.list_vmware_windows())
            except Exception:
                return []

        if not HAS_WIN32_WINDOW:
            return []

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
            try:
                entries = VMXParser.parse_file(vmx_path)
                target_name = entries.get("displayName", vmx_path.stem)
            except Exception:
                target_name = vmx_path.stem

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
    def resolve_vm_surface(cls, vmx_path: Path, display_name: Optional[str] = None) -> Optional[VMDisplaySurfaceInfo]:
        """
        Locate the specific VMware window, identify the guest display surface handle (MKSEmbedded),
        and compute client and screen geometry.
        """
        if not HAS_WIN32_WINDOW:
            return None

        norm_vmx = vmx_path.resolve()
        target_name = display_name
        if not target_name:
            try:
                entries = VMXParser.parse_file(norm_vmx)
                target_name = entries.get("displayName", norm_vmx.stem)
            except Exception:
                target_name = norm_vmx.stem

        win = cls.find_vm_window(norm_vmx, target_name)
        if not win:
            return None

        main_hwnd = win.hwnd
        viewport_hwnd = cls.find_mks_viewport(main_hwnd) or main_hwnd

        try:
            viewport_class = win32gui.GetClassName(viewport_hwnd)
        except Exception:
            viewport_class = "Unknown"

        # Client rect of viewport (dimensions)
        try:
            c_rect = win32gui.GetClientRect(viewport_hwnd)
            width, height = c_rect[2], c_rect[3]
        except Exception:
            width, height = 0, 0

        # Screen rect of viewport
        try:
            screen_pt = win32gui.ClientToScreen(viewport_hwnd, (0, 0))
            screen_left, screen_top = screen_pt[0], screen_pt[1]
            screen_right = screen_left + width
            screen_bottom = screen_top + height
        except Exception:
            screen_left, screen_top, screen_right, screen_bottom = 0, 0, 0, 0

        is_minimized = False
        try:
            is_minimized = win32gui.IsIconic(main_hwnd) != 0
        except Exception:
            pass

        is_foreground = False
        try:
            is_foreground = win32gui.GetForegroundWindow() == main_hwnd
        except Exception:
            pass

        return VMDisplaySurfaceInfo(
            vmx_path=str(norm_vmx),
            display_name=target_name,
            main_window_hwnd=main_hwnd,
            main_window_title=win.title,
            viewport_hwnd=viewport_hwnd,
            viewport_class=viewport_class,
            viewport_rect={"width": width, "height": height},
            screen_rect={
                "left": screen_left,
                "top": screen_top,
                "right": screen_right,
                "bottom": screen_bottom,
            },
            is_minimized=is_minimized,
            is_foreground=is_foreground,
            tab_name=target_name if target_name in win.title else None,
        )

    @classmethod
    def bring_to_foreground(cls, hwnd: int, viewport_hwnd: Optional[int] = None) -> bool:
        """Bring window to foreground and set active input focus across platforms."""
        import sys
        if sys.platform.startswith("darwin"):
            import asyncio
            from vmware_mcp.gui.macos_gui import MacOSGUIController
            try:
                return asyncio.run(MacOSGUIController.focus_window(hwnd))
            except Exception:
                return False
        elif sys.platform.startswith("linux"):
            import asyncio
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            try:
                return asyncio.run(LinuxGUIController.focus_window(hwnd))
            except Exception:
                return False

        try:
            if not HAS_WIN32_WINDOW:
                return False

            if win32gui.IsIconic(hwnd):
                win32gui.ShowWindow(hwnd, win32con.SW_RESTORE)
            else:
                win32gui.ShowWindow(hwnd, win32con.SW_SHOW)

            # Thread input attachment trick for guaranteed foreground activation
            current_thread = ctypes.windll.kernel32.GetCurrentThreadId()
            target_thread, _ = win32process.GetWindowThreadProcessId(hwnd)

            attached = False
            if current_thread != target_thread and hasattr(ctypes.windll.user32, "AttachThreadInput"):
                attached = bool(ctypes.windll.user32.AttachThreadInput(current_thread, target_thread, True))

            try:
                # Bypass Windows SetForegroundWindow restrictions using Alt key trick
                ctypes.windll.user32.keybd_event(win32con.VK_MENU, 0, 0, 0)
                ctypes.windll.user32.SetForegroundWindow(hwnd)
                ctypes.windll.user32.keybd_event(win32con.VK_MENU, 0, win32con.KEYEVENTF_KEYUP, 0)

                target_focus = viewport_hwnd or hwnd
                win32gui.SetFocus(target_focus)
            finally:
                if attached:
                    ctypes.windll.user32.AttachThreadInput(current_thread, target_thread, False)

            return True
        except Exception as e:
            logger.warning(f"Could not bring window {hwnd} to foreground: {e}")
            return False

    @classmethod
    def set_fullscreen(cls, hwnd: int, fullscreen: bool = True) -> bool:
        """
        Toggle VMware fullscreen display mode.
        """
        import sys
        if sys.platform.startswith("darwin"):
            import asyncio
            from vmware_mcp.gui.macos_gui import MacOSGUIController
            try:
                return asyncio.run(MacOSGUIController.set_fullscreen(hwnd, fullscreen))
            except Exception:
                return False
        elif sys.platform.startswith("linux"):
            import asyncio
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            try:
                return asyncio.run(LinuxGUIController.set_fullscreen(hwnd, fullscreen))
            except Exception:
                return False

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

    @classmethod
    def is_desktop_locked(cls) -> bool:
        """
        Detect whether the interactive desktop is currently locked across platforms.
        """
        import sys
        if sys.platform.startswith("darwin") or sys.platform.startswith("linux"):
            from vmware_mcp.host import get_host_adapter
            return get_host_adapter().is_desktop_locked()

        if not HAS_WIN32_WINDOW:
            return False
        try:
            user32 = ctypes.windll.user32
            hdesk = user32.OpenInputDesktop(0, False, 0x0100)
            if hdesk == 0:
                err = ctypes.GetLastError()
                if err in (5, 0):  # 5 = ERROR_ACCESS_DENIED
                    return True
            else:
                user32.CloseDesktop(hdesk)
                return False
        except Exception:
            pass
        return False
