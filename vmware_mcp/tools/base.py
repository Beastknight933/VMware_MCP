"""
Base Schemas and Result Models for VMware MCP Tools.
"""

from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class BaseToolResponse(BaseModel):
    """Standardized root container for MCP tool execution responses."""

    success: bool = Field(default=True, description="Whether the operation completed successfully")
    timestamp: str = Field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat(),
        description="UTC timestamp of the tool execution",
    )
    error: Optional[Dict[str, Any]] = Field(
        default=None,
        description="Structured error details if success is False",
    )


class InstallationDetails(BaseModel):
    """Details of the detected VMware Workstation installation."""

    is_installed: bool
    install_path: Optional[str]
    version: Optional[str]
    build_number: Optional[str]
    release_series: Optional[str]
    registered_hive: Optional[str]
    product_code: Optional[str]


class VersionResponse(BaseToolResponse):
    """Response model for vmware_get_version."""

    version: Optional[str]
    build_number: Optional[str]
    release_series: str
    product_name: str
    is_supported_version: bool
    compatibility_notes: str


class ServiceStatusItem(BaseModel):
    """Status entry for an individual Windows service."""

    service_name: str
    display_name: str
    status: str
    is_running: bool
    is_essential: bool


class ServicesListResponse(BaseToolResponse):
    """Response model for vmware_list_services."""

    total_services: int
    running_services: int
    essential_services_running: bool
    services: List[ServiceStatusItem]


class CapabilityFlags(BaseModel):
    """Dictionary of supported capabilities and available tools."""

    vmrun_available: bool
    vmcli_available: bool
    dict_tool_available: bool
    vmrest_available: bool
    vdiskmanager_available: bool
    vmss2core_available: bool
    mkisofs_available: bool
    seven_zip_available: bool
    vnetlib_available: bool
    headless_power_control: bool
    snapshot_management: bool
    guest_script_execution: bool
    safe_vmx_dict_mutation: bool
    mks_headless_screenshot: bool
    virtual_disk_manipulation: bool
    media_iso_authoring: bool
    checkpoint_crash_analysis: bool
    authd_service_running: bool
    dhcp_service_running: bool
    nat_service_running: bool


class CapabilitiesResponse(BaseToolResponse):
    """Response model for vmware_get_capabilities."""

    hypervisor_version: Optional[str]
    release_series: str
    capabilities: CapabilityFlags
    whp_coexistence_mode: bool
    summary: str


class HealthCheckResponse(BaseToolResponse):
    """Response model for vmware_health."""

    overall_status: str = Field(description="'HEALTHY', 'DEGRADED', or 'CRITICAL'")
    is_operational: bool
    installation_valid: bool
    essential_services_healthy: bool
    hyperv_whp_active: bool
    issues_detected: List[str]
    remediation_recommendations: List[str]
    environment: Dict[str, Any]


class HostInformationResponse(BaseToolResponse):
    """Response model for vmware_get_host_information."""

    os_platform: str
    os_release: str
    os_version: str
    architecture: str
    host_name: str
    hyperv_active: bool
    whp_mode: bool
    vmware_install_path: Optional[str]
    active_vm_count: int
    running_vms: List[str]


class DiagnosticsResponse(BaseToolResponse):
    """Response model for vmware_get_diagnostics."""

    health_status: str
    audit_log_path: str
    audit_log_size_bytes: int
    available_binaries: Dict[str, bool]
    services_state: Dict[str, str]
    hyperv_whp_notes: str
    system_recommendations: List[str]
