"""
MCP Tools for CPU, Memory, Firmware, and Compatibility Management.
"""

from pathlib import Path
import time
from typing import Any, Dict, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.hw.cpu_mem import CPUManager, MemoryManager
from vmware_mcp.hw.firmware import CompatibilityManager, FirmwareManager
from vmware_mcp.vm.resolver import VMResolver


def register_compute_tools(server: Any) -> None:
    """Register CPU, Memory, Firmware, and Compatibility configuration tools."""

    @server.tool(
        name="hw_get_cpu",
        description="Inspect virtual CPU count, cores per socket, socket allocation, hot-add, and nested virtualization settings.",
    )
    async def hw_get_cpu(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect CPU topology."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = CPUManager.get_cpu(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_cpu", {"identifier": identifier}, duration, True, res.model_dump())
            return {"vmx_path": str(vmx_path), "cpu": res.model_dump()}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_cpu", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_cpu",
        description="Configure virtual CPU count, cores per socket, hot-add, Intel VT-x/AMD-V nested virtualization, and vPMC.",
    )
    async def hw_set_cpu(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        vcpus: Optional[int] = Field(default=None, description="Total virtual CPUs allocated to the VM (e.g. 2, 4, 8)"),
        cores_per_socket: Optional[int] = Field(default=None, description="Cores per virtual socket (vcpus must be divisible by this)"),
        hotadd: Optional[bool] = Field(default=None, description="Enable CPU hot-add capability while VM is running"),
        vhv_enabled: Optional[bool] = Field(default=None, description="Enable Intel VT-x/AMD-V nested virtualization in guest"),
        vpmc_enabled: Optional[bool] = Field(default=None, description="Enable virtual CPU performance monitoring counters"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure virtual CPU allocation."""
        start = time.perf_counter()
        params = {
            "identifier": identifier,
            "vcpus": vcpus,
            "cores_per_socket": cores_per_socket,
            "hotadd": hotadd,
            "vhv_enabled": vhv_enabled,
            "vpmc_enabled": vpmc_enabled,
            "dry_run": dry_run,
        }
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await CPUManager.set_cpu(
                vmx_path=vmx_path,
                vcpus=vcpus,
                cores_per_socket=cores_per_socket,
                hotadd=hotadd,
                vhv_enabled=vhv_enabled,
                vpmc_enabled=vpmc_enabled,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_cpu", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_cpu", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_get_memory",
        description="Inspect virtual RAM capacity in MB and GB, and memory hot-add setting.",
    )
    async def hw_get_memory(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect RAM allocation."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = MemoryManager.get_memory(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_memory", {"identifier": identifier}, duration, True, res.model_dump())
            return {"vmx_path": str(vmx_path), "memory": res.model_dump()}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_memory", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_memory",
        description="Configure virtual RAM allocation in Megabytes (MB) and memory hot-add.",
    )
    async def hw_set_memory(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        memory_mb: int = Field(description="Virtual RAM capacity in Megabytes (MB, e.g. 2048, 4096, 8192)"),
        hotadd: Optional[bool] = Field(default=None, description="Enable memory hot-add capability while VM is running"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure virtual RAM."""
        start = time.perf_counter()
        params = {"identifier": identifier, "memory_mb": memory_mb, "hotadd": hotadd, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await MemoryManager.set_memory(
                vmx_path=vmx_path,
                memory_mb=memory_mb,
                hotadd=hotadd,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_memory", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_memory", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_get_firmware",
        description="Inspect boot firmware architecture (BIOS or UEFI), Secure Boot status, and virtual TPM.",
    )
    async def hw_get_firmware(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect boot firmware."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = FirmwareManager.get_firmware(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_firmware", {"identifier": identifier}, duration, True, res.model_dump())
            return {"vmx_path": str(vmx_path), "firmware": res.model_dump()}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_firmware", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_firmware",
        description="Configure boot firmware (BIOS or UEFI), UEFI Secure Boot, and virtual TPM (vTPM).",
    )
    async def hw_set_firmware(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        firmware: Optional[str] = Field(default=None, description="Boot firmware architecture ('bios' or 'efi')"),
        secure_boot: Optional[bool] = Field(default=None, description="Enable UEFI Secure Boot (requires firmware='efi')"),
        vtpm: Optional[bool] = Field(default=None, description="Enable virtual Trusted Platform Module (vTPM)"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure boot firmware."""
        start = time.perf_counter()
        params = {"identifier": identifier, "firmware": firmware, "secure_boot": secure_boot, "vtpm": vtpm, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await FirmwareManager.set_firmware(
                vmx_path=vmx_path,
                firmware=firmware,
                secure_boot=secure_boot,
                vtpm=vtpm,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_firmware", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_firmware", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_get_compatibility",
        description="Inspect virtual hardware compatibility version, guest OS identifier, and VM display name.",
    )
    async def hw_get_compatibility(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect compatibility metadata."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = CompatibilityManager.get_compatibility(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_compatibility", {"identifier": identifier}, duration, True, res.model_dump())
            return {"vmx_path": str(vmx_path), "compatibility": res.model_dump()}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_compatibility", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_compatibility",
        description="Configure virtual hardware version (e.g. 21, 22), guest OS type, and display name.",
    )
    async def hw_set_compatibility(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        hw_version: Optional[int] = Field(default=None, description="VMware virtual hardware version (e.g. 21 for Workstation 17/25H2)"),
        guest_os: Optional[str] = Field(default=None, description="Target guest OS identifier (e.g. 'cachyos-64', 'windows11-64')"),
        display_name: Optional[str] = Field(default=None, description="Friendly display name in VMware inventory"),
        annotation: Optional[str] = Field(default=None, description="User documentation notes"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure compatibility metadata."""
        start = time.perf_counter()
        params = {"identifier": identifier, "hw_version": hw_version, "guest_os": guest_os, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await CompatibilityManager.set_compatibility(
                vmx_path=vmx_path,
                hw_version=hw_version,
                guest_os=guest_os,
                display_name=display_name,
                annotation=annotation,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_compatibility", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_compatibility", params, duration, False, error={"message": str(e)})
            raise
