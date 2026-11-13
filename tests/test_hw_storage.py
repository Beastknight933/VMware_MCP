"""
Unit and Integration Tests for Storage Controllers, Disks, ISO Media, and Floppy Drives.
"""

from pathlib import Path
import pytest

from vmware_mcp.hw.models import ControllerType
from vmware_mcp.hw.storage import StorageManager
from vmware_mcp.server import create_server


SAMPLE_STORAGE_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "TestStorageVM"
guestOS = "ubuntu-64"
scsi0.present = "TRUE"
scsi0.virtualDev = "lsilogic"
scsi0:0.present = "TRUE"
scsi0:0.fileName = "os_root.vmdk"
scsi0:0.deviceType = "scsi-hardDisk"
scsi0:0.mode = "persistent"
sata0.present = "TRUE"
sata0:1.present = "TRUE"
sata0:1.deviceType = "cdrom-image"
sata0:1.fileName = "install.iso"
sata0:1.startConnected = "TRUE"
"""


@pytest.fixture
def storage_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "storage_vm.vmx"
    vmx.write_text(SAMPLE_STORAGE_VMX, encoding="utf-8")
    return vmx


@pytest.mark.asyncio
async def test_storage_controllers(storage_vmx: Path):
    """Test listing and setting storage controllers."""
    controllers = StorageManager.list_controllers(storage_vmx)
    assert len(controllers) >= 2
    types = {c.controller_type for c in controllers}
    assert ControllerType.SCSI in types
    assert ControllerType.SATA in types

    # Add NVMe controller
    applied = await StorageManager.set_controller(
        storage_vmx,
        controller_type="nvme",
        index=0,
        present=True,
        dry_run=False,
    )
    assert applied.applied is True

    updated_ctrls = StorageManager.list_controllers(storage_vmx)
    assert any(c.controller_type == ControllerType.NVME and c.present for c in updated_ctrls)


@pytest.mark.asyncio
async def test_disk_attach_and_detach(storage_vmx: Path):
    """Test attaching and detaching virtual disks."""
    disks = StorageManager.list_disks(storage_vmx)
    assert len(disks) == 1
    assert disks[0].node == "scsi0:0"
    assert disks[0].filename == "os_root.vmdk"

    # Attach secondary disk
    applied = await StorageManager.attach_disk(
        storage_vmx,
        node="scsi0:1",
        vmdk_path="data.vmdk",
        mode="persistent",
        dry_run=False,
    )
    assert applied.applied is True

    updated_disks = StorageManager.list_disks(storage_vmx)
    assert len(updated_disks) == 2
    nodes = {d.node for d in updated_disks}
    assert "scsi0:1" in nodes

    # Detach secondary disk
    detached = await StorageManager.detach_disk(storage_vmx, node="scsi0:1", dry_run=False)
    assert detached.applied is True

    final_disks = StorageManager.list_disks(storage_vmx)
    assert len(final_disks) == 1


@pytest.mark.asyncio
async def test_optical_media(storage_vmx: Path):
    """Test optical drive inspection, ISO mounting, and ejection."""
    drives = StorageManager.list_optical_drives(storage_vmx)
    assert len(drives) == 1
    assert drives[0].node == "sata0:1"
    assert drives[0].filename == "install.iso"
    assert drives[0].start_connected is True

    # Eject ISO
    ejected = await StorageManager.eject_iso(storage_vmx, node="sata0:1", dry_run=False)
    assert ejected.applied is True

    drives_ejected = StorageManager.list_optical_drives(storage_vmx)
    assert drives_ejected[0].filename == "auto detect"
    assert drives_ejected[0].start_connected is False

    # Mount new ISO
    mounted = await StorageManager.attach_iso(
        storage_vmx,
        node="sata0:1",
        iso_path=r"C:\ISOs\ubuntu-24.04.iso",
        start_connected=True,
        dry_run=False,
    )
    assert mounted.applied is True

    drives_mounted = StorageManager.list_optical_drives(storage_vmx)
    assert drives_mounted[0].filename == r"C:\ISOs\ubuntu-24.04.iso"
    assert drives_mounted[0].start_connected is True


@pytest.mark.asyncio
async def test_floppy_configuration(storage_vmx: Path):
    """Test configuring virtual floppy drive."""
    res = await StorageManager.configure_floppy(
        storage_vmx,
        index=0,
        image_path=r"C:\images\floppy.flp",
        present=True,
        start_connected=True,
        dry_run=False,
    )
    assert res.applied is True


@pytest.mark.asyncio
async def test_create_and_attach_disk_dry_run(storage_vmx: Path):
    """Test create_and_attach_disk dry-run preview."""
    res = await StorageManager.create_and_attach_disk(
        storage_vmx,
        node="scsi0:2",
        size_gb=10.0,
        adapter_type="lsilogic",
        dry_run=True,
    )
    assert res["dry_run"] is True
    assert res["created"] is False
    assert res["size_gb"] == 10.0


@pytest.mark.asyncio
async def test_storage_tools_registration():
    """Verify storage tools are registered on central MCP server."""
    server = create_server()
    registered_tools = await server.list_tools()
    tool_names = {t.name for t in registered_tools}

    expected_tools = [
        "hw_list_controllers",
        "hw_set_controller",
        "hw_list_disks",
        "hw_attach_disk",
        "hw_detach_disk",
        "hw_create_and_attach_disk",
        "hw_expand_disk",
        "hw_list_optical_drives",
        "hw_attach_iso",
        "hw_eject_iso",
        "hw_configure_floppy",
    ]
    for exp in expected_tools:
        assert exp in tool_names, f"Expected tool {exp} to be registered"
