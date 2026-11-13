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
        Query Windows host network adapters corresponding to VMware VMnet interfaces.
        Returns: { 'vmnet1': {'alias': '...', 'ip': '...', 'mac': '...'}, ... }
        """
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-NetAdapter | Where-Object { $_.Name -like '*VMnet*' -or $_.InterfaceDescription -like '*VMware*' } | "
            "Select-Object Name, InterfaceAlias, MacAddress, Status | ConvertTo-Json -Compress",
        ]
        res = await process_runner.run(cmd, timeout=8.0)
        adapters: Dict[str, Dict[str, str]] = {}

        if res.exit_code == 0 and res.stdout.strip():
            import json
            try:
                data = json.loads(res.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    name = item.get("Name") or item.get("InterfaceAlias") or ""
                    m = re.search(r"vmnet(\d+)", name, re.IGNORECASE)
                    if m:
                        key = f"vmnet{m.group(1)}".lower()
                        adapters[key] = {
                            "alias": name,
                            "mac": item.get("MacAddress", "").replace("-", ":").lower(),
                            "status": item.get("Status", "Unknown"),
                        }
            except Exception as e:
                logger.debug(f"Failed to parse Get-NetAdapter JSON: {e}")

        # Correlate IP addresses
        ip_cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -like '*VMnet*' } | "
            "Select-Object InterfaceAlias, IPAddress | ConvertTo-Json -Compress",
        ]
        res_ip = await process_runner.run(ip_cmd, timeout=8.0)
        if res_ip.exit_code == 0 and res_ip.stdout.strip():
            import json
            try:
                data = json.loads(res_ip.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    alias = item.get("InterfaceAlias", "")
                    ip = item.get("IPAddress", "")
                    m = re.search(r"vmnet(\d+)", alias, re.IGNORECASE)
                    if m:
                        key = f"vmnet{m.group(1)}".lower()
                        if key in adapters:
                            adapters[key]["ip"] = ip
                        else:
                            adapters[key] = {"alias": alias, "ip": ip, "mac": "", "status": "Up"}
            except Exception as e:
                logger.debug(f"Failed to parse Get-NetIPAddress JSON: {e}")

        return adapters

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
