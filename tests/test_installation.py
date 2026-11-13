"""
Unit and Integration Tests for Automated Unattended OS Installation Engine (Phase 6).
"""

from pathlib import Path
import pytest

from vmware_mcp.installation.installer_engine import AutomatedInstallerEngine
from vmware_mcp.installation.models import DistroProfile, InstallationPlan, UnattendedOptions
from vmware_mcp.installation.profiles import get_profile
from vmware_mcp.installation.unattended_media import UnattendedMediaBuilder
from vmware_mcp.server import create_server


EXPECTED_PHASE6_TOOLS = {
    # Part A: Networking
    "net_list_vmnets",
    "net_list_dhcp_leases",
    "net_list_port_forwarding",
    "net_add_port_forwarding",
    "net_remove_port_forwarding",
    "net_test_connectivity",
    "net_test_vm_connectivity",
    "net_troubleshoot",
    # Part B: Storage
    "storage_discover_disks",
    "storage_inspect_vmdk",
    "storage_create_disk",
    "storage_expand_disk",
    "storage_convert_disk",
    "storage_check_disk",
    "storage_validate_chain",
    "storage_discover_isos",
    "storage_inspect_iso",
    # Part C: Automated Installation
    "install_automated_os",
    "install_generate_unattended_config",
}


def test_unattended_media_builder_fat12(tmp_path: Path):
    """Test generating a valid 1.44MB FAT12 virtual floppy image."""
    flp_path = tmp_path / "test_unattended.flp"
    sample_files = {
        "autounattend.xml": b"<unattend>test_windows_config</unattend>",
        "preseed.cfg": b"d-i debian-installer/locale string en_US",
    }

    UnattendedMediaBuilder.create_fat12_floppy(sample_files, flp_path)

    assert flp_path.is_file()
    assert flp_path.stat().st_size == 1474560  # Exactly 1.44 MB

    # Verify boot signature
    content = flp_path.read_bytes()
    assert content[510] == 0x55
    assert content[511] == 0xAA

    # Verify file content is present in data sectors
    assert b"test_windows_config" in content
    assert b"debian-installer" in content


def test_distribution_profiles():
    """Verify config generation across supported Linux and Windows distributions."""
    options = UnattendedOptions(hostname="test-host", username="testuser", password="SecretPassword123")

    # Ubuntu Subiquity
    u_prof = get_profile(DistroProfile.UBUNTU)
    u_files = u_prof.generate_configs(options)
    assert "USERDATA" in u_files
    assert b"autoinstall:" in u_files["USERDATA"]

    # Debian Preseed
    d_prof = get_profile(DistroProfile.DEBIAN)
    d_files = d_prof.generate_configs(options)
    assert "PRESEED.CFG" in d_files
    assert b"debian-installer" in d_files["PRESEED.CFG"]

    # Fedora Kickstart
    f_prof = get_profile(DistroProfile.FEDORA)
    f_files = f_prof.generate_configs(options)
    assert "KS.CFG" in f_files
    assert b"%packages" in f_files["KS.CFG"]

    # Windows Autounattend
    w_prof = get_profile(DistroProfile.WINDOWS_11)
    w_files = w_prof.generate_configs(options)
    assert "AUTOUNATTEND.XML" in w_files
    assert b"BypassTPMCheck" in w_files["AUTOUNATTEND.XML"]
    assert b"BypassSecureBootCheck" in w_files["AUTOUNATTEND.XML"]


@pytest.mark.asyncio
async def test_automated_installer_dry_run(tmp_path: Path):
    """Test dry-run unattended installation plan validation and reporting."""
    iso_file = tmp_path / "ubuntu-24.04-live-server-amd64.iso"
    iso_file.write_bytes(b"mock_iso_content")

    plan = InstallationPlan(
        vm_name="DryRun-Ubuntu",
        distro=DistroProfile.UBUNTU,
        iso_path=str(iso_file),
        cpus=4,
        cores_per_socket=2,
        memory_mb=8192,
        disk_size_gb=50,
        network_type="nat",
        firmware="uefi",
        secure_boot=True,
    )

    report = await AutomatedInstallerEngine.run_installation(plan, dry_run=True)
    assert report.success is True
    assert report.vm_name == "DryRun-Ubuntu"
    assert report.distro == "ubuntu"
    assert report.hardware["cpus"] == 4
    assert report.hardware["memory_mb"] == 8192
    assert report.hardware["disk_size_gb"] == 50
    assert report.verification_details["dry_run"] is True


@pytest.mark.asyncio
async def test_phase6_tools_registration():
    """Verify that all Phase 6 tools are registered in the MCPServer."""
    server = create_server()
    tools = await server.list_tools()
    tool_names = {t.name for t in tools}

    for expected in EXPECTED_PHASE6_TOOLS:
        assert expected in tool_names, f"Expected Phase 6 tool '{expected}' was not registered"

    # Total tools: 121 (7 discovery + 23 VM + 33 HW + 25 Guest + 14 GUI + 19 Phase 6)
    assert len(tool_names) == 121
