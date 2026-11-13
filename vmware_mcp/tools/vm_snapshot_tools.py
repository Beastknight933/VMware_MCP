"""
Virtual Machine Snapshot Lifecycle and Hierarchy Tools.
"""

import time
from typing import Any, Dict, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vm.snapshot import SnapshotEngine


def register_snapshot_tools(server: Any) -> None:
    """Register snapshot management and hierarchy tools."""

    @server.tool(
        name="vm_snapshot_list",
        description="List all snapshots for a virtual machine, including the snapshot tree hierarchy, timestamps, and descriptions.",
    )
    async def vm_snapshot_list(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List snapshots and hierarchy."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await SnapshotEngine.list_snapshots(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_list", {"identifier": identifier}, duration, True, {"total": res.get("total_snapshots", 0)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_list", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_snapshot_create",
        description="Create a point-in-time snapshot of the virtual machine state and memory.",
    )
    async def vm_snapshot_create(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        name: str = Field(description="Name for the new snapshot (no slashes)"),
        description: Optional[str] = Field(default=None, description="Optional descriptive note for the snapshot"),
    ) -> Dict[str, Any]:
        """Take a snapshot."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await SnapshotEngine.create_snapshot(vmx_path, name=name, description=description)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_create", {"identifier": identifier, "name": name}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_create", {"identifier": identifier, "name": name}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_snapshot_revert",
        description="Revert virtual machine state to a designated snapshot, discarding state changes since the snapshot.",
    )
    async def vm_snapshot_revert(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        name: str = Field(description="Exact snapshot name to revert to"),
    ) -> Dict[str, Any]:
        """Revert to snapshot."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await SnapshotEngine.revert_snapshot(vmx_path, name=name)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_revert", {"identifier": identifier, "name": name}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_revert", {"identifier": identifier, "name": name}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_snapshot_delete",
        description="Delete a virtual machine snapshot and merge its delta disk tree back into parent storage.",
    )
    async def vm_snapshot_delete(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        name: str = Field(description="Exact snapshot name to delete"),
        and_delete_children: bool = Field(default=False, description="Whether to delete child snapshots recursively"),
    ) -> Dict[str, Any]:
        """Delete a snapshot."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await SnapshotEngine.delete_snapshot(vmx_path, name=name, and_delete_children=and_delete_children)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_delete", {"identifier": identifier, "name": name}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_delete", {"identifier": identifier, "name": name}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_snapshot_rename",
        description="Rename an existing snapshot title or update its description without modifying disk data.",
    )
    async def vm_snapshot_rename(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        current_name: str = Field(description="Current name of the snapshot"),
        new_name: str = Field(description="New title for the snapshot"),
        new_description: Optional[str] = Field(default=None, description="Optional updated description"),
    ) -> Dict[str, Any]:
        """Rename a snapshot."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await SnapshotEngine.rename_snapshot(vmx_path, current_name=current_name, new_name=new_name, new_description=new_description)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_rename", {"identifier": identifier, "current": current_name, "new": new_name}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_snapshot_rename", {"identifier": identifier, "current": current_name, "new": new_name}, duration, False, error={"message": str(e)})
            raise
