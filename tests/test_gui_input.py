"""
Tests for VMware Keyboard and Mouse Input Injection and GUI Tool Registration.
"""

from pathlib import Path
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.gui.input import InputInjector
from vmware_mcp.server import create_server


EXPECTED_GUI_TOOLS = {
    "gui_capture_screenshot",
    "gui_get_display_state",
    "gui_send_key",
    "gui_send_key_combination",
    "gui_type_text",
    "gui_move_mouse",
    "gui_click",
    "gui_double_click",
    "gui_scroll",
    "gui_set_resolution",
    "gui_set_window_mode",
    "gui_get_clipboard",
    "gui_set_clipboard",
    "gui_configure_vnc",
}


def test_input_hid_key_map():
    """Verify standard HID key mappings and modifier bitmasks."""
    assert InputInjector.HID_KEY_MAP["enter"] == 0x28
    assert InputInjector.HID_KEY_MAP["esc"] == 0x29
    assert InputInjector.HID_KEY_MAP["tab"] == 0x2B
    assert InputInjector.HID_KEY_MAP["space"] == 0x2C
    assert InputInjector.HID_KEY_MAP["f1"] == 0x3A
    assert InputInjector.HID_KEY_MAP["f12"] == 0x45
    assert InputInjector.HID_KEY_MAP["up"] == 0x52
    assert InputInjector.HID_KEY_MAP["down"] == 0x51
    assert InputInjector.HID_KEY_MAP["a"] == 0x04

    assert InputInjector.MODIFIER_MAP["ctrl"] == 0x01
    assert InputInjector.MODIFIER_MAP["shift"] == 0x02
    assert InputInjector.MODIFIER_MAP["alt"] == 0x04
    assert InputInjector.MODIFIER_MAP["gui"] == 0x08


@pytest.mark.asyncio
async def test_send_key_unknown_key(tmp_path: Path):
    """Test error handling when passing an unmapped key name."""
    fake_vmx = tmp_path / "fake.vmx"
    fake_vmx.touch()
    with pytest.raises(VMwareMCPError) as exc_info:
        await InputInjector.send_key(fake_vmx, "totally_invalid_key_123")
    assert exc_info.value.code == "ERR_UNKNOWN_KEY"


@pytest.mark.asyncio
async def test_send_key_combination_validation(tmp_path: Path):
    """Test validation of key combinations (missing action key or invalid action key)."""
    fake_vmx = tmp_path / "fake.vmx"
    fake_vmx.touch()

    # Only modifiers, no action key
    with pytest.raises(VMwareMCPError) as exc_info:
        await InputInjector.send_key_combination(fake_vmx, ["ctrl", "alt"])
    assert exc_info.value.code == "ERR_INVALID_KEY_COMBO"

    # Invalid action key
    with pytest.raises(VMwareMCPError) as exc_info:
        await InputInjector.send_key_combination(fake_vmx, ["ctrl", "alt", "bad_key_xyz"])
    assert exc_info.value.code == "ERR_UNKNOWN_KEY"


def test_target_viewport_error_when_no_gui(tmp_path: Path):
    """Test that mouse operations fail cleanly when no GUI console window is open."""
    fake_vmx = tmp_path / "missing_gui.vmx"
    fake_vmx.touch()
    with pytest.raises(VMwareMCPError) as exc_info:
        InputInjector._target_viewport(fake_vmx)
    assert exc_info.value.code == "ERR_GUI_WINDOW_NOT_FOUND"


@pytest.mark.asyncio
async def test_gui_tools_registration():
    """Verify that all Phase 5 GUI and display automation tools are registered."""
    server = create_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}

    for expected in EXPECTED_GUI_TOOLS:
        assert expected in tool_names, f"Expected tool '{expected}' was not registered in MCPServer"

    # Total registered tools must be 102 (7 discovery + 23 VM + 33 HW + 25 Guest + 14 GUI)
    assert len(tool_names) == 102
