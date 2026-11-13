"""
Unit Tests for In-Memory VMX Parser and Topology Extractor (vmware_mcp.vmx.parser).
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.vmx.parser import VMXParser


def test_parse_vmx_lines():
    """Verify parsing of standard VMX key-value formats."""
    sample_vmx = """
    .encoding = "UTF-8"
    config.version = "8"
    virtualHW.version = "22"
    displayName = "Test Linux Box"
    guestOS = "ubuntu-64"
    memsize = "4096"
    numvcpus = "4"
    cpuid.coresPerSocket = "2"
    firmware = "efi"
    ethernet0.present = "TRUE"
    ethernet0.connectionType = "nat"
    ethernet0.virtualDev = "vmxnet3"
    ethernet0.generatedAddress = "00:0c:29:12:34:56"
    scsi0:0.present = "TRUE"
    scsi0:0.fileName = "disk1.vmdk"
    """

    with tempfile.NamedTemporaryFile("w", suffix=".vmx", delete=False, encoding="utf-8") as tf:
        tf.write(sample_vmx)
        tmp_path = Path(tf.name)

    try:
        entries = VMXParser.parse_file(tmp_path)
        assert entries["virtualHW.version"] == "22"
        assert entries["displayName"] == "Test Linux Box"
        assert entries["memsize"] == "4096"
        assert entries["numvcpus"] == "4"

        topology = VMXParser.extract_topology(entries)
        assert topology["display_name"] == "Test Linux Box"
        assert topology["guest_os"] == "ubuntu-64"
        assert topology["memory_mb"] == 4096
        assert topology["num_vcpus"] == 4
        assert topology["cores_per_socket"] == 2
        assert topology["firmware"] == "efi"
        assert len(topology["network_adapters"]) == 1
        assert topology["network_adapters"][0]["virtual_dev"] == "vmxnet3"
        assert topology["network_adapters"][0]["mac_address"] == "00:0c:29:12:34:56"
    finally:
        if tmp_path.exists():
            tmp_path.unlink()


def test_atomic_write_and_backup():
    """Verify atomic write and .bak backup generation."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        vmx_path = Path(tmp_dir) / "test.vmx"
        entries = {".encoding": "UTF-8", "displayName": "OriginalName", "memsize": "2048"}
        VMXParser.write_file(vmx_path, entries, make_backup=False)

        assert vmx_path.is_file()
        assert not vmx_path.with_suffix(".vmx.bak").exists()

        # Update and make backup
        entries["displayName"] = "UpdatedName"
        VMXParser.write_file(vmx_path, entries, make_backup=True)

        assert vmx_path.with_suffix(".vmx.bak").is_file()
        parsed = VMXParser.parse_file(vmx_path)
        assert parsed["displayName"] == "UpdatedName"
