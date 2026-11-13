"""
Virtual Machine Network and Internet Connectivity Root-Cause Diagnostic Engine.
"""

from pathlib import Path
from typing import List, Optional

from vmware_mcp.diagnostics.models import VMNetworkDiagnosticReport
from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.logging import logger
from vmware_mcp.network.connectivity import ConnectivityTester
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.vmx.parser import VMXParser


class VMNetworkDiagnostics:
    """Diagnoses why a virtual machine cannot access the local network or internet."""

    @classmethod
    async def diagnose(cls, vmx_path: Path) -> VMNetworkDiagnosticReport:
        """Run deep network diagnosis for target virtual machine."""
        norm_vmx = vmx_path.resolve()
        entries = VMXParser.parse_file(norm_vmx)
        vm_name = entries.get("displayName", norm_vmx.stem)

        issues: List[str] = []
        recs: List[str] = []

        # 1. Check VMX adapter configuration
        is_present = entries.get("ethernet0.present", "TRUE").upper() == "TRUE"
        conn_type = entries.get("ethernet0.connectionType", "nat").lower()
        start_connected = entries.get("ethernet0.startConnected", "TRUE").upper() == "TRUE"

        gen_mac = entries.get("ethernet0.generatedAddress")
        static_mac = entries.get("ethernet0.address")
        mac = (gen_mac or static_mac or "").lower()

        if not is_present:
            issues.append("Virtual network adapter 'ethernet0' is disabled in VMX (ethernet0.present = FALSE).")
            recs.append("Enable network adapter via 'hw_set_network_adapter(adapter_index=0, present=True)'.")

        if not start_connected:
            issues.append("Virtual network adapter is configured NOT to connect on boot (ethernet0.startConnected = FALSE).")
            recs.append("Configure adapter to start connected via 'hw_set_network_adapter(adapter_index=0, start_connected=True)'.")

        # 2. Check host services
        dhcp_svc = ServiceDetector.query_service("VMnetDHCP", "VMware DHCP Service", True)
        nat_svc = ServiceDetector.query_service("VMware NAT Service", "VMware NAT Service", True)

        if conn_type in ("nat", "hostonly") and not dhcp_svc.is_running:
            issues.append(f"Network type is '{conn_type}', but Windows host service 'VMnetDHCP' is STOPPED.")
            recs.append("Start VMware DHCP Service via 'net start VMnetDHCP'.")

        if conn_type == "nat" and not nat_svc.is_running:
            issues.append("Network type is 'nat', but Windows host service 'VMware NAT Service' is STOPPED.")
            recs.append("Start VMware NAT Service via 'net start \"VMware NAT Service\"'.")

        # 3. Check DHCP lease
        assigned_ip: Optional[str] = None
        if mac:
            lease = DHCPManager.find_lease_by_mac(mac)
            if lease:
                assigned_ip = lease.ip_address

        if not assigned_ip and conn_type in ("nat", "hostonly"):
            issues.append(f"No active DHCP lease found for VM MAC {mac}. Guest may have failed to request DHCP or has static misconfiguration.")
            recs.append("Restart VM network service inside guest (e.g. 'systemctl restart systemd-networkd' or 'dhclient').")

        # 4. Reachability probe
        if assigned_ip:
            reach_res = await ConnectivityTester.test_connectivity(assigned_ip, ports_to_probe=[22, 5985], timeout_sec=2.0)
            if not reach_res.is_reachable:
                issues.append(f"Assigned IP {assigned_ip} is not responding to ICMP ping or SSH/WinRM from host.")
                recs.append("Verify in-guest firewall is not blocking incoming host traffic.")

        is_healthy = len(issues) == 0

        return VMNetworkDiagnosticReport(
            vm_name=vm_name,
            vmx_path=str(norm_vmx),
            adapter_configured=is_present,
            connection_type=conn_type,
            start_connected=start_connected,
            mac_address=mac or None,
            assigned_ip=assigned_ip,
            dhcp_service_running=dhcp_svc.is_running,
            nat_service_running=nat_svc.is_running,
            is_healthy=is_healthy,
            issues=issues,
            recommendations=recs,
        )
