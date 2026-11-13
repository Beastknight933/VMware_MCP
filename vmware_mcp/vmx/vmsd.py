"""
VMware Snapshot Database (.vmsd) Parser, Hierarchy Builder, and Renamer.
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.logging import logger
from vmware_mcp.vmx.parser import VMXParser


class VMSDManager:
    """Parses and manages snapshot metadata stored in the VM snapshot database (.vmsd)."""

    @classmethod
    def get_vmsd_path(cls, vmx_path: Path) -> Path:
        """Resolve the corresponding .vmsd file path for a .vmx file."""
        return vmx_path.with_suffix(".vmsd")

    @classmethod
    def parse_snapshots(cls, vmx_path: Path) -> List[Dict[str, Any]]:
        """Parse snapshot records and build tree hierarchy from .vmsd."""
        vmsd_path = cls.get_vmsd_path(vmx_path)
        if not vmsd_path.is_file():
            return []

        entries = VMXParser.parse_file(vmsd_path)
        num_snapshots = int(entries.get("snapshot.numSnapshots", "0"))
        current_uid = entries.get("snapshot.current", "")

        snapshots_by_uid: Dict[str, Dict[str, Any]] = {}

        # Scan snapshot<N> entries
        pattern = re.compile(r"^snapshot(\d+)\.(.+)$")
        raw_items: Dict[str, Dict[str, str]] = {}
        for k, v in entries.items():
            m = pattern.match(k)
            if m:
                idx, field = m.group(1), m.group(2)
                if idx not in raw_items:
                    raw_items[idx] = {}
                raw_items[idx][field] = v

        for idx, item in raw_items.items():
            uid = item.get("uid", str(idx))
            display_name = item.get("displayName", f"Snapshot {uid}")
            desc = item.get("description", "")
            parent_uid = item.get("parent", "-1")
            filename = item.get("filename", "")

            snapshots_by_uid[uid] = {
                "uid": uid,
                "name": display_name,
                "description": desc,
                "parent_uid": parent_uid if parent_uid != "-1" else None,
                "filename": filename,
                "is_current": uid == current_uid,
                "children": [],
            }

        # Build tree relationships
        root_nodes = []
        for uid, snap in snapshots_by_uid.items():
            parent_id = snap["parent_uid"]
            if parent_id and parent_id in snapshots_by_uid:
                snapshots_by_uid[parent_id]["children"].append(snap)
            else:
                root_nodes.append(snap)

        return list(snapshots_by_uid.values())

    @classmethod
    def rename_snapshot(
        cls,
        vmx_path: Path,
        current_name: str,
        new_name: str,
        new_description: Optional[str] = None,
    ) -> bool:
        """Update snapshot display name and description in the .vmsd file."""
        vmsd_path = cls.get_vmsd_path(vmx_path)
        if not vmsd_path.is_file():
            return False

        entries = VMXParser.parse_file(vmsd_path)
        target_prefix = None

        for k, v in entries.items():
            if k.endswith(".displayName") and v.strip() == current_name.strip():
                target_prefix = k.rsplit(".", 1)[0]
                break

        if not target_prefix:
            logger.warning(f"Snapshot with name '{current_name}' not found in {vmsd_path}")
            return False

        entries[f"{target_prefix}.displayName"] = new_name
        if new_description is not None:
            entries[f"{target_prefix}.description"] = new_description

        VMXParser.write_file(vmsd_path, entries)
        logger.info(f"Renamed snapshot '{current_name}' -> '{new_name}' in {vmsd_path}")
        return True
