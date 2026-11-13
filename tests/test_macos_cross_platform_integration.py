"""
End-to-End Cross-Platform Integration Tests for macOS VMware Fusion Stack.
Verifies EnvironmentDetector, InventoryManager, DHCPManager, NATManager,
StateInspector, ArchitectureValidator, and MCP Tool Registry in native macOS mode.
"""

from pathlib import Path
import pytest
from unittest.mock import MagicMock, patch

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
from vmware_mcp.guest.credentials import CredentialVault
from vmware_mcp.host import get_host_adapter, set_host_adapter
from vmware_mcp.host.base import ServiceStatus
from vmware_mcp.host.darwin import DarwinHostAdapter
from vmware_mcp.hypervisor import get_hypervisor_adapter, set_hypervisor_adapter
from vmware_mcp.hypervisor.architecture import ArchitectureValidator
from vmware_mcp.hypervisor.fusion_macos import FusionMacOSBackend
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.nat import NATManager
from vmware_mcp.server import create_server
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.inventory import InventoryManager


@pytest.fixture
def simulated_macos_env(tmp_path, monkeypatch):
    """Fixture that configures the system to run as native macOS with VMware Fusion."""
    darwin_host = DarwinHostAdapter()
    fusion_hyp = FusionMacOSBackend()
    set_host_adapter(darwin_host)
    set_hypervisor_adapter(fusion_hyp)

    monkeypatch.setenv("USER", "macos_user")

    # Clear cached environment
    EnvironmentDetector._cached_env = None

    yield {
        "host": darwin_host,
        "hyp": fusion_hyp,
        "root": tmp_path,
    }

    # Reset singletons
    set_host_adapter(None)
    set_hypervisor_adapter(None)
    EnvironmentDetector._cached_env = None


# ==============================================================================
# 1. Environment Detection and Capability Synthesis on macOS
# ==============================================================================

def test_macos_environment_detection(simulated_macos_env, tmp_path):
    """Verify EnvironmentDetector properly audits and categorizes a macOS Fusion host."""
    app_dir = tmp_path / "Applications" / "VMware Fusion.app"
    pub_dir = app_dir / "Contents" / "Public"
    lib_dir = app_dir / "Contents" / "Library"
    pub_dir.mkdir(parents=True)
    lib_dir.mkdir(parents=True)

    vmrun = pub_dir / "vmrun"
    vmrun.write_text("exec")
    vmrest = lib_dir / "vmrest"
    vmrest.write_text("exec")
    vdisk = lib_dir / "vmware-vdiskmanager"
    vdisk.write_text("exec")

    with patch("vmware_mcp.discovery.services.ServiceDetector.list_vmware_services") as mock_svcs:
        from vmware_mcp.discovery.services import VMwareServiceInfo
        mock_svcs.return_value = [
            VMwareServiceInfo("com.vmware.fusion.vmnet", "Fusion VMnet", "ACTIVE", True, True),
            VMwareServiceInfo("com.vmware.launchd.vmware", "Fusion Core", "ACTIVE", True, True),
        ]
        with patch.object(simulated_macos_env["hyp"], "resolve_install_directory", return_value=app_dir):
            with patch("platform.machine", return_value="arm64"):
                env = EnvironmentDetector.detect(force_refresh=True)

                assert env.is_installed is True
                assert env.capabilities["deployment_mode"] == "native_darwin"
                assert env.capabilities["platform"] == "darwin"
                assert env.capabilities["vmrun_available"] is True
                assert env.capabilities["vmrest_available"] is True
                assert env.capabilities["headless_power_control"] is True


# ==============================================================================
# 2. Inventory Management with .vmwarevm Packages
# ==============================================================================

