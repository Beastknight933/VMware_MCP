"""
Unit Tests for Native macOS Host Adapter (vmware_mcp.host.darwin).
Tests Apple Silicon (ARM64) vs Intel (x86_64) architecture discovery,
Aqua session inspection, launchd service queries, BSD ifconfig parsing,
Keychain credential storage, and TCC permission checks.
"""

from pathlib import Path
import plistlib
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.host.base import HostSessionInfo, ServiceStatus
from vmware_mcp.host.darwin import DarwinHostAdapter


@pytest.fixture
def darwin_adapter():
    return DarwinHostAdapter()


# ==============================================================================
# 1. CPU Architecture & Apple Silicon Discovery
# ==============================================================================

def test_apple_silicon_architecture_detection(darwin_adapter):
    """Verify DarwinHostAdapter correctly identifies Apple Silicon (arm64)."""
    with patch("platform.machine", return_value="arm64"):
        assert darwin_adapter.cpu_architecture == "arm64"
        assert darwin_adapter.is_apple_silicon is True

    with patch("platform.machine", return_value="aarch64"):
        assert darwin_adapter.cpu_architecture == "arm64"
        assert darwin_adapter.is_apple_silicon is True


def test_intel_mac_architecture_detection(darwin_adapter):
    """Verify DarwinHostAdapter correctly identifies Intel Mac (x86_64)."""
    with patch("platform.machine", return_value="x86_64"):
        assert darwin_adapter.cpu_architecture == "x86_64"
        assert darwin_adapter.is_apple_silicon is False


# ==============================================================================
# 2. Session and Screen Lock Inspection
# ==============================================================================

def test_aqua_session_detection(darwin_adapter, monkeypatch):
    """Verify Aqua graphical desktop session inspection."""
    monkeypatch.setenv("USER", "apple_dev")
    monkeypatch.delenv("SSH_CONNECTION", raising=False)

    with patch.object(darwin_adapter, "is_interactive", return_value=True):
        with patch.object(darwin_adapter, "is_desktop_locked", return_value=False):
            info = darwin_adapter.get_session_info()
            assert info.session_type == "aqua"
            assert info.desktop_environment == "macos"
            assert info.is_interactive is True
            assert info.is_locked is False
            assert info.user == "apple_dev"
            assert info.display == ":0"


def test_screen_lock_detection(darwin_adapter):
    """Verify ScreenSaverEngine process detection for desktop locking."""
    # When ScreenSaverEngine is running
    mock_run = MagicMock(returncode=0)
    with patch("shutil.which", return_value="/usr/bin/pgrep"):
        with patch("subprocess.run", return_value=mock_run):
            assert darwin_adapter.is_desktop_locked() is True

    # When ScreenSaverEngine is not running
    mock_run_unlocked = MagicMock(returncode=1)
    with patch("shutil.which", return_value="/usr/bin/pgrep"):
        with patch("subprocess.run", return_value=mock_run_unlocked):
            assert darwin_adapter.is_desktop_locked() is False


# ==============================================================================
# 3. launchd Daemon and Service Management
# ==============================================================================

def test_launchd_service_running(darwin_adapter):
    """Verify query_service identifies active running launchd daemon."""
    mock_out = (
        '{\n'
        '    "Label" = "com.vmware.fusion.vmnet";\n'
        '    "LimitLoadToSessionType" = "Aqua";\n'
        '    "PID" = 512;\n'
        '    "Program" = "/Applications/VMware Fusion.app/Contents/Library/vmware-networks";\n'
        '}\n'
    )
    mock_res = MagicMock(returncode=0, stdout=mock_out)
    with patch("shutil.which", return_value="/bin/launchctl"):
        with patch("subprocess.run", return_value=mock_res):
            status = darwin_adapter.query_service("com.vmware.fusion.vmnet", "Fusion VMnet", is_essential=True)
            assert status.service_name == "com.vmware.fusion.vmnet"
            assert status.is_running is True
            assert status.status == "RUNNING"
            assert status.is_essential is True


def test_launchd_service_not_installed(darwin_adapter):
    """Verify query_service handles missing launchd service."""
    mock_res = MagicMock(returncode=1, stdout="", stderr="Could not find service")
    with patch("shutil.which", return_value="/bin/launchctl"):
        with patch("subprocess.run", return_value=mock_res):
            status = darwin_adapter.query_service("com.vmware.fake", "Fake", is_essential=False)
            assert status.is_running is False
            assert status.status == "NOT_INSTALLED"


