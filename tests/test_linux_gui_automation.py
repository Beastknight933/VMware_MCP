"""
Unit Tests for Native Linux GUI Automation (vmware_mcp.gui.linux_gui).
Tests display server resolution (X11 vs Wayland), desktop environment tooling (GNOME vs KDE Plasma),
window enumeration, input injection (xdotool vs ydotool), clipboard sync, and window capture.
"""

from pathlib import Path
import pytest
from unittest.mock import AsyncMock, MagicMock, patch
from PIL import Image

from vmware_mcp.exceptions import VMwareMCPError, VMwareUnsupportedCapabilityError
from vmware_mcp.gui.linux_gui import LinuxDisplayContext, LinuxGUIController
from vmware_mcp.gui.models import MouseButton, WindowInfo
from vmware_mcp.process import ProcessResult


# ==============================================================================
# 1. Display Server & Desktop Environment Context Detection
# ==============================================================================

def test_display_context_x11_gnome(monkeypatch):
    """Verify X11 and GNOME context resolution with xdotool and maim."""
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")

    def fake_which(cmd):
        if cmd in ("xdotool", "xclip", "maim"):
            return f"/usr/bin/{cmd}"
        return None

    with patch("shutil.which", side_effect=fake_which):
        ctx = LinuxGUIController.get_display_context()
        assert ctx.display_server == "x11"
        assert ctx.desktop_environment == "gnome"
        assert ctx.has_xdotool is True
        assert ctx.has_xclip is True
        assert ctx.screenshot_tool == "maim"


def test_display_context_wayland_kde_plasma(monkeypatch):
    """Verify Wayland and KDE Plasma context resolution with ydotool and spectacle."""
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")

    def fake_which(cmd):
        if cmd in ("ydotool", "wl-copy", "wl-paste", "spectacle"):
            return f"/usr/bin/{cmd}"
        return None

    with patch("shutil.which", side_effect=fake_which):
        ctx = LinuxGUIController.get_display_context()
        assert ctx.display_server == "wayland"
        assert ctx.desktop_environment == "kde"
        assert ctx.has_ydotool is True
        assert ctx.has_wl_clipboard is True
        assert ctx.screenshot_tool == "spectacle"


# ==============================================================================
# 2. Window Enumeration (X11 & Wayland)
# ==============================================================================

@pytest.mark.asyncio
async def test_x11_window_enumeration_wmctrl():
    """Verify parsing X11 windows via wmctrl -l -p -G."""
    wmctrl_output = (
        "0x02800003  0 1234  100  200  1024  768 hostvmware VMware Workstation 25H2\n"
        "0x02800009  0 5678    0    0   800  600 bash gnome-terminal\n"
    )
    mock_res = ProcessResult(args=["wmctrl"], exit_code=0, stdout=wmctrl_output, stderr="", duration_ms=5.0)

    ctx = LinuxDisplayContext(
        display_server="x11",
        desktop_environment="gnome",
        has_xdotool=True,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=True,
        has_wl_clipboard=False,
        screenshot_tool="maim",
    )

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("shutil.which", return_value="/usr/bin/wmctrl"):
            with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res):
                windows = await LinuxGUIController.list_vmware_windows()
                assert len(windows) == 1
                assert windows[0].hwnd == int("0x02800003", 16)
                assert "VMware Workstation" in windows[0].title
                assert windows[0].rect["width"] == 1024
                assert windows[0].rect["height"] == 768


@pytest.mark.asyncio
async def test_wayland_window_enumeration_kde_dbus():
    """Verify KDE Plasma Wayland window discovery via KWin D-Bus interface."""
    ctx = LinuxDisplayContext(
        display_server="wayland",
        desktop_environment="kde",
        has_xdotool=False,
        has_ydotool=True,
        has_wtype=False,
        has_xclip=False,
        has_wl_clipboard=True,
        screenshot_tool="spectacle",
    )

    mock_dbus = ProcessResult(args=["qdbus"], exit_code=0, stdout="windowId: 1001\ncaption: VMware Workstation\n", stderr="", duration_ms=5.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("shutil.which", return_value="/usr/bin/qdbus"):
            with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_dbus):
                windows = await LinuxGUIController.list_vmware_windows()
                assert len(windows) == 1
                assert "KDE Wayland" in windows[0].title


# ==============================================================================
# 3. Input Injection (Keyboard and Mouse)
# ==============================================================================

@pytest.mark.asyncio
async def test_x11_keyboard_text_injection():
    """Verify typing text via xdotool under X11."""
    ctx = LinuxDisplayContext(
        display_server="x11",
        desktop_environment="gnome",
        has_xdotool=True,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=True,
        has_wl_clipboard=False,
        screenshot_tool="maim",
    )

    mock_res = ProcessResult(args=["xdotool"], exit_code=0, stdout="", stderr="", duration_ms=5.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res) as mock_run:
            success = await LinuxGUIController.inject_keyboard_text("Hello World", wid=42)
            assert success is True
            args = mock_run.call_args[0][0]
            assert "xdotool" in args
            assert "type" in args
            assert "Hello World" in args


