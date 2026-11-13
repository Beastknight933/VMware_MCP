"""
Hyper-V and Windows Hypervisor Platform (WHP) Coexistence Detector.
"""

from dataclasses import dataclass
import shutil
import subprocess
from typing import Optional

from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.logging import logger


@dataclass
class HyperVCoexistenceStatus:
    """Status of Hyper-V coexistence and WHP virtualization mode."""

    is_hyperv_active: bool
    vmms_status: str
    vmcompute_status: str
    whp_mode_active: bool
    notes: str

    def to_dict(self) -> dict:
        return {
            "is_hyperv_active": self.is_hyperv_active,
            "vmms_status": self.vmms_status,
            "vmcompute_status": self.vmcompute_status,
            "whp_mode_active": self.whp_mode_active,
            "notes": self.notes,
        }


class HyperVDetector:
    """Detects Microsoft Hyper-V virtualization services and WHP status."""

    @classmethod
    def detect(cls) -> HyperVCoexistenceStatus:
        """Inspect host for active Hyper-V services."""
        vmms_info = ServiceDetector.query_service("vmms", "Hyper-V Virtual Machine Management", False)
        vmcompute_info = ServiceDetector.query_service("vmcompute", "Hyper-V Host Compute Service", False)

        is_hyperv_active = vmms_info.is_running or vmcompute_info.is_running
        whp_mode = is_hyperv_active

        if is_hyperv_active:
            notes = (
                "Hyper-V / Host Compute Service is active. VMware Workstation is operating "
                "in Windows Hypervisor Platform (WHP) coexistence mode."
            )
        else:
            notes = "Hyper-V services are inactive. VMware is operating in native virtualization driver mode (vmmon)."

        logger.debug(f"Hyper-V / WHP Status: active={is_hyperv_active}, vmms={vmms_info.status}, vmcompute={vmcompute_info.status}")

        return HyperVCoexistenceStatus(
            is_hyperv_active=is_hyperv_active,
            vmms_status=vmms_info.status,
            vmcompute_status=vmcompute_info.status,
            whp_mode_active=whp_mode,
            notes=notes,
        )
