"""
Unit and Integration Tests for VMware Storage, VMDK Descriptors, Chains, and ISO Media (Phase 6).
"""

from pathlib import Path
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.storage.chain_validator import DiskChainValidator
from vmware_mcp.storage.disk_manager import DiskManager
from vmware_mcp.storage.iso_manager import ISOManager
from vmware_mcp.storage.models import DiskFormatType
from vmware_mcp.storage.vmdk_parser import VMDKParser


SAMPLE_BASE_VMDK = """\
# Disk DescriptorFile
version=1
encoding="windows-1252"
CID=11223344
parentCID=ffffffff
createType="monolithicSparse"

# Extent description
RW 83886080 SPARSE "test-disk.vmdk"

# The Disk Data Base 
#DDB

ddb.adapterType = "lsilogic"
ddb.geometry.cylinders = "5221"
ddb.geometry.heads = "255"
ddb.geometry.sectors = "63"
ddb.uuid = "60 00 C2 9e 01 28 cc ad-ff d1 b4 c9 81 c5 22 30"
ddb.virtualHWVersion = "22"
"""

SAMPLE_DELTA_VMDK_1 = """\
# Disk DescriptorFile
version=1
encoding="windows-1252"
CID=55667788
parentCID=11223344
createType="monolithicSparse"
parentFileNameHint="test-disk.vmdk"

# Extent description
RW 83886080 SPARSE "test-disk-000001.vmdk"

# The Disk Data Base 
#DDB
ddb.adapterType = "lsilogic"
"""

SAMPLE_DELTA_VMDK_2 = """\
# Disk DescriptorFile
version=1
encoding="windows-1252"
CID=99aabbcc
parentCID=55667788
createType="monolithicSparse"
parentFileNameHint="test-disk-000001.vmdk"

# Extent description
RW 83886080 SPARSE "test-disk-000002.vmdk"

# The Disk Data Base 
#DDB
ddb.adapterType = "lsilogic"
"""


def test_vmdk_parser_base_descriptor(tmp_path: Path):
    """Test parsing a base VMDK descriptor."""
    vmdk = tmp_path / "test-disk.vmdk"
    vmdk.write_text(SAMPLE_BASE_VMDK, encoding="utf-8")

    info = VMDKParser.parse_file(vmdk)
    assert info.cid == "11223344"
    assert info.parent_cid == "ffffffff"
    assert info.has_parent is False
    assert info.is_delta is False
    assert info.capacity_sectors == 83886080
    assert info.capacity_gb == 40.0
    assert info.adapter_type == "lsilogic"
    assert info.geometry["heads"] == 255


def test_disk_chain_validator_valid_chain(tmp_path: Path):
    """Test building and validating a contiguous snapshot delta chain."""
    base = tmp_path / "test-disk.vmdk"
    s1 = tmp_path / "test-disk-000001.vmdk"
    s2 = tmp_path / "test-disk-000002.vmdk"

    base.write_text(SAMPLE_BASE_VMDK, encoding="utf-8")
    s1.write_text(SAMPLE_DELTA_VMDK_1, encoding="utf-8")
    s2.write_text(SAMPLE_DELTA_VMDK_2, encoding="utf-8")

    chain = DiskChainValidator.build_chain(s2)
    assert chain.is_valid is True
    assert chain.chain_length == 3
    assert len(chain.issues) == 0
    assert Path(chain.root_vmdk).name == "test-disk.vmdk"


def test_disk_chain_validator_broken_cid(tmp_path: Path):
    """Test detecting broken CID continuity in snapshot delta chain."""
    base = tmp_path / "test-disk.vmdk"
    s1 = tmp_path / "test-disk-000001.vmdk"

    base.write_text(SAMPLE_BASE_VMDK, encoding="utf-8")
    # Tamper s1 to have mismatched parentCID
    tampered_s1 = SAMPLE_DELTA_VMDK_1.replace("parentCID=11223344", "parentCID=deadbeef")
    s1.write_text(tampered_s1, encoding="utf-8")

    chain = DiskChainValidator.build_chain(s1)
    assert chain.is_valid is False
    assert any("CID Mismatch" in issue for issue in chain.issues)


def test_disk_chain_safe_mutation_gate(tmp_path: Path):
    """Test blocking base disk mutations when active snapshot children exist."""
    base = tmp_path / "test-disk.vmdk"
    s1 = tmp_path / "test-disk-000001.vmdk"

    base.write_text(SAMPLE_BASE_VMDK, encoding="utf-8")
    s1.write_text(SAMPLE_DELTA_VMDK_1, encoding="utf-8")

    with pytest.raises(VMwareMCPError) as exc_info:
        DiskChainValidator.validate_safe_mutation(base, action="expand")
    assert exc_info.value.code == "ERR_CHAIN_DEPENDENCY_VIOLATION"


@pytest.mark.asyncio
async def test_disk_manager_dry_run_create(tmp_path: Path):
    """Test dry-run virtual disk creation."""
    target_disk = tmp_path / "new_disk.vmdk"
    res = await DiskManager.create_disk(
        disk_path=target_disk,
        size_gb=50,
        adapter_type="nvme",
        disk_type=DiskFormatType.MONOLITHIC_SPARSE,
        dry_run=True,
    )
    assert res["dry_run"] is True
    assert res["size_gb"] == 50
    assert "-c" in res["command"]
    assert "50GB" in res["command"]
    assert not target_disk.exists()


def test_iso_manager_synthetic_iso(tmp_path: Path):
    """Test ISO inspection with synthetic ISO 9660 volume header."""
    iso_file = tmp_path / "test.iso"
    # Create file large enough to contain sector 16 (32768 bytes) + ISO magic "CD001" at 32769
    data = bytearray(36864)
    data[32769:32774] = b"CD001"
    iso_file.write_bytes(data)

    info = ISOManager.inspect_iso(iso_file)
    assert info.file_name == "test.iso"
    assert info.is_valid_iso is True
    assert info.size_bytes == 36864
