"""
CPU and Memory Virtual Hardware Management for VMware Workstation.
"""

from pathlib import Path
from typing import Optional

from vmware_mcp.hw.models import CPUTopologyConfig, MemoryConfig
from vmware_mcp.vmx.config_engine import ChangePreviewResult, VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class CPUManager:
    """Manages virtual CPU count, socket allocation, and hardware virtualization flags."""

    @classmethod
    def get_cpu(cls, vmx_path: Path) -> CPUTopologyConfig:
        """Inspect and parse CPU topology settings from the VMX configuration."""
        entries = VMXParser.parse_file(vmx_path)

        numvcpus = int(entries.get("numvcpus", "1"))
        cores_per_socket = int(entries.get("cpuid.coresPerSocket", "1"))
        sockets = max(1, numvcpus // cores_per_socket)
        hotadd = entries.get("vcpu.hotadd", "FALSE").upper() == "TRUE"
        vhv_enabled = entries.get("vhv.enable", "FALSE").upper() == "TRUE"
        vpmc_enabled = entries.get("vpmc.enable", "FALSE").upper() == "TRUE"

        return CPUTopologyConfig(
            numvcpus=numvcpus,
            cores_per_socket=cores_per_socket,
            sockets=sockets,
            hotadd=hotadd,
            vhv_enabled=vhv_enabled,
            vpmc_enabled=vpmc_enabled,
        )

    @classmethod
    async def set_cpu(
        cls,
        vmx_path: Path,
        vcpus: Optional[int] = None,
        cores_per_socket: Optional[int] = None,
        hotadd: Optional[bool] = None,
        vhv_enabled: Optional[bool] = None,
        vpmc_enabled: Optional[bool] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure virtual CPU allocation and CPU virtualization features.

        Args:
            vmx_path: Path to target .vmx file.
            vcpus: Total virtual CPU count.
            cores_per_socket: Number of cores per virtual socket.
            hotadd: Enable or disable CPU hot-add capability.
            vhv_enabled: Enable Intel VT-x/AMD-V nested virtualization.
            vpmc_enabled: Enable virtual CPU performance monitoring counters.
            dry_run: Preview changes without modifying configuration.
            force: Bypass non-critical validation rules.
        """
        changes: dict[str, Optional[str]] = {}

        if vcpus is not None:
            changes["numvcpus"] = str(vcpus)

        if cores_per_socket is not None:
            changes["cpuid.coresPerSocket"] = str(cores_per_socket)

        if hotadd is not None:
            changes["vcpu.hotadd"] = "TRUE" if hotadd else "FALSE"

        if vhv_enabled is not None:
            changes["vhv.enable"] = "TRUE" if vhv_enabled else "FALSE"

        if vpmc_enabled is not None:
            changes["vpmc.enable"] = "TRUE" if vpmc_enabled else "FALSE"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )


class MemoryManager:
    """Manages virtual machine RAM capacity and hot-add settings."""

    @classmethod
    def get_memory(cls, vmx_path: Path) -> MemoryConfig:
        """Inspect and parse RAM allocation settings from the VMX configuration."""
        entries = VMXParser.parse_file(vmx_path)

        memsize_mb = int(entries.get("memsize", "1024"))
        hotadd = entries.get("mem.hotadd", "FALSE").upper() == "TRUE"

        return MemoryConfig(
            memsize_mb=memsize_mb,
            memsize_gb=round(memsize_mb / 1024.0, 3),
            hotadd=hotadd,
        )

    @classmethod
    async def set_memory(
        cls,
        vmx_path: Path,
        memory_mb: int,
        hotadd: Optional[bool] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure virtual RAM capacity and hot-add capability.

        Args:
            vmx_path: Path to target .vmx file.
            memory_mb: Target virtual RAM in Megabytes (must be >= 4MB, recommended multiple of 4).
            hotadd: Enable or disable memory hot-add capability.
            dry_run: Preview changes without modifying configuration.
            force: Bypass non-critical validation rules.
        """
        changes: dict[str, Optional[str]] = {
            "memsize": str(memory_mb),
        }

        if hotadd is not None:
            changes["mem.hotadd"] = "TRUE" if hotadd else "FALSE"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )
