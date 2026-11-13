"""
Unit Tests for VMware Workstation Linux Hypervisor Backend (vmware_mcp.hypervisor.workstation_linux).
Tests executable discovery, /etc/vmware/config version derivation, path resolutions,
vmrun argument formulation, and vmrest REST daemon integration.
"""

from pathlib import Path
import subprocess
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.hypervisor.workstation_linux import WorkstationLinuxBackend
from vmware_mcp.hypervisor.vmrest import VMRestManager


@pytest.fixture
def linux_backend():
    return WorkstationLinuxBackend()


# ==============================================================================
# 1. Directory and Binary Resolution
# ==============================================================================

def test_resolve_install_directory(linux_backend, tmp_path):
    """Verify install directory resolution for Linux layout."""
    libdir = tmp_path / "usr" / "lib" / "vmware"
    libdir.mkdir(parents=True)

    with patch.object(linux_backend, "STANDARD_LIB_DIRS", [libdir]):
        resolved = linux_backend.resolve_install_directory()
        assert resolved == libdir


def test_discover_binaries(linux_backend, tmp_path):
    """Verify discovery of Linux binaries (vmrun, vmware, vmware-vdiskmanager, dictTool, vmrest, etc.)."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(parents=True)

    vmrun_bin = bin_dir / "vmrun"
    vmrun_bin.write_text("#!/bin/sh\nexit 0\n")
    vdisk_bin = bin_dir / "vmware-vdiskmanager"
    vdisk_bin.write_text("#!/bin/sh\nexit 0\n")
    dict_bin = bin_dir / "dictTool"
    dict_bin.write_text("#!/bin/sh\nexit 0\n")
    vmrest_bin = bin_dir / "vmrest"
    vmrest_bin.write_text("#!/bin/sh\nexit 0\n")

    with patch("shutil.which", return_value=None):
        binaries = linux_backend.discover_binaries(install_dir=bin_dir)

        assert "vmrun" in binaries
        assert binaries["vmrun"].exists is True
        assert binaries["vmrun.exe"].exists is True  # Cross-platform compatibility alias

        assert "vmware-vdiskmanager" in binaries
        assert binaries["vmware-vdiskmanager"].exists is True

        assert "dictTool" in binaries
        assert binaries["dictTool"].exists is True

        assert "vmrest" in binaries
        assert binaries["vmrest"].exists is True


def test_get_binary_path_cross_platform_lookup(linux_backend, tmp_path):
    """Verify get_binary_path finds binary using either Windows or Linux name."""
    bin_dir = tmp_path / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    target = bin_dir / "vmrun"
    target.write_text("binary")

    with patch.object(linux_backend, "discover_binaries") as mock_disc:
        from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
        info = VMwareBinaryInfo("vmrun", target, True, 100, True)
        mock_disc.return_value = {"vmrun": info, "vmrun.exe": info}

        assert linux_backend.get_binary_path("vmrun") == target
        assert linux_backend.get_binary_path("vmrun.exe") == target


# ==============================================================================
# 2. Version and Build Derivation
# ==============================================================================

def test_version_from_etc_vmware_config(linux_backend, tmp_path):
    """Verify parsing product version and build number from /etc/vmware/config."""
    sample_config = (
        'player.product.version = "25.0.1"\n'
        'player.product.buildNumber = "25219725"\n'
        'installerDefaults.component.libdir = "/usr/lib/vmware"\n'
    )
    mock_file = tmp_path / "config"
    mock_file.write_text(sample_config)

    with patch("pathlib.Path.is_file", return_value=True):
        with patch("pathlib.Path.read_text", return_value=sample_config):
            ver, build, series = linux_backend.get_version_and_build()
            assert ver == "25.0.1"
            assert build == "25219725"
            assert series == "25H2"


def test_version_fallback_to_vmware_cli(linux_backend):
    """Verify version derivation falling back to 'vmware -v' when config is absent."""
    with patch("pathlib.Path.is_file", return_value=False):
        with patch.object(linux_backend, "get_binary_path", return_value=Path("/usr/bin/vmware")):
            mock_proc = MagicMock(returncode=0, stdout="VMware Workstation 25.0.1 build-25219725\n")
            with patch("subprocess.run", return_value=mock_proc):
                ver, build, series = linux_backend.get_version_and_build()
                assert ver == "25.0.1"
                assert build == "25219725"
                assert series == "25H2"


# ==============================================================================
# 3. Path Resolutions
# ==============================================================================

def test_linux_paths(linux_backend):
    """Verify Linux configuration and inventory file paths."""
    inv = linux_backend.get_inventory_path()
    assert inv == Path.home() / ".vmware" / "inventory.vmls"

    dhcp_conf = linux_backend.get_dhcp_conf_path()
    assert dhcp_conf == Path("/etc/vmware/vmnetdhcp.conf")

    net_conf = linux_backend.get_networking_conf_path()
    assert net_conf == Path("/etc/vmware/networking")

    allowed_roots = linux_backend.get_default_allowed_roots()
    assert "/var/lib/vmware/Virtual Machines" in allowed_roots
    assert str(Path.home() / "vmware") in allowed_roots


# ==============================================================================
# 4. Command Formulation (-T ws)
# ==============================================================================

def test_build_vmrun_command(linux_backend):
    """Verify building vmrun command on Linux ensures '-T ws' parameter."""
    with patch.object(linux_backend, "get_binary_path", return_value=Path("/usr/bin/vmrun")):
        cmd = linux_backend.build_vmrun_command("start", "/home/user/vmware/ubuntu/ubuntu.vmx", "nogui")
        assert cmd[0] == "/usr/bin/vmrun"
        assert cmd[1:3] == ["-T", "ws"]
        assert cmd[3] == "start"
        assert cmd[5] == "nogui"


def test_build_vmrun_command_with_guest_auth(linux_backend):
    """Verify building vmrun command with guest authentication flags."""
    with patch.object(linux_backend, "get_binary_path", return_value=Path("/usr/bin/vmrun")):
        cmd = linux_backend.build_vmrun_command(
            "runProgramInGuest",
            "/home/user/vmware/ubuntu/ubuntu.vmx",
            "/bin/ls",
            gu_username="root",
            gu_password="secretpassword",
        )
        assert "-gu" in cmd
        assert cmd[cmd.index("-gu") + 1] == "root"
        assert "-gp" in cmd
        assert cmd[cmd.index("-gp") + 1] == "secretpassword"


# ==============================================================================
# 5. VMRest REST API Controller
# ==============================================================================

def test_vmrest_manager_availability():
    """Verify VMRestManager discovery and availability."""
    with patch("vmware_mcp.hypervisor.vmrest.EnvironmentDetector.detect") as mock_det:
        from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
        info = VMwareBinaryInfo("vmrest", Path("/usr/bin/vmrest"), True, 1024, True)
        mock_env = MagicMock()
        mock_env.binaries = {"vmrest": info}
        mock_det.return_value = mock_env

        with patch("pathlib.Path.is_file", return_value=True):
            assert VMRestManager.is_available() is True
            assert VMRestManager.get_binary_path() == Path("/usr/bin/vmrest")


def test_vmrest_manager_status():
    """Verify VMRestManager get_status report."""
    with patch.object(VMRestManager, "get_binary_path", return_value=Path("/usr/bin/vmrest")):
        with patch.object(VMRestManager, "is_service_listening", return_value=False):
            status = VMRestManager.get_status(host="127.0.0.1", port=8697)
            assert status["available"] is True
            assert status["is_listening"] is False
            assert status["endpoint"] == "http://127.0.0.1:8697"
