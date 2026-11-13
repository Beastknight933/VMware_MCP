"""
Unit Tests for Native Linux Host Adapter (vmware_mcp.host.linux).
Tests systemd service management, D-Bus session inspection, desktop lock detection,
iproute2 network adapter discovery, and Linux package managers across GNOME and KDE Plasma.
"""

import json
from pathlib import Path
import subprocess
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.host.linux import LinuxHostAdapter
from vmware_mcp.host.base import HostSessionInfo, ServiceStatus


@pytest.fixture
def linux_adapter():
    return LinuxHostAdapter()


# ==============================================================================
# 1. Session and Desktop Environment Detection
# ==============================================================================

def test_x11_gnome_session_detection(linux_adapter, monkeypatch):
    """Verify X11 and GNOME desktop environment detection."""
    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "GNOME")
    monkeypatch.setenv("XDG_SESSION_ID", "2")
    monkeypatch.setenv("USER", "testuser")

    with patch.object(linux_adapter, "is_desktop_locked", return_value=False):
        info = linux_adapter.get_session_info()
        assert info.session_type == "x11"
        assert info.desktop_environment == "gnome"
        assert info.is_interactive is True
        assert info.is_locked is False
        assert info.display == ":0"
        assert info.user == "testuser"
        assert info.session_id == 2


def test_wayland_kde_plasma_session_detection(linux_adapter, monkeypatch):
    """Verify Wayland and KDE Plasma desktop environment detection."""
    monkeypatch.setenv("XDG_SESSION_TYPE", "wayland")
    monkeypatch.setenv("WAYLAND_DISPLAY", "wayland-0")
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.setenv("XDG_CURRENT_DESKTOP", "KDE")
    monkeypatch.setenv("KDE_FULL_SESSION", "true")
    monkeypatch.setenv("XDG_SESSION_ID", "5")

    with patch.object(linux_adapter, "is_desktop_locked", return_value=False):
        info = linux_adapter.get_session_info()
        assert info.session_type == "wayland"
        assert info.desktop_environment == "kde"
        assert info.is_interactive is True
        assert info.wayland_display == "wayland-0"


def test_headless_session_detection(linux_adapter, monkeypatch):
    """Verify headless server environment detection."""
    monkeypatch.delenv("XDG_SESSION_TYPE", raising=False)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)
    monkeypatch.delenv("DISPLAY", raising=False)
    monkeypatch.delenv("XDG_CURRENT_DESKTOP", raising=False)

    with patch.object(linux_adapter, "is_desktop_locked", return_value=False):
        info = linux_adapter.get_session_info()
        assert info.session_type == "headless"
        assert info.is_interactive is False


# ==============================================================================
# 2. Desktop Lock Detection (loginctl and D-Bus)
# ==============================================================================

