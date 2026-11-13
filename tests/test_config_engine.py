"""
Unit Tests for VMXConfigEngine: Validation, Dry-Run Previews, Backups, and dictTool Integration.
"""

from pathlib import Path
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.vmx.config_engine import VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


SAMPLE_VMX_CONTENT = """config.version = "8"
virtualHW.version = "21"
vmci0.present = "TRUE"
displayName = "TestConfigEngineVM"
guestOS = "ubuntu-64"
memsize = "2048"
numvcpus = "4"
cpuid.coresPerSocket = "2"
firmware = "bios"
scsi0.present = "TRUE"
scsi0.virtualDev = "lsilogic"
scsi0:0.present = "TRUE"
scsi0:0.fileName = "disk1.vmdk"
sata0.present = "TRUE"
sata0:1.present = "TRUE"
sata0:1.deviceType = "cdrom-image"
sata0:1.fileName = "auto detect"
ethernet0.present = "TRUE"
ethernet0.connectionType = "nat"
ethernet0.virtualDev = "vmxnet3"
"""


@pytest.fixture
def temp_vmx_file(tmp_path: Path) -> Path:
    vmx = tmp_path / "test_vm.vmx"
    vmx.write_text(SAMPLE_VMX_CONTENT, encoding="utf-8")
    return vmx


def test_validation_cpu_topology():
    """Verify cores per socket must divide total vcpus cleanly."""
    entries = {"numvcpus": "4", "cpuid.coresPerSocket": "2"}
    is_valid, errors, _ = VMXConfigEngine.validate_changes(entries, {}, "off")
    assert is_valid
    assert len(errors) == 0

    # Invalid: 5 vcpus with 2 cores per socket (5 % 2 != 0)
    entries_invalid = {"numvcpus": "5", "cpuid.coresPerSocket": "2"}
    is_valid, errors, _ = VMXConfigEngine.validate_changes(entries_invalid, {}, "off")
    assert not is_valid
    assert any("cleanly divisible" in e for e in errors)


def test_validation_offline_keys_rejection():
    """Verify offline-only keys cannot be changed when VM is powered on."""
    entries = {"firmware": "bios"}
    changes = {"firmware": "efi"}
    is_valid, errors, _ = VMXConfigEngine.validate_changes(entries, changes, "on")
    assert not is_valid
    assert any("cannot be modified while virtual machine is powered on" in e for e in errors)


def test_validation_memory_size():
    """Verify memsize minimum bounds."""
    entries = {"memsize": "2"}
    is_valid, errors, _ = VMXConfigEngine.validate_changes(entries, {}, "off")
    assert not is_valid
    assert any("must be at least 4MB" in e for e in errors)


@pytest.mark.asyncio
async def test_dry_run_preview(temp_vmx_file: Path):
    """Verify dry-run mode returns change previews without modifying file on disk."""
    changes = {
        "numvcpus": "8",
        "cpuid.coresPerSocket": "4",
        "annotation": "Automated update",
    }
    result = await VMXConfigEngine.apply_changes(temp_vmx_file, changes, dry_run=True)
    assert result.dry_run is True
    assert result.applied is False
    assert result.valid is True
    assert len(result.changes) == 3

    # Ensure disk file was NOT modified
    disk_entries = VMXParser.parse_file(temp_vmx_file)
    assert disk_entries["numvcpus"] == "4"
    assert "annotation" not in disk_entries


@pytest.mark.asyncio
async def test_apply_changes_with_backup(temp_vmx_file: Path):
    """Verify changes are written to disk and backup is created."""
    changes = {
        "numvcpus": "2",
        "cpuid.coresPerSocket": "1",
        "newCustomKey": "CustomValue123",
    }
    result = await VMXConfigEngine.apply_changes(temp_vmx_file, changes, dry_run=False)
    assert result.applied is True
    assert result.dry_run is False
    assert result.backup_path is not None
    assert Path(result.backup_path).is_file()

    # Verify updated values on disk
    disk_entries = VMXParser.parse_file(temp_vmx_file)
    assert disk_entries["numvcpus"] == "2"
    assert disk_entries["newCustomKey"] == "CustomValue123"


@pytest.mark.asyncio
async def test_key_removal(temp_vmx_file: Path):
    """Verify setting value to None deletes the key from VMX."""
    changes = {
        "guestOS": None,
    }
    result = await VMXConfigEngine.apply_changes(temp_vmx_file, changes, dry_run=False)
    assert result.applied is True

    disk_entries = VMXParser.parse_file(temp_vmx_file)
    assert "guestOS" not in disk_entries
