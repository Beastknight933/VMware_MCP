"""
In-Memory VMX Parser, Serializer, and Hardware Topology Extractor.
"""

from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Dict, List, Optional

from vmware_mcp.logging import logger


class VMXParser:
    """Safely parses and serializes VMware .vmx configuration dictionaries."""

    LINE_PATTERN = re.compile(r'^\s*([a-zA-Z0-9_\.:\-]+)\s*=\s*"(.*)"\s*$|^\s*([a-zA-Z0-9_\.:\-]+)\s*=\s*([^"\s]+)\s*$')

    @classmethod
    def parse_file(cls, path: Path) -> Dict[str, str]:
        """Read and parse a VMX file into a flat key-value dictionary."""
        entries: Dict[str, str] = {}
        if not path.is_file():
            raise FileNotFoundError(f"VMX file does not exist: {path}")

        # Multi-encoding reading
        content = None
        for enc in ("utf-8-sig", "utf-8", "cp1252", "latin-1"):
            try:
                content = path.read_text(encoding=enc)
                break
            except UnicodeDecodeError:
                continue

        if content is None:
            content = path.read_text(encoding="utf-8", errors="replace")

        for line in content.splitlines():
            line = line.strip()
            if not line or line.startswith("#"):
                continue
            m = cls.LINE_PATTERN.match(line)
            if m:
                k = m.group(1) or m.group(3)
                v = m.group(2) if m.group(1) else m.group(4)
                entries[k] = v or ""

        return entries

    @classmethod
    def write_file(cls, path: Path, entries: Dict[str, str], make_backup: bool = True) -> None:
        """Atomically write dictionary to VMX file using temporary file and atomic replace."""
        if make_backup and path.is_file():
            bak_path = path.with_suffix(".vmx.bak")
            try:
                shutil.copy2(path, bak_path)
            except OSError as e:
                logger.warning(f"Could not create VMX backup {bak_path}: {e}")

        # Ensure .encoding header is present
        sorted_keys = sorted(entries.keys())
        if ".encoding" in entries:
            sorted_keys.remove(".encoding")
            sorted_keys.insert(0, ".encoding")

        lines = []
        for k in sorted_keys:
            v = entries[k]
            lines.append(f'{k} = "{v}"')

        # Write to temp file in same directory for atomic rename
        temp_dir = path.parent
        with tempfile.NamedTemporaryFile("w", dir=temp_dir, delete=False, encoding="utf-8") as tf:
            tf.write("\n".join(lines) + "\n")
            temp_name = tf.name

        try:
            shutil.move(temp_name, path)
        except OSError:
            # Fallback for Windows if target exists
            if path.exists():
                path.unlink()
            shutil.move(temp_name, path)

    @classmethod
    def extract_topology(cls, entries: Dict[str, str]) -> Dict[str, Any]:
        """Extract structured virtual hardware specifications from VMX dictionary."""
        display_name = entries.get("displayName", entries.get("nvram", "Unknown VM").replace(".nvram", ""))
        guest_os = entries.get("guestOS", "unknown")
        hw_version = entries.get("virtualHW.version", "unknown")
        num_vcpus = int(entries.get("numvcpus", "1"))
        cores_per_socket = int(entries.get("cpuid.coresPerSocket", "1"))
        memory_mb = int(entries.get("memsize", "1024"))
        firmware = entries.get("firmware", "bios").lower()

        # Encryption detection
        is_encrypted = "encryption.keySafe" in entries or "encryption.data" in entries

        # Network adapters
        nics: List[Dict[str, str]] = []
        for i in range(10):
            prefix = f"ethernet{i}"
            if entries.get(f"{prefix}.present", "").upper() == "TRUE":
                nics.append({
                    "device": prefix,
                    "type": entries.get(f"{prefix}.connectionType", "nat"),
                    "virtual_dev": entries.get(f"{prefix}.virtualDev", "e1000"),
                    "mac_address": entries.get(f"{prefix}.generatedAddress", entries.get(f"{prefix}.address", "")),
                    "start_connected": entries.get(f"{prefix}.startConnected", "TRUE").upper() == "TRUE",
                })

        # Disks and CD-ROMs
        disks: List[Dict[str, str]] = []
        for prefix in ("scsi0:", "sata0:", "nvme0:", "ide0:", "ide1:"):
            for unit in range(4):
                node = f"{prefix}{unit}"
                if entries.get(f"{node}.present", "").upper() == "TRUE":
                    filename = entries.get(f"{node}.fileName", "")
                    dev_type = entries.get(f"{node}.deviceType", "disk")
                    disks.append({
                        "node": node,
                        "file_name": filename,
                        "device_type": dev_type,
                        "mode": entries.get(f"{node}.mode", "persistent"),
                    })

        return {
            "display_name": display_name,
            "guest_os": guest_os,
            "hardware_version": hw_version,
            "num_vcpus": num_vcpus,
            "cores_per_socket": cores_per_socket,
            "memory_mb": memory_mb,
            "firmware": firmware,
            "is_encrypted": is_encrypted,
            "network_adapters": nics,
            "disks": disks,
        }
