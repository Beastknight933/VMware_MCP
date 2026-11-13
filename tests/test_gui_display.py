"""
Tests for VMware Display Inspection, Resolution, VNC Server Configuration, and Clipboard Controller.
"""

import io
from pathlib import Path
from PIL import Image
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.gui.clipboard import ClipboardController
from vmware_mcp.gui.display import DisplayController
from vmware_mcp.gui.models import ScreenshotResult
from vmware_mcp.gui.screenshot import ScreenshotEngine
from vmware_mcp.vmx.parser import VMXParser


SAMPLE_VMX_CONTENT = """\
.encoding = "windows-1252"
config.version = "8"
virtualHW.version = "22"
displayName = "Test-Display-VM"
guestOS = "debian12-64"
memsize = "4096"
numvcpus = "2"
remotedisplay.vnc.enabled = "FALSE"
remotedisplay.vnc.port = "5900"
"""


@pytest.fixture
def mock_display_vmx(tmp_path: Path) -> Path:
    vmx_file = tmp_path / "test_display.vmx"
    vmx_file.write_text(SAMPLE_VMX_CONTENT, encoding="utf-8")
    return vmx_file


@pytest.mark.asyncio
async def test_display_state_offline_vm(mock_display_vmx: Path):
    """Test inspecting display state on an offline mock VM."""
    state = await DisplayController.get_display_state(mock_display_vmx)
    assert state.display_name == "Test-Display-VM"
    assert state.is_running is False
    assert state.vnc_enabled is False
    assert state.vnc_port == 5900
    assert isinstance(state.supported_screenshot_backends, list)


@pytest.mark.asyncio
async def test_display_configure_vnc(mock_display_vmx: Path):
    """Test configuring VNC RFB endpoint in VMX."""
    # 1. Dry run
    res_dry = await DisplayController.configure_vnc(
        mock_display_vmx, enabled=True, port=5902, password="testpassword", dry_run=True
    )
    assert res_dry["vnc_enabled"] is True
    assert res_dry["vnc_port"] == 5902
    assert res_dry["dry_run"] is True

    # Verify not written yet
    entries = VMXParser.parse_file(mock_display_vmx)
    assert entries.get("remotedisplay.vnc.enabled") == "FALSE"

    # 2. Live write
    res_live = await DisplayController.configure_vnc(
        mock_display_vmx, enabled=True, port=5902, password="testpassword", dry_run=False
    )
    assert res_live["vnc_enabled"] is True
    assert res_live["vnc_port"] == 5902

    entries_after = VMXParser.parse_file(mock_display_vmx)
    assert entries_after.get("remotedisplay.vnc.enabled") == "TRUE"
    assert entries_after.get("remotedisplay.vnc.port") == "5902"
    assert entries_after.get("remotedisplay.vnc.password") == "testpassword"


def test_clipboard_controller():
    """Test host clipboard read/write interaction."""
    test_text = "Universal_VMware_MCP_Clipboard_Test_Text_12345"
    res_set = ClipboardController.set_clipboard_text(test_text)
    assert res_set["success"] is True

    res_get = ClipboardController.get_clipboard_text()
    assert res_get["has_text"] is True
    assert test_text in res_get["content"]


def test_screenshot_verify_png_valid(tmp_path: Path):
    """Test validating a valid synthetic PNG file."""
    img_path = tmp_path / "valid.png"
    img = Image.new("RGB", (640, 480), color="blue")
    img.save(img_path, format="PNG")

    width, height, size = ScreenshotEngine._verify_png_file(img_path)
    assert width == 640
    assert height == 480
    assert size > 100


def test_screenshot_verify_png_corrupt(tmp_path: Path):
    """Test validating a corrupted or non-existent PNG file."""
    # Non-existent
    with pytest.raises(FileNotFoundError):
        ScreenshotEngine._verify_png_file(tmp_path / "does_not_exist.png")

    # Corrupt / tiny
    tiny_path = tmp_path / "tiny.png"
    tiny_path.write_bytes(b"short")
    with pytest.raises(VMwareMCPError) as exc_info:
        ScreenshotEngine._verify_png_file(tiny_path)
    assert exc_info.value.code == "ERR_SCREENSHOT_CORRUPT"


def test_screenshot_result_multimodal_content():
    """Test that ScreenshotResult produces multimodal MCP image content blocks."""
    mock_b64 = "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg=="
    res = ScreenshotResult(
        vmx_path="C:/Virtual Machines/test.vmx",
        display_name="Test-VM",
        backend_used="mks",
        screenshot_path="C:/Virtual Machines/test.png",
        width=1920,
        height=1080,
        file_size_bytes=102400,
        image_base64=mock_b64,
        timestamp="2026-11-13T12:00:00Z",
    )

    mcp_content = res.to_mcp_content()
    assert len(mcp_content) == 2
    assert mcp_content[0]["type"] == "text"
    assert "1920x1080" in mcp_content[0]["text"]
    assert mcp_content[1]["type"] == "image"
    assert mcp_content[1]["mimeType"] == "image/png"
    assert mcp_content[1]["data"] == mock_b64

    d = res.to_dict()
    assert "content" in d
    assert len(d["content"]) == 2
