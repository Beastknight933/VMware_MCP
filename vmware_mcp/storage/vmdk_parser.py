"""
VMDK Descriptor Parser and Extent Analyzer for VMware Virtual Disks.
Supports standalone text descriptors and monolithic sparse embedded descriptors.
"""

from pathlib import Path
import re
import struct
from typing import Dict, List, Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.storage.models import ExtentInfo, VMDKInfo


class VMDKParser:
    """Parses VMware Virtual Disk (.vmdk) headers, CIDs, extents, and geometry."""

    SPARSE_MAGIC = b"KDMV"  # 0x564d444b (VMDK) in little-endian

    @classmethod
    def _extract_descriptor_text(cls, path: Path) -> str:
        """
        Extract the plaintext descriptor from either a text .vmdk file
        or a binary monolithicSparse .vmdk file with an embedded header.
        """
        if not path.is_file():
            raise FileNotFoundError(f"VMDK file not found: {path}")

        # Read first 4KB to inspect format
        with open(path, "rb") as f:
            header_bytes = f.read(4096)

        # Check if plain text descriptor
        if b"# Disk DescriptorFile" in header_bytes or b"#DDB" in header_bytes:
            # Plain text file or text at beginning
            return header_bytes.decode("utf-8", errors="replace")

        # Check if monolithic sparse binary header
        if header_bytes.startswith(cls.SPARSE_MAGIC):
            # Monolithic sparse header structure (VMware VMDK Spec):
            # offset 0: magic (4 bytes)
            # offset 4: version (4 bytes uint32)
            # offset 8: flags (4 bytes uint32)
            # offset 12: capacity (8 bytes uint64 sectors)
            # offset 20: grainSize (8 bytes uint64 sectors)
            # offset 28: descriptorOffset (8 bytes uint64 sectors)
            # offset 36: descriptorSize (8 bytes uint64 sectors)
            try:
                desc_offset_sectors, desc_size_sectors = struct.unpack_from("<QQ", header_bytes, 28)
                desc_byte_offset = desc_offset_sectors * 512
                desc_byte_len = desc_size_sectors * 512
                if desc_byte_len == 0 or desc_byte_len > 10 * 1024 * 1024:
                    desc_byte_len = 65536  # Safe fallback 64KB

                with open(path, "rb") as f:
                    f.seek(desc_byte_offset)
                    raw_desc = f.read(desc_byte_len)

                desc_text = raw_desc.decode("utf-8", errors="replace")
                if "# Disk DescriptorFile" in desc_text:
                    return desc_text
            except Exception as e:
                logger.debug(f"Failed to read binary sparse descriptor table: {e}")

        # Final fallback: search for descriptor magic in the first 64KB
        with open(path, "rb") as f:
            chunk = f.read(65536)
            idx = chunk.find(b"# Disk DescriptorFile")
            if idx != -1:
                return chunk[idx:].decode("utf-8", errors="replace")

        raise VMwareMCPError(
            message=f"File '{path.name}' is not a valid VMware Virtual Disk descriptor.",
            code="ERR_INVALID_VMDK_DESCRIPTOR",
            category="STORAGE",
        )

    @classmethod
    def parse_file(cls, vmdk_path: Path) -> VMDKInfo:
        """Parse complete VMDK metadata from a .vmdk file path."""
        norm_path = vmdk_path.resolve()
        desc_text = cls._extract_descriptor_text(norm_path)
        return cls.parse_text(desc_text, norm_path)

    @classmethod
    def parse_text(cls, desc_text: str, file_path: Path) -> VMDKInfo:
        """Parse descriptor text into a structured VMDKInfo model."""
        # 1. Basic properties
        cid_m = re.search(r"^\s*CID\s*=\s*([0-9a-fA-F]+)", desc_text, re.MULTILINE)
        cid = cid_m.group(1).lower() if cid_m else "00000000"

        pcid_m = re.search(r"^\s*parentCID\s*=\s*([0-9a-fA-F]+)", desc_text, re.MULTILINE)
        pcid = pcid_m.group(1).lower() if pcid_m else "ffffffff"

        type_m = re.search(r'^\s*createType\s*=\s*"([^"]+)"', desc_text, re.MULTILINE)
        create_type = type_m.group(1) if type_m else "monolithicSparse"

        hint_m = re.search(r'^\s*parentFileNameHint\s*=\s*"([^"]+)"', desc_text, re.MULTILINE)
        parent_hint = hint_m.group(1) if hint_m else None

        # 2. Extents
        extents: List[ExtentInfo] = []
        total_sectors = 0
        extent_pattern = re.compile(
            r'^\s*(RW|RDONLY)\s+(\d+)\s+([A-Za-z0-9_]+)\s+"([^"]+)"', re.MULTILINE
        )
        for m in extent_pattern.finditer(desc_text):
            access = m.group(1)
            sec = int(m.group(2))
            ext_type = m.group(3)
            fname = m.group(4)
            extents.append(
                ExtentInfo(
                    access=access,
                    size_sectors=sec,
                    extent_type=ext_type,
                    file_name=fname,
                )
            )
            total_sectors += sec

        # 3. DDB properties
        adapter_m = re.search(r'^\s*ddb\.adapterType\s*=\s*"([^"]+)"', desc_text, re.MULTILINE)
        adapter_type = adapter_m.group(1) if adapter_m else "lsilogic"

        uuid_m = re.search(r'^\s*ddb\.uuid\s*=\s*"([^"]+)"', desc_text, re.MULTILINE)
        uuid = uuid_m.group(1) if uuid_m else None

        hw_m = re.search(r'^\s*ddb\.virtualHWVersion\s*=\s*"([^"]+)"', desc_text, re.MULTILINE)
        hw_ver = hw_m.group(1) if hw_m else None

        geom: Dict[str, int] = {}
        for g_key in ("cylinders", "heads", "sectors"):
            gm = re.search(rf'^\s*ddb\.geometry\.{g_key}\s*=\s*"(\d+)"', desc_text, re.MULTILINE)
            if gm:
                geom[g_key] = int(gm.group(1))

        # Sector conversion: 1 sector = 512 bytes
        cap_bytes = total_sectors * 512
        cap_gb = round(cap_bytes / (1024 ** 3), 2)
        has_parent = pcid != "ffffffff"

        # Check if delta disk by naming convention or parent
        is_delta = has_parent or bool(re.search(r"-\d{6}\.vmdk$", file_path.name, re.IGNORECASE))

        return VMDKInfo(
            path=str(file_path),
            file_name=file_path.name,
            create_type=create_type,
            capacity_sectors=total_sectors,
            capacity_bytes=cap_bytes,
            capacity_gb=cap_gb,
            adapter_type=adapter_type,
            cid=cid,
            parent_cid=pcid,
            has_parent=has_parent,
            parent_filename_hint=parent_hint,
            extents=extents,
            geometry=geom,
            uuid=uuid,
            is_delta=is_delta,
            hardware_version=hw_ver,
        )
