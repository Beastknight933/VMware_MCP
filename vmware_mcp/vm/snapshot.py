"""
Virtual Machine Snapshot Lifecycle and Hierarchy Management Engine.
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vmx.vmsd import VMSDManager


class SnapshotEngine:
    """Manages creation, rollback, deletion, renaming, and tree hierarchy of snapshots."""

    @classmethod
    def _require_vmrun(cls) -> Path:
        env = EnvironmentDetector.detect()
        bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if not bin_info or not bin_info.exists:
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp_p = get_hypervisor_adapter().get_binary_path("vmrun")
            if hyp_p and hyp_p.is_file():
                return hyp_p
            raise VMwareMCPError("vmrun is required for snapshot operations.", code="ERR_VMRUN_MISSING")
        return bin_info.path

    @classmethod
    def _build_cmd(cls, subcommand: str, vmx_path: Path, *args: str) -> List[str]:
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        vmrun_bin = cls._require_vmrun()
        cmd = [str(vmrun_bin), "-T", target_flag, subcommand, str(vmx_path)]
        cmd.extend(args)
        return cmd

    @classmethod
    async def list_snapshots(cls, vmx_path: Path) -> Dict[str, Any]:
        """Enumerate snapshots and build hierarchical tree representation."""
        norm_path = vmx_path.resolve()

        cmd = cls._build_cmd("listSnapshots", norm_path, "showTree")
        res = await process_runner.run(cmd)

        raw_lines = [line.strip() for line in res.stdout.splitlines() if line.strip()]
        names: List[str] = []
        for line in raw_lines:
            if line.startswith("Total snapshots:"):
                continue
            # Remove tree prefix characters like |-, `--
            clean_name = re.sub(r"^[|\s\-`]+", "", line).strip()
            if clean_name:
                names.append(clean_name)

        # Parse detailed metadata from .vmsd
        vmsd_snapshots = VMSDManager.parse_snapshots(norm_path)

        return {
            "success": True,
            "vmx_path": str(norm_path),
            "total_snapshots": len(names),
            "snapshot_names": names,
            "hierarchy": vmsd_snapshots,
            "raw_tree": res.stdout.strip(),
            "method_used": "vmrun_listSnapshots_showTree",
        }

    @classmethod
    async def create_snapshot(
        cls,
        vmx_path: Path,
        name: str,
        description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Create a point-in-time virtual machine snapshot."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("create_snapshot", OperationType.MUTATE)

        vmrun_bin = cls._require_vmrun()
        norm_path = vmx_path.resolve()

        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Snapshot name cannot be empty.")
        if "/" in clean_name or "\\" in clean_name:
            raise ValueError("Snapshot name cannot contain slashes ('/' or '\\').")

        cmd = cls._build_cmd("snapshot", norm_path, clean_name)
        await process_runner.run(cmd, timeout=60.0, vmx_lock_target=str(norm_path), check=True)

        # If description is provided, update .vmsd record
        if description:
            VMSDManager.rename_snapshot(norm_path, clean_name, clean_name, new_description=description)

        # Verification check
        listing = await cls.list_snapshots(norm_path)
        verified = clean_name in listing["snapshot_names"]

        logger.info(f"Created snapshot '{clean_name}' for {norm_path.name}")
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "snapshot_name": clean_name,
            "description": description,
            "method_used": "vmrun_snapshot",
            "verified": verified,
        }

    @classmethod
    async def revert_snapshot(cls, vmx_path: Path, name: str) -> Dict[str, Any]:
        """Revert virtual machine state to a designated snapshot."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("revert_snapshot", OperationType.MUTATE)

        vmrun_bin = cls._require_vmrun()
        norm_path = vmx_path.resolve()
        clean_name = name.strip()

        cmd = cls._build_cmd("revertToSnapshot", norm_path, clean_name)
        res = await process_runner.run(cmd, timeout=60.0, vmx_lock_target=str(norm_path), check=True)

        logger.info(f"Reverted {norm_path.name} to snapshot '{clean_name}'")
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "reverted_to": clean_name,
            "method_used": "vmrun_revertToSnapshot",
            "verified": res.success,
        }

    @classmethod
    async def delete_snapshot(
        cls,
        vmx_path: Path,
        name: str,
        and_delete_children: bool = False,
        confirmation_token: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Delete a snapshot and merge delta disks."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        # Deleting snapshot trees is destructive
        PermissionController.check_permission(
            "delete_snapshot",
            OperationType.DESTRUCTIVE if and_delete_children else OperationType.MUTATE,
            confirmation_token="CONFIRM_DELETE" if not and_delete_children or confirmation_token == "CONFIRM_DELETE" else None,
        )

        vmrun_bin = cls._require_vmrun()
        norm_path = vmx_path.resolve()
        clean_name = name.strip()

        cmd = cls._build_cmd("deleteSnapshot", norm_path, clean_name)
        if and_delete_children:
            cmd.append("andDeleteChildren")

        await process_runner.run(cmd, timeout=120.0, vmx_lock_target=str(norm_path), check=True)

        # Verification check
        listing = await cls.list_snapshots(norm_path)
        verified = clean_name not in listing["snapshot_names"]

        logger.info(f"Deleted snapshot '{clean_name}' from {norm_path.name} (delete_children={and_delete_children})")
        return {
            "success": True,
            "vmx_path": str(norm_path),
            "deleted_snapshot": clean_name,
            "and_delete_children": and_delete_children,
            "method_used": "vmrun_deleteSnapshot",
            "verified": verified,
        }

    @classmethod
    async def rename_snapshot(
        cls,
        vmx_path: Path,
        current_name: str,
        new_name: str,
        new_description: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Rename an existing snapshot."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("rename_snapshot", OperationType.MUTATE)

        norm_path = vmx_path.resolve()
        success = VMSDManager.rename_snapshot(norm_path, current_name, new_name, new_description)

        if not success:
            raise VMwareMCPError(
                message=f"Snapshot '{current_name}' could not be renamed in {norm_path.name}.",
                code="ERR_SNAPSHOT_RENAME_FAILED",
            )

        return {
            "success": True,
            "vmx_path": str(norm_path),
            "old_name": current_name,
            "new_name": new_name,
            "new_description": new_description,
            "method_used": "vmsd_rename",
            "verified": True,
        }
