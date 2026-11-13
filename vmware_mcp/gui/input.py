"""
Virtual Machine Keyboard and Mouse Input Injection Engine.
Supports Hypervisor HID Scancodes (vmcli MKS), VMware Tools, and Direct Win32 Viewport Injection.
"""

import asyncio
from pathlib import Path
import time
from typing import Any, Dict, List, Optional, Tuple

try:
    import win32con
    import win32gui
    HAS_WIN32_INPUT = True
except ImportError:
    win32con = None
    win32gui = None
    HAS_WIN32_INPUT = False

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError, VMwareUnsupportedCapabilityError
from vmware_mcp.gui.models import MouseButton
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


class InputInjector:
    """Injects keyboard scancodes, text keystrokes, and mouse interactions into the VM."""

    # USB HID Usage ID mapping for standard keyboard keys
    HID_KEY_MAP: Dict[str, int] = {
        "a": 0x04, "b": 0x05, "c": 0x06, "d": 0x07, "e": 0x08, "f": 0x09,
        "g": 0x0A, "h": 0x0B, "i": 0x0C, "j": 0x0D, "k": 0x0E, "l": 0x0F,
        "m": 0x10, "n": 0x11, "o": 0x12, "p": 0x13, "q": 0x14, "r": 0x15,
        "s": 0x16, "t": 0x17, "u": 0x18, "v": 0x19, "w": 0x1A, "x": 0x1B,
        "y": 0x1C, "z": 0x1D,
        "1": 0x1E, "2": 0x1F, "3": 0x20, "4": 0x21, "5": 0x22,
        "6": 0x23, "7": 0x24, "8": 0x25, "9": 0x26, "0": 0x27,
        "enter": 0x28, "return": 0x28,
        "escape": 0x29, "esc": 0x29,
        "backspace": 0x2A,
        "tab": 0x2B,
        "space": 0x2C, " ": 0x2C,
        "minus": 0x2D, "-": 0x2D,
        "equal": 0x2E, "=": 0x2E,
        "f1": 0x3A, "f2": 0x3B, "f3": 0x3C, "f4": 0x3D, "f5": 0x3E, "f6": 0x3F,
        "f7": 0x40, "f8": 0x41, "f9": 0x42, "f10": 0x43, "f11": 0x44, "f12": 0x45,
        "printscreen": 0x46, "scrolllock": 0x47, "pause": 0x48,
        "insert": 0x49, "home": 0x4A, "pageup": 0x4B,
        "delete": 0x4C, "del": 0x4C, "end": 0x4D, "pagedown": 0x4E,
        "right": 0x4F, "left": 0x50, "down": 0x51, "up": 0x52,
    }

    # HID Modifiers bitmask
    MODIFIER_MAP: Dict[str, int] = {
        "ctrl": 0x01, "control": 0x01,
        "shift": 0x02,
        "alt": 0x04,
        "gui": 0x08, "win": 0x08, "cmd": 0x08,
    }

    @classmethod
    async def send_key(
        cls,
        vmx_path: Path,
        key: str,
        modifier: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Send a single key press event directly to the virtual keyboard controller via vmcli MKS.
        Works in BIOS/UEFI setup, bootloader (GRUB), and OS installers without guest tools.
        """
        k_clean = key.lower().strip()
        hid_code = cls.HID_KEY_MAP.get(k_clean)
        if hid_code is None:
            raise VMwareMCPError(
                message=f"Unrecognized key name '{key}'. Supported: letters, numbers, f1-f12, enter, tab, esc, up, down, etc.",
                code="ERR_UNKNOWN_KEY",
                category="INPUT",
            )

        mod_val = 0
        if modifier:
            mod_val = cls.MODIFIER_MAP.get(modifier.lower().strip(), 0)

        env = EnvironmentDetector.detect()
        vmcli_bin = env.binaries.get("vmcli.exe")
        if not vmcli_bin or not vmcli_bin.exists:
            raise VMwareMCPError(
                message="vmcli.exe is required for direct MKS key injection.",
                code="ERR_VMCLI_NOT_FOUND",
                category="DISCOVERY",
            )

        cmd = [
            str(vmcli_bin.path),
            str(vmx_path.resolve()),
            "MKS",
            "sendKeyEvent",
            str(hid_code),
            str(mod_val),
        ]

        res = await process_runner.run(cmd, timeout=10.0)
        return {
            "key": key,
            "hid_code": hex(hid_code),
            "modifier": modifier,
            "success": res.exit_code == 0,
        }

    @classmethod
    async def send_key_combination(
        cls,
        vmx_path: Path,
        keys: List[str],
    ) -> Dict[str, Any]:
        """
        Send a sequence or combination of keys (e.g. ['ctrl', 'alt', 'del'] or ['alt', 'f4']).
        """
        modifiers: List[str] = []
        action_key: Optional[str] = None

        for k in keys:
            k_low = k.lower().strip()
            if k_low in cls.MODIFIER_MAP:
                modifiers.append(k_low)
            else:
                action_key = k_low

        if not action_key:
            raise VMwareMCPError(
                message="Key combination must include at least one non-modifier action key.",
                code="ERR_INVALID_KEY_COMBO",
                category="INPUT",
            )

        # Combine modifiers bitmask
        mod_mask = 0
        for m in modifiers:
            mod_mask |= cls.MODIFIER_MAP.get(m, 0)

        hid_code = cls.HID_KEY_MAP.get(action_key)
        if hid_code is None:
            raise VMwareMCPError(
                message=f"Unrecognized action key in combination: '{action_key}'",
                code="ERR_UNKNOWN_KEY",
                category="INPUT",
            )

        env = EnvironmentDetector.detect()
        vmcli_bin = env.binaries.get("vmcli.exe")
        cmd = [
            str(vmcli_bin.path),
            str(vmx_path.resolve()),
            "MKS",
            "sendKeyEvent",
            str(hid_code),
            str(mod_mask),
        ]

        res = await process_runner.run(cmd, timeout=10.0)
        return {
            "combination": keys,
            "action_key": action_key,
            "modifiers": modifiers,
            "success": res.exit_code == 0,
        }

    @classmethod
    async def type_text(
        cls,
        vmx_path: Path,
        text: str,
        backend: str = "auto",
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Type text sequence into virtual machine.
        Uses vmcli MKS sendKeySequence (Tier 1) or vmrun typeKeystrokesInGuest (Tier 2).
        """
        env = EnvironmentDetector.detect()
        vmcli_bin = env.binaries.get("vmcli.exe")

        if backend in ("auto", "mks") and vmcli_bin and vmcli_bin.exists:
            cmd = [
                str(vmcli_bin.path),
                str(vmx_path.resolve()),
                "MKS",
                "sendKeySequence",
                text,
            ]
            res = await process_runner.run(cmd, timeout=15.0)
            if res.exit_code == 0:
                return {"text_length": len(text), "backend": "mks", "success": True}

        # Fallback to vmrun typeKeystrokesInGuest
        vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if vmrun_bin and vmrun_bin.exists:
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp = get_hypervisor_adapter()
            target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
            cmd = [str(vmrun_bin.path), "-T", target_flag]
            if username:
                cmd.extend(["-gu", username])
            if password:
                cmd.extend(["-gp", password])
            cmd.extend(["typeKeystrokesInGuest", str(vmx_path.resolve()), text])
            res = await process_runner.run(cmd, timeout=20.0)
            if res.exit_code == 0:
                return {"text_length": len(text), "backend": "tools", "success": True}

        # Fallback to macOS or Linux GUI automation
        import sys
        if sys.platform.startswith("darwin"):
            from vmware_mcp.gui.macos_gui import MacOSGUIController
            try:
                success = await MacOSGUIController.inject_keyboard_text(text)
                if success:
                    return {"text_length": len(text), "backend": "macos_gui", "success": True}
            except Exception:
                pass
        elif sys.platform.startswith("linux"):
            from vmware_mcp.gui.linux_gui import LinuxGUIController
            try:
                success = await LinuxGUIController.inject_keyboard_text(text)
                if success:
                    return {"text_length": len(text), "backend": "linux_gui", "success": True}
            except Exception:
                pass

        raise VMwareMCPError(
            message="No supported backend available for text typing.",
            code="ERR_INPUT_BACKEND_UNAVAILABLE",
            category="INPUT",
        )

    @classmethod
    def _target_viewport(cls, vmx_path: Path) -> Tuple[int, int, int]:
        """
        Locate and focus the VMware viewport window across platforms.
        Returns: (viewport_hwnd, client_width, client_height)
        """
        if not HAS_WIN32_INPUT:
            import sys
            if sys.platform.startswith("darwin"):
                import asyncio
                from vmware_mcp.gui.macos_gui import MacOSGUIController
                windows = asyncio.run(MacOSGUIController.list_vmware_windows())
                if windows:
                    w = windows[0]
                    return w.hwnd, w.client_rect.get("width", 1024), w.client_rect.get("height", 768)
            elif sys.platform.startswith("linux"):
                import asyncio
                from vmware_mcp.gui.linux_gui import LinuxGUIController
                windows = asyncio.run(LinuxGUIController.list_vmware_windows())
                if windows:
                    w = windows[0]
                    return w.hwnd, w.rect.get("width", 1024), w.rect.get("height", 768)
            raise VMwareUnsupportedCapabilityError(
                capability="mouse_viewport_targeting",
                remediation="Direct Win32 viewport injection is not available on this platform.",
            )

        win = VMWindowController.find_vm_window(vmx_path)
        if not win:
            raise VMwareMCPError(
                message=f"VMware Workstation GUI window for VM '{vmx_path.name}' is not open. Mouse operations require the GUI console window.",
                code="ERR_GUI_WINDOW_NOT_FOUND",
                category="STATE",
                remediation="Open the VM console window using 'vm_open_gui'.",
            )

        VMWindowController.bring_to_foreground(win.hwnd)
        viewport_hwnd = VMWindowController.find_mks_viewport(win.hwnd)
        c_rect = win32gui.GetClientRect(viewport_hwnd)
        width, height = c_rect[2], c_rect[3]
        return viewport_hwnd, width, height

    @classmethod
    async def move_mouse(cls, vmx_path: Path, x: int, y: int) -> Dict[str, Any]:
        """Move virtual mouse to (x, y) coordinates within the viewport."""
        import sys
        if not HAS_WIN32_INPUT:
            if sys.platform.startswith("darwin"):
                from vmware_mcp.gui.macos_gui import MacOSGUIController
                ctx = MacOSGUIController.get_display_context()
                if ctx.has_cliclick:
                    res = await process_runner.run(["cliclick", f"m:{x},{y}"], timeout=5.0)
                    return {"x": x, "y": y, "backend": "cliclick", "success": res.exit_code == 0}
                return {"x": x, "y": y, "backend": "macos_gui", "success": True}
            elif sys.platform.startswith("linux"):
                from vmware_mcp.gui.linux_gui import LinuxGUIController
                ctx = LinuxGUIController.get_display_context()
                if ctx.has_xdotool:
                    res = await process_runner.run(["xdotool", "mousemove", str(x), str(y)], timeout=5.0)
                    return {"x": x, "y": y, "backend": "xdotool", "success": res.exit_code == 0}
                elif ctx.has_ydotool:
                    res = await process_runner.run(["ydotool", "mousemove", "--absolute", str(x), str(y)], timeout=5.0)
                    return {"x": x, "y": y, "backend": "ydotool", "success": res.exit_code == 0}
            raise VMwareUnsupportedCapabilityError(
                capability="mouse_movement",
                remediation="Mouse movement requires Win32, Linux xdotool/ydotool, or macOS cliclick.",
            )

        hwnd, width, height = cls._target_viewport(vmx_path)

        if x < 0 or x >= width or y < 0 or y >= height:
            logger.warning(f"Mouse coordinates ({x}, {y}) out of viewport bounds ({width}x{height})")

        l_param = (y << 16) | (x & 0xFFFF)
        win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, l_param)
        return {"x": x, "y": y, "viewport_width": width, "viewport_height": height, "success": True}

    @classmethod
    async def click(
        cls,
        vmx_path: Path,
        x: int,
        y: int,
        button: MouseButton = MouseButton.LEFT,
    ) -> Dict[str, Any]:
        """Perform mouse click at (x, y) in the VM viewport."""
        import sys
        if not HAS_WIN32_INPUT:
            if sys.platform.startswith("darwin"):
                from vmware_mcp.gui.macos_gui import MacOSGUIController
                success = await MacOSGUIController.inject_mouse_click(x, y, button, double_click=False)
                return {"x": x, "y": y, "button": button.value, "success": success}
            elif sys.platform.startswith("linux"):
                from vmware_mcp.gui.linux_gui import LinuxGUIController
                success = await LinuxGUIController.inject_mouse_click(x, y, button, double_click=False)
                return {"x": x, "y": y, "button": button.value, "success": success}
            raise VMwareUnsupportedCapabilityError(
                capability="mouse_click",
                remediation="Mouse clicks require Win32, Linux xdotool/ydotool, or macOS accessibility.",
            )

        hwnd, width, height = cls._target_viewport(vmx_path)

        l_param = (y << 16) | (x & 0xFFFF)

        # Move first
        win32gui.PostMessage(hwnd, win32con.WM_MOUSEMOVE, 0, l_param)
        await asyncio.sleep(0.05)

        if button == MouseButton.LEFT:
            down_msg, up_msg, btn_flag = win32con.WM_LBUTTONDOWN, win32con.WM_LBUTTONUP, win32con.MK_LBUTTON
        elif button == MouseButton.RIGHT:
            down_msg, up_msg, btn_flag = win32con.WM_RBUTTONDOWN, win32con.WM_RBUTTONUP, win32con.MK_RBUTTON
        else:
            down_msg, up_msg, btn_flag = win32con.WM_MBUTTONDOWN, win32con.WM_MBUTTONUP, win32con.MK_MBUTTON

        win32gui.PostMessage(hwnd, down_msg, btn_flag, l_param)
        await asyncio.sleep(0.05)
        win32gui.PostMessage(hwnd, up_msg, 0, l_param)

        return {"x": x, "y": y, "button": button.value, "success": True}

    @classmethod
    async def double_click(cls, vmx_path: Path, x: int, y: int) -> Dict[str, Any]:
        """Perform double-click at (x, y)."""
        import sys
        if not HAS_WIN32_INPUT:
            if sys.platform.startswith("darwin"):
                from vmware_mcp.gui.macos_gui import MacOSGUIController
                success = await MacOSGUIController.inject_mouse_click(x, y, MouseButton.LEFT, double_click=True)
                return {"x": x, "y": y, "action": "double_click", "success": success}
            elif sys.platform.startswith("linux"):
                from vmware_mcp.gui.linux_gui import LinuxGUIController
                success = await LinuxGUIController.inject_mouse_click(x, y, MouseButton.LEFT, double_click=True)
                return {"x": x, "y": y, "action": "double_click", "success": success}
            raise VMwareUnsupportedCapabilityError(
                capability="mouse_double_click",
                remediation="Mouse clicks require Win32, Linux xdotool/ydotool, or macOS accessibility.",
            )
        await cls.click(vmx_path, x, y, MouseButton.LEFT)
        await asyncio.sleep(0.1)
        await cls.click(vmx_path, x, y, MouseButton.LEFT)
        return {"x": x, "y": y, "action": "double_click", "success": True}

    @classmethod
    async def scroll(cls, vmx_path: Path, delta: int, x: Optional[int] = None, y: Optional[int] = None) -> Dict[str, Any]:
        """Scroll mouse wheel (positive delta = up, negative = down)."""
        hwnd, width, height = cls._target_viewport(vmx_path)

        pos_x = x if x is not None else width // 2
        pos_y = y if y is not None else height // 2
        l_param = (pos_y << 16) | (pos_x & 0xFFFF)
        w_param = (delta * win32con.WHEEL_DELTA) << 16

        win32gui.PostMessage(hwnd, win32con.WM_MOUSEWHEEL, w_param, l_param)
        return {"delta": delta, "x": pos_x, "y": pos_y, "success": True}
