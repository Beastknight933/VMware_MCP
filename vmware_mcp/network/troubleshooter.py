"""
Virtual Networking Troubleshooting and Diagnostic Engine.
"""

from typing import Dict, List

from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.logging import logger
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.discovery import VMnetDiscovery
from vmware_mcp.network.models import NetworkTroubleshootingResult
from vmware_mcp.network.nat import NATManager


class NetworkTroubleshooter:
    """Diagnoses virtual networking health, service states, and configuration bottlenecks."""

    @classmethod
    async def troubleshoot(cls) -> NetworkTroubleshootingResult:
        """Run deep diagnostics on VMware virtual networks and return structured report."""
        issues: List[str] = []
        recommendations: List[str] = []

        # 1. Inspect Windows Services
        dhcp_svc = ServiceDetector.query_service("VMnetDHCP", "VMware DHCP Service", True)
        nat_svc = ServiceDetector.query_service("VMware NAT Service", "VMware NAT Service", True)

        services = {
            "VMnetDHCP": dhcp_svc.status.lower(),
            "VMware NAT Service": nat_svc.status.lower(),
        }

        if not dhcp_svc.is_running:
            issues.append("VMnetDHCP service is NOT running. Virtual machines will not receive dynamic IP addresses.")
            recommendations.append("Start the VMware DHCP Service via 'net start VMnetDHCP' or through the Windows Services console.")

        if not nat_svc.is_running:
            issues.append("VMware NAT Service is NOT running. VMs on VMnet8 (NAT) will lack outbound internet and inbound port forwarding.")
            recommendations.append("Start the VMware NAT Service via 'net start \"VMware NAT Service\"'.")

        # 2. Discover VMnets
        vmnets = await VMnetDiscovery.discover_all_vmnets()
        vmnet_names = [v.name for v in vmnets]

        # Check VMnet8
        v8 = next((v for v in vmnets if v.name == "vmnet8"), None)
        if not v8:
            issues.append("VMnet8 (default NAT segment) is missing from host configuration.")
            recommendations.append("Recreate VMnet8 using VMware Virtual Network Editor (vmnetcfg.exe).")
        elif not v8.host_adapter_ip:
            issues.append("Host virtual adapter for VMnet8 has no assigned IPv4 address.")
            recommendations.append("Verify Windows adapter settings for 'VMware Network Adapter VMnet8'.")

        # 3. Leases and Port Forwarding
        leases = DHCPManager.get_active_leases()
        pf_rules = NATManager.list_port_forward_rules()

        healthy = len(issues) == 0

        return NetworkTroubleshootingResult(
            healthy=healthy,
            services=services,
            detected_vmnets=vmnet_names,
            active_leases_count=len(leases),
            port_forwarding_rules_count=len(pf_rules),
            issues=issues,
            recommendations=recommendations,
        )
