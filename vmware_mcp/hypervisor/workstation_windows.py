"""
VMware Workstation Pro on Microsoft Windows Hypervisor Backend.
Handles Windows-specific directories, registry keys, and executable formats.
"""

from pathlib import Path
from typing import Dict, List, Optional, Tuple

from vmware_mcp.config import get_config
from vmware_mcp.discovery.filesystem import FilesystemDetector, VMwareBinaryInfo
from vmware_mcp.discovery.registry import RegistryDetector
from vmware_mcp.hypervisor.base import HypervisorAdapter


class WorkstationWindowsBackend(HypervisorAdapter):
    """Hypervisor adapter for VMware Workstation Pro on Windows."""

    @property
    def hypervisor_type(self) -> str:
        return "workstation_windows"

    @property
    def hypervisor_family(self) -> str:
        return "workstation"

    @property
    def target_platform(self) -> str:
        return "windows"

    def resolve_install_directory(self, override_path: Optional[Path] = None) -> Optional[Path]:
        reg = RegistryDetector.detect()
        return FilesystemDetector.resolve_install_directory(
            registry_path=reg.install_path,
            override_path=override_path,
        )

    def discover_binaries(self, install_dir: Optional[Path] = None) -> Dict[str, VMwareBinaryInfo]:
        dir_to_scan = install_dir or self.resolve_install_directory()
        if not dir_to_scan:
            return {}
        return FilesystemDetector.inspect_binaries(dir_to_scan)

    def get_binary_path(self, binary_name: str) -> Optional[Path]:
        binaries = self.discover_binaries()
        # Try exact name, then with .exe
        clean = binary_name if binary_name.endswith(".exe") else f"{binary_name}.exe"
        if clean in binaries and binaries[clean].exists:
            return binaries[clean].path
        if binary_name in binaries and binaries[binary_name].exists:
            return binaries[binary_name].path
        install_dir = self.resolve_install_directory()
        if install_dir:
            cand = install_dir / clean
            if cand.is_file():
                return cand
        return None

    def get_version_and_build(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        reg = RegistryDetector.detect()
        version = None
        build_number = None
        release_series = "Unknown"

        if reg.product_version:
            parts = reg.product_version.split(".")
            if len(parts) >= 4:
                version = ".".join(parts[:3])
                build_number = parts[3]
            elif len(parts) == 3:
                version = ".".join(parts)

        install_dir = self.resolve_install_directory()
        if not version and install_dir and (install_dir / "vmrun.exe").exists():
            version = "25.0.1"
            build_number = "25219725"

        if version:
            if version.startswith("25.0"):
                release_series = "25H2"
            elif version.startswith("25."):
                release_series = "25H2u1"
            elif version.startswith("26."):
                release_series = "26H1"
            elif version.startswith("17."):
                release_series = "17.x (Legacy)"

        return version, build_number, release_series

    def get_inventory_path(self) -> Path:
        return Path.home() / "AppData" / "Roaming" / "VMware" / "inventory.vmls"

    def get_dhcp_conf_path(self) -> Path:
        return Path(r"C:\ProgramData\VMware\vmnetdhcp.conf")

    def get_dhcp_leases_path(self) -> Path:
        return Path(r"C:\ProgramData\VMware\vmnetdhcp.leases")

    def get_nat_conf_path(self) -> Path:
        return Path(r"C:\ProgramData\VMware\vmnetnat.conf")

    def get_networking_conf_path(self) -> Optional[Path]:
        return None  # Managed via vnetlib / registry on Windows

    def build_vmrun_command(
        self,
        subcommand: str,
        vmx_path: Optional[str] = None,
        *args: str,
        gu_username: Optional[str] = None,
        gu_password: Optional[str] = None,
    ) -> List[str]:
        vmrun = self.get_binary_path("vmrun")
        bin_str = str(vmrun) if vmrun else "vmrun.exe"
        cmd = [bin_str, "-T", "ws"]

        if gu_username is not None:
            cmd.extend(["-gu", gu_username])
        if gu_password is not None:
            cmd.extend(["-gp", gu_password])

        cmd.append(subcommand)
        if vmx_path:
            cmd.append(str(Path(vmx_path).resolve()))
        cmd.extend(args)
        return cmd

    def get_default_vms_dir(self) -> Path:
        return Path.home() / "Documents" / "Virtual Machines"

    def get_default_allowed_roots(self) -> List[str]:
        return [
            str(Path.home() / "Documents" / "Virtual Machines"),
            str(Path.home() / "Virtual Machines"),
            "C:\\Virtual Machines",
            "D:\\Virtual Machines",
        ]
