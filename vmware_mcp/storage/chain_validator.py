"""
Snapshot Delta and VMDK Dependency Chain Integrity Validator.
Verifies CID -> parentCID linkages and blocks destructive actions on dependent parent disks.
"""

from pathlib import Path
from typing import Dict, List, Optional, Set

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.storage.models import DiskChainInfo, DiskChainLink, VMDKInfo
from vmware_mcp.storage.vmdk_parser import VMDKParser


class DiskChainValidator:
    """Inspects and validates snapshot delta hierarchies and disk dependency chains."""

    @classmethod
    def build_chain(cls, leaf_vmdk: Path) -> DiskChainInfo:
        """
        Traverse upwards from a leaf delta VMDK to the root parent disk.
        Returns the complete ordered chain and flags any missing files or broken CIDs.
        """
        curr_path = leaf_vmdk.resolve()
        visited: Set[Path] = set()
        vmdks: List[VMDKInfo] = []
        issues: List[str] = []

        while curr_path:
            if curr_path in visited:
                issues.append(f"Circular disk chain loop detected at {curr_path.name}")
                break
            visited.add(curr_path)

            if not curr_path.is_file():
                issues.append(f"Chain link file missing from disk: {curr_path}")
                break

            try:
                info = VMDKParser.parse_file(curr_path)
                vmdks.append(info)
            except Exception as e:
                issues.append(f"Failed to parse VMDK header at {curr_path.name}: {e}")
                break

            if not info.has_parent:
                # Reached base root disk
                break

            # Find parent path
            hint = info.parent_filename_hint
            if hint:
                parent_path = (curr_path.parent / hint).resolve()
            else:
                issues.append(f"Delta disk {curr_path.name} has parentCID {info.parent_cid} but no parentFileNameHint.")
                break

            curr_path = parent_path

        # Order list from root (depth 0) to leaf
        ordered_vmdks = list(reversed(vmdks))
        links: List[DiskChainLink] = []
        is_valid = len(issues) == 0

        for i, info in enumerate(ordered_vmdks):
            link_valid = True
            if i > 0:
                parent_info = ordered_vmdks[i - 1]
                if info.parent_cid.lower() != parent_info.cid.lower():
                    link_valid = False
                    is_valid = False
                    issues.append(
                        f"CID Mismatch: Disk '{info.file_name}' expects parentCID '{info.parent_cid}', "
                        f"but parent '{parent_info.file_name}' has CID '{parent_info.cid}'."
                    )

            links.append(
                DiskChainLink(
                    depth=i,
                    vmdk_path=info.path,
                    cid=info.cid,
                    parent_cid=info.parent_cid,
                    file_exists=Path(info.path).is_file(),
                    is_valid_link=link_valid,
                )
            )

        root_name = ordered_vmdks[0].file_name if ordered_vmdks else leaf_vmdk.name
        return DiskChainInfo(
            root_vmdk=str(ordered_vmdks[0].path) if ordered_vmdks else str(leaf_vmdk),
            leaf_vmdk=str(leaf_vmdk),
            chain_length=len(links),
            links=links,
            is_valid=is_valid,
            issues=issues,
        )

    @classmethod
    def check_dependent_children(cls, target_vmdk: Path, search_dir: Optional[Path] = None) -> List[Path]:
        """
        Scan a directory (or the VM directory) to detect if any child snapshots depend on target_vmdk.
        """
        norm_target = target_vmdk.resolve()
        folder = search_dir or norm_target.parent

        children: List[Path] = []
        target_name = norm_target.name.lower()

        try:
            target_info = VMDKParser.parse_file(norm_target)
            target_cid = target_info.cid.lower()
        except Exception:
            target_cid = None

        for vmdk_file in folder.glob("*.vmdk"):
            if vmdk_file.resolve() == norm_target:
                continue
            try:
                info = VMDKParser.parse_file(vmdk_file)
                if not info.has_parent:
                    continue

                hint = (info.parent_filename_hint or "").lower()
                hint_name = Path(hint).name if hint else ""

                if hint_name == target_name or (target_cid and info.parent_cid.lower() == target_cid):
                    children.append(vmdk_file)
            except Exception:
                continue

        return children

    @classmethod
    def validate_safe_mutation(cls, vmdk_path: Path, action: str = "expand") -> None:
        """
        Validate that a VMDK can be safely modified, expanded, or converted without
        corrupting active snapshot delta chains.
        """
        norm_vmdk = vmdk_path.resolve()
        children = cls.check_dependent_children(norm_vmdk)
        if children:
            child_names = ", ".join(c.name for c in children)
            raise VMwareMCPError(
                message=(
                    f"Safety Violation: Cannot {action} '{norm_vmdk.name}'. "
                    f"One or more snapshot delta disks depend on it ({child_names}). "
                    f"Modifying a parent disk invalidates child snapshot chains."
                ),
                code="ERR_CHAIN_DEPENDENCY_VIOLATION",
                category="STORAGE",
                remediation="Consolidate or delete snapshots before mutating the base disk.",
            )
