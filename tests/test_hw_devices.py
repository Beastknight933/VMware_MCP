"""
Unit and Integration Tests for Display, USB, Sound, Serial, Parallel, Shared Folders, and Direct VMX Tools.
"""

from pathlib import Path
import pytest

from vmware_mcp.hw.display_media import DeviceManager, DisplayManager
from vmware_mcp.server import create_server
from vmware_mcp.vmx.config_engine import VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


SAMPLE_DEVICE_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "TestDeviceVM"
guestOS = "ubuntu-64"
mks.enable3d = "FALSE"
svga.graphicsMemoryKB = "262144"
svga.numDisplays = "1"
usb.present = "TRUE"
usb_xhci.present = "TRUE"
sound.present = "TRUE"
sound.virtualDev = "hdaudio"
"""


@pytest.fixture
def device_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "device_vm.vmx"
    vmx.write_text(SAMPLE_DEVICE_VMX, encoding="utf-8")
    return vmx


@pytest.mark.asyncio
async def test_display_configuration(device_vmx: Path):
    """Test inspecting and configuring virtual display and 3D acceleration."""
    disp = DisplayManager.get_display(device_vmx)
    assert disp.accelerate_3d is False
    assert disp.vram_size_mb == 256
    assert disp.num_displays == 1

    applied = await DisplayManager.set_display(
        device_vmx,
        enable_3d=True,
        vram_mb=1024,
        num_displays=2,
        dry_run=False,
    )
    assert applied.applied is True

    updated = DisplayManager.get_display(device_vmx)
    assert updated.accelerate_3d is True
    assert updated.vram_size_mb == 1024
    assert updated.num_displays == 2


@pytest.mark.asyncio
async def test_usb_and_sound_configuration(device_vmx: Path):
    """Test USB version switches and audio card configuration."""
    # USB 2.0 configuration
    res_usb = await DeviceManager.configure_usb(device_vmx, usb_version="2.0", dry_run=False)
    assert res_usb.applied is True

    entries = VMXParser.parse_file(device_vmx)
    assert entries.get("ehci.present") == "TRUE"
    assert entries.get("usb_xhci.present") == "FALSE"

    # Sound configuration
    res_sound = await DeviceManager.configure_sound(
        device_vmx,
        virtual_dev="es1371",
        present=True,
        dry_run=False,
    )
    assert res_sound.applied is True

    entries = VMXParser.parse_file(device_vmx)
    assert entries.get("sound.virtualdev") == "es1371"


@pytest.mark.asyncio
async def test_serial_and_parallel_ports(device_vmx: Path):
    """Test serial COM and parallel LPT port configuration."""
    # Serial named pipe
    res_serial = await DeviceManager.configure_serial(
        device_vmx,
        index=0,
        file_type="pipe",
        file_name=r"\\.\pipe\vmware_debug",
        pipe_endpoint="server",
        yield_on_msr=True,
        dry_run=False,
    )
    assert res_serial.applied is True

    entries = VMXParser.parse_file(device_vmx)
    assert entries.get("serial0.filetype") == "pipe"
    assert entries.get("serial0.filename") == r"\\.\pipe\vmware_debug"
    assert entries.get("serial0.pipe.endpoint") == "server"

    # Parallel port
    res_par = await DeviceManager.configure_parallel(
        device_vmx,
        index=0,
        file_type="file",
        file_name=r"C:\logs\printer_out.txt",
        dry_run=False,
    )
    assert res_par.applied is True


@pytest.mark.asyncio
async def test_shared_folders(device_vmx: Path, tmp_path: Path):
    """Test adding, listing, and removing HGFS shared folders."""
    share_dir = tmp_path / "host_share"
    share_dir.mkdir(parents=True, exist_ok=True)

    applied = await DeviceManager.configure_shared_folder(
        device_vmx,
        share_name="workspace",
        host_path=str(share_dir),
        guest_name="workspace",
        read_only=False,
        enabled=True,
        dry_run=False,
    )
    assert applied.applied is True

    shares = DeviceManager.list_shared_folders(device_vmx)
    assert len(shares) >= 1
    assert any(s.share_name == "workspace" for s in shares)

    # Remove share
    removed = await DeviceManager.remove_shared_folder(device_vmx, share_name="workspace", dry_run=False)
    assert removed.applied is True


@pytest.mark.asyncio
async def test_direct_vmx_entry_manipulation(device_vmx: Path):
    """Test setting and removing low-level arbitrary configuration keys."""
    # Set arbitrary key
    applied = await VMXConfigEngine.apply_changes(
        device_vmx,
        changes={"gui.fitGuestUsing": "stretchGuest"},
        dry_run=False,
    )
    assert applied.applied is True

    entries = VMXParser.parse_file(device_vmx)
    assert entries.get("gui.fitGuestUsing") == "stretchGuest"

    # Remove key
    removed = await VMXConfigEngine.apply_changes(
        device_vmx,
        changes={"gui.fitGuestUsing": None},
        dry_run=False,
    )
    assert removed.applied is True

    entries_after = VMXParser.parse_file(device_vmx)
    assert "gui.fitGuestUsing" not in entries_after


@pytest.mark.asyncio
async def test_device_tools_registration():
    """Verify display, audio, USB, and direct VMX tools are registered on central MCP server."""
    server = create_server()
    registered_tools = await server.list_tools()
    tool_names = {t.name for t in registered_tools}

    expected_tools = [
        "hw_get_display",
        "hw_set_display",
        "hw_configure_usb",
        "hw_configure_sound",
        "hw_configure_serial",
        "hw_configure_parallel",
        "hw_list_shared_folders",
        "hw_configure_shared_folder",
        "hw_remove_shared_folder",
        "vm_set_config_entry",
        "vm_remove_config_entry",
    ]
    for exp in expected_tools:
        assert exp in tool_names, f"Expected tool {exp} to be registered"
