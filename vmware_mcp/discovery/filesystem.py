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
        Path("/usr/lib/vmware"),
        Path("/usr/bin"),
        Path("/opt/vmware"),
        Path("/Applications/VMware Fusion.app"),
        Path("/Applications/VMware Fusion Tech Preview.app"),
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
                # Validate by checking for at least vmware or vmrun (with or without .exe, or in macOS bundle)
                if (
                    (candidate / "vmware.exe").is_file()
                    or (candidate / "vmrun.exe").is_file()
                    or (candidate / "vmware").is_file()
                    or (candidate / "vmrun").is_file()
                    or (candidate / "Contents" / "Info.plist").is_file()
                    or (candidate / "Contents" / "Public" / "vmrun").is_file()
                    or (candidate / "Contents" / "Library" / "vmrun").is_file()
                ):
                    logger.debug(f"Validated VMware installation directory: {candidate}")
                    return candidate

        # Fallback: if /usr/bin/vmware exists on Linux
        if Path("/usr/bin/vmware").is_file():
            lib_cand = Path("/usr/lib/vmware")
            return lib_cand if lib_cand.is_dir() else Path("/usr/bin")

        # Fallback: check hypervisor adapter
        try:
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp_inst = get_hypervisor_adapter().resolve_install_directory()
            if hyp_inst and hyp_inst.is_dir():
                return hyp_inst
        except Exception:
            pass

        return None

    @classmethod
    def inspect_binaries(cls, install_dir: Path) -> Dict[str, VMwareBinaryInfo]:
        """Scan directory for required VMware automation and support binaries across Windows, Linux, and macOS."""
        results: Dict[str, VMwareBinaryInfo] = {}

        for binary_name in cls.TARGET_BINARIES:
            base_name = binary_name.replace(".exe", "")
            found_path: Optional[Path] = None

            # 1. Exact match in install_dir
            if (install_dir / binary_name).is_file():
                found_path = install_dir / binary_name
            # 2. Base name in install_dir (Linux style)
            elif (install_dir / base_name).is_file():
                found_path = install_dir / base_name
            # 3. macOS App Bundle locations
            elif (install_dir / "Contents" / "Public" / base_name).is_file():
                found_path = install_dir / "Contents" / "Public" / base_name
            elif (install_dir / "Contents" / "Library" / base_name).is_file():
                found_path = install_dir / "Contents" / "Library" / base_name
            elif (install_dir / "Contents" / "MacOS" / base_name).is_file():
                found_path = install_dir / "Contents" / "MacOS" / base_name
            # 4. /usr/bin or /usr/lib/vmware/bin candidate
            elif (Path("/usr/bin") / base_name).is_file():
                found_path = Path("/usr/bin") / base_name
            elif (Path("/usr/lib/vmware/bin") / base_name).is_file():
                found_path = Path("/usr/lib/vmware/bin") / base_name
            else:
                which_p = shutil.which(base_name) or shutil.which(binary_name)
                if which_p:
                    found_path = Path(which_p)

            if found_path and found_path.is_file():
                try:
                    size = found_path.stat().st_size
                    is_exec = os.access(found_path, os.X_OK)
                    info = VMwareBinaryInfo(
                        name=binary_name,
                        path=found_path,
                        exists=True,
                        size_bytes=size,
                        executable=is_exec,
                    )
                    results[binary_name] = info
                    results[base_name] = info
                except OSError as e:
                    logger.warning(f"Could not stat binary '{found_path}': {e}")
                    info = VMwareBinaryInfo(
                        name=binary_name,
                        path=found_path,
                        exists=True,
                        size_bytes=0,
                        executable=False,
                    )
                    results[binary_name] = info
                    results[base_name] = info
            else:
                bin_path = install_dir / binary_name
                info = VMwareBinaryInfo(
                    name=binary_name,
                    path=bin_path,
                    exists=False,
                    size_bytes=0,
                    executable=False,
                )
                results[binary_name] = info
                results[base_name] = info

        return results
