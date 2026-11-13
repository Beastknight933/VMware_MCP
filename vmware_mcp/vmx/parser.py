"""
In-Memory VMX Parser, Serializer, and Hardware Topology Extractor.
"""

from pathlib import Path
import re
import shutil
import tempfile
from typing import Any, Dict, List, Optional

from vmware_mcp.logging import logger


class CaseInsensitiveDict(dict):
    """
    Dictionary with case-insensitive key lookups while preserving original key casing.
    Essential for VMware VMX files where keys like 'guestOS', 'virtualHW.version',
    and 'sound.virtualDev' may be accessed in varied casing.
    """

    def __init__(self, *args, **kwargs):
        super().__init__()
        self._lower_map: Dict[str, str] = {}
        self.update(*args, **kwargs)

    def __setitem__(self, key: Any, value: Any) -> None:
        key_str = str(key)
        existing_key = self._lower_map.get(key_str.lower())
        if existing_key and existing_key != key_str:
            super().__delitem__(existing_key)
        self._lower_map[key_str.lower()] = key_str
        super().__setitem__(key_str, value)

    def __getitem__(self, key: Any) -> Any:
        real_key = self._lower_map.get(str(key).lower())
        if real_key is not None:
            return super().__getitem__(real_key)
        raise KeyError(key)

    def __delitem__(self, key: Any) -> None:
        real_key = self._lower_map.pop(str(key).lower(), None)
        if real_key is not None:
            super().__delitem__(real_key)
        else:
            raise KeyError(key)

    def __contains__(self, key: object) -> bool:
        return str(key).lower() in self._lower_map

    def get(self, key: Any, default: Any = None) -> Any:
        real_key = self._lower_map.get(str(key).lower())
        if real_key is not None:
            return super().get(real_key, default)
        return default

    def pop(self, key: Any, default: Any = ...) -> Any:
        real_key = self._lower_map.pop(str(key).lower(), None)
        if real_key is not None:
            return super().pop(real_key)
        if default is not ...:
            return default
        raise KeyError(key)

    def update(self, *args, **kwargs) -> None:
        if args:
            if hasattr(args[0], "items"):
                for k, v in args[0].items():
                    self[k] = v
            else:
                for k, v in args[0]:
                    self[k] = v
        for k, v in kwargs.items():
            self[k] = v

    def copy(self) -> "CaseInsensitiveDict":
        return CaseInsensitiveDict(self)


class VMXParser:
    """Safely parses and serializes VMware .vmx configuration dictionaries."""

    LINE_PATTERN = re.compile(r'^\s*([a-zA-Z0-9_\.:\-]+)\s*=\s*"(.*)"\s*$|^\s*([a-zA-Z0-9_\.:\-]+)\s*=\s*([^"\s]+)\s*$')

    @classmethod
    def parse_file(cls, path: Path) -> CaseInsensitiveDict:
        """Read and parse a VMX file into a case-insensitive key-value dictionary."""
        entries = CaseInsensitiveDict()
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
