"""
Hypervisor Abstraction Layer for VMware Desktop Products.
Supports VMware Workstation Pro (Windows/Linux) and VMware Fusion (macOS).
"""

import sys
from typing import Optional

from vmware_mcp.hypervisor.architecture import ArchitectureValidator
from vmware_mcp.hypervisor.base import HypervisorAdapter
from vmware_mcp.hypervisor.fusion_macos import FusionMacOSBackend
from vmware_mcp.hypervisor.vmrest import VMRestManager
from vmware_mcp.hypervisor.workstation_linux import WorkstationLinuxBackend
from vmware_mcp.hypervisor.workstation_windows import WorkstationWindowsBackend

_hypervisor_adapter_instance: Optional[HypervisorAdapter] = None


def get_hypervisor_adapter() -> HypervisorAdapter:
    """Resolve and return the singleton hypervisor backend adapter."""
    global _hypervisor_adapter_instance
    if _hypervisor_adapter_instance is None:
        if sys.platform.startswith("darwin"):
            _hypervisor_adapter_instance = FusionMacOSBackend()
        elif sys.platform.startswith("linux"):
            _hypervisor_adapter_instance = WorkstationLinuxBackend()
        elif sys.platform.startswith("win"):
            _hypervisor_adapter_instance = WorkstationWindowsBackend()
        else:
            # Fallback to Linux adapter in POSIX/generic environments
            _hypervisor_adapter_instance = WorkstationLinuxBackend()
    return _hypervisor_adapter_instance


def set_hypervisor_adapter(adapter: Optional[HypervisorAdapter]) -> None:
    """Explicitly set or reset the hypervisor adapter instance (used for testing)."""
    global _hypervisor_adapter_instance
    _hypervisor_adapter_instance = adapter


__all__ = [
    "HypervisorAdapter",
    "WorkstationWindowsBackend",
    "WorkstationLinuxBackend",
    "FusionMacOSBackend",
    "ArchitectureValidator",
    "VMRestManager",
    "get_hypervisor_adapter",
    "set_hypervisor_adapter",
]