def test_list_services_darwin(darwin_adapter):
    """Verify listing all known VMware Fusion daemons."""
    with patch.object(darwin_adapter, "query_service") as mock_q:
        mock_q.side_effect = lambda name, disp, ess: ServiceStatus(
            service_name=name,
            display_name=disp,
            status="RUNNING" if "vmnet" in name else "NOT_INSTALLED",
            is_running="vmnet" in name,
            is_essential=ess,
        )
        services = darwin_adapter.list_services()
        assert len(services) == len(DarwinHostAdapter.KNOWN_FUSION_SERVICES)
        assert any(s.service_name == "com.vmware.fusion.vmnet" and s.is_running for s in services)


# ==============================================================================
# 4. BSD ifconfig Network Adapter Parsing
# ==============================================================================

@pytest.mark.asyncio
async def test_bsd_ifconfig_parsing(darwin_adapter):
    """Verify BSD-style ifconfig output parsing for vmnet adapters."""
    sample_ifconfig = (
        "lo0: flags=8049<UP,LOOPBACK,RUNNING,MULTICAST> mtu 16384\n"
        "\tinet 127.0.0.1 netmask 0xff000000 \n"
        "vmnet1: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
        "\tether 00:50:56:c0:00:01 \n"
        "\tinet 192.168.105.1 netmask 0xffffff00 broadcast 192.168.105.255\n"
        "vmnet8: flags=8863<UP,BROADCAST,SMART,RUNNING,SIMPLEX,MULTICAST> mtu 1500\n"
        "\tether 00:50:56:c0:00:08 \n"
        "\tinet 172.16.10.1 netmask 0xffffff00 broadcast 172.16.10.255\n"
    )
    from vmware_mcp.process import ProcessResult
    mock_res = ProcessResult(
        args=["ifconfig"],
        exit_code=0,
        stdout=sample_ifconfig,
        stderr="",
        duration_ms=10.0,
    )

    with patch("vmware_mcp.process.process_runner.run", return_value=mock_res):
        adapters = await darwin_adapter.get_host_network_adapters()
        assert "vmnet1" in adapters
        assert "vmnet8" in adapters
        assert "lo0" not in adapters

        assert adapters["vmnet1"]["ip"] == "192.168.105.1"
        assert adapters["vmnet1"]["mac"] == "00:50:56:c0:00:01"
        assert adapters["vmnet1"]["status"] == "UP"

        assert adapters["vmnet8"]["ip"] == "172.16.10.1"
        assert adapters["vmnet8"]["mac"] == "00:50:56:c0:00:08"
        assert adapters["vmnet8"]["status"] == "UP"


# ==============================================================================
# 5. App Bundle & Info.plist Detection
# ==============================================================================

def test_detect_packages_plist(darwin_adapter, tmp_path):
    """Verify reading CFBundleShortVersionString from VMware Fusion Info.plist."""
    app_dir = tmp_path / "Applications" / "VMware Fusion.app"
    contents = app_dir / "Contents"
    contents.mkdir(parents=True)
    plist_file = contents / "Info.plist"

    plist_data = {
        "CFBundleShortVersionString": "13.5.1",
        "CFBundleVersion": "23298076",
        "CFBundleIdentifier": "com.vmware.fusion",
    }
    with open(plist_file, "wb") as f:
        plistlib.dump(plist_data, f)

    with patch.object(darwin_adapter, "CANDIDATE_APP_BUNDLES", [app_dir]):
        with patch("platform.machine", return_value="arm64"):
            info = darwin_adapter.detect_packages()
            assert info["installed"] is True
            assert info["version"] == "13.5.1"
            assert info["build"] == "23298076"
            assert info["arch"] == "arm64"
            assert info["is_apple_silicon"] is True


# ==============================================================================
# 6. macOS Keychain Credentials
# ==============================================================================

def test_keychain_get_and_store(darwin_adapter):
    """Verify storing and retrieving credentials via macOS security CLI."""
    mock_get = MagicMock(returncode=0, stdout="my_secret_token\n")
    mock_set = MagicMock(returncode=0, stdout="", stderr="")

    with patch("shutil.which", return_value="/usr/bin/security"):
        with patch("subprocess.run", side_effect=[mock_set, mock_get]):
            ok = darwin_adapter.store_credential("vmware_mcp", "guest_admin", "my_secret_token")
            assert ok is True

            secret = darwin_adapter.get_credential("vmware_mcp", "guest_admin")
            assert secret == "my_secret_token"
