"""
Host Virtualization Stack, Hyper-V Coexistence, and Resource Diagnostic Engine.
"""

from pathlib import Path
import shutil
from typing import Any, Dict, List

from vmware_mcp.diagnostics.models import HostVirtualizationReport
from vmware_mcp.discovery.hyperv import HyperVDetector
from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.logging import logger


class HostVirtualizationDiagnostics:
    """Diagnoses host virtualization capabilities, WHP coexistence, services, and disk capacity."""

    @classmethod
    def diagnose(cls) -> HostVirtualizationReport:
        """Run deep audit on host platform virtualization readiness."""
        issues: List[str] = []
        recs: List[str] = []

        # 1. Hyper-V & WHP Coexistence
        hv_info = HyperVDetector.detect()
        hyperv_active = hv_info.is_hyperv_active
        whp_available = hv_info.whp_mode_active

        if hyperv_active:
            recs.append("Windows Hyper-V is active. VMware Workstation is operating in Windows Hypervisor Platform (WHP) coexistence mode.")

        # 2. Services State
        services: Dict[str, str] = {}
        for s_name, disp, ess in ServiceDetector.KNOWN_SERVICES:
            s_info = ServiceDetector.query_service(s_name, disp, ess)
            services[s_name] = s_info.status.lower()
            if ess and not s_info.is_running:
                issues.append(f"Essential VMware service '{s_name}' is not running.")
                recs.append(f"Start service via 'net start \"{s_name}\"'.")

        # 3. Disk Space on VM Storage Drives
        paths_to_audit = [Path("C:/Virtual Machines"), Path.home() / "Documents" / "Virtual Machines", Path("C:/")]
        volumes: List[Dict[str, Any]] = []
        seen_roots = set()

        for p in paths_to_audit:
            try:
                root = p.anchor or str(p)
                if root.lower() in seen_roots:
                    continue
                seen_roots.add(root.lower())

                usage = shutil.disk_usage(p if p.exists() else root)
                free_gb = round(usage.free / (1024 ** 3), 2)
                total_gb = round(usage.total / (1024 ** 3), 2)

                volumes.append({
                    "drive": root,
                    "total_gb": total_gb,
                    "free_gb": free_gb,
                    "percent_free": round((usage.free / usage.total) * 100, 1),
                })

                if free_gb < 15.0:
                    issues.append(f"Low disk space on drive '{root}' ({free_gb}GB free). Virtual machines may suspend or fail disk expansion.")
                    recs.append(f"Free up at least 20GB of disk space on drive {root}.")
            except Exception as e:
                logger.debug(f"Could not read disk usage for {p}: {e}")

        healthy = len(issues) == 0

        return HostVirtualizationReport(
            hyperv_active=hyperv_active,
            whp_mode_available=whp_available,
            services=services,
            vm_storage_volumes=volumes,
            healthy=healthy,
            issues=issues,
            recommendations=recs,
        )
