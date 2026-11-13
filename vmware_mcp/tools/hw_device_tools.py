"""
MCP Tools for Display, Audio, USB, Serial/Parallel Ports, HGFS Shared Folders, and Direct VMX Settings.
"""

from pathlib import Path
import time
from typing import Any, Dict, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.hw.display_media import DeviceManager, DisplayManager
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vmx.config_engine import VMXConfigEngine


def register_device_tools(server: Any) -> None:
    """Register Display, USB, Audio, Serial, Parallel, Shared Folders, and Direct VMX mutation tools."""

    @server.tool(
        name="hw_get_display",
        description="Inspect virtual display adapter, 3D hardware acceleration status, VRAM size, and monitor count.",
    )
    async def hw_get_display(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect display settings."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = DisplayManager.get_display(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_display", {"identifier": identifier}, duration, True, res.model_dump())
            return {"vmx_path": str(vmx_path), "display": res.model_dump()}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_get_display", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_display",
        description="Configure virtual display parameters, 3D graphics acceleration, and video RAM (VRAM) allocation.",
    )
    async def hw_set_display(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        enable_3d: Optional[bool] = Field(default=None, description="Enable or disable 3D graphics acceleration"),
        vram_mb: Optional[int] = Field(default=None, description="Allocated VRAM in Megabytes (MB, e.g. 256, 512, 1024, 2048)"),
        num_displays: Optional[int] = Field(default=None, description="Number of virtual monitors (1-4)"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure display settings."""
        start = time.perf_counter()
        params = {"identifier": identifier, "enable_3d": enable_3d, "vram_mb": vram_mb, "num_displays": num_displays, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DisplayManager.set_display(
                vmx_path=vmx_path,
                enable_3d=enable_3d,
                vram_mb=vram_mb,
                num_displays=num_displays,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_display", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_display", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_usb",
        description="Configure virtual USB controller architecture (USB 1.1, USB 2.0, USB 3.0, USB 3.1 xHCI).",
    )
    async def hw_configure_usb(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        usb_version: str = Field(default="3.1", description="USB architecture standard ('1.1', '2.0', '3.0', '3.1')"),
        present: bool = Field(default=True, description="Enable or disable USB controller in VM"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure USB controller."""
        start = time.perf_counter()
        params = {"identifier": identifier, "usb_version": usb_version, "present": present, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.configure_usb(
                vmx_path=vmx_path,
                usb_version=usb_version,
                present=present,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_usb", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_usb", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_sound",
        description="Configure virtual audio card (e.g. High Definition Audio 'hdaudio' or 'es1371').",
    )
    async def hw_configure_sound(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        virtual_dev: str = Field(default="hdaudio", description="Virtual sound hardware model ('hdaudio' or 'es1371')"),
        present: bool = Field(default=True, description="Enable or disable virtual sound adapter"),
        autodetect: bool = Field(default=True, description="Automatically connect to host default audio output"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure sound adapter."""
        start = time.perf_counter()
        params = {"identifier": identifier, "virtual_dev": virtual_dev, "present": present, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.configure_sound(
                vmx_path=vmx_path,
                virtual_dev=virtual_dev,
                present=present,
                autodetect=autodetect,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_sound", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_sound", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_serial",
        description="Configure a virtual serial (COM) port connected to a named pipe, file, or physical port.",
    )
    async def hw_configure_serial(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        index: int = Field(default=0, description="Serial port index (0 for serial0, 1 for serial1)"),
        file_type: str = Field(default="pipe", description="Port backing type: 'pipe', 'file', or 'device'"),
        file_name: str = Field(default=r"\\.\pipe\com_1", description="Named pipe path or output file path"),
        pipe_endpoint: str = Field(default="server", description="Named pipe role: 'server' or 'client'"),
        yield_on_msr: bool = Field(default=True, description="Yield CPU time during polled I/O"),
        present: bool = Field(default=True, description="Enable serial port"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure serial port."""
        start = time.perf_counter()
        params = {"identifier": identifier, "index": index, "file_type": file_type, "file_name": file_name, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.configure_serial(
                vmx_path=vmx_path,
                index=index,
                file_type=file_type,
                file_name=file_name,
                pipe_endpoint=pipe_endpoint,
                yield_on_msr=yield_on_msr,
                present=present,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_serial", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_serial", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_parallel",
        description="Configure a virtual parallel (LPT) port.",
    )
    async def hw_configure_parallel(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        index: int = Field(default=0, description="Parallel port index (0 for parallel0)"),
        file_type: str = Field(default="file", description="Port backing type ('file' or 'device')"),
        file_name: Optional[str] = Field(default=None, description="Output file path or physical device name (e.g. 'LPT1')"),
        present: bool = Field(default=True, description="Enable parallel port"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure parallel port."""
        start = time.perf_counter()
        params = {"identifier": identifier, "index": index, "file_type": file_type, "file_name": file_name, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.configure_parallel(
                vmx_path=vmx_path,
                index=index,
                file_type=file_type,
                file_name=file_name,
                present=present,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_parallel", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_parallel", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_list_shared_folders",
        description="Inspect and list all Host-Guest Shared Folders (HGFS) configured for the virtual machine.",
    )
    async def hw_list_shared_folders(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List shared folders."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = DeviceManager.list_shared_folders(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            serialized = [f.model_dump() for f in res]
            audit_logger.record_event("hw_list_shared_folders", {"identifier": identifier}, duration, True, serialized)
            return {"vmx_path": str(vmx_path), "shared_folders": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_list_shared_folders", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_configure_shared_folder",
        description="Configure or mount a Host-Guest Shared Folder (HGFS). Handles both offline VMX setup and live runtime synchronization.",
    )
    async def hw_configure_shared_folder(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        share_name: str = Field(description="Unique identifier name for the share in the guest"),
        host_path: str = Field(description="Directory path on the Windows host to share"),
        guest_name: Optional[str] = Field(default=None, description="Mount name inside the guest (defaults to share_name)"),
        read_only: bool = Field(default=False, description="Read-only access permission"),
        enabled: bool = Field(default=True, description="Enable or disable the share"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Configure shared folder."""
        start = time.perf_counter()
        params = {"identifier": identifier, "share_name": share_name, "host_path": host_path, "read_only": read_only, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.configure_shared_folder(
                vmx_path=vmx_path,
                share_name=share_name,
                host_path=host_path,
                guest_name=guest_name,
                read_only=read_only,
                enabled=enabled,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_shared_folder", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_configure_shared_folder", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_remove_shared_folder",
        description="Remove a Host-Guest Shared Folder (HGFS) from the virtual machine.",
    )
    async def hw_remove_shared_folder(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        share_name: str = Field(description="Name of the shared folder to remove"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Remove shared folder."""
        start = time.perf_counter()
        params = {"identifier": identifier, "share_name": share_name, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await DeviceManager.remove_shared_folder(
                vmx_path=vmx_path,
                share_name=share_name,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_remove_shared_folder", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_remove_shared_folder", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_set_config_entry",
        description="Safely set or update any arbitrary VMX configuration key using dictTool with automatic backup, validation, and post-verification.",
    )
    async def vm_set_config_entry(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        key: str = Field(description="VMX configuration key name (e.g. 'gui.fitGuestUsing', 'isolation.tools.copy.disable')"),
        value: str = Field(description="Value string to assign to the key"),
        dry_run: bool = Field(default=False, description="Preview configuration change without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Safely set single VMX configuration key."""
        start = time.perf_counter()
        params = {"identifier": identifier, "key": key, "value": value, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await VMXConfigEngine.apply_changes(
                vmx_path=vmx_path,
                changes={key: value},
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_set_config_entry", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_set_config_entry", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_remove_config_entry",
        description="Safely remove an arbitrary configuration key from the VMX file using dictTool with automatic backup.",
    )
    async def vm_remove_config_entry(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        key: str = Field(description="VMX configuration key name to delete"),
        dry_run: bool = Field(default=False, description="Preview configuration change without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation"),
    ) -> Dict[str, Any]:
        """Safely remove single VMX configuration key."""
        start = time.perf_counter()
        params = {"identifier": identifier, "key": key, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await VMXConfigEngine.apply_changes(
                vmx_path=vmx_path,
                changes={key: None},
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_remove_config_entry", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_remove_config_entry", params, duration, False, error={"message": str(e)})
            raise
