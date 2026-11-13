"""
Unit and Integration Tests for Virtual Network Adapters (vNICs) and Network Modes.
"""

from pathlib import Path
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.hw.models import NetworkType
from vmware_mcp.hw.network import NetworkAdapterManager
from vmware_mcp.server import create_server


SAMPLE_NET_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "TestNetworkVM"
guestOS = "ubuntu-64"
ethernet0.present = "TRUE"
ethernet0.connectionType = "nat"
ethernet0.virtualDev = "vmxnet3"
ethernet0.addressType = "generated"
ethernet0.generatedAddress = "00:0c:29:ab:cd:ef"
ethernet0.startConnected = "TRUE"
"""


@pytest.fixture
def network_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "network_vm.vmx"
    vmx.write_text(SAMPLE_NET_VMX, encoding="utf-8")
    return vmx


@pytest.mark.asyncio
async def test_network_adapters_inspect_and_add(network_vmx: Path):
    """Test inspecting existing adapters and adding a second adapter."""
    adapters = NetworkAdapterManager.list_adapters(network_vmx)
    assert len(adapters) == 1
    assert adapters[0].index == 0
    assert adapters[0].connection_type == NetworkType.NAT
    assert adapters[0].virtual_dev == "vmxnet3"
    assert adapters[0].mac_address == "00:0c:29:ab:cd:ef"

    # Add secondary bridged adapter
    applied = await NetworkAdapterManager.set_adapter(
        network_vmx,
        index=1,
        connection_type="bridged",
        virtual_dev="e1000e",
        mac_address_type="generated",
        start_connected=True,
        present=True,
        dry_run=False,
    )
    assert applied.applied is True

    updated = NetworkAdapterManager.list_adapters(network_vmx)
    assert len(updated) == 2
    assert updated[1].index == 1
    assert updated[1].connection_type == NetworkType.BRIDGED
    assert updated[1].virtual_dev == "e1000e"


@pytest.mark.asyncio
async def test_network_static_mac_validation(network_vmx: Path):
    """Test valid and invalid static MAC addresses."""
    # Valid static MAC
    applied = await NetworkAdapterManager.set_adapter(
        network_vmx,
        index=0,
        mac_address_type="static",
        mac_address="00:50:56:12:34:56",
        dry_run=False,
    )
    assert applied.applied is True

    # Invalid static MAC format should raise error
    with pytest.raises(VMwareMCPError) as exc:
        await NetworkAdapterManager.set_adapter(
            network_vmx,
            index=0,
            mac_address_type="static",
            mac_address="invalid-mac-address",
            dry_run=False,
        )
    assert "Invalid MAC address format" in str(exc.value)


@pytest.mark.asyncio
async def test_remove_network_adapter(network_vmx: Path):
    """Test disabling and removing a network adapter."""
    res = await NetworkAdapterManager.remove_adapter(network_vmx, index=0, dry_run=False)
    assert res.applied is True

    adapters = NetworkAdapterManager.list_adapters(network_vmx)
    assert len(adapters) == 0 or adapters[0].present is False


@pytest.mark.asyncio
async def test_network_tools_registration():
    """Verify network tools are registered on central MCP server."""
    server = create_server()
    registered_tools = await server.list_tools()
    tool_names = {t.name for t in registered_tools}

    expected_tools = [
        "hw_list_network_adapters",
        "hw_set_network_adapter",
        "hw_remove_network_adapter",
    ]
    for exp in expected_tools:
        assert exp in tool_names, f"Expected tool {exp} to be registered"
