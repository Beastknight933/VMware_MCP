"""
Unit Tests for VMware Installation and Environment Discovery (vmware_mcp.discovery).
"""

from pathlib import Path
import pytest

from vmware_mcp.discovery.detector import EnvironmentDetector, VMwareEnvironment
from vmware_mcp.discovery.filesystem import FilesystemDetector
from vmware_mcp.discovery.hyperv import HyperVDetector
from vmware_mcp.discovery.registry import RegistryDetector


def test_registry_detector():
    """Verify registry detector reads VMware registry keys."""
    reg_info = RegistryDetector.detect()
    # On this live host, VMware is installed
    assert reg_info.install_path is not None
    assert reg_info.install_path.is_dir()
    assert reg_info.product_version is not None
    assert "25." in reg_info.product_version


def test_filesystem_detector_resolve_path():
    """Verify installation directory resolution."""
    install_dir = FilesystemDetector.resolve_install_directory()
    assert install_dir is not None
    assert install_dir.is_dir()
    assert (install_dir / "vmrun.exe").is_file() or (install_dir / "vmware.exe").is_file()


def test_filesystem_detector_binaries():
    """Verify binary inspection identifies essential 25H2 binaries."""
    install_dir = FilesystemDetector.resolve_install_directory()
    assert install_dir is not None

    binaries = FilesystemDetector.inspect_binaries(install_dir)
    assert "vmrun.exe" in binaries
    assert binaries["vmrun.exe"].exists is True
    assert binaries["vmrun.exe"].size_bytes > 0

    assert "dictTool.exe" in binaries
    assert binaries["dictTool.exe"].exists is True

    assert "vmcli.exe" in binaries
    assert binaries["vmcli.exe"].exists is True


def test_hyperv_detector():
    """Verify Hyper-V and WHP status detection."""
    status = HyperVDetector.detect()
    assert isinstance(status.is_hyperv_active, bool)
    assert isinstance(status.whp_mode_active, bool)
    assert len(status.notes) > 0


def test_environment_detector_consolidation():
    """Verify consolidated environment model values."""
    env = EnvironmentDetector.detect(force_refresh=True)
    assert isinstance(env, VMwareEnvironment)
    assert env.is_installed is True
    assert env.version == "25.0.1"
    assert env.release_series in ("25H2", "25H2u1")
    assert env.capabilities["vmrun_available"] is True
    assert env.capabilities["dict_tool_available"] is True
    assert env.capabilities["vmcli_available"] is True
