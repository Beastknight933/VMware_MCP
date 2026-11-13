"""
Pydantic Data Models for VMware Deep Diagnostics and System Auditing.
"""

from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class LogFinding(BaseModel):
    """An identified warning, error, or diagnostic event in a VMware log file."""

    timestamp: Optional[str] = Field(default=None, description="Event timestamp")
    level: str = Field(description="Severity level: 'PANIC', 'ERROR', or 'WARNING'")
    source: str = Field(description="Component or thread that produced the message")
    message: str = Field(description="Raw log event message")
    category: str = Field(description="Failure domain: 'HYPERVISOR', 'STORAGE', 'NETWORK', 'GRAPHICS', or 'SYSTEM'")
    recommendation: Optional[str] = Field(default=None, description="Actionable fix or troubleshooting step")


class LogAnalysisReport(BaseModel):
    """Analysis summary of virtual machine execution logs (vmware.log)."""

    log_path: str = Field(description="Path to analyzed log file")
    total_lines: int = Field(description="Total lines parsed")
    error_count: int = Field(description="Total errors or panics found")
    warning_count: int = Field(description="Total warnings found")
    whp_detected: bool = Field(default=False, description="Whether Windows Hypervisor Platform (WHP) was utilized")
    findings: List[LogFinding] = Field(default_factory=list, description="Categorized significant log events")
    recommendations: List[str] = Field(default_factory=list, description="Consolidated troubleshooting suggestions")


class VMFolderInspectionReport(BaseModel):
    """Deep structural inspection of a virtual machine directory on disk."""

    folder_path: str = Field(description="Path to virtual machine directory")
    vm_name: str = Field(description="Virtual machine name")
    total_size_bytes: int = Field(description="Aggregate disk space used by VM folder")
    total_size_gb: float = Field(description="Disk space used in Gigabytes")
    files: List[Dict[str, Any]] = Field(default_factory=list, description="Detailed catalogue of all files and their roles")
    stale_locks: List[str] = Field(default_factory=list, description="Orphaned .lck files/directories when VM is offline")
    snapshot_count: int = Field(default=0, description="Number of snapshot delta files on disk")
    recommendations: List[str] = Field(default_factory=list, description="Storage hygiene and cleanup recommendations")


class VMNetworkDiagnosticReport(BaseModel):
    """Root-cause diagnostic report on virtual machine network and internet reachability."""

    vm_name: str = Field(description="Virtual machine display name")
    vmx_path: str = Field(description="Path to .vmx configuration")
    adapter_configured: bool = Field(description="Whether a virtual network adapter is enabled in VMX")
    connection_type: str = Field(description="Configured network mode (nat, bridged, hostonly, custom)")
    start_connected: bool = Field(description="Whether adapter connects on boot")
    mac_address: Optional[str] = Field(default=None, description="Assigned hardware MAC address")
    assigned_ip: Optional[str] = Field(default=None, description="Discovered IPv4 address via DHCP lease or Tools")
    dhcp_service_running: bool = Field(description="Whether host VMnetDHCP service is active")
    nat_service_running: bool = Field(description="Whether host VMware NAT Service is active")
    is_healthy: bool = Field(description="Overall network health indicator")
    issues: List[str] = Field(default_factory=list, description="Identified network anomalies or failures")
    recommendations: List[str] = Field(default_factory=list, description="Actionable network resolution steps")


class HostVirtualizationReport(BaseModel):
    """Status report on host virtualization architecture, services, and hardware support."""

    hyperv_active: bool = Field(description="Whether Windows Hyper-V hypervisor is currently active")
    whp_mode_available: bool = Field(description="Whether VMware can run alongside Hyper-V via WHP")
    services: Dict[str, str] = Field(description="Status of all VMware Windows daemons")
    vm_storage_volumes: List[Dict[str, Any]] = Field(default_factory=list, description="Drive space for VM storage paths")
    healthy: bool = Field(description="Overall host virtualization health")
    issues: List[str] = Field(default_factory=list, description="Host virtualization impediments")
    recommendations: List[str] = Field(default_factory=list, description="Host optimization recommendations")


class FullVMDiagnosticReport(BaseModel):
    """Consolidated multi-layered diagnostic audit of a virtual machine."""

    vm_name: str = Field(description="Virtual machine name")
    vmx_path: str = Field(description="Path to .vmx file")
    power_state: str = Field(description="Current power state")
    hardware: Dict[str, Any] = Field(description="Hardware configuration audit")
    storage: Dict[str, Any] = Field(description="VMDK and snapshot chain health")
    networking: VMNetworkDiagnosticReport = Field(description="Virtual networking diagnosis")
    folder: VMFolderInspectionReport = Field(description="Disk folder and lock state")
    recent_logs: LogAnalysisReport = Field(description="Recent log errors and warnings")
    overall_health: str = Field(description="'HEALTHY', 'DEGRADED', or 'CRITICAL'")
    actionable_summary: List[str] = Field(default_factory=list, description="High-priority steps to resolve issues")
