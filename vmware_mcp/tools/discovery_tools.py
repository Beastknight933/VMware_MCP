"""
Foundational Discovery and Health Diagnostics Tools for VMware MCP.
"""

import os
from pathlib import Path
import platform
import re
import time
from typing import Any, Dict, List, Optional

from vmware_mcp.audit import audit_logger
from vmware_mcp.config import get_config
from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.tools.base import (
    CapabilitiesResponse,
    CapabilityFlags,
    DiagnosticsResponse,
    HealthCheckResponse,
    HostInformationResponse,
    InstallationDetails,
    ServicesListResponse,
    ServiceStatusItem,
    VersionResponse,
)


def register_discovery_tools(server: Any) -> None:
    """Register all foundational discovery, health, and diagnostic tools with the MCP server."""

    @server.tool(
        name="vmware_detect_installation",
        description="Inspect Windows registry and filesystem to detect VMware Workstation installation, install path, and core binaries.",
    )
    async def vmware_detect_installation(force_refresh: bool = False) -> Dict[str, Any]:
        """Detect and return VMware Workstation installation details."""
        start = time.perf_counter()
        try:
            env = EnvironmentDetector.detect(force_refresh=force_refresh)
            data = {
                "success": True,
                "is_installed": env.is_installed,
                "install_path": str(env.install_path) if env.install_path else None,
                "version": env.version,
                "build_number": env.build_number,
                "release_series": env.release_series,
                "product_code": env.registry_info.product_code,
                "registered_hive": env.registry_info.registered_hive,
                "available_binaries": {k: v.exists for k, v in env.binaries.items()},
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_detect_installation", {"force_refresh": force_refresh}, duration, True, data)
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            err_data = {"error": str(e)}
            audit_logger.record_event("vmware_detect_installation", {"force_refresh": force_refresh}, duration, False, error=err_data)
            return {"success": False, "error": {"code": "ERR_DETECTION_FAILED", "message": str(e)}}

    @server.tool(
        name="vmware_get_version",
        description="Retrieve the exact VMware Workstation version, build number, and release series (e.g. 25H2).",
    )
    async def vmware_get_version() -> VersionResponse:
        """Query product version, build number, and series compatibility."""
        start = time.perf_counter()
        try:
            env = EnvironmentDetector.detect()
            is_supported = env.release_series in ("25H2", "25H2u1", "26H1")

            notes = (
                f"Release series {env.release_series} is fully supported by this Universal MCP server. "
                "Hardware version 22 and dictTool are available."
                if is_supported
                else f"Release series {env.release_series} may have reduced capability or legacy syntax."
            )

            res = VersionResponse(
                success=True,
                version=env.version,
                build_number=env.build_number,
                release_series=env.release_series or "Unknown",
                product_name="VMware Workstation Pro",
                is_supported_version=is_supported,
                compatibility_notes=notes,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_version", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_version", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vmware_list_services",
        description="Query the live execution status of all VMware Windows host daemons (Authd, DHCP, NAT, USB).",
    )
    async def vmware_list_services() -> ServicesListResponse:
        """Inspect and return VMware Windows background services."""
        start = time.perf_counter()
        try:
            services = ServiceDetector.list_vmware_services()
            service_items = [
                ServiceStatusItem(
                    service_name=s.service_name,
                    display_name=s.display_name,
                    status=s.status,
                    is_running=s.is_running,
                    is_essential=s.is_essential,
                )
                for s in services
            ]

            running_count = sum(1 for s in services if s.is_running)
            essential_ok = all(s.is_running for s in services if s.is_essential)

            res = ServicesListResponse(
                success=True,
                total_services=len(services),
                running_services=running_count,
                essential_services_running=essential_ok,
                services=service_items,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_list_services", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_list_services", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vmware_get_capabilities",
        description="Report hypervisor capability flags, available execution engines (vmrun, vmcli, dictTool), and feature matrix.",
    )
    async def vmware_get_capabilities() -> CapabilitiesResponse:
        """Synthesize and report hypervisor automation capabilities."""
        start = time.perf_counter()
        try:
            env = EnvironmentDetector.detect()
            caps = CapabilityFlags(**env.capabilities)

            summary = (
                f"VMware Workstation {env.version or 'Unknown'} ({env.release_series}). "
                f"Deployment Mode: {caps.deployment_mode} (Host Bridge: {caps.host_bridge_status}). "
                f"Engines available: "
                f"dictTool={'Yes' if caps.dict_tool_available else 'No'}, "
                f"vmcli={'Yes' if caps.vmcli_available else 'No'}, "
                f"vmrun={'Yes' if caps.vmrun_available else 'No'}, "
                f"vdiskmanager={'Yes' if caps.vdiskmanager_available else 'No'}, "
                f"GUI Automation={'Yes' if caps.gui_available else 'No'}. "
                f"WHP Coexistence: {'Active' if env.hyperv_coexistence.whp_mode_active else 'Inactive'}."
            )

            res = CapabilitiesResponse(
                success=True,
                hypervisor_version=env.version,
                release_series=env.release_series or "Unknown",
                capabilities=caps,
                whp_coexistence_mode=env.hyperv_coexistence.whp_mode_active,
                summary=summary,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_capabilities", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_capabilities", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vmware_health",
        description="Execute a full diagnostic health check of the VMware installation, essential services, binaries, and host compatibility.",
    )
    async def vmware_health() -> HealthCheckResponse:
        """Perform comprehensive health inspection and report actionable issues."""
        start = time.perf_counter()
        try:
            env = EnvironmentDetector.detect(force_refresh=True)

            issues: List[str] = []
            recommendations: List[str] = []

            # 1. Installation Check
            if not env.is_installed:
                issues.append("VMware Workstation Pro installation could not be detected on this host.")
                recommendations.append("Install VMware Workstation Pro 25H2 or configure VMWARE_MCP_INSTALL_PATH.")

            # 2. Binary Checks
            if not env.capabilities.get("vmrun_available"):
                issues.append("vmrun.exe is missing from installation directory.")
                recommendations.append("Repair VMware Workstation installation to restore vmrun.")
            if not env.capabilities.get("dict_tool_available"):
                issues.append("dictTool.exe was not found. Safe atomic VMX modifications will use fallback parsers.")
                recommendations.append("Ensure VMware Workstation 25H2 build 25219725 or later is installed.")

            # 3. Essential Services Checks
            for s in env.services:
                if s.is_essential and not s.is_running:
                    issues.append(f"Essential service '{s.service_name}' ({s.display_name}) is {s.status}.")
                    recommendations.append(f"Start service using 'net start \"{s.service_name}\"' in administrative shell.")

            # Health classification
            if not env.is_installed or not env.capabilities.get("vmrun_available"):
                overall_status = "CRITICAL"
                is_operational = False
            elif issues:
                overall_status = "DEGRADED"
                is_operational = True
            else:
                overall_status = "HEALTHY"
                is_operational = True

            res = HealthCheckResponse(
                success=True,
                overall_status=overall_status,
                is_operational=is_operational,
                installation_valid=env.is_installed,
                essential_services_healthy=all(s.is_running for s in env.services if s.is_essential),
                hyperv_whp_active=env.hyperv_coexistence.whp_mode_active,
                issues_detected=issues,
                remediation_recommendations=recommendations,
                environment={
                    "version": env.version,
                    "build": env.build_number,
                    "series": env.release_series,
                    "path": str(env.install_path) if env.install_path else None,
                },
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_health", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_health", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vmware_get_host_information",
        description="Retrieve host system platform metrics, Hyper-V coexistence details, and active running VMs.",
    )
    async def vmware_get_host_information() -> HostInformationResponse:
        """Inspect host operating system and enumerate currently running virtual machines."""
        start = time.perf_counter()
        try:
            env = EnvironmentDetector.detect()
            running_vms: List[str] = []

            # Enumerate active VMs if vmrun is present
            if env.capabilities.get("vmrun_available"):
                bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
                vmrun_bin = bin_info.path if bin_info and bin_info.exists else (env.install_path / "vmrun.exe" if env.install_path else Path("vmrun"))
                try:
                    from vmware_mcp.hypervisor import get_hypervisor_adapter
                    hyp = get_hypervisor_adapter()
                    target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
                    res = await process_runner.run([str(vmrun_bin), "-T", target_flag, "list"], timeout=10.0)
                    if res.success:
                        lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
                        for line in lines:
                            if line.lower().endswith(".vmx"):
                                running_vms.append(line)
                except Exception as e:
                    logger.warning(f"Could not query active VMs via vmrun: {e}")

            res = HostInformationResponse(
                success=True,
                os_platform=platform.system(),
                os_release=platform.release(),
                os_version=platform.version(),
                architecture=platform.machine(),
                host_name=platform.node(),
                hyperv_active=env.hyperv_coexistence.is_hyperv_active,
                whp_mode=env.hyperv_coexistence.whp_mode_active,
                vmware_install_path=str(env.install_path) if env.install_path else None,
                active_vm_count=len(running_vms),
                running_vms=running_vms,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_host_information", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_host_information", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vmware_get_diagnostics",
        description="Fetch deep diagnostics including binary accessibility, audit log state, service states, and system recommendations.",
    )
    async def vmware_get_diagnostics() -> DiagnosticsResponse:
        """Retrieve aggregated diagnostics and operational status."""
        start = time.perf_counter()
        try:
            config = get_config()
            env = EnvironmentDetector.detect()

            audit_size = 0
            if config.audit_log_path.exists():
                try:
                    audit_size = config.audit_log_path.stat().st_size
                except OSError:
                    pass

            available_bins = {k: v.exists for k, v in env.binaries.items()}
            service_states = {s.service_name: s.status for s in env.services}

            recs: List[str] = []
            if not env.capabilities.get("nat_service_running"):
                recs.append("VMware NAT Service is stopped. NAT-networked VMs will not have internet connectivity.")
            if not env.capabilities.get("dhcp_service_running"):
                recs.append("VMware DHCP Service is stopped. VMs relying on dynamic host IP assignment will stall.")
            if env.hyperv_coexistence.whp_mode_active:
                recs.append("Host is operating under WHP coexistence. Ensure adequate memory buffers for guest boot.")

            res = DiagnosticsResponse(
                success=True,
                health_status="HEALTHY" if not recs else "DEGRADED",
                audit_log_path=str(config.audit_log_path),
                audit_log_size_bytes=audit_size,
                available_binaries=available_bins,
                services_state=service_states,
                hyperv_whp_notes=env.hyperv_coexistence.notes,
                system_recommendations=recs,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_diagnostics", {}, duration, True, res.model_dump())
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vmware_get_diagnostics", {}, duration, False, error={"message": str(e)})
            raise