@pytest.mark.asyncio
async def test_wayland_keyboard_text_injection_ydotool():
    """Verify typing text via ydotool under Wayland."""
    ctx = LinuxDisplayContext(
        display_server="wayland",
        desktop_environment="kde",
        has_xdotool=False,
        has_ydotool=True,
        has_wtype=False,
        has_xclip=False,
        has_wl_clipboard=True,
        screenshot_tool="spectacle",
    )

    mock_res = ProcessResult(args=["ydotool"], exit_code=0, stdout="", stderr="", duration_ms=5.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res) as mock_run:
            success = await LinuxGUIController.inject_keyboard_text("Wayland Test")
            assert success is True
            args = mock_run.call_args[0][0]
            assert "ydotool" in args
            assert "type" in args
            assert "Wayland Test" in args


@pytest.mark.asyncio
async def test_x11_mouse_click():
    """Verify mouse click injection via xdotool."""
    ctx = LinuxDisplayContext(
        display_server="x11",
        desktop_environment="gnome",
        has_xdotool=True,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=True,
        has_wl_clipboard=False,
        screenshot_tool="maim",
    )

    mock_res = ProcessResult(args=["xdotool"], exit_code=0, stdout="", stderr="", duration_ms=5.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res) as mock_run:
            success = await LinuxGUIController.inject_mouse_click(150, 250, MouseButton.LEFT)
            assert success is True
            args = mock_run.call_args[0][0]
            assert "xdotool" in args
            assert "mousemove" in args
            assert "150" in args
            assert "250" in args


@pytest.mark.asyncio
async def test_wayland_mouse_click_ydotool():
    """Verify mouse click injection via ydotool on Wayland."""
    ctx = LinuxDisplayContext(
        display_server="wayland",
        desktop_environment="gnome",
        has_xdotool=False,
        has_ydotool=True,
        has_wtype=False,
        has_xclip=False,
        has_wl_clipboard=True,
        screenshot_tool="gnome-screenshot",
    )

    mock_res = ProcessResult(args=["ydotool"], exit_code=0, stdout="", stderr="", duration_ms=5.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res) as mock_run:
            success = await LinuxGUIController.inject_mouse_click(200, 300, MouseButton.LEFT)
            assert success is True


# ==============================================================================
# 4. Clipboard Operations (X11 & Wayland)
# ==============================================================================

@pytest.mark.asyncio
async def test_x11_clipboard_read():
    """Verify reading clipboard via xclip on X11."""
    ctx = LinuxDisplayContext(
        display_server="x11",
        desktop_environment="gnome",
        has_xdotool=True,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=True,
        has_wl_clipboard=False,
        screenshot_tool="maim",
    )

    mock_res = ProcessResult(args=["xclip"], exit_code=0, stdout="Copied text from guest", stderr="", duration_ms=3.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("shutil.which", return_value="/usr/bin/xclip"):
            with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res):
                clip = await LinuxGUIController.get_clipboard_text()
                assert clip["has_text"] is True
                assert clip["content"] == "Copied text from guest"


@pytest.mark.asyncio
async def test_wayland_clipboard_read():
    """Verify reading clipboard via wl-paste on Wayland."""
    ctx = LinuxDisplayContext(
        display_server="wayland",
        desktop_environment="kde",
        has_xdotool=False,
        has_ydotool=True,
        has_wtype=False,
        has_xclip=False,
        has_wl_clipboard=True,
        screenshot_tool="spectacle",
    )

    mock_res = ProcessResult(args=["wl-paste"], exit_code=0, stdout="Wayland clipboard text", stderr="", duration_ms=3.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res):
            clip = await LinuxGUIController.get_clipboard_text()
            assert clip["has_text"] is True
            assert clip["content"] == "Wayland clipboard text"


# ==============================================================================
# 5. Screenshot Capture (X11 & Wayland)
# ==============================================================================

@pytest.mark.asyncio
async def test_x11_window_capture_maim(tmp_path):
    """Verify window screenshot capture using maim on X11."""
    ctx = LinuxDisplayContext(
        display_server="x11",
        desktop_environment="gnome",
        has_xdotool=True,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=True,
        has_wl_clipboard=False,
        screenshot_tool="maim",
    )

    out_file = tmp_path / "shot.png"
    # Create valid dummy PNG image
    img = Image.new("RGB", (640, 480), color="blue")
    img.save(out_file)

    mock_res = ProcessResult(args=["maim"], exit_code=0, stdout="", stderr="", duration_ms=10.0)

    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with patch("vmware_mcp.gui.linux_gui.process_runner.run", return_value=mock_res):
            w, h, size = await LinuxGUIController.capture_window_screenshot(1001, out_file)
            assert w == 640
            assert h == 480
            assert size > 0


@pytest.mark.asyncio
async def test_wayland_screenshot_missing_tool_raises(tmp_path):
    """Verify raising VMwareUnsupportedCapabilityError when no screenshot tool is installed on Wayland."""
    ctx = LinuxDisplayContext(
        display_server="wayland",
        desktop_environment="generic",
        has_xdotool=False,
        has_ydotool=False,
        has_wtype=False,
        has_xclip=False,
        has_wl_clipboard=False,
        screenshot_tool=None,
    )

    out_file = tmp_path / "fail.png"
    with patch.object(LinuxGUIController, "get_display_context", return_value=ctx):
        with pytest.raises(VMwareUnsupportedCapabilityError) as exc_info:
            await LinuxGUIController.capture_window_screenshot(1001, out_file)
        assert exc_info.value.details.get("capability") == "LINUX_WINDOW_CAPTURE"