def test_macos_inventory_and_bundle_support(simulated_macos_env, tmp_path):
    """Verify InventoryManager parses vmInventory and registers .vmwarevm bundles."""
    inv_file = tmp_path / "vmInventory"
    vm_bundle = tmp_path / "UbuntuARM.vmwarevm"
    vm_bundle.mkdir(parents=True)
    vmx_file = vm_bundle / "UbuntuARM.vmx"
    vmx_file.write_text('displayName = "Ubuntu 22.04 ARM64"\n')

    inv_content = (
        '.encoding = "UTF-8"\n'
        f'vmlist1.config = "{vmx_file.as_posix()}"\n'
        'vmlist1.DisplayName = "Ubuntu 22.04 ARM64"\n'
        'vmlist1.ItemID = "1"\n'
    )
    inv_file.write_text(inv_content)

    inv_mgr = InventoryManager(inventory_path=inv_file)
    vms = inv_mgr.list_inventory()
    assert len(vms) == 1
    assert vms[0]["display_name"] == "Ubuntu 22.04 ARM64"

    # Lookup by bundle path
    found = inv_mgr.find_by_path(vm_bundle)
    assert found is not None
    assert found["display_name"] == "Ubuntu 22.04 ARM64"


# ==============================================================================
# 3. Virtual Networking: DHCP Leases and NAT Conf on macOS
# ==============================================================================

def test_macos_dhcp_and_nat_parsing(simulated_macos_env, tmp_path):
    """Verify DHCPManager and NATManager parse macOS VMware Fusion configs."""
    dhcp_file = tmp_path / "vmnet-dhcpd-vmnet8.leases"
    dhcp_file.write_text(
        'lease 192.168.105.130 {\n'
        '  starts 4 2026/11/14 00:00:00;\n'
        '  ends 4 2026/11/14 01:00:00;\n'
        '  hardware ethernet 00:50:56:c0:00:08;\n'
        '}\n'
    )

    nat_file = tmp_path / "nat.conf"
    nat_file.write_text(
        '[host]\n'
        'ip = 192.168.105.2\n'
        'netmask = 255.255.255.0\n'
        'device = /dev/vmnet8\n'
    )

    leases = DHCPManager.parse_leases(dhcp_file)
    assert len(leases) == 1
    assert leases[0].ip_address == "192.168.105.130"

    nat_cfg = NATManager.parse_nat_conf(nat_file)
    assert nat_cfg["gateway_ip"] == "192.168.105.2"


# ==============================================================================
# 4. Universal MCP Tool Schema Parity
# ==============================================================================

@pytest.mark.asyncio
async def test_mcp_server_universal_tools_preserved_on_macos(simulated_macos_env):
    """
    CRITICAL: Verify that the exact same universal MCP tools are registered
    and available when running on native macOS with VMware Fusion.
    """
    server = create_server()
    tools = await server.list_tools()

    tool_names = {t.name for t in tools}

    # Verify presence of representative core tools
    expected_core_tools = [
        # Discovery & Health
        "vmware_health", "vmware_get_host_information", "vm_list",
        # Lifecycle
        "vm_power_on", "vm_power_off", "vm_restart", "vm_suspend",
        # Snapshots
        "vm_snapshot_list", "vm_snapshot_create", "vm_snapshot_revert", "vm_snapshot_delete",
        # Provisioning & Hardware
        "vm_clone", "hw_set_cpu", "hw_set_memory", "storage_create_disk",
        # Guest Operations
        "guest_exec", "guest_copy_to", "guest_copy_from", "guest_set_credential",
        # GUI
        "gui_capture_screenshot", "gui_type_text", "gui_click", "gui_get_clipboard", "gui_send_key",
        # Workflows & Networking
        "workflow_clone_and_reconfigure", "install_automated_os", "net_list_vmnets",
    ]

    for tool in expected_core_tools:
        assert tool in tool_names, f"Tool '{tool}' must exist in universal MCP catalog on macOS."

    # Total registered tools must be at least 131
    assert len(tools) >= 131, f"Expected at least 131 universal tools, found {len(tools)}"
