"""
Filesystem Detection and Binary Discovery for VMware Workstation.
"""

from dataclasses import dataclass
import os
from pathlib import Path
from typing import Dict, List, Optional

from vmware_mcp.config import get_config
from vmware_mcp.logging import logger


@dataclass
class VMwareBinaryInfo:
    """Metadata describing an identified VMware binary."""

    name: str
    path: Path
    exists: bool
    size_bytes: int
    executable: bool

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "path": str(self.path),
            "exists": self.exists,
            "size_bytes": self.size_bytes,
            "executable": self.executable,
        }


class FilesystemDetector:
    """Discovers VMware directories and inspects binary executables on the Windows host."""

    STANDARD_INSTALL_DIRS = [
        Path(r"C:\Program Files (x86)\VMware\VMware Workstation"),
        Path(r"C:\Program Files\VMware\VMware Workstation"),
    ]

    TARGET_BINARIES = [
        "vmrun.exe",
        "vmcli.exe",
        "dictTool.exe",
        "vmrest.exe",
        "vmware-vdiskmanager.exe",
        "vmss2core.exe",
        "mkisofs.exe",
        "7za.exe",
        "vnetlib64.exe",
        "vmware.exe",
        "vmware-kvm.exe",
    ]

    @classmethod
    def resolve_install_directory(
        cls,
        registry_path: Optional[Path] = None,
        override_path: Optional[Path] = None,
    ) -> Optional[Path]:
        """Determine the root VMware Workstation directory from candidates."""
        config = get_config()
        candidates: List[Path] = []

        if override_path:
            candidates.append(Path(override_path))
        if config.vmware_install_path:
            candidates.append(config.vmware_install_path)
        if registry_path:
            candidates.append(registry_path)
        candidates.extend(cls.STANDARD_INSTALL_DIRS)

        for candidate in candidates:
            if candidate and candidate.is_dir():
                # Validate by checking for at least vmware.exe or vmrun.exe
                if (candidate / "vmware.exe").is_file() or (candidate / "vmrun.exe").is_file():
                    logger.debug(f"Validated VMware installation directory: {candidate}")
                    return candidate

        return None

    @classmethod
    def inspect_binaries(cls, install_dir: Path) -> Dict[str, VMwareBinaryInfo]:
        """Scan directory for required VMware automation and support binaries."""
        results: Dict[str, VMwareBinaryInfo] = {}

        for binary_name in cls.TARGET_BINARIES:
            bin_path = install_dir / binary_name
            if bin_path.is_file():
                try:
                    size = bin_path.stat().st_size
                    is_exec = os.access(bin_path, os.X_OK)
                    results[binary_name] = VMwareBinaryInfo(
                        name=binary_name,
                        path=bin_path,
                        exists=True,
                        size_bytes=size,
                        executable=is_exec,
                    )
                except OSError as e:
                    logger.warning(f"Could not stat binary '{bin_path}': {e}")
                    results[binary_name] = VMwareBinaryInfo(
                        name=binary_name,
                        path=bin_path,
                        exists=True,
                        size_bytes=0,
                        executable=False,
                    )
            else:
                results[binary_name] = VMwareBinaryInfo(
                    name=binary_name,
                    path=bin_path,
                    exists=False,
                    size_bytes=0,
                    executable=False,
                )

        return results
