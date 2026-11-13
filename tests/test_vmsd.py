"""
Unit Tests for Snapshot Database (.vmsd) Parsing and Renaming (vmware_mcp.vmx.vmsd).
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.vmx.vmsd import VMSDManager


def test_vmsd_parsing_and_renaming():
    """Verify parsing snapshot tree and renaming from isolated .vmsd file."""
    sample_vmsd = """
    .encoding = "UTF-8"
    snapshot.numSnapshots = "2"
    snapshot.current = "1"
    snapshot0.uid = "0"
    snapshot0.filename = "Ubuntu-Snapshot0.vmsn"
    snapshot0.displayName = "Initial Setup"
    snapshot0.description = "Clean installation"
    snapshot0.parent = "-1"
    snapshot1.uid = "1"
    snapshot1.filename = "Ubuntu-Snapshot1.vmsn"
    snapshot1.displayName = "Package Installed"
    snapshot1.description = "Docker installed"
    snapshot1.parent = "0"
    """

    with tempfile.TemporaryDirectory() as tmp_dir:
        vmx_path = Path(tmp_dir) / "Ubuntu.vmx"
        vmx_path.write_text('.encoding = "UTF-8"\n', encoding="utf-8")

        vmsd_path = Path(tmp_dir) / "Ubuntu.vmsd"
        vmsd_path.write_text(sample_vmsd, encoding="utf-8")

        snapshots = VMSDManager.parse_snapshots(vmx_path)
        assert len(snapshots) == 2

        # Check snapshot 0
        s0 = next(s for s in snapshots if s["uid"] == "0")
        assert s0["name"] == "Initial Setup"
        assert s0["description"] == "Clean installation"
        assert len(s0["children"]) == 1
        assert s0["children"][0]["uid"] == "1"

        # Check snapshot 1
        s1 = next(s for s in snapshots if s["uid"] == "1")
        assert s1["name"] == "Package Installed"
        assert s1["is_current"] is True

        # Rename snapshot 0
        renamed = VMSDManager.rename_snapshot(vmx_path, "Initial Setup", "Base Golden Image", "Updated Golden Image")
        assert renamed is True

        snapshots_updated = VMSDManager.parse_snapshots(vmx_path)
        s0_updated = next(s for s in snapshots_updated if s["uid"] == "0")
        assert s0_updated["name"] == "Base Golden Image"
        assert s0_updated["description"] == "Updated Golden Image"
