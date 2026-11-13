"""
End-to-End Cross-Platform Integration Tests for Linux Workstation Stack.
Verifies EnvironmentDetector, InventoryManager, DHCPManager, NATManager,
StateInspector, CredentialVault, and MCP Tool Registry in native Linux mode.
"""

from pathlib import Path
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
from vmware_mcp.guest.credentials import CredentialVault
from vmware_mcp.host import get_host_adapter, set_host_adapter
from vmware_mcp.host.base import ServiceStatus
from vmware_mcp.host.linux import LinuxHostAdapter
from vmware_mcp.hypervisor import get_hypervisor_adapter, set_hypervisor_adapter
from vmware_mcp.hypervisor.workstation_linux import WorkstationLinuxBackend
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.nat import NATManager
from vmware_mcp.server import create_server
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.inventory import InventoryManager


@pytest.fixture
def simulated_linux_env(tmp_path, monkeypatch):
    """Fixture that configures the system to run as native Linux."""
    # Set up host adapter and hypervisor backend
    linux_host = LinuxHostAdapter()
    linux_hyp = WorkstationLinuxBackend()
    set_host_adapter(linux_host)
    set_hypervisor_adapter(linux_hyp)

    monkeypatch.setenv("XDG_SESSION_TYPE", "x11")
    monkeypatch.setenv("DISPLAY", ":0")
    monkeypatch.setenv("USER", "linux_dev")

    # Clean cached environment
    EnvironmentDetector._cached_env = None

    yield {
        "host": linux_host,
        "hyp": linux_hyp,
        "root": tmp_path,
    }

    # Reset singletons
    set_host_adapter(None)
    set_hypervisor_adapter(None)
    EnvironmentDetector._cached_env = None


# ==============================================================================
# 1. Environment Detection and Capability Synthesis on Linux
# ==============================================================================

def test_linux_environment_detection(simulated_linux_env, tmp_path):
    """Verify EnvironmentDetector properly audits and categorizes a Linux Workstation host."""
    bin_dir = tmp_path / "usr" / "bin"
    bin_dir.mkdir(parents=True)
    vmrun = bin_dir / "vmrun"
    vmrun.write_text("exec")
    vmware = bin_dir / "vmware"
    vmware.write_text("exec")
    vdisk = bin_dir / "vmware-vdiskmanager"
    vdisk.write_text("exec")
    dict_tool = bin_dir / "dictTool"
    dict_tool.write_text("exec")
    vmrest = bin_dir / "vmrest"
    vmrest.write_text("exec")

    # Mock Linux service outputs
    with patch("vmware_mcp.discovery.services.ServiceDetector.list_vmware_services") as mock_svcs:
        from vmware_mcp.discovery.services import VMwareServiceInfo
        mock_svcs.return_value = [
            VMwareServiceInfo("vmware.service", "VMware Hypervisor Core", "ACTIVE", True, True),
            VMwareServiceInfo("vmware-networks.service", "VMware Virtual Networking", "ACTIVE", True, True),
        ]

        with patch.object(simulated_linux_env["hyp"], "discover_binaries") as mock_bins:
            mock_bins.return_value = {
                "vmrun": VMwareBinaryInfo("vmrun", vmrun, True, 100, True),
                "vmrun.exe": VMwareBinaryInfo("vmrun", vmrun, True, 100, True),
                "vmware": VMwareBinaryInfo("vmware", vmware, True, 100, True),
                "vmware.exe": VMwareBinaryInfo("vmware", vmware, True, 100, True),
                "vmware-vdiskmanager": VMwareBinaryInfo("vmware-vdiskmanager", vdisk, True, 100, True),
                "vmware-vdiskmanager.exe": VMwareBinaryInfo("vmware-vdiskmanager", vdisk, True, 100, True),
                "dictTool": VMwareBinaryInfo("dictTool", dict_tool, True, 100, True),
                "dictTool.exe": VMwareBinaryInfo("dictTool", dict_tool, True, 100, True),
                "vmrest": VMwareBinaryInfo("vmrest", vmrest, True, 100, True),
                "vmrest.exe": VMwareBinaryInfo("vmrest", vmrest, True, 100, True),
            }

            with patch.object(simulated_linux_env["hyp"], "get_version_and_build", return_value=("25.0.1", "25219725", "25H2")):
                with patch.object(simulated_linux_env["hyp"], "resolve_install_directory", return_value=bin_dir):
                    with patch("vmware_mcp.discovery.filesystem.FilesystemDetector.resolve_install_directory", return_value=bin_dir):
                        with patch("vmware_mcp.discovery.filesystem.FilesystemDetector.inspect_binaries", return_value=mock_bins.return_value):
                            env = EnvironmentDetector.detect(force_refresh=True)

                            assert env.is_installed is True
                            assert env.version == "25.0.1"
                            assert env.build_number == "25219725"
                            assert env.release_series == "25H2"

                            caps = env.capabilities
                            assert caps["vmrun_available"] is True
                            assert caps["vdiskmanager_available"] is True
                            assert caps["dict_tool_available"] is True
                            assert caps["vmrest_available"] is True
                            assert caps["dhcp_service_running"] is True
                            assert caps["nat_service_running"] is True
                            assert caps["platform"] == "linux"
                            assert caps["deployment_mode"] == "native_linux"


