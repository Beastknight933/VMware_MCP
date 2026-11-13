"""
Unit Tests for VMware Fusion Hypervisor Backend (vmware_mcp.hypervisor.fusion_macos).
Tests Fusion application bundle layout, '-T fusion' vmrun CLI commands,
.vmwarevm package resolution, Info.plist version extraction, and vmInventory paths.
"""

from pathlib import Path
import plistlib
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.hypervisor.fusion_macos import FusionMacOSBackend


@pytest.fixture
def fusion_backend():
    return FusionMacOSBackend()


# ==============================================================================
# 1. Product Identity and Platform Metadata
# ==============================================================================

def test_fusion_backend_metadata(fusion_backend):
    """Verify Fusion backend reports correct hypervisor identifiers."""
    assert fusion_backend.hypervisor_type == "fusion_macos"
    assert fusion_backend.hypervisor_family == "fusion"
    assert fusion_backend.target_platform == "darwin"


# ==============================================================================
# 2. Installation Directory and App Bundle Resolution
# ==============================================================================

def test_resolve_install_directory_standard(fusion_backend, tmp_path):
    """Verify resolving standard /Applications/VMware Fusion.app installation."""
    app_dir = tmp_path / "Applications" / "VMware Fusion.app"
    app_dir.mkdir(parents=True)

    with patch.object(fusion_backend, "STANDARD_APP_DIRS", [app_dir]):
        resolved = fusion_backend.resolve_install_directory()
        assert resolved == app_dir


def test_resolve_install_directory_override(fusion_backend, tmp_path):
    """Verify custom override installation directory."""
    custom_dir = tmp_path / "CustomFusion.app"
    custom_dir.mkdir(parents=True)

    resolved = fusion_backend.resolve_install_directory(override_path=custom_dir)
    assert resolved == custom_dir


# ==============================================================================
# 3. Binary Discovery in App Bundle
# ==============================================================================

def test_discover_binaries_in_app_bundle(fusion_backend, tmp_path):
    """Verify discovery of vmrun in Contents/Public and vmrest in Contents/Library."""
    app_dir = tmp_path / "VMware Fusion.app"
    pub_dir = app_dir / "Contents" / "Public"
    lib_dir = app_dir / "Contents" / "Library"
    pub_dir.mkdir(parents=True)
    lib_dir.mkdir(parents=True)

    vmrun_bin = pub_dir / "vmrun"
    vmrun_bin.write_text("exec")
    vmrest_bin = lib_dir / "vmrest"
    vmrest_bin.write_text("exec")
    vdisk_bin = lib_dir / "vmware-vdiskmanager"
    vdisk_bin.write_text("exec")

    with patch.object(fusion_backend, "resolve_install_directory", return_value=app_dir):
        binaries = fusion_backend.discover_binaries(install_dir=app_dir)
        assert "vmrun" in binaries
        assert binaries["vmrun"].exists is True
        assert binaries["vmrun"].path == vmrun_bin

        assert "vmrest" in binaries
        assert binaries["vmrest"].exists is True
        assert binaries["vmrest"].path == vmrest_bin

        assert "vmware-vdiskmanager" in binaries
        assert binaries["vmware-vdiskmanager"].exists is True


# ==============================================================================
# 4. Version & Build Derivation from Info.plist
# ==============================================================================

def test_get_version_and_build_fusion13(fusion_backend, tmp_path):
    """Verify parsing Fusion 13 version from Info.plist."""
    app_dir = tmp_path / "VMware Fusion.app"
    contents = app_dir / "Contents"
    contents.mkdir(parents=True)
    plist_file = contents / "Info.plist"

    plist_data = {
        "CFBundleShortVersionString": "13.5.2",
        "CFBundleVersion": "23775653",
    }
    with open(plist_file, "wb") as f:
        plistlib.dump(plist_data, f)

    with patch.object(fusion_backend, "resolve_install_directory", return_value=app_dir):
        ver, build, series = fusion_backend.get_version_and_build()
        assert ver == "13.5.2"
        assert build == "23775653"
        assert series == "Fusion 13"


