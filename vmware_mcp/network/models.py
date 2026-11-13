"""
Pydantic Data Models for VMware Virtual Networking Management.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class VMnetType(str, Enum):
    BRIDGED = "bridged"
    HOST_ONLY = "host_only"
    NAT = "nat"
    CUSTOM = "custom"


class VMnetInfo(BaseModel):
    """Information regarding a VMware Virtual Ethernet Network (VMnet)."""

    name: str = Field(description="VMnet identifier, e.g. 'vmnet0', 'vmnet1', 'vmnet8'")
    network_type: VMnetType = Field(description="Network topology type: bridged, host_only, nat, or custom")
    subnet: Optional[str] = Field(default=None, description="IPv4 subnet address, e.g. '192.168.174.0'")
    netmask: Optional[str] = Field(default=None, description="Subnet mask, e.g. '255.255.255.0'")
    dhcp_enabled: bool = Field(default=False, description="Whether VMware DHCP service serves this segment")
    dhcp_range_start: Optional[str] = Field(default=None, description="DHCP pool start address")
    dhcp_range_end: Optional[str] = Field(default=None, description="DHCP pool end address")
    nat_gateway: Optional[str] = Field(default=None, description="NAT gateway IP address if NAT is enabled")
    host_adapter_name: Optional[str] = Field(default=None, description="Windows host virtual network adapter alias")
    host_adapter_ip: Optional[str] = Field(default=None, description="Windows host IP on this VMnet adapter")
    mac_address: Optional[str] = Field(default=None, description="Host virtual adapter MAC address")


class DHCPLeaseInfo(BaseModel):
    """A DHCP lease allocated by the VMware DHCP service (VMnetDHCP)."""

    ip_address: str = Field(description="Leased IPv4 address")
    mac_address: str = Field(description="Client hardware MAC address (lowercase colon-delimited)")
    client_hostname: Optional[str] = Field(default=None, description="Client hostname if provided by DHCP client")
    starts: Optional[str] = Field(default=None, description="Lease start timestamp (UTC)")
    ends: Optional[str] = Field(default=None, description="Lease expiration timestamp (UTC)")
    is_active: bool = Field(default=True, description="Whether this lease is currently unexpired")


class PortForwardRule(BaseModel):
    """A TCP or UDP port forwarding rule in VMware NAT engine (vmnetnat.conf)."""

    protocol: str = Field(description="Network protocol: 'tcp' or 'udp'")
    host_port: int = Field(description="Inbound port on the Windows host")
    guest_ip: str = Field(description="Target guest VM IP address")
    guest_port: int = Field(description="Target destination port inside the guest VM")
    description: Optional[str] = Field(default=None, description="Optional rule description or service label")


class ConnectivityTestResult(BaseModel):
    """Result of host-to-guest or network connectivity testing."""

    target: str = Field(description="Target IP address or hostname")
    is_reachable: bool = Field(description="Whether the host could reach the target")
    ping_success: bool = Field(description="Whether ICMP echo request succeeded")
    latency_ms: Optional[float] = Field(default=None, description="Round-trip latency in milliseconds")
    open_ports: Dict[int, bool] = Field(default_factory=dict, description="Tested TCP ports and their connection status")
    diagnostics: List[str] = Field(default_factory=list, description="Diagnostic notes or errors observed")


class NetworkTroubleshootingResult(BaseModel):
    """Comprehensive diagnostic report on virtual networking health."""

    healthy: bool = Field(description="True if all critical networking components are functional")
    services: Dict[str, str] = Field(description="State of VMware networking services (e.g. VMnetDHCP, NAT)")
    detected_vmnets: List[str] = Field(description="Active VMnet segments discovered")
    active_leases_count: int = Field(description="Number of currently active DHCP leases")
    port_forwarding_rules_count: int = Field(description="Number of configured NAT port forwarding rules")
    issues: List[str] = Field(default_factory=list, description="List of identified issues or misconfigurations")
    recommendations: List[str] = Field(default_factory=list, description="Remediation steps for detected issues")
