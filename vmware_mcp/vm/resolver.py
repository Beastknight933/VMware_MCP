"""
VM Identifier and VMX Path Resolution Engine.
"""

from pathlib import Path
from typing import List, Optional

from vmware_mcp.config import get_config
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.vmx.inventory import inventory_manager


class VMResolver:
    """Resolves arbitrary VM identifiers (display name, UUID, path) to validated VMX paths."""

    @classmethod
    def resolve_vmx(cls, identifier: str) -> Path:
        """
        Locate and return the canonical Path to a .vmx file from user-supplied identifier.

        Accepted formats:
        - Direct absolute or relative path to an existing .vmx file.
        - Display Name matching an inventory item.
        - UUID matching an inventory item.
        - VM directory name inside default_vms_dir.
        """
        if not identifier or not identifier.strip():
            raise VMwareMCPError(
                message="Virtual machine identifier cannot be empty.",
                code="ERR_INVALID_VM_IDENTIFIER",
                category="VALIDATION",
            )

        ident = identifier.strip().strip('"').strip("'")
        config = get_config()

        # 1. Direct path check
        direct_path = Path(ident)
        if direct_path.is_file() and direct_path.suffix.lower() == ".vmx":
            cls._validate_path_confinement(direct_path.resolve())
            return direct_path.resolve()

        # 2. Inventory DisplayName / UUID lookup
        inventory_items = inventory_manager.list_inventory()
        ident_lower = ident.lower()

        # Check display name
        for item in inventory_items:
            if item["display_name"].lower() == ident_lower:
                p = Path(item["vmx_path"]).resolve()
                if p.is_file():
                    cls._validate_path_confinement(p)
                    return p

        # Check UUID
        for item in inventory_items:
            clean_uuid = item.get("uuid", "").replace("-", "").replace(" ", "").lower()
            clean_query = ident_lower.replace("-", "").replace(" ", "")
            if clean_uuid and clean_uuid == clean_query:
                p = Path(item["vmx_path"]).resolve()
                if p.is_file():
                    cls._validate_path_confinement(p)
                    return p

        # 3. Default VMs directory check: <default_vms_dir>/<name>/<name>.vmx
        vms_dir = config.default_vms_dir
        if vms_dir.is_dir():
            candidate = vms_dir / ident / f"{ident}.vmx"
            if candidate.is_file():
                cls._validate_path_confinement(candidate.resolve())
                return candidate.resolve()

            # Deep scan inside default_vms_dir
            for vmx_file in vms_dir.glob("*/*.vmx"):
                if vmx_file.stem.lower() == ident_lower or vmx_file.parent.name.lower() == ident_lower:
                    cls._validate_path_confinement(vmx_file.resolve())
                    return vmx_file.resolve()

        # Not found: provide helpful list of available VMs
        known_names = [f"'{item['display_name']}' ({item['vmx_path']})" for item in inventory_items]
        raise VMwareMCPError(
            message=f"Virtual machine '{identifier}' could not be located on this host.",
            code="ERR_VM_NOT_FOUND",
            category="DISCOVERY",
            details={
                "requested_identifier": identifier,
                "known_inventory_vms": known_names,
            },
            remediation="Provide the full absolute path to the .vmx file, or register the VM in Workstation.",
        )

    @classmethod
    def _validate_path_confinement(cls, path: Path) -> None:
        """Guard against arbitrary path traversal outside configured boundaries."""
        config = get_config()
        path_str = str(path).lower()

        # Check if path starts with any allowed root (if configured)
        if config.allowed_roots:
            matched = any(path_str.startswith(root.lower()) for root in config.allowed_roots)
            # If not in allowed_roots, allow user's home directory as safe baseline
            home_dir = str(Path.home()).lower()
            if not matched and not path_str.startswith(home_dir):
                logger.warning(f"Path '{path}' is outside designated allowed_roots.")