def test_desktop_lock_loginctl_yes(linux_adapter):
    """Verify desktop locked detection via loginctl LockedHint=yes."""
    with patch("shutil.which", return_value="/usr/bin/loginctl"):
        mock_proc = MagicMock(returncode=0, stdout="LockedHint=yes\n", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            assert linux_adapter.is_desktop_locked() is True


def test_desktop_lock_loginctl_no(linux_adapter):
    """Verify desktop unlocked detection via loginctl LockedHint=no."""
    with patch("shutil.which", return_value="/usr/bin/loginctl"):
        mock_proc = MagicMock(returncode=0, stdout="LockedHint=no\n", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            assert linux_adapter.is_desktop_locked() is False


def test_desktop_lock_dbus_screensaver(linux_adapter):
    """Verify desktop locked detection via org.freedesktop.ScreenSaver D-Bus call."""
    def fake_which(cmd):
        if cmd == "loginctl":
            return None
        if cmd == "dbus-send":
            return "/usr/bin/dbus-send"
        return None

    mock_proc = MagicMock(returncode=0, stdout="boolean true\n", stderr="")
    with patch("shutil.which", side_effect=fake_which):
        with patch("subprocess.run", return_value=mock_proc):
            assert linux_adapter.is_desktop_locked() is True


# ==============================================================================
# 3. Systemd Service Management
# ==============================================================================

def test_systemd_query_service_active(linux_adapter):
    """Verify querying an active systemd service."""
    with patch("shutil.which", return_value="/usr/bin/systemctl"):
        mock_proc = MagicMock(returncode=0, stdout="active\n", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            status = linux_adapter.query_service("vmware.service", "VMware Hypervisor Core", is_essential=True)
            assert status.service_name == "vmware.service"
            assert status.is_running is True
            assert status.status == "ACTIVE"
            assert status.is_essential is True


def test_systemd_query_service_inactive(linux_adapter):
    """Verify querying an inactive systemd service."""
    with patch("shutil.which", return_value="/usr/bin/systemctl"):
        mock_proc = MagicMock(returncode=3, stdout="inactive\n", stderr="")
        with patch("subprocess.run", return_value=mock_proc):
            status = linux_adapter.query_service("vmware-networks.service")
            assert status.is_running is False
            assert status.status == "INACTIVE"


def test_systemd_query_service_not_found(linux_adapter):
    """Verify querying a service that is not installed."""
    with patch("shutil.which", return_value="/usr/bin/systemctl"):
        mock_proc = MagicMock(returncode=4, stdout="", stderr="Unit nonexistent.service could not be found.")
        with patch("subprocess.run", return_value=mock_proc):
            status = linux_adapter.query_service("nonexistent.service")
            assert status.is_running is False
            assert status.status == "NOT_INSTALLED"


def test_list_services(linux_adapter):
    """Verify listing all standard Linux hypervisor services."""
    with patch.object(linux_adapter, "query_service") as mock_q:
        mock_q.return_value = ServiceStatus("vmware.service", "VMware Core", "ACTIVE", True, True)
        services = linux_adapter.list_services()
        assert len(services) == 4
        assert any(s.service_name == "vmware.service" for s in services)


# ==============================================================================
# 4. Linux Network Adapter Discovery (ip -json addr show)
# ==============================================================================

@pytest.mark.asyncio
async def test_ip_json_adapter_discovery(linux_adapter):
    """Verify parsing ip -json addr show for VMnet virtual network adapters."""
    sample_ip_json = json.dumps([
        {
            "ifindex": 1,
            "ifname": "lo",
            "flags": ["LOOPBACK", "UP"],
            "address": "00:00:00:00:00:00",
            "operstate": "UNKNOWN",
            "addr_info": [{"family": "inet", "local": "127.0.0.1"}],
        },
        {
            "ifindex": 10,
            "ifname": "vmnet1",
            "flags": ["BROADCAST", "MULTICAST", "UP"],
            "address": "00:50:56:c0:00:01",
            "operstate": "UP",
            "addr_info": [{"family": "inet", "local": "192.168.120.1", "prefixlen": 24}],
        },
        {
            "ifindex": 11,
            "ifname": "vmnet8",
            "flags": ["BROADCAST", "MULTICAST", "UP"],
            "address": "00:50:56:c0:00:08",
            "operstate": "UP",
            "addr_info": [{"family": "inet", "local": "192.168.150.1", "prefixlen": 24}],
        },
    ])

    from vmware_mcp.process import ProcessResult
    mock_res = ProcessResult(args=["ip", "-json", "addr", "show"], exit_code=0, stdout=sample_ip_json, stderr="", duration_ms=10.0)

    with patch("shutil.which", return_value="/usr/bin/ip"):
        with patch("vmware_mcp.process.process_runner.run", return_value=mock_res):
            adapters = await linux_adapter.get_host_network_adapters()
            assert "vmnet1" in adapters
            assert adapters["vmnet1"]["ip"] == "192.168.120.1"
            assert adapters["vmnet1"]["mac"] == "00:50:56:c0:00:01"
            assert adapters["vmnet1"]["status"] == "UP"

            assert "vmnet8" in adapters
            assert adapters["vmnet8"]["ip"] == "192.168.150.1"
            assert adapters["vmnet8"]["mac"] == "00:50:56:c0:00:08"


# ==============================================================================
# 5. Linux Package Discovery (dpkg, rpm, pacman, /etc/vmware/config)
# ==============================================================================

def test_package_discovery_dpkg(linux_adapter):
    """Verify dpkg package discovery for Debian/Ubuntu hosts."""
    def fake_which(cmd):
        return "/usr/bin/dpkg" if cmd == "dpkg" else None

    mock_dpkg = MagicMock(returncode=0, stdout="Package: vmware-workstation\nStatus: install ok installed\nVersion: 25.0.1-25219725\n")
    with patch("shutil.which", side_effect=fake_which):
        with patch("subprocess.run", return_value=mock_dpkg):
            pkg = linux_adapter.detect_packages()
            assert pkg["manager"] == "dpkg"
            assert pkg["installed"] is True
            assert pkg["version"] == "25.0.1-25219725"


def test_package_discovery_pacman(linux_adapter):
    """Verify pacman package discovery for Arch Linux / CachyOS hosts."""
    def fake_which(cmd):
        return "/usr/bin/pacman" if cmd == "pacman" else None

    mock_pacman = MagicMock(returncode=0, stdout="vmware-workstation 25.0.1-1\n")
    with patch("shutil.which", side_effect=fake_which):
        with patch("subprocess.run", return_value=mock_pacman):
            pkg = linux_adapter.detect_packages()
            assert pkg["manager"] == "pacman"
            assert pkg["installed"] is True
            assert pkg["version"] == "25.0.1-1"


def test_package_discovery_config_fallback(linux_adapter, tmp_path, monkeypatch):
    """Verify /etc/vmware/config fallback detection when package manager is unavailable."""
    with patch("shutil.which", return_value=None):
        cfg_file = tmp_path / "config"
        cfg_file.write_text('player.product.version = "25.0.1"\nplayer.product.buildNumber = "25219725"\n')
        with patch("pathlib.Path.is_file", return_value=True):
            with patch("pathlib.Path.read_text", return_value=cfg_file.read_text()):
                pkg = linux_adapter.detect_packages()
                assert pkg["manager"] == "bundle_installer"
                assert pkg["installed"] is True
                assert pkg["version"] == "25.0.1"


# ==============================================================================
# 6. Linux Credential Storage (Secret Service and Encrypted Vault)
# ==============================================================================

def test_credential_storage_and_retrieval(linux_adapter):
    """Verify storing, retrieving, and deleting credentials via Linux Secret Service or vault."""
    with patch("shutil.which", return_value=None):  # Fallback to internal encrypted vault
        success = linux_adapter.store_credential("vmware_mcp", "admin", "secret_pass_123")
        assert success is True

        retrieved = linux_adapter.get_credential("vmware_mcp", "admin")
        assert retrieved == "secret_pass_123"

        deleted = linux_adapter.delete_credential("vmware_mcp", "admin")
        assert deleted is True

        assert linux_adapter.get_credential("vmware_mcp", "admin") is None
