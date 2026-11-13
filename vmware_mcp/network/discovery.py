"""
VMnet Virtual Network Topology Discovery for VMware Workstation.
"""

from pathlib import Path
import re
from typing import Dict, List, Optional

from vmware_mcp.logging import logger
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.models import VMnetInfo, VMnetType
from vmware_mcp.network.nat import NATManager
from vmware_mcp.process import process_runner


class VMnetDiscovery:
    """Discovers and correlates all VMware virtual networks (VMnet0 to VMnet19)."""

    @classmethod
    async def get_host_vmnet_adapters(cls) -> Dict[str, Dict[str, str]]:
        """
        Query host network adapters corresponding to VMware VMnet interfaces.
        Delegates to the active HostOSAdapter (PowerShell on Windows, iproute2 on Linux).
        Returns: { 'vmnet1': {'alias': '...', 'ip': '...', 'mac': '...'}, ... }
        """
        from vmware_mcp.host import get_host_adapter
        host = get_host_adapter()
        return await host.get_host_network_adapters()

    @classmethod
    async def discover_all_vmnets(
        cls,
        dhcp_conf: Optional[Path] = None,
        nat_conf: Optional[Path] = None,
    ) -> List[VMnetInfo]:
        """
        Enumerate all virtual networks, aggregating DHCP configurations, NAT gateways, and host adapters.
        """
        dhcp_data = DHCPManager.parse_dhcp_conf(dhcp_conf)
        nat_data = NATManager.parse_nat_conf(nat_conf)
        host_adapters = await cls.get_host_vmnet_adapters()

        # Known standard VMnets:
        # VMnet0 = Bridged
        # VMnet1 = Host-only default
        # VMnet8 = NAT default
        found_names = set(dhcp_data.keys()) | set(host_adapters.keys()) | {"vmnet0", "vmnet1", "vmnet8"}
        vmnets: List[VMnetInfo] = []

        for name in sorted(found_names, key=lambda x: int(re.search(r"\d+", x).group(0)) if re.search(r"\d+", x) else 999):
            # Determine network type
            if name == "vmnet0":
                net_type = VMnetType.BRIDGED
            elif name == "vmnet8" or (nat_data.get("device") and nat_data["device"].lower() == name):
                net_type = VMnetType.NAT
            elif name == "vmnet1":
                net_type = VMnetType.HOST_ONLY
            elif "vmnet" in name:
                # Custom network
                net_type = VMnetType.CUSTOM
            else:
                net_type = VMnetType.CUSTOM

            dhcp_seg = dhcp_data.get(name, {})
            adapter = host_adapters.get(name, {})

            nat_gw = nat_data.get("gateway_ip") if net_type == VMnetType.NAT else None

            vmnets.append(
                VMnetInfo(
                    name=name,
                    network_type=net_type,
                    subnet=dhcp_seg.get("subnet"),
                    netmask=dhcp_seg.get("netmask"),
                    dhcp_enabled=bool(dhcp_seg),
                    dhcp_range_start=dhcp_seg.get("range_start"),
                    dhcp_range_end=dhcp_seg.get("range_end"),
                    nat_gateway=nat_gw,
                    host_adapter_name=adapter.get("alias"),
                    host_adapter_ip=adapter.get("ip"),
                    mac_address=adapter.get("mac"),
                )
            )

        return vmnets
