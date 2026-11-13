"""
Unit and Integration Tests for CPU, Memory, Firmware, and Compatibility Hardware Modules.
"""

from pathlib import Path
import pytest

from vmware_mcp.hw.cpu_mem import CPUManager, MemoryManager
from vmware_mcp.hw.firmware import CompatibilityManager, FirmwareManager
from vmware_mcp.hw.models import FirmwareType
from vmware_mcp.server import create_server


SAMPLE_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "TestComputeVM"
guestOS = "ubuntu-64"
memsize = "4096"
numvcpus = "4"
cpuid.coresPerSocket = "2"
firmware = "bios"
"""


@pytest.fixture
def compute_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "compute_vm.vmx"
    vmx.write_text(SAMPLE_VMX, encoding="utf-8")
    return vmx


@pytest.mark.asyncio
async def test_cpu_manager_inspect_and_set(compute_vmx: Path):
    """Test inspecting and updating CPU settings."""
    cfg = CPUManager.get_cpu(compute_vmx)
    assert cfg.numvcpus == 4
    assert cfg.cores_per_socket == 2
    assert cfg.sockets == 2
    assert cfg.hotadd is False

    # Dry run preview
    preview = await CPUManager.set_cpu(
        compute_vmx,
        vcpus=8,
        cores_per_socket=4,
        hotadd=True,
        vhv_enabled=True,
        vpmc_enabled=True,
        dry_run=True,
    )
    assert preview.dry_run is True
    assert preview.valid is True
    assert len(preview.changes) >= 4

    # Apply live
    applied = await CPUManager.set_cpu(
        compute_vmx,
        vcpus=8,
        cores_per_socket=4,
        hotadd=True,
        vhv_enabled=True,
        vpmc_enabled=True,
        dry_run=False,
    )
    assert applied.applied is True

    # Re-inspect
    updated = CPUManager.get_cpu(compute_vmx)
    assert updated.numvcpus == 8
    assert updated.cores_per_socket == 4
    assert updated.sockets == 2
    assert updated.hotadd is True
    assert updated.vhv_enabled is True
    assert updated.vpmc_enabled is True


@pytest.mark.asyncio
async def test_memory_manager_inspect_and_set(compute_vmx: Path):
    """Test inspecting and configuring virtual RAM."""
    cfg = MemoryManager.get_memory(compute_vmx)
    assert cfg.memsize_mb == 4096
    assert cfg.memsize_gb == 4.0
    assert cfg.hotadd is False

    applied = await MemoryManager.set_memory(compute_vmx, memory_mb=8192, hotadd=True, dry_run=False)
    assert applied.applied is True

    updated = MemoryManager.get_memory(compute_vmx)
    assert updated.memsize_mb == 8192
    assert updated.memsize_gb == 8.0
    assert updated.hotadd is True


@pytest.mark.asyncio
async def test_firmware_manager(compute_vmx: Path):
    """Test firmware switching, Secure Boot, and vTPM."""
    cfg = FirmwareManager.get_firmware(compute_vmx)
    assert cfg.firmware == FirmwareType.BIOS
    assert cfg.secure_boot is False
    assert cfg.vtpm is False

    # Setting Secure Boot should automatically set firmware to EFI
    applied = await FirmwareManager.set_firmware(
        compute_vmx,
        secure_boot=True,
        vtpm=True,
        dry_run=False,
    )
    assert applied.applied is True

    updated = FirmwareManager.get_firmware(compute_vmx)
    assert updated.firmware == FirmwareType.EFI
    assert updated.secure_boot is True
    assert updated.vtpm is True


@pytest.mark.asyncio
async def test_compatibility_manager(compute_vmx: Path):
    """Test virtual hardware version and metadata updates."""
    cfg = CompatibilityManager.get_compatibility(compute_vmx)
    assert cfg.virtual_hw_version == 21
    assert cfg.guest_os == "ubuntu-64"
    assert cfg.display_name == "TestComputeVM"

    applied = await CompatibilityManager.set_compatibility(
        compute_vmx,
        hw_version=22,
        guest_os="cachyos-64",
        display_name="UpdatedComputeVM",
        annotation="Test annotation notes",
        dry_run=False,
    )
    assert applied.applied is True

    updated = CompatibilityManager.get_compatibility(compute_vmx)
    assert updated.virtual_hw_version == 22
    assert updated.guest_os == "cachyos-64"
    assert updated.display_name == "UpdatedComputeVM"
    assert updated.annotation == "Test annotation notes"


@pytest.mark.asyncio
async def test_compute_tools_registration():
    """Verify compute tools are correctly registered on the central MCP server."""
    server = create_server()
    registered_tools = await server.list_tools()
    tool_names = {t.name for t in registered_tools}

    expected_tools = [
        "hw_get_cpu",
        "hw_set_cpu",
        "hw_get_memory",
        "hw_set_memory",
        "hw_get_firmware",
        "hw_set_firmware",
        "hw_get_compatibility",
        "hw_set_compatibility",
    ]
    for exp in expected_tools:
        assert exp in tool_names, f"Expected tool {exp} to be registered"
