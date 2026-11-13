"""
Unit Tests for Native macOS GUI Automation and Screen Capture (vmware_mcp.gui.macos_gui).
Tests AppleScript window discovery, focus management, input injection,
clipboard synchronization (pbcopy/pbpaste), and macOS TCC privacy permission auditing.
"""

from pathlib import Path
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from vmware_mcp.exceptions import VMwareMacOSPermissionError
from vmware_mcp.gui.macos_gui import MacOSDisplayContext, MacOSGUIController
from vmware_mcp.gui.models import MouseButton
from vmware_mcp.process import ProcessResult


@pytest.fixture
def clean_context():
    return MacOSDisplayContext(
        display_server="aqua",
        desktop_environment="macos",
        has_osascript=True,
        has_screencapture=True,
        has_cliclick=True,
        has_pbcopy=True,
        has_pbpaste=True,
        has_accessibility_permission=True,
        has_screen_recording_permission=True,
    )


# ==============================================================================
# 1. Window Discovery and Listing
# ==============================================================================

@pytest.mark.asyncio
async def test_list_vmware_windows_applescript():
    """Verify parsing AppleScript output into structured WindowInfo objects."""
    sample_applescript_output = (
        "Ubuntu 22.04 ARM64||100.0,200.0||1280.0,800.0\n"
        "Virtual Machine Library||50.0,50.0||600.0,400.0\n"
    )
    mock_res = ProcessResult(
        args=["osascript"],
        exit_code=0,
        stdout=sample_applescript_output,
        stderr="",
        duration_ms=15.0,
    )

    with patch("vmware_mcp.process.process_runner.run", return_value=mock_res):
        windows = await MacOSGUIController.list_vmware_windows()
        assert len(windows) == 2

        w1 = windows[0]
        assert w1.title == "Ubuntu 22.04 ARM64"
        assert w1.class_name == "NSWindow"
        assert w1.rect["left"] == 100
        assert w1.rect["top"] == 200
        assert w1.client_rect["width"] == 1280
        assert w1.client_rect["height"] == 800
        assert w1.is_foreground is True

        w2 = windows[1]
        assert w2.title == "Virtual Machine Library"
        assert w2.rect["left"] == 50
        assert w2.rect["top"] == 50
        assert w2.client_rect["width"] == 600
        assert w2.client_rect["height"] == 400


# ==============================================================================
# 2. Window Focus and Fullscreen
# ==============================================================================

@pytest.mark.asyncio
async def test_focus_window():
    """Verify focus_window activates VMware Fusion application via AppleScript."""
    mock_res = ProcessResult(["osascript"], 0, "", "", 10.0)
    with patch("vmware_mcp.process.process_runner.run", return_value=mock_res) as mock_run:
        success = await MacOSGUIController.focus_window(1001, window_name="Ubuntu")
        assert success is True
        call_args = mock_run.call_args[0][0]
        assert "osascript" in call_args
        assert any("VMware Fusion" in arg for arg in call_args)


@pytest.mark.asyncio
async def test_set_fullscreen():
    """Verify set_fullscreen sends Command+Control+F shortcut."""
    mock_res = ProcessResult(["osascript"], 0, "", "", 10.0)
    with patch.object(MacOSGUIController, "focus_window", return_value=True):
        with patch("vmware_mcp.process.process_runner.run", return_value=mock_res) as mock_run:
            success = await MacOSGUIController.set_fullscreen(1001, fullscreen=True)
            assert success is True
            call_args = mock_run.call_args[0][0]
            assert any("command down" in arg and "control down" in arg for arg in call_args)


# ==============================================================================
# 3. Input Injection and Permission Enforcement
# ==============================================================================

@pytest.mark.asyncio
async def test_inject_keyboard_text_success(clean_context):
    """Verify keyboard text injection when permissions are present."""
    mock_res = ProcessResult(["cliclick"], 0, "", "", 10.0)
    with patch.object(MacOSGUIController, "get_display_context", return_value=clean_context):
        with patch("vmware_mcp.process.process_runner.run", return_value=mock_res) as mock_run:
            success = await MacOSGUIController.inject_keyboard_text("echo hello")
            assert success is True
            call_args = mock_run.call_args[0][0]
            assert "cliclick" in call_args
            assert "t:echo hello" in call_args


