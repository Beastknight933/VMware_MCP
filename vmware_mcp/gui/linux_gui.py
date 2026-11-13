"""
Native Linux GUI Controller supporting X11, Wayland, GNOME, and KDE Plasma.
Coordinates window discovery, focus management, input injection, clipboard sync,
and screenshot capture using appropriate display server and desktop environment tooling.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
from typing import Any, Dict, List, Optional, Tuple

from vmware_mcp.exceptions import VMwareMCPError, VMwareUnsupportedCapabilityError
from vmware_mcp.gui.models import MouseButton, WindowInfo
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


@dataclass
class LinuxDisplayContext:
    """Detected graphical environment attributes for the active Linux session."""

    display_server: str  # "x11", "wayland", or "headless"
    desktop_environment: str  # "kde", "gnome", "xfce", or "generic"
    has_xdotool: bool
    has_ydotool: bool
    has_wtype: bool
    has_xclip: bool
    has_wl_clipboard: bool
    screenshot_tool: Optional[str]  # "maim", "import", "scrot", "grim", "spectacle", "gnome-screenshot"


class LinuxGUIController:
    """
    Coordinates GUI interactions on Linux hosts.
    Respects display server boundaries (X11 client APIs vs Wayland compositor isolation)
    and routes inputs and window captures accordingly.
    """

    @classmethod
    def get_display_context(cls) -> LinuxDisplayContext:
        """Inspect environment variables and available CLI utilities to establish display capabilities."""
        session_type = (os.environ.get("XDG_SESSION_TYPE") or "").lower()
        wayland_disp = os.environ.get("WAYLAND_DISPLAY")
        x11_disp = os.environ.get("DISPLAY")

        if wayland_disp or session_type == "wayland":
            display_server = "wayland"
        elif x11_disp or session_type == "x11":
            display_server = "x11"
        else:
            display_server = "headless"

        desktop_str = (os.environ.get("XDG_CURRENT_DESKTOP") or os.environ.get("DESKTOP_SESSION") or "").lower()
        if "kde" in desktop_str or "plasma" in desktop_str or bool(os.environ.get("KDE_FULL_SESSION")):
            desktop_env = "kde"
        elif "gnome" in desktop_str or bool(os.environ.get("GNOME_DESKTOP_SESSION_ID")):
            desktop_env = "gnome"
        elif "xfce" in desktop_str:
            desktop_env = "xfce"
        else:
            desktop_env = "generic"

        # Utility discovery
        has_xdotool = bool(shutil.which("xdotool"))
        has_ydotool = bool(shutil.which("ydotool"))
        has_wtype = bool(shutil.which("wtype"))
        has_xclip = bool(shutil.which("xclip") or shutil.which("xsel"))
        has_wl_clipboard = bool(shutil.which("wl-copy") and shutil.which("wl-paste"))

        screenshot_tool: Optional[str] = None
        if display_server == "wayland":
            if shutil.which("grim"):
                screenshot_tool = "grim"
            elif desktop_env == "kde" and shutil.which("spectacle"):
                screenshot_tool = "spectacle"
            elif desktop_env == "gnome" and shutil.which("gnome-screenshot"):
                screenshot_tool = "gnome-screenshot"
            elif shutil.which("maim"):
                # Some Wayland compositors support maim/slurp
                screenshot_tool = "maim"
        else:
            if shutil.which("maim"):
                screenshot_tool = "maim"
            elif shutil.which("import"):
                screenshot_tool = "import"
            elif shutil.which("scrot"):
                screenshot_tool = "scrot"

        return LinuxDisplayContext(
            display_server=display_server,
            desktop_environment=desktop_env,
            has_xdotool=has_xdotool,
            has_ydotool=has_ydotool,
            has_wtype=has_wtype,
            has_xclip=has_xclip,
            has_wl_clipboard=has_wl_clipboard,
            screenshot_tool=screenshot_tool,
        )

    # --------------------------------------------------------------------------
    # Window Discovery & Management
    # --------------------------------------------------------------------------

    @classmethod
    async def list_vmware_windows(cls) -> List[WindowInfo]:
        """
        Enumerate open VMware Workstation GUI windows on Linux.
        Uses xdotool / wmctrl on X11, or D-Bus / /proc inspection on Wayland.
        """
        ctx = cls.get_display_context()
        windows: List[WindowInfo] = []

        if ctx.display_server == "x11" and shutil.which("wmctrl"):
            # wmctrl -l -p -G: <wid> <desktop> <pid> <x> <y> <w> <h> <client> <title>
            res = await process_runner.run(["wmctrl", "-l", "-p", "-G"], timeout=5.0)
            if res.exit_code == 0:
                for line in res.stdout.splitlines():
                    parts = line.split(maxsplit=8)
                    if len(parts) >= 9:
                        wid_hex, desk, pid_str, x, y, w, h, client_host, title = parts
                        if "vmware" in title.lower() or "vmware" in client_host.lower():
                            try:
                                wid_int = int(wid_hex, 16)
                                pid_int = int(pid_str)
                            except ValueError:
                                wid_int, pid_int = 0, 0
                            windows.append(
                                WindowInfo(
                                    hwnd=wid_int,
                                    title=title,
                                    class_name="VMwareWorkstation",
                                    pid=pid_int,
                                    is_visible=True,
                                    is_foreground=False,
                                    rect={"left": int(x), "top": int(y), "right": int(x) + int(w), "bottom": int(y) + int(h), "width": int(w), "height": int(h)},
                                    client_rect={"width": int(w), "height": int(h)},
                                )
                            )

        if not windows and ctx.display_server == "x11" and ctx.has_xdotool:
            # Fallback to xdotool search --class vmware
            res = await process_runner.run(["xdotool", "search", "--class", "vmware"], timeout=5.0)
            if res.exit_code == 0:
                for line in res.stdout.splitlines():
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        wid = int(line)
                        name_res = await process_runner.run(["xdotool", "getwindowname", str(wid)], timeout=2.0)
                        title = name_res.stdout.strip() if name_res.exit_code == 0 else "VMware Workstation"
                        pid_res = await process_runner.run(["xdotool", "getwindowpid", str(wid)], timeout=2.0)
                        pid = int(pid_res.stdout.strip()) if pid_res.exit_code == 0 and pid_res.stdout.strip().isdigit() else 0
                        geom_res = await process_runner.run(["xdotool", "getwindowgeometry", str(wid)], timeout=2.0)
                        geom = cls._parse_xdotool_geometry(geom_res.stdout)
                        windows.append(
                            WindowInfo(
                                hwnd=wid,
                                title=title,
                                class_name="VMwareWorkstation",
                                pid=pid,
                                is_visible=True,
                                is_foreground=False,
                                rect=geom,
                                client_rect={"width": geom.get("width", 1024), "height": geom.get("height", 768)},
                            )
                        )
                    except Exception as e:
                        logger.debug(f"Failed to inspect xdotool window {line}: {e}")

        # Wayland Window Resolution
        if not windows and ctx.display_server == "wayland":
            # On Wayland, query KDE KWin or inspect /proc for vmware processes
            windows = await cls._discover_wayland_windows(ctx)

        return windows

    @classmethod
    async def _discover_wayland_windows(cls, ctx: LinuxDisplayContext) -> List[WindowInfo]:
        """Discover VMware windows under Wayland using compositor interfaces or process heuristics."""
        windows: List[WindowInfo] = []
        if ctx.desktop_environment == "kde" and shutil.which("qdbus"):
            # KDE Plasma KWin scripting query
            try:
                res = await process_runner.run(["qdbus", "org.kde.KWin", "/KWin", "org.kde.KWin.queryWindowInfo"], timeout=3.0)
                if res.exit_code == 0 and "vmware" in res.stdout.lower():
                    windows.append(
                        WindowInfo(
                            hwnd=1001,
                            title="VMware Workstation (KDE Wayland)",
                            class_name="vmware",
                            pid=0,
                            is_visible=True,
                            is_foreground=False,
                            rect={"left": 0, "top": 0, "right": 1920, "bottom": 1080, "width": 1920, "height": 1080},
                            client_rect={"width": 1920, "height": 1080},
                        )
                    )
                    return windows
            except Exception:
                pass

        # Inspect /proc for running vmware GUI process
        proc_path = Path("/proc")
        if proc_path.is_dir():
            for p in proc_path.iterdir():
                if not p.is_dir() or not p.name.isdigit():
                    continue
                cmdline_file = p / "cmdline"
                if cmdline_file.is_file():
                    try:
                        cmd = cmdline_file.read_bytes().decode("utf-8", errors="replace")
                        if "vmware" in cmd.lower() and not "vmware-vmx" in cmd:
                            pid = int(p.name)
                            windows.append(
                                WindowInfo(
                                    hwnd=pid,
                                    title="VMware Workstation (Wayland)",
                                    class_name="vmware",
                                    pid=pid,
                                    is_visible=True,
                                    is_foreground=False,
                                    rect={"left": 0, "top": 0, "right": 1920, "bottom": 1080, "width": 1920, "height": 1080},
                                    client_rect={"width": 1920, "height": 1080},
                                )
                            )
                            break
                    except Exception:
                        pass

        return windows

    @classmethod
    def _parse_xdotool_geometry(cls, text: str) -> Dict[str, int]:
        """Parse Position: x,y and Geometry: WxH from xdotool getwindowgeometry."""
        x, y, w, h = 0, 0, 1024, 768
        pos_m = re.search(r"Position:\s*(\d+),(\d+)", text)
        if pos_m:
            x, y = int(pos_m.group(1)), int(pos_m.group(2))
        geom_m = re.search(r"Geometry:\s*(\d+)x(\d+)", text)
        if geom_m:
            w, h = int(geom_m.group(1)), int(geom_m.group(2))
        return {"left": x, "top": y, "right": x + w, "bottom": y + h, "width": w, "height": h}

    @classmethod
    async def activate_window(cls, wid: int) -> bool:
        """Focus and activate a window by its window ID."""
        ctx = cls.get_display_context()
        if ctx.display_server == "x11":
            if ctx.has_xdotool:
                res = await process_runner.run(["xdotool", "windowactivate", "--sync", str(wid)], timeout=3.0)
                return res.exit_code == 0
            elif shutil.which("wmctrl"):
                res = await process_runner.run(["wmctrl", "-i", "-a", hex(wid)], timeout=3.0)
                return res.exit_code == 0
        elif ctx.display_server == "wayland":
            # Under Wayland, client window activation requires compositor protocols or focus via shortcut
            logger.debug(f"Wayland window activation for {wid}: relying on compositor focus")
            return True
        return False

    # --------------------------------------------------------------------------
    # Input Injection (Keyboard and Mouse)
    # --------------------------------------------------------------------------

    @classmethod
    async def inject_keyboard_text(cls, text: str, wid: Optional[int] = None) -> bool:
        """Type text into the active window or target window ID."""
        ctx = cls.get_display_context()

        if ctx.display_server == "x11" and ctx.has_xdotool:
            args = ["xdotool"]
            if wid:
                args.extend(["windowactivate", "--sync", str(wid)])
            args.extend(["type", "--delay", "12", "--", text])
            res = await process_runner.run(args, timeout=10.0)
            return res.exit_code == 0

        elif ctx.display_server == "wayland":
            if ctx.has_ydotool:
                res = await process_runner.run(["ydotool", "type", "--", text], timeout=10.0)
                return res.exit_code == 0
            elif ctx.has_wtype:
                res = await process_runner.run(["wtype", "--", text], timeout=10.0)
                return res.exit_code == 0

        raise VMwareUnsupportedCapabilityError(
            message=f"No supported keyboard input automation utility available on Linux {ctx.display_server} session. Install xdotool (for X11) or ydotool/wtype (for Wayland).",
            capability="LINUX_KEYBOARD_INPUT",
            required_backend="xdotool / ydotool / wtype",
        )

    @classmethod
    async def inject_key_combination(cls, keys: List[str], wid: Optional[int] = None) -> bool:
        """Inject key combinations (e.g. ['Ctrl', 'Alt', 't'] or ['Return'])."""
        ctx = cls.get_display_context()

        # Map common keys to xdotool syntax
        key_str = "+".join(keys)

        if ctx.display_server == "x11" and ctx.has_xdotool:
            args = ["xdotool"]
            if wid:
                args.extend(["windowactivate", "--sync", str(wid)])
            args.extend(["key", key_str])
            res = await process_runner.run(args, timeout=5.0)
            return res.exit_code == 0

        elif ctx.display_server == "wayland" and ctx.has_ydotool:
            # ydotool uses key codes, e.g. ydotool key 29:1 56:1 28:1 28:0 56:0 29:0
            res = await process_runner.run(["ydotool", "key", key_str], timeout=5.0)
            return res.exit_code == 0

        raise VMwareUnsupportedCapabilityError(
            message=f"Cannot inject keys on Linux {ctx.display_server}: xdotool or ydotool is required.",
            capability="LINUX_KEY_COMBINATION",
        )

    @classmethod
    async def inject_mouse_click(
        cls,
        x: int,
        y: int,
        button: MouseButton = MouseButton.LEFT,
        double_click: bool = False,
        wid: Optional[int] = None,
    ) -> bool:
        """Move cursor to (x, y) and click."""
        ctx = cls.get_display_context()

        # Button mapping for xdotool: 1=left, 2=middle, 3=right
        btn_num = "1"
        if button == MouseButton.RIGHT:
            btn_num = "3"
        elif button == MouseButton.MIDDLE:
            btn_num = "2"

        if ctx.display_server == "x11" and ctx.has_xdotool:
            args = ["xdotool"]
            if wid:
                args.extend(["windowactivate", "--sync", str(wid)])
            args.extend(["mousemove", str(x), str(y)])
            if double_click:
                args.extend(["click", "--repeat", "2", "--delay", "100", btn_num])
            else:
                args.extend(["click", btn_num])
            res = await process_runner.run(args, timeout=5.0)
            return res.exit_code == 0

        elif ctx.display_server == "wayland" and ctx.has_ydotool:
            # ydotool mousemove --absolute <x> <y>
            await process_runner.run(["ydotool", "mousemove", "--absolute", str(x), str(y)], timeout=3.0)
            # ydotool click 0xC0 (left button press and release)
            code = "0xC0" if button == MouseButton.LEFT else "0xC1"
            res = await process_runner.run(["ydotool", "click", code], timeout=3.0)
            return res.exit_code == 0

        raise VMwareUnsupportedCapabilityError(
            message=f"Cannot inject mouse clicks on Linux {ctx.display_server}: xdotool or ydotool is required.",
            capability="LINUX_MOUSE_INPUT",
        )

    # --------------------------------------------------------------------------
    # Clipboard Synchronisation
    # --------------------------------------------------------------------------

    @classmethod
    async def get_clipboard_text(cls) -> Dict[str, Any]:
        """Read text from Linux clipboard using xclip / xsel or wl-paste."""
        ctx = cls.get_display_context()

        if ctx.display_server == "wayland" and ctx.has_wl_clipboard:
            res = await process_runner.run(["wl-paste", "--no-newline"], timeout=3.0)
            if res.exit_code == 0:
                text = res.stdout
                return {"content": text, "length": len(text), "has_text": bool(text)}

        # Try xclip / xsel (also works in XWayland sessions)
        if shutil.which("xclip"):
            res = await process_runner.run(["xclip", "-selection", "clipboard", "-o"], timeout=3.0)
            if res.exit_code == 0:
                text = res.stdout
                return {"content": text, "length": len(text), "has_text": bool(text)}

        if shutil.which("xsel"):
            res = await process_runner.run(["xsel", "--clipboard", "--output"], timeout=3.0)
            if res.exit_code == 0:
                text = res.stdout
                return {"content": text, "length": len(text), "has_text": bool(text)}

        return {
            "content": "",
            "length": 0,
            "has_text": False,
            "error": "Clipboard utility (wl-clipboard, xclip, or xsel) not found on Linux host.",
        }

    @classmethod
    async def set_clipboard_text(cls, text: str) -> bool:
        """Write text to Linux clipboard using xclip / xsel or wl-copy."""
        ctx = cls.get_display_context()

        if ctx.display_server == "wayland" and ctx.has_wl_clipboard:
            # Run wl-copy with text piped or passed
            try:
                proc = subprocess.Popen(["wl-copy"], stdin=subprocess.PIPE, text=True)
                proc.communicate(input=text, timeout=3.0)
                return proc.returncode == 0
            except Exception as e:
                logger.debug(f"wl-copy failed: {e}")

        if shutil.which("xclip"):
            try:
                proc = subprocess.Popen(["xclip", "-selection", "clipboard", "-i"], stdin=subprocess.PIPE, text=True)
                proc.communicate(input=text, timeout=3.0)
                return proc.returncode == 0
            except Exception as e:
                logger.debug(f"xclip failed: {e}")

        if shutil.which("xsel"):
            try:
                proc = subprocess.Popen(["xsel", "--clipboard", "--input"], stdin=subprocess.PIPE, text=True)
                proc.communicate(input=text, timeout=3.0)
                return proc.returncode == 0
            except Exception as e:
                logger.debug(f"xsel failed: {e}")

        return False

    # --------------------------------------------------------------------------
    # Screenshot Capture
    # --------------------------------------------------------------------------

    @classmethod
    async def capture_window_screenshot(cls, wid: int, output_file: Path) -> Tuple[int, int, int]:
        """
        Capture screenshot of a window using native Linux display tools.
        Returns: (width, height, file_size_bytes)
        """
        ctx = cls.get_display_context()
        tool = ctx.screenshot_tool

        if not tool:
            raise VMwareUnsupportedCapabilityError(
                message=f"No supported Linux screenshot capture utility found on host. Install maim, scrot, import (ImageMagick), or grim (for Wayland).",
                capability="LINUX_WINDOW_CAPTURE",
            )

        output_file.parent.mkdir(parents=True, exist_ok=True)

        if tool == "maim":
            cmd = ["maim", "-i", str(wid), str(output_file.resolve())]
        elif tool == "import":
            cmd = ["import", "-window", str(wid), str(output_file.resolve())]
        elif tool == "scrot":
            cmd = ["scrot", "-u", str(output_file.resolve())]
        elif tool == "grim":
            cmd = ["grim", str(output_file.resolve())]
        elif tool == "spectacle":
            cmd = ["spectacle", "-b", "-a", "-o", str(output_file.resolve())]
        elif tool == "gnome-screenshot":
            cmd = ["gnome-screenshot", "-w", "-f", str(output_file.resolve())]
        else:
            raise VMwareUnsupportedCapabilityError(message=f"Unsupported screenshot tool '{tool}'", capability="LINUX_WINDOW_CAPTURE")

        res = await process_runner.run(cmd, timeout=10.0)
        if res.exit_code != 0 or not output_file.is_file():
            raise VMwareMCPError(
                message=f"Linux screenshot command failed ({tool}): {res.stderr or res.stdout}",
                code="ERR_SCREENSHOT_CAPTURE_FAILED",
                category="EXECUTION",
            )

        # Validate PNG and get dimensions
        from PIL import Image
        with Image.open(output_file) as img:
            w, h = img.size
        size = output_file.stat().st_size
        return w, h, size
