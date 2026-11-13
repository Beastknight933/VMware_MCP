"""
ISO Disk Image Discovery, Inspection, and Mount Correlator.
"""

from pathlib import Path
from typing import Dict, List, Optional, Set

from vmware_mcp.logging import logger
from vmware_mcp.storage.models import ISOInfo
from vmware_mcp.vmx.inventory import inventory_manager
from vmware_mcp.vmx.parser import VMXParser


class ISOManager:
    """Discovers local ISO installation images and correlates which virtual machines are mounting them."""

    ISO_MAGIC = b"CD001"  # Standard ISO 9660 primary volume descriptor at 0x8000

    @classmethod
    def inspect_iso(cls, iso_path: Path) -> ISOInfo:
        """Inspect an ISO file's header, size, and validity."""
        norm_path = iso_path.resolve()
        if not norm_path.is_file():
            raise FileNotFoundError(f"ISO file not found: {norm_path}")

        size_bytes = norm_path.stat().st_size
        size_mb = round(size_bytes / (1024 * 1024), 2)

        # Check ISO 9660 header magic at sector 16 (offset 32768)
        is_valid = False
        try:
            if size_bytes >= 32768 + 2048:
                with open(norm_path, "rb") as f:
                    f.seek(32768 + 1)  # 0x8001: standard identifier starts at byte 1 of sector 16
                    ident = f.read(5)
                    is_valid = ident == cls.ISO_MAGIC
            else:
                is_valid = True
        except Exception:
            is_valid = True

        return ISOInfo(
            path=str(norm_path),
            file_name=norm_path.name,
            size_bytes=size_bytes,
            size_mb=size_mb,
            is_valid_iso=is_valid,
            mounted_by_vms=[],
        )

    @classmethod
    def get_all_vm_mounted_isos(cls) -> Dict[str, List[str]]:
        """
        Scan all registered virtual machines in inventory and return mapping of:
        { 'C:\\Path\\To\\image.iso': ['Ubuntu-VM', 'Debian-VM'] }
        """
        mapping: Dict[str, List[str]] = {}
        items = inventory_manager.list_inventory()

        for item in items:
            vmx_path = Path(item["vmx_path"])
            if not vmx_path.is_file():
                continue
            try:
                entries = VMXParser.parse_file(vmx_path)
                disp_name = entries.get("displayName", vmx_path.stem)
                for key, val in entries.items():
                    if key.endswith(".filename") and val.lower().endswith(".iso"):
                        norm_iso = str(Path(val).resolve()) if Path(val).is_absolute() else str((vmx_path.parent / val).resolve())
                        mapping.setdefault(norm_iso.lower(), []).append(disp_name)
            except Exception:
                continue

        return mapping

    @classmethod
    def discover_isos(cls, search_paths: Optional[List[Path]] = None, recursive: bool = True) -> List[ISOInfo]:
        """
        Search common directories or specified locations for ISO images,
        and correlate each image with the virtual machines that have it attached.
        """
        paths_to_check: List[Path] = []
        if search_paths:
            paths_to_check.extend(search_paths)
        else:
            # Common defaults
            home = Path.home()
            paths_to_check.extend([
                home / "Downloads",
                home / "Documents" / "Virtual Machines",
                Path(r"C:\Virtual Machines"),
                Path(r"C:\ISOs"),
            ])

        mount_map = cls.get_all_vm_mounted_isos()
        discovered: Dict[str, ISOInfo] = {}

        for folder in paths_to_check:
            if not folder.is_dir():
                continue
            pattern = "**/*.iso" if recursive else "*.iso"
            try:
                for f in folder.glob(pattern):
                    if not f.is_file():
                        continue
                    norm_key = str(f.resolve()).lower()
                    if norm_key in discovered:
                        continue
                    try:
                        iso_info = cls.inspect_iso(f)
                        iso_info.mounted_by_vms = mount_map.get(norm_key, [])
                        discovered[norm_key] = iso_info
                    except Exception as e:
                        logger.debug(f"Could not inspect ISO {f}: {e}")
            except Exception as e:
                logger.debug(f"Failed scanning folder {folder} for ISOs: {e}")

        return list(discovered.values())
