"""
Virtual Machine Inventory, Discovery, Configuration, and Provisioning Tools.
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.config import get_config
from vmware_mcp.logging import logger
from vmware_mcp.vm.provision import ProvisioningEngine
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.dict_tool import dict_tool
from vmware_mcp.vmx.inventory import inventory_manager
from vmware_mcp.vmx.parser import VMXParser


def register_management_tools(server: Any) -> None:
    """Register VM inventory, configuration, and provisioning tools."""

    @server.tool(
        name="vm_list",
        description="Enumerate all virtual machines on the host, combining active running VMs with registered inventory and known directories.",
    )
    async def vm_list(include_offline: bool = True) -> Dict[str, Any]:
        """List all virtual machines with their live power states, paths, and guest OS."""
        start = time.perf_counter()
        try:
            running_paths = set(await StateInspector.get_running_vm_paths())
            inventory_items = inventory_manager.list_inventory()
            seen_paths = set()
            vms = []

            # 1. Process inventory items
            for item in inventory_items:
                vmx = Path(item["vmx_path"])
                norm_str = str(vmx.resolve())
                seen_paths.add(norm_str.lower())
                is_running = any(os_case.lower() == norm_str.lower() for os_case in running_paths)

                if is_running or include_offline:
                    vms.append({
                        "display_name": item["display_name"],
                        "vmx_path": norm_str,
                        "power_state": "on" if is_running else "off",
                        "is_running": is_running,
                        "uuid": item.get("uuid"),
                        "registered_in_gui": True,
                        "exists_on_disk": item.get("exists_on_disk", True),
                    })

            # 2. Add running VMs that might not be in inventory
            for rvm in running_paths:
                if rvm.lower() not in seen_paths:
                    rvm_path = Path(rvm)
                    seen_paths.add(rvm.lower())
                    vms.append({
                        "display_name": rvm_path.stem,
                        "vmx_path": str(rvm_path.resolve()),
                        "power_state": "on",
                        "is_running": True,
                        "registered_in_gui": False,
                        "exists_on_disk": rvm_path.is_file(),
                    })

            data = {
                "success": True,
                "total_vms": len(vms),
                "running_vms_count": len(running_paths),
                "vms": vms,
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_list", {"include_offline": include_offline}, duration, True, {"total": len(vms)})
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_list", {"include_offline": include_offline}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_get_info",
        description="Retrieve comprehensive hardware topology, virtual disks, network interfaces, and tools status for a VM.",
    )
    async def vm_get_info(
        identifier: str = Field(description="VM display name, UUID, or full .vmx file path"),
    ) -> Dict[str, Any]:
        """Fetch detailed hardware and configuration topology."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            entries = VMXParser.parse_file(vmx_path)
            topology = VMXParser.extract_topology(entries)
            state = await StateInspector.inspect(vmx_path)

            data = {
                "success": True,
                "vmx_path": str(vmx_path),
                "display_name": topology["display_name"],
                "power_state": state.power_state,
                "is_running": state.is_running,
                "ip_address": state.ip_address,
                "tools_status": state.tools_status,
                "guest_os": topology["guest_os"],
                "hardware_version": topology["hardware_version"],
                "num_vcpus": topology["num_vcpus"],
                "cores_per_socket": topology["cores_per_socket"],
                "memory_mb": topology["memory_mb"],
                "firmware": topology["firmware"],
                "is_encrypted": topology["is_encrypted"],
                "network_adapters": topology["network_adapters"],
                "disks": topology["disks"],
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_info", {"identifier": identifier}, duration, True, {"display_name": topology["display_name"]})
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_info", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_get_state",
        description="Inspect real-time execution state, lock contention, active PIDs, and encryption flags of a VM.",
    )
    async def vm_get_state(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Query real-time power, lock, and execution state."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            state = await StateInspector.inspect(vmx_path)
            res = {"success": True, **state.to_dict()}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_state", {"identifier": identifier}, duration, True, {"state": state.power_state})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_state", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_get_config",
        description="Inspect low-level VMX configuration dictionary or query specific configuration parameters.",
    )
    async def vm_get_config(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        keys: Optional[List[str]] = Field(default=None, description="Optional list of specific VMX keys to query"),
    ) -> Dict[str, Any]:
        """Query specific VMX keys or return core configuration parameters."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            entries = VMXParser.parse_file(vmx_path)

            if keys:
                filtered = {k: entries.get(k) for k in keys if k in entries}
                result_entries = filtered
            else:
                # Return sanitized core keys to prevent token explosion
                safe_prefixes = ("numvcpu", "memsize", "guestos", "displayname", "virtualhw", "ethernet", "scsi", "sata", "nvme", "firmware", "mks", "sound")
                result_entries = {k: v for k, v in entries.items() if any(k.lower().startswith(p) for p in safe_prefixes)}

            data = {
                "success": True,
                "vmx_path": str(vmx_path),
                "total_keys_found": len(result_entries),
                "entries": result_entries,
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_config", {"identifier": identifier, "keys": keys}, duration, True, {"keys_count": len(result_entries)})
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_get_config", {"identifier": identifier, "keys": keys}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_register",
        description="Register an existing .vmx virtual machine into the VMware Workstation GUI library (inventory.vmls).",
    )
    async def vm_register(
        vmx_path: str = Field(description="Full path to the .vmx file to register"),
        display_name: Optional[str] = Field(default=None, description="Optional custom display name in GUI library"),
    ) -> Dict[str, Any]:
        """Register a VM in the graphical library."""
        start = time.perf_counter()
        try:
            path = Path(vmx_path).resolve()
            inventory_manager.register_vm(path, display_name=display_name)
            data = {
                "success": True,
                "vmx_path": str(path),
                "display_name": display_name or path.stem,
                "message": f"Successfully registered '{path.name}' into VMware Workstation library.",
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_register", {"vmx_path": vmx_path, "display_name": display_name}, duration, True, data)
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_register", {"vmx_path": vmx_path}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_unregister",
        description="Remove a virtual machine from the VMware Workstation GUI library without deleting any disk files.",
    )
    async def vm_unregister(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Unregister a VM from the graphical library."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            unregistered = inventory_manager.unregister_vm(vmx_path)
            data = {
                "success": True,
                "vmx_path": str(vmx_path),
                "unregistered": unregistered,
                "message": f"Unregistered {vmx_path.name} from GUI inventory.",
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_unregister", {"identifier": identifier}, duration, True, data)
            return data
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_unregister", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_create",
        description="Create and provision a new virtual machine from scratch with hardware version 22 and registered disk.",
    )
    async def vm_create(
        name: str = Field(description="Display name of the new virtual machine"),
        guest_os: str = Field(default="ubuntu-64", description="Guest OS type (e.g. ubuntu-64, other6xlinux-64, windows11-64)"),
        target_dir: Optional[str] = Field(default=None, description="Optional directory path for VM files"),
        vcpus: int = Field(default=2, description="Number of virtual CPUs (default: 2)"),
        memory_mb: int = Field(default=2048, description="Memory in megabytes (default: 2048)"),
        disk_size_gb: int = Field(default=20, description="Virtual disk capacity in GB (default: 20)"),
        firmware: str = Field(default="efi", description="Boot firmware: 'efi' or 'bios' (default: efi)"),
    ) -> Dict[str, Any]:
        """Provision a brand new VM."""
        start = time.perf_counter()
        try:
            target_path = Path(target_dir).resolve() if target_dir else None
            res = await ProvisioningEngine.create_vm(
                name=name,
                guest_os=guest_os,
                target_dir=target_path,
                vcpus=vcpus,
                memory_mb=memory_mb,
                disk_size_gb=disk_size_gb,
                firmware=firmware,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_create", {"name": name, "guest_os": guest_os}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_create", {"name": name}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_clone",
        description="Clone an existing VM to create a full independent copy or a lightweight linked clone.",
    )
    async def vm_clone(
        source: str = Field(description="Source VM identifier or .vmx path"),
        destination_vmx: str = Field(description="Full path to target .vmx destination"),
        clone_type: str = Field(default="full", description="'full' (independent copy) or 'linked' (fast, snapshot-based)"),
        snapshot_name: Optional[str] = Field(default=None, description="Snapshot base name (required if clone_type is 'linked')"),
        clone_name: Optional[str] = Field(default=None, description="Optional custom display name for the clone"),
    ) -> Dict[str, Any]:
        """Clone an existing VM."""
        start = time.perf_counter()
        try:
            src_path = VMResolver.resolve_vmx(source)
            dst_path = Path(destination_vmx).resolve()
            res = await ProvisioningEngine.clone_vm(
                source_vmx=src_path,
                dest_vmx=dst_path,
                clone_type=clone_type,
                snapshot_name=snapshot_name,
                clone_name=clone_name,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_clone", {"source": source, "destination": destination_vmx, "type": clone_type}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_clone", {"source": source}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_delete",
        description="Permanently delete a virtual machine and its disk files. Requires explicit confirmation safety token.",
    )
    async def vm_delete(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        confirm_destruction: bool = Field(default=False, description="Must be explicitly set to True to confirm deletion"),
        target_name_match: Optional[str] = Field(default=None, description="Must match the VM's display name to confirm target"),
    ) -> Dict[str, Any]:
        """Safely delete a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await ProvisioningEngine.delete_vm(
                vmx_path=vmx_path,
                confirm_destruction=confirm_destruction,
                target_name_match=target_name_match,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_delete", {"identifier": identifier, "confirmed": confirm_destruction}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_delete", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise
