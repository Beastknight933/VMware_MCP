"""
Unit and Integration Tests for VMware Virtual Networking Management (Phase 6).
"""

from pathlib import Path
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.network.connectivity import ConnectivityTester
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.discovery import VMnetDiscovery
from vmware_mcp.network.models import VMnetType
from vmware_mcp.network.nat import NATManager
from vmware_mcp.network.troubleshooter import NetworkTroubleshooter


SAMPLE_DHCP_CONF = """\
# VMware Virtual Network DHCP Configuration
allow unknown-clients;
default-lease-time 1800;

# Virtual ethernet segment 1
subnet 192.168.20.0 netmask 255.255.255.0 {
range 192.168.20.128 192.168.20.254;
option broadcast-address 192.168.20.255;
option domain-name-servers 192.168.20.1;
}

# Virtual ethernet segment 8
subnet 192.168.174.0 netmask 255.255.255.0 {
range 192.168.174.128 192.168.174.254;
option broadcast-address 192.168.174.255;
option domain-name-servers 192.168.174.2;
}
"""

SAMPLE_LEASES = """\
lease 192.168.174.130 {
	starts 5 2026/11/13 14:00:00;
	ends 5 2099/11/13 15:00:00;
	hardware ethernet 00:0c:29:21:2f:1d;
	client-hostname "test-ubuntu-vm";
}
lease 192.168.20.135 {
	starts 5 2020/01/01 10:00:00;
	ends 5 2020/01/01 11:00:00;
	hardware ethernet 00:0c:29:aa:bb:cc;
	client-hostname "expired-vm";
}
"""

SAMPLE_NAT_CONF = """\
# Windows NAT configuration file
[host]
ip = 192.168.174.2/24
hostMAC = 00:50:56:C0:00:08
device = vmnet8
activeFTP = 1

[incomingtcp]
# SSH forward
8822 = 192.168.174.130:22 # Forward to Ubuntu SSH

[incomingudp]
8053 = 192.168.174.130:53
"""


@pytest.fixture
def mock_net_env(tmp_path: Path):
    dhcp_file = tmp_path / "vmnetdhcp.conf"
    leases_file = tmp_path / "vmnetdhcp.leases"
    nat_file = tmp_path / "vmnetnat.conf"

    dhcp_file.write_text(SAMPLE_DHCP_CONF, encoding="utf-8")
    leases_file.write_text(SAMPLE_LEASES, encoding="utf-8")
    nat_file.write_text(SAMPLE_NAT_CONF, encoding="utf-8")

    return {"dhcp": dhcp_file, "leases": leases_file, "nat": nat_file}


def test_dhcp_manager_parsing(mock_net_env):
    """Test DHCP configuration and active lease parsing."""
    dhcp_conf = DHCPManager.parse_dhcp_conf(mock_net_env["dhcp"])
    assert "vmnet1" in dhcp_conf
    assert dhcp_conf["vmnet1"]["subnet"] == "192.168.20.0"
    assert dhcp_conf["vmnet1"]["range_start"] == "192.168.20.128"

    assert "vmnet8" in dhcp_conf
    assert dhcp_conf["vmnet8"]["subnet"] == "192.168.174.0"

    # Leases
    all_leases = DHCPManager.parse_leases(mock_net_env["leases"])
    assert len(all_leases) == 2

    active = DHCPManager.get_active_leases(mock_net_env["leases"])
    assert len(active) == 1
    assert active[0].ip_address == "192.168.174.130"
    assert active[0].client_hostname == "test-ubuntu-vm"

    # Find by MAC
    found = DHCPManager.find_lease_by_mac("00-0C-29-21-2F-1D", mock_net_env["leases"])
    assert found is not None
    assert found.ip_address == "192.168.174.130"


def test_nat_manager_port_forwarding(mock_net_env):
    """Test NAT configuration and port forwarding rule manipulation."""
    nat_info = NATManager.parse_nat_conf(mock_net_env["nat"])
    assert nat_info["gateway_ip"] == "192.168.174.2/24"
    assert nat_info["device"] == "vmnet8"

    rules = NATManager.list_port_forward_rules(mock_net_env["nat"])
    assert len(rules) == 2

    tcp_rule = next(r for r in rules if r.protocol == "tcp")
    assert tcp_rule.host_port == 8822
    assert tcp_rule.guest_ip == "192.168.174.130"
    assert tcp_rule.guest_port == 22

    # Duplicate port conflict
    with pytest.raises(VMwareMCPError) as exc_info:
        NATManager.add_port_forward_rule(
            protocol="tcp",
            host_port=8822,
            guest_ip="192.168.174.140",
            guest_port=22,
            conf_file=mock_net_env["nat"],
        )
    assert exc_info.value.code == "ERR_PORT_CONFLICT"

    # Add new rule
    add_res = NATManager.add_port_forward_rule(
        protocol="tcp",
        host_port=8080,
        guest_ip="192.168.174.130",
        guest_port=80,
        description="Web Server",
        conf_file=mock_net_env["nat"],
    )
    assert add_res["applied"] is True

    rules_after = NATManager.list_port_forward_rules(mock_net_env["nat"])
    assert len(rules_after) == 3

    # Remove rule
    rem_res = NATManager.remove_port_forward_rule(
        protocol="tcp",
        host_port=8080,
        conf_file=mock_net_env["nat"],
    )
    assert rem_res["removed"] is True

    rules_final = NATManager.list_port_forward_rules(mock_net_env["nat"])
    assert len(rules_final) == 2


@pytest.mark.asyncio
async def test_vmnet_discovery(mock_net_env):
    """Test aggregating virtual network segments from DHCP, NAT, and host adapters."""
    vmnets = await VMnetDiscovery.discover_all_vmnets(
        dhcp_conf=mock_net_env["dhcp"],
        nat_conf=mock_net_env["nat"],
    )
    names = {v.name: v for v in vmnets}
    assert "vmnet0" in names
    assert names["vmnet0"].network_type == VMnetType.BRIDGED

    assert "vmnet1" in names
    assert names["vmnet1"].network_type == VMnetType.HOST_ONLY
    assert names["vmnet1"].subnet == "192.168.20.0"

    assert "vmnet8" in names
    assert names["vmnet8"].network_type == VMnetType.NAT
    assert names["vmnet8"].subnet == "192.168.174.0"
    assert names["vmnet8"].nat_gateway == "192.168.174.2/24"


@pytest.mark.asyncio
async def test_connectivity_tester_local():
    """Test TCP probing on localhost loopback."""
    res = await ConnectivityTester.test_connectivity("127.0.0.1", ports_to_probe=[9999], timeout_sec=1.0)
    assert res.target == "127.0.0.1"
    assert 9999 in res.open_ports
    assert res.open_ports[9999] is False  # port 9999 should not be open


@pytest.mark.asyncio
async def test_network_troubleshooter():
    """Test running network diagnostics on host environment."""
    report = await NetworkTroubleshooter.troubleshoot()
    assert isinstance(report.healthy, bool)
    assert "VMnetDHCP" in report.services
    assert "VMware NAT Service" in report.services
    assert isinstance(report.detected_vmnets, list)