def test_get_version_and_build_fusion14(fusion_backend, tmp_path):
    """Verify parsing Fusion 14 version from Info.plist."""
    app_dir = tmp_path / "VMware Fusion.app"
    contents = app_dir / "Contents"
    contents.mkdir(parents=True)
    plist_file = contents / "Info.plist"

    plist_data = {
        "CFBundleShortVersionString": "14.0.0",
        "CFBundleVersion": "25000000",
    }
    with open(plist_file, "wb") as f:
        plistlib.dump(plist_data, f)

    with patch.object(fusion_backend, "resolve_install_directory", return_value=app_dir):
        ver, build, series = fusion_backend.get_version_and_build()
        assert ver == "14.0.0"
        assert build == "25000000"
        assert series == "Fusion 14"


# ==============================================================================
# 5. Configuration and Inventory Paths
# ==============================================================================

def test_fusion_configuration_paths(fusion_backend):
    """Verify Fusion-specific inventory, DHCP, and NAT configuration paths."""
    inv_path = fusion_backend.get_inventory_path()
    assert "VMware Fusion" in str(inv_path)
    assert inv_path.name == "vmInventory"

    dhcp_leases = fusion_backend.get_dhcp_leases_path()
    assert "vmnet-dhcpd-vmnet8.leases" in str(dhcp_leases)

    nat_conf = fusion_backend.get_nat_conf_path()
    assert "nat.conf" in str(nat_conf)

    net_conf = fusion_backend.get_networking_conf_path()
    assert "networking" in str(net_conf)


# ==============================================================================
# 6. Command Formulation: '-T fusion' Flag
# ==============================================================================

def test_build_vmrun_command_fusion_flag(fusion_backend):
    """
    CRITICAL: Verify building vmrun command under Fusion enforces '-T fusion' (never '-T ws').
    """
    with patch.object(fusion_backend, "get_binary_path", return_value=Path("/usr/local/bin/vmrun")):
        cmd = fusion_backend.build_vmrun_command("start", "/Users/dev/VMs/Ubuntu.vmx", "nogui")
        assert cmd[0] == "/usr/local/bin/vmrun"
        assert cmd[1:3] == ["-T", "fusion"]
        assert cmd[3] == "start"
        assert cmd[4] == "/Users/dev/VMs/Ubuntu.vmx"
        assert cmd[5] == "nogui"


def test_build_vmrun_command_with_auth(fusion_backend):
    """Verify vmrun command includes guest credentials with '-T fusion'."""
    with patch.object(fusion_backend, "get_binary_path", return_value=Path("/usr/local/bin/vmrun")):
        cmd = fusion_backend.build_vmrun_command(
            "runProgramInGuest",
            "/Users/dev/VMs/Ubuntu.vmx",
            "/bin/ls",
            gu_username="admin",
            gu_password="secretpassword",
        )
        assert cmd[1:3] == ["-T", "fusion"]
        assert "-gu" in cmd and "admin" in cmd
        assert "-gp" in cmd and "secretpassword" in cmd
        assert cmd[-1] == "/bin/ls"


# ==============================================================================
# 7. macOS .vmwarevm Bundle Resolution
# ==============================================================================

def test_resolve_vmx_from_bundle(fusion_backend, tmp_path):
    """Verify resolving .vmwarevm package directory to internal .vmx file."""
    bundle_dir = tmp_path / "DebianARM.vmwarevm"
    bundle_dir.mkdir(parents=True)
    vmx_file = bundle_dir / "DebianARM.vmx"
    vmx_file.write_text("config")

    resolved = fusion_backend.resolve_vmx_from_bundle(bundle_dir)
    assert resolved == vmx_file

    # When given VMX directly, returns unmodified
    assert fusion_backend.resolve_vmx_from_bundle(vmx_file) == vmx_file


def test_build_vmrun_command_resolves_bundle(fusion_backend, tmp_path):
    """Verify build_vmrun_command automatically resolves .vmwarevm bundle argument."""
    bundle_dir = tmp_path / "Windows11.vmwarevm"
    bundle_dir.mkdir(parents=True)
    vmx_file = bundle_dir / "Windows11.vmx"
    vmx_file.write_text("config")

    with patch.object(fusion_backend, "get_binary_path", return_value=Path("/usr/local/bin/vmrun")):
        cmd = fusion_backend.build_vmrun_command("start", str(bundle_dir), "gui")
        assert cmd[1:3] == ["-T", "fusion"]
        assert cmd[3] == "start"
        assert cmd[4] == vmx_file.as_posix()
        assert cmd[5] == "gui"