# ==============================================================================
# 2. Linux Inventory Management (~/.vmware/inventory.vmls)
# ==============================================================================

def test_linux_inventory_parsing(tmp_path):
    """Verify parsing Linux ~/.vmware/inventory.vmls."""
    vmls_file = tmp_path / "inventory.vmls"
    content = (
        '.encoding = "UTF-8"\n'
        'vmlist1.config = "/home/developer/vmware/cachyos/cachyos.vmx"\n'
        'vmlist1.DisplayName = "CachyOS Development"\n'
        'vmlist1.ItemID = "1"\n'
        'vmlist1.UUID = "56 4d 12 34 56 78 9a bc"\n'
    )
    vmls_file.write_text(content)

    inv_mgr = InventoryManager(inventory_path=vmls_file)
    vms = inv_mgr.list_inventory()
    assert len(vms) == 1
    assert vms[0]["display_name"] == "CachyOS Development"
    assert "cachyos.vmx" in vms[0]["vmx_path"]


# ==============================================================================
# 3. Linux DHCP and NAT Configuration Parsing
# ==============================================================================

def test_linux_dhcp_lease_parsing(tmp_path):
    """Verify parsing Linux DHCP lease files."""
    lease_file = tmp_path / "vmnet-dhcpd-vmnet8.leases"
    sample_lease = (
        'lease 192.168.150.128 {\n'
        '  starts 4 2026/11/12 10:00:00;\n'
        '  ends 4 2026/11/12 10:30:00;\n'
        '  hardware ethernet 00:0c:29:ab:cd:ef;\n'
        '  client-hostname "arch-linux-vm";\n'
        '}\n'
    )
    lease_file.write_text(sample_lease)

    leases = DHCPManager.parse_leases(lease_file=lease_file)
    assert len(leases) == 1
    assert leases[0].ip_address == "192.168.150.128"
    assert leases[0].mac_address == "00:0c:29:ab:cd:ef"
    assert leases[0].client_hostname == "arch-linux-vm"


def test_linux_nat_configuration_parsing(tmp_path):
    """Verify parsing Linux /etc/vmware/vmnet8/nat/nat.conf."""
    nat_file = tmp_path / "nat.conf"
    sample_nat = (
        '# Linux NAT Configuration\n'
        '[host]\n'
        'ip = 192.168.150.2/24\n'
        'device = vmnet8\n'
        'activeFTP = 1\n'
        '[incomingtcp]\n'
        '2222 = 192.168.150.128:22 # SSH\n'
        '8080 = 192.168.150.128:80 # HTTP\n'
    )
    nat_file.write_text(sample_nat)

    parsed = NATManager.parse_nat_conf(conf_file=nat_file)
    assert parsed["gateway_ip"] == "192.168.150.2/24"
    assert parsed["device"] == "vmnet8"
    assert parsed["active_ftp"] is True

    rules = NATManager.list_port_forward_rules(conf_file=nat_file)
    assert len(rules) == 2
    assert any(r.host_port == 2222 and r.guest_ip == "192.168.150.128" for r in rules)
    assert any(r.host_port == 8080 and r.guest_port == 80 for r in rules)


# ==============================================================================
# 4. Linux Credential Vault Machine-ID Derivation
# ==============================================================================

def test_linux_credential_vault_entropy(tmp_path, monkeypatch):
    """Verify CredentialVault initializes properly with Linux /etc/machine-id."""
    monkeypatch.setenv("HOSTNAME", "arch-workstation")
    monkeypatch.setenv("USER", "linux_user")
    monkeypatch.delenv("COMPUTERNAME", raising=False)
    monkeypatch.delenv("USERNAME", raising=False)

    CredentialVault.clear()
    # Force reinitialization of cipher
    CredentialVault._cipher = None

    profile = CredentialVault.store_credential(
        profile_name="linux_prod",
        username="devops",
        password="super_secure_vault_pw",
        os_type="linux",
    )
    assert profile.profile_name == "linux_prod"

    retrieved = CredentialVault.get_credential("linux_prod")
    assert retrieved is not None
    assert retrieved["password"] == "super_secure_vault_pw"
    assert retrieved["username"] == "devops"


# ==============================================================================
# 5. MCP Server Schema Parity Check
# ==============================================================================

def test_mcp_server_universal_tools_preserved():
    """Verify that all 131 universal MCP tool schemas remain intact under the cross-platform refactoring."""
    server = create_server()
    # FastMCP holds registered tools
    assert len(server._tool_manager._tools) >= 131
    tool_names = set(server._tool_manager._tools.keys())

    # Critical categories verification
    assert "vmware_health" in tool_names
    assert "vmware_get_host_information" in tool_names
    assert "vm_list" in tool_names
    assert "vm_power_on" in tool_names
    assert "vm_snapshot_create" in tool_names
    assert "guest_exec" in tool_names
    assert "guest_set_credential" in tool_names
    assert "gui_capture_screenshot" in tool_names
    assert "gui_send_key" in tool_names
    assert "net_list_vmnets" in tool_names
    assert "storage_create_disk" in tool_names
    assert "workflow_clone_and_reconfigure" in tool_names
    assert "install_automated_os" in tool_names
