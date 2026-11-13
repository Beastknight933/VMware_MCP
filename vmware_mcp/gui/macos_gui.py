"""
Native macOS GUI Automation and Screen Capture Controller for VMware Fusion.
Coordinates window discovery, focus management, input injection, clipboard sync,
and screenshot capture using AppleScript (osascript), screencapture, pbcopy/pbpaste,
and optional cliclick utility.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

from vmware_mcp.exceptions import VMwareMCPError, VMwareMacOSPermissionError, VMwareUnsupportedCapabilityError
from vmware_mcp.gui.models import MouseButton, WindowInfo
from vmware_mcp.host.darwin import DarwinHostAdapter
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


@dataclass
class MacOSDisplayContext:
    """Detected graphical environment and tool attributes for the active macOS session."""

    display_server: str = "aqua"
    desktop_environment: str = "macos"
    has_osascript: bool = True
    has_screencapture: bool = True
    has_cliclick: bool = False
    has_pbcopy: bool = True
    has_pbpaste: bool = True
    has_accessibility_permission: bool = True
    has_screen_recording_permission: bool = True


class MacOSGUIController:
    """
    Coordinates GUI interactions with VMware Fusion on macOS.
    Integrates with AppleScript via osascript, screencapture CLI, and native pasteboards.
    Respects macOS TCC (Transparency, Consent, and Control) privacy boundaries.
    """

    @classmethod
    def get_display_context(cls) -> MacOSDisplayContext:
        """Inspect available macOS CLI utilities and security permissions."""
        has_osascript = bool(shutil.which("osascript"))
        has_screencapture = bool(shutil.which("screencapture"))
        has_cliclick = bool(shutil.which("cliclick"))
        has_pbcopy = bool(shutil.which("pbcopy"))
        has_pbpaste = bool(shutil.which("pbpaste"))

        has_accessibility = DarwinHostAdapter.check_accessibility_permission()
        has_screen_rec = DarwinHostAdapter.check_screen_recording_permission()

        return MacOSDisplayContext(
            display_server="aqua",
            desktop_environment="macos",
            has_osascript=has_osascript,
            has_screencapture=has_screencapture,
            has_cliclick=has_cliclick,
            has_pbcopy=has_pbcopy,
            has_pbpaste=has_pbpaste,
            has_accessibility_permission=has_accessibility,
            has_screen_recording_permission=has_screen_rec,
        )

    # --------------------------------------------------------------------------
    # Window Discovery and Management
    # --------------------------------------------------------------------------

    @classmethod
    async def list_vmware_windows(cls) -> List[WindowInfo]:
        """
        Enumerate all active VMware Fusion top-level windows using AppleScript.
        """
        script = (
            'tell application "System Events"\n'
            '    if not (exists process "VMware Fusion") then\n'
            '        return ""\n'
            '    end if\n'
            '    tell process "VMware Fusion"\n'
            '        set outList to {}\n'
            '        set winList to every window\n'
            '        repeat with w in winList\n'
            '            set wTitle to name of w\n'
            '            set wPos to position of w\n'
            '            set wSize to size of w\n'
            '            set end of outList to (wTitle & "||" & (item 1 of wPos) & "," & (item 2 of wPos) & "||" & (item 1 of wSize) & "," & (item 2 of wSize))\n'
            '        end repeat\n'
            '        set AppleScript\'s text item delimiters to "\n"\n'
            '        return outList as text\n'
            '    end tell\n'
            'end tell\n'
        )

        res = await process_runner.run(["osascript", "-e", script], timeout=5.0)
        if res.exit_code != 0 or not res.stdout.strip():
            return []

        windows: List[WindowInfo] = []
        lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]

        for i, line in enumerate(lines):
            try:
                parts = line.split("||")
                if len(parts) < 3:
                    continue
                title = parts[0]
                pos_parts = parts[1].split(",")
                size_parts = parts[2].split(",")

                x, y = int(float(pos_parts[0])), int(float(pos_parts[1]))
                w, h = int(float(size_parts[0])), int(float(size_parts[1]))

                wid = 1000 + i + 1

                windows.append(
                    WindowInfo(
                        hwnd=wid,
                        title=title,
                        class_name="NSWindow",
                        pid=0,
                        is_visible=True,
                        is_foreground=(i == 0),
                        rect={"left": x, "top": y, "right": x + w, "bottom": y + h},
                        client_rect={"width": w, "height": h},
                    )
                )
            except Exception as e:
                logger.debug(f"Failed to parse macOS window line '{line}': {e}")

        return windows

    @classmethod
    async def find_window_for_vm(cls, vmx_path: str, vm_name: Optional[str] = None) -> Optional[WindowInfo]:
        """Locate the specific VMware Fusion window hosting the target VM."""
        from pathlib import Path
        path = Path(vmx_path)
        target_name = vm_name or path.stem
        target_lower = target_name.lower()

        windows = await cls.list_vmware_windows()
        for win in windows:
            if target_lower in win.title.lower():
                return win

        if windows:
            return windows[0]
        return None

    @classmethod
    async def focus_window(cls, wid: int, window_name: Optional[str] = None) -> bool:
        """Bring VMware Fusion to foreground and focus specific window."""
        script = 'tell application "VMware Fusion" to activate'
        if window_name:
            script += (
                f'\ntell application "System Events"\n'
                f'    tell process "VMware Fusion"\n'
                f'        perform action "AXRaise" of (first window whose name contains "{window_name}")\n'
                f'    end tell\n'
                f'end tell'
            )

        res = await process_runner.run(["osascript", "-e", script], timeout=4.0)
        return res.exit_code == 0

    @classmethod
    async def set_fullscreen(cls, wid: int, fullscreen: bool = True) -> bool:
        """Toggle VMware Fusion fullscreen mode (Command+Control+F)."""
        await cls.focus_window(wid)
        script = (
            'tell application "System Events"\n'
            '    keystroke "f" using {command down, control down}\n'
            'end tell'
        )
        res = await process_runner.run(["osascript", "-e", script], timeout=3.0)
        return res.exit_code == 0

    # --------------------------------------------------------------------------
    # Input Injection (Keyboard and Mouse)
    # --------------------------------------------------------------------------

    @classmethod
    async def inject_keyboard_text(cls, text: str, wid: Optional[int] = None) -> bool:
        """Inject arbitrary keyboard text into the focused VMware Fusion window."""
        ctx = cls.get_display_context()
        if not ctx.has_accessibility_permission:
            raise VMwareMacOSPermissionError(
                permission_type="Accessibility",
                operation="inject_keyboard_text",
            )

        if wid:
            await cls.focus_window(wid)

        if ctx.has_cliclick:
            escaped = text.replace('"', '\\"')
            res = await process_runner.run(["cliclick", f"t:{escaped}"], timeout=10.0)
            return res.exit_code == 0

        # AppleScript keystroke
        escaped_apple = text.replace('\\', '\\\\').replace('"', '\\"')
        script = f'tell application "System Events" to keystroke "{escaped_apple}"'
        res = await process_runner.run(["osascript", "-e", script], timeout=10.0)
        return res.exit_code == 0

    @classmethod
    async def inject_key_combination(cls, keys: List[str], wid: Optional[int] = None) -> bool:
        """
        Inject key combination (e.g. ['Control', 'Alt', 't'] or ['Return']).
        """
        ctx = cls.get_display_context()
        if not ctx.has_accessibility_permission:
            raise VMwareMacOSPermissionError(
                permission_type="Accessibility",
                operation="inject_key_combination",
            )

        if wid:
            await cls.focus_window(wid)

        modifiers: List[str] = []
        regular_key: Optional[str] = None
        key_code: Optional[int] = None

        KEY_CODE_MAP = {
            "return": 36, "enter": 36, "tab": 48, "space": 49,
            "backspace": 51, "delete": 51, "escape": 53, "esc": 53,
            "up": 126, "down": 125, "left": 123, "right": 124,
        }

        for k in keys:
            kl = k.lower()
            if kl in ("command", "cmd"):
                modifiers.append("command down")
            elif kl in ("control", "ctrl"):
                modifiers.append("control down")
            elif kl in ("option", "alt"):
                modifiers.append("option down")
            elif kl in ("shift",):
                modifiers.append("shift down")
            elif kl in KEY_CODE_MAP:
                key_code = KEY_CODE_MAP[kl]
            else:
                regular_key = k

        mod_str = f" using {{{', '.join(modifiers)}}}" if modifiers else ""

        if key_code is not None:
            script = f'tell application "System Events" to key code {key_code}{mod_str}'
        elif regular_key:
            escaped = regular_key.replace('\\', '\\\\').replace('"', '\\"')
            script = f'tell application "System Events" to keystroke "{escaped}"{mod_str}'
        else:
            return False

        res = await process_runner.run(["osascript", "-e", script], timeout=5.0)
        return res.exit_code == 0

    @classmethod
    async def inject_mouse_click(
        cls,
        x: int,
        y: int,
        button: MouseButton = MouseButton.LEFT,
        double_click: bool = False,
    ) -> bool:
        """Inject mouse click at screen coordinates (x, y)."""
        ctx = cls.get_display_context()
        if not ctx.has_accessibility_permission:
            raise VMwareMacOSPermissionError(
                permission_type="Accessibility",
                operation="inject_mouse_click",
            )

        if ctx.has_cliclick:
            if double_click:
                action = f"dc:{x},{y}"
            elif button == MouseButton.RIGHT:
                action = f"rc:{x},{y}"
            else:
                action = f"c:{x},{y}"
            res = await process_runner.run(["cliclick", action], timeout=5.0)
            return res.exit_code == 0

        # AppleScript click heuristic
        script = f'tell application "System Events" to click at {{{x}, {y}}}'
        res = await process_runner.run(["osascript", "-e", script], timeout=5.0)
        return res.exit_code == 0

    # --------------------------------------------------------------------------
    # Clipboard Synchronization
    # --------------------------------------------------------------------------

    @classmethod
    async def get_clipboard_text(cls) -> Dict[str, Any]:
        """Read text from macOS pasteboard using pbpaste."""
        pbpaste = shutil.which("pbpaste") or "pbpaste"
        res = await process_runner.run([pbpaste], timeout=3.0)
        text = res.stdout or ""
        return {
            "content": text,
            "length": len(text),
            "has_text": bool(text),
        }

    @classmethod
    async def set_clipboard_text(cls, text: str) -> bool:
        """Write text to macOS pasteboard using pbcopy."""
        pbcopy = shutil.which("pbcopy") or "pbcopy"
        try:
            proc = subprocess.Popen([pbcopy], stdin=subprocess.PIPE)
            proc.communicate(input=text.encode("utf-8"), timeout=3.0)
            return proc.returncode == 0
        except Exception as e:
            logger.debug(f"pbcopy execution failed: {e}")
            return False

    # --------------------------------------------------------------------------
    # Screen Capture
    # --------------------------------------------------------------------------

    @classmethod
    async def capture_window_screenshot(
        cls,
        wid: int,
        output_path: Path,
        rect: Optional[Dict[str, int]] = None,
    ) -> Tuple[int, int, int]:
        """
        Capture VMware Fusion window or rectangular region using macOS screencapture CLI.
        Returns: (width, height, file_size_bytes)
        """
        ctx = cls.get_display_context()
        if not ctx.has_screen_recording_permission:
            raise VMwareMacOSPermissionError(
                permission_type="Screen Recording",
                operation="capture_window_screenshot",
            )

        screencapture = shutil.which("screencapture") or "screencapture"
        output_file = Path(output_path)
        output_file.parent.mkdir(parents=True, exist_ok=True)

        if rect:
            # -R<x,y,w,h> captures rectangle
            x, y = rect.get("left", 0), rect.get("top", 0)
            w, h = rect.get("width", 800), rect.get("height", 600)
            cmd = [screencapture, "-x", f"-R{x},{y},{w},{h}", str(output_file)]
        elif wid and wid > 0:
            # -l<window_id> captures specific window
            cmd = [screencapture, "-x", f"-l{wid}", str(output_file)]
        else:
            # Full screen capture
            cmd = [screencapture, "-x", str(output_file)]

        res = await process_runner.run(cmd, timeout=10.0)
        if res.exit_code != 0 or not output_file.is_file():
            raise VMwareMCPError(
                message=f"macOS screencapture failed: {res.stderr or res.stdout}",
                code="ERR_SCREENSHOT_FAILED",
                category="GUI",
            )

        size_bytes = output_file.stat().st_size
        width, height = 0, 0

        # Read PNG header if possible
        try:
            with open(output_file, "rb") as f:
                header = f.read(24)
                if header.startswith(b"\x89PNG\r\n\x1a\n"):
                    import struct
                    width, height = struct.unpack(">II", header[16:24])
        except Exception:
            pass

        return width, height, size_bytes
