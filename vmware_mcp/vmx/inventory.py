"""
VMware Workstation GUI Inventory Manager (inventory.vmls).
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional
import uuid

from vmware_mcp.logging import logger
from vmware_mcp.vmx.parser import VMXParser


class InventoryManager:
    """Manages the VMware Workstation GUI inventory registry (inventory.vmls)."""

    DEFAULT_INVENTORY_PATH = Path.home() / "AppData" / "Roaming" / "VMware" / "inventory.vmls"
    LINUX_INVENTORY_PATH = Path.home() / ".vmware" / "inventory.vmls"
    DARWIN_INVENTORY_PATH = Path.home() / "Library" / "Application Support" / "VMware Fusion" / "vmInventory"

    @classmethod
    def get_default_inventory_path(cls) -> Path:
        """Resolve the active inventory file based on platform and file existence."""
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_path = get_hypervisor_adapter().get_inventory_path()
        if hyp_path.is_file():
            return hyp_path
        if cls.DARWIN_INVENTORY_PATH.is_file():
            return cls.DARWIN_INVENTORY_PATH
        if cls.LINUX_INVENTORY_PATH.is_file():
            return cls.LINUX_INVENTORY_PATH
        if cls.DEFAULT_INVENTORY_PATH.is_file():
            return cls.DEFAULT_INVENTORY_PATH
        return hyp_path

    def __init__(self, inventory_path: Optional[Path] = None):
        self.inventory_path = inventory_path or self.get_default_inventory_path()

    def list_inventory(self) -> List[Dict[str, Any]]:
        """Parse all registered virtual machines in inventory.vmls."""
        if not self.inventory_path.is_file():
            return []

        entries = VMXParser.parse_file(self.inventory_path)
        items: Dict[str, Dict[str, Any]] = {}

        # Collect vmlist<N> keys
        vmlist_pattern = re.compile(r"^vmlist(\d+)\.(.+)$")
        for k, v in entries.items():
            m = vmlist_pattern.match(k)
            if m:
                idx, field = m.group(1), m.group(2)
                if idx not in items:
                    items[idx] = {"index": int(idx)}
                items[idx][field] = v

        result: List[Dict[str, Any]] = []
        for idx in sorted(items.keys(), key=int):
            data = items[idx]
            config_path = data.get("config", "").strip()
            if config_path:
                norm_path = Path(config_path)
                result.append({
                    "item_id": data.get("ItemID", str(idx)),
                    "display_name": data.get("DisplayName", norm_path.stem),
                    "vmx_path": str(norm_path),
                    "uuid": data.get("UUID", ""),
                    "state": data.get("State", "normal"),
                    "exists_on_disk": norm_path.is_file(),
                })

        return result

    def find_by_name(self, name: str) -> Optional[Dict[str, Any]]:
        """Look up inventory record by display name (case-insensitive)."""
        name_lower = name.lower()
        for item in self.list_inventory():
            if item["display_name"].lower() == name_lower:
                return item
        return None

    def find_by_path(self, path: Path) -> Optional[Dict[str, Any]]:
        """Look up inventory record by normalized VMX or .vmwarevm bundle path."""
        norm_target = path.resolve()
        for item in self.list_inventory():
            item_path = Path(item["vmx_path"]).resolve()
            if item_path == norm_target:
                return item
            if norm_target.suffix.lower() == ".vmwarevm" and item_path.parent == norm_target:
                return item
        return None

    def register_vm(self, vmx_path: Path, display_name: Optional[str] = None) -> bool:
        """Register a virtual machine into inventory."""
        target_path = vmx_path
        if target_path.is_dir() and target_path.suffix.lower() == ".vmwarevm":
            from vmware_mcp.hypervisor.fusion_macos import FusionMacOSBackend
            target_path = FusionMacOSBackend().resolve_vmx_from_bundle(target_path)

        if not target_path.is_file():
            raise FileNotFoundError(f"Cannot register non-existent VMX file: {target_path}")

        # If already registered, return True
        existing = self.find_by_path(target_path)
        if existing:
            logger.debug(f"VM already registered in inventory: {target_path}")
            return True

        entries = VMXParser.parse_file(self.inventory_path) if self.inventory_path.is_file() else {".encoding": "UTF-8"}

        # Find first unused vmlist index
        used_indices = set()
        for k in entries.keys():
            m = re.match(r"^vmlist(\d+)\.", k)
            if m:
                used_indices.add(int(m.group(1)))

        new_idx = 0
        while new_idx in used_indices:
            new_idx += 1

        prefix = f"vmlist{new_idx}"
        resolved_name = display_name or vmx_path.stem
        vm_uuid = str(uuid.uuid4())

        entries[f"{prefix}.config"] = str(vmx_path.resolve())
        entries[f"{prefix}.DisplayName"] = resolved_name
        entries[f"{prefix}.ParentID"] = "0"
        entries[f"{prefix}.ItemID"] = str(new_idx)
        entries[f"{prefix}.SeqID"] = str(new_idx)
        entries[f"{prefix}.IsFavorite"] = "FALSE"
        entries[f"{prefix}.IsClone"] = "FALSE"
        entries[f"{prefix}.CfgVersion"] = "8"
        entries[f"{prefix}.State"] = "normal"
        entries[f"{prefix}.UUID"] = vm_uuid
        entries[f"{prefix}.IsCfgPathNormalized"] = "TRUE"

        # Update index count
        current_count = int(entries.get("index.count", "0"))
        entries[f"index{current_count}.id"] = str(vmx_path.resolve())
        entries[f"index{current_count}.hostID"] = "localhost"
        entries[f"index{current_count}.field.count"] = "1"
        entries[f"index{current_count}.field0.name"] = "guest"
        entries[f"index{current_count}.field0.value"] = "other"
        entries[f"index{current_count}.field0.default"] = "TRUE"
        entries["index.count"] = str(current_count + 1)

        self.inventory_path.parent.mkdir(parents=True, exist_ok=True)
        VMXParser.write_file(self.inventory_path, entries)
        logger.info(f"Registered VM '{resolved_name}' ({vmx_path}) in inventory index {new_idx}")
        return True

    def unregister_vm(self, vmx_path: Path) -> bool:
        """Unregister a virtual machine from inventory.vmls without deleting disk files."""
        if not self.inventory_path.is_file():
            return False

        entries = VMXParser.parse_file(self.inventory_path)
        norm_target = str(vmx_path.resolve()).lower()

        # Find matching vmlist prefix
        target_prefixes = []
        for k, v in entries.items():
            if k.endswith(".config") and str(Path(v).resolve()).lower() == norm_target:
                prefix = k.split(".")[0]
                target_prefixes.append(prefix)

        if not target_prefixes:
            return False

        # Remove keys matching prefix
        keys_to_remove = [k for k in entries.keys() if any(k.startswith(f"{p}.") for p in target_prefixes)]
        for k in keys_to_remove:
            del entries[k]

        VMXParser.write_file(self.inventory_path, entries)
        logger.info(f"Unregistered VM ({vmx_path}) from inventory")
        return True


# Global singleton instance
inventory_manager = InventoryManager()
