"""
MCP Tools for Virtual Storage Controllers, Hard Disks, ISO Media, and Floppy Drives.
"""

from pathlib import Path
import time
from typing import Any, Dict, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.hw.storage import StorageManager
from vmware_mcp.vm.resolver import VMResolver


def register_storage_tools(server: Any) -> None:
    """Register storage controllers, virtual disks, and optical media management tools."""

    @server.tool(
        name="hw_list_controllers",
        description="List all virtual storage controllers (SCSI, SATA, NVMe, IDE) configured in the virtual machine.",
    )
    async def hw_list_controllers(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List storage controllers."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = StorageManager.list_controllers(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            serialized = [c.model_dump() for c in res]
            audit_logger.record_event("hw_list_controllers", {"identifier": identifier}, duration, True, serialized)
            return {"vmx_path": str(vmx_path), "controllers": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_list_controllers", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_controller",
        description="Configure or add a virtual storage controller (e.g. enable NVMe, change SCSI model to pvscsi/lsilogic).",
    )
    async def hw_set_controller(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        controller_type: str = Field(description="Storage bus architecture ('scsi', 'sata', 'nvme', 'ide')"),
        index: int = Field(default=0, description="Controller index (e.g. 0 for scsi0 or nvme0)"),
        virtual_dev: Optional[str] = Field(default=None, description="SCSI controller model (e.g. 'lsilogic', 'pvscsi', 'lsisas1068')"),
        present: bool = Field(default=True, description="Whether controller is enabled"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure storage controller."""
        start = time.perf_counter()
        params = {"identifier": identifier, "controller_type": controller_type, "index": index, "virtual_dev": virtual_dev, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.set_controller(
                vmx_path=vmx_path,
                controller_type=controller_type,
                index=index,
                virtual_dev=virtual_dev,
                present=present,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_controller", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_controller", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_list_disks",
        description="Inspect and list all attached virtual hard disks, their bus nodes (e.g. scsi0:0), and sizes.",
    )
    async def hw_list_disks(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List attached virtual disks."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = StorageManager.list_disks(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            serialized = [d.model_dump() for d in res]
            audit_logger.record_event("hw_list_disks", {"identifier": identifier}, duration, True, serialized)
            return {"vmx_path": str(vmx_path), "disks": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_list_disks", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_attach_disk",
        description="Attach an existing VMDK virtual disk to a specified storage node (e.g. 'scsi0:0', 'nvme0:0', 'sata0:0').",
    )
    async def hw_attach_disk(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        node: str = Field(description="Storage bus node (e.g. 'scsi0:0', 'nvme0:0', 'sata0:0')"),
        vmdk_path: str = Field(description="Path to existing .vmdk file (relative to VMX or absolute)"),
        mode: str = Field(default="persistent", description="Disk mode: 'persistent', 'independent-persistent', 'independent-nonpersistent'"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Attach existing disk."""
        start = time.perf_counter()
        params = {"identifier": identifier, "node": node, "vmdk_path": vmdk_path, "mode": mode, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.attach_disk(
                vmx_path=vmx_path,
                node=node,
                vmdk_path=vmdk_path,
                mode=mode,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_attach_disk", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_attach_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_detach_disk",
        description="Detach a virtual disk from a storage node (does not delete the underlying VMDK file).",
    )
    async def hw_detach_disk(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        node: str = Field(description="Storage bus node to detach (e.g. 'scsi0:1')"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Detach disk."""
        start = time.perf_counter()
        params = {"identifier": identifier, "node": node, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.detach_disk(
                vmx_path=vmx_path,
                node=node,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_detach_disk", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_detach_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_create_and_attach_disk",
        description="Create a new virtual disk file via vmware-vdiskmanager and attach it to the virtual machine.",
    )
    async def hw_create_and_attach_disk(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        node: str = Field(description="Target storage node (e.g. 'scsi0:1', 'nvme0:1')"),
        size_gb: float = Field(description="Disk capacity in Gigabytes (GB)"),
        adapter_type: str = Field(default="lsilogic", description="Adapter type ('lsilogic', 'ide', 'buslogic')"),
        disk_type: int = Field(default=0, description="VMDK type (0: single growable, 1: split growable, 2: preallocated)"),
        filename: Optional[str] = Field(default=None, description="Custom VMDK filename (default: auto-generated based on VM name and node)"),
        dry_run: bool = Field(default=False, description="Preview operation without creating disk on disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Create and attach virtual disk."""
        start = time.perf_counter()
        params = {"identifier": identifier, "node": node, "size_gb": size_gb, "adapter_type": adapter_type, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await StorageManager.create_and_attach_disk(
                vmx_path=vmx_path,
                node=node,
                size_gb=size_gb,
                adapter_type=adapter_type,
                disk_type=disk_type,
                filename=filename,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_create_and_attach_disk", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_create_and_attach_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_expand_disk",
        description="Expand an existing virtual disk (.vmdk) to a larger capacity using vmware-vdiskmanager.",
    )
    async def hw_expand_disk(
        vmdk_path: str = Field(description="Absolute path to the .vmdk file to expand"),
        new_capacity_gb: float = Field(description="New expanded disk capacity in Gigabytes (must exceed current capacity)"),
    ) -> Dict[str, Any]:
        """Expand virtual disk."""
        start = time.perf_counter()
        params = {"vmdk_path": vmdk_path, "new_capacity_gb": new_capacity_gb}
        try:
            path = Path(vmdk_path).resolve()
            res = await StorageManager.expand_disk(path, new_capacity_gb)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_expand_disk", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_expand_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_list_optical_drives",
        description="Inspect and list all CD/DVD optical drives in the virtual machine and mounted ISO media.",
    )
    async def hw_list_optical_drives(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List optical drives."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = StorageManager.list_optical_drives(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            serialized = [d.model_dump() for d in res]
            audit_logger.record_event("hw_list_optical_drives", {"identifier": identifier}, duration, True, serialized)
            return {"vmx_path": str(vmx_path), "optical_drives": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_list_optical_drives", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_attach_iso",
        description="Mount an ISO disk image to an optical CD/DVD drive (e.g. 'sata0:1', 'ide1:0').",
    )
    async def hw_attach_iso(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        node: str = Field(description="Target optical drive node (e.g. 'sata0:1', 'ide1:0')"),
        iso_path: str = Field(description="Path to .iso file"),
        start_connected: bool = Field(default=True, description="Connect drive automatically on VM power on"),
        autodetect: bool = Field(default=False, description="Auto-detect physical media"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Mount ISO disc image."""
        start = time.perf_counter()
        params = {"identifier": identifier, "node": node, "iso_path": iso_path, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.attach_iso(
                vmx_path=vmx_path,
                node=node,
                iso_path=iso_path,
                start_connected=start_connected,
                autodetect=autodetect,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_attach_iso", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_attach_iso", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_eject_iso",
        description="Eject an ISO disk image from a virtual CD/DVD drive.",
    )
    async def hw_eject_iso(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        node: str = Field(description="Target optical drive node (e.g. 'sata0:1')"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Eject ISO image."""
        start = time.perf_counter()
        params = {"identifier": identifier, "node": node, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.eject_iso(
                vmx_path=vmx_path,
                node=node,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_eject_iso", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_eject_iso", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_floppy",
        description="Configure or attach a virtual floppy disk drive and .flp disk image.",
    )
    async def hw_configure_floppy(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        index: int = Field(default=0, description="Floppy drive index (0 for floppy0)"),
        image_path: Optional[str] = Field(default=None, description="Path to .flp floppy disk image"),
        present: bool = Field(default=True, description="Enable or disable floppy drive"),
        start_connected: bool = Field(default=True, description="Connect floppy drive on VM power on"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure floppy drive."""
        start = time.perf_counter()
        params = {"identifier": identifier, "index": index, "image_path": image_path, "present": present, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await StorageManager.configure_floppy(
                vmx_path=vmx_path,
                index=index,
                image_path=image_path,
                present=present,
                start_connected=start_connected,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_floppy", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_floppy", params, duration, False, error={"message": str(e)})
            raise