@pytest.mark.asyncio
async def test_inject_keyboard_text_permission_denied():
    """Verify attempting text injection without Accessibility permission raises structured error."""
    denied_ctx = MacOSDisplayContext(
        display_server="aqua",
        desktop_environment="macos",
        has_accessibility_permission=False,
    )
    with patch.object(MacOSGUIController, "get_display_context", return_value=denied_ctx):
        with pytest.raises(VMwareMacOSPermissionError) as exc_info:
            await MacOSGUIController.inject_keyboard_text("test")

        err = exc_info.value
        assert err.code == "ERR_MACOS_PERMISSION_DENIED"
        assert err.category == "PERMISSIONS"
        assert err.details["permission_type"] == "Accessibility"
        assert "Privacy & Security" in err.remediation


@pytest.mark.asyncio
async def test_inject_mouse_click_cliclick(clean_context):
    """Verify mouse click injection using cliclick."""
    mock_res = ProcessResult(["cliclick"], 0, "", "", 10.0)
    with patch.object(MacOSGUIController, "get_display_context", return_value=clean_context):
        with patch("vmware_mcp.process.process_runner.run", return_value=mock_res) as mock_run:
            success = await MacOSGUIController.inject_mouse_click(450, 300, MouseButton.LEFT)
            assert success is True
            call_args = mock_run.call_args[0][0]
            assert "cliclick" in call_args
            assert "c:450,300" in call_args


# ==============================================================================
# 4. Clipboard Synchronization (pbcopy and pbpaste)
# ==============================================================================

@pytest.mark.asyncio
async def test_get_clipboard_pbpaste():
    """Verify reading clipboard text using pbpaste."""
    mock_res = ProcessResult(["pbpaste"], 0, "macOS clipboard content", "", 5.0)
    with patch("vmware_mcp.process.process_runner.run", return_value=mock_res):
        clip = await MacOSGUIController.get_clipboard_text()
        assert clip["content"] == "macOS clipboard content"
        assert clip["has_text"] is True
        assert clip["length"] == len("macOS clipboard content")


@pytest.mark.asyncio
async def test_set_clipboard_pbcopy():
    """Verify setting clipboard text via pbcopy subprocess."""
    mock_proc = MagicMock()
    mock_proc.communicate.return_value = (b"", b"")
    mock_proc.returncode = 0

    with patch("subprocess.Popen", return_value=mock_proc):
        success = await MacOSGUIController.set_clipboard_text("new content")
        assert success is True
        mock_proc.communicate.assert_called_once_with(input=b"new content", timeout=3.0)


# ==============================================================================
# 5. Screenshot Capture and Permission Auditing
# ==============================================================================

@pytest.mark.asyncio
async def test_capture_window_screenshot_success(clean_context, tmp_path):
    """Verify screencapture invocation for specific window."""
    out_file = tmp_path / "fusion_win.png"
    # Write a valid dummy PNG header
    out_file.write_bytes(
        b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR\x00\x00\x05\x00\x00\x00\x03 \x08\x02\x00\x00\x00"
    )

    mock_res = ProcessResult(["screencapture"], 0, "", "", 15.0)
    with patch.object(MacOSGUIController, "get_display_context", return_value=clean_context):
        with patch("vmware_mcp.process.process_runner.run", return_value=mock_res) as mock_run:
            w, h, size = await MacOSGUIController.capture_window_screenshot(1001, out_file)
            assert size > 0
            call_args = mock_run.call_args[0][0]
            assert "screencapture" in call_args
            assert "-l1001" in call_args


@pytest.mark.asyncio
async def test_capture_screenshot_permission_denied(tmp_path):
    """Verify missing Screen Recording permission raises structured error."""
    out_file = tmp_path / "test.png"
    denied_ctx = MacOSDisplayContext(
        display_server="aqua",
        desktop_environment="macos",
        has_screen_recording_permission=False,
    )
    with patch.object(MacOSGUIController, "get_display_context", return_value=denied_ctx):
        with pytest.raises(VMwareMacOSPermissionError) as exc_info:
            await MacOSGUIController.capture_window_screenshot(1001, out_file)

        err = exc_info.value
        assert err.code == "ERR_MACOS_PERMISSION_DENIED"
        assert err.details["permission_type"] == "Screen Recording"
        assert "Privacy & Security" in err.remediation
