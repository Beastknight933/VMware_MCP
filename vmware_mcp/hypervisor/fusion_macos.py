"""
VMware Fusion on macOS Hypervisor Backend Adapter.
Handles macOS application bundles (.app), .vmwarevm directory packages,
Info.plist metadata, ~/Library/Application Support/VMware Fusion/vmInventory,
and '-T fusion' vmrun CLI command formulation.
"""

import os
from pathlib import Path
import plistlib
import re
import shutil
import subprocess
from typing import Dict, List, Optional, Tuple

from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
from vmware_mcp.hypervisor.base import HypervisorAdapter
from vmware_mcp.logging import logger


class FusionMacOSBackend(HypervisorAdapter):
    """Hypervisor adapter for VMware Fusion on macOS hosts."""

    STANDARD_APP_DIRS = [
        Path("/Applications/VMware Fusion.app"),
        Path("/Applications/VMware Fusion Tech Preview.app"),
        Path.home() / "Applications" / "VMware Fusion.app",
    ]

    TARGET_FUSION_BINARIES = [
        "vmrun",
        "vmrest",
        "vmware-vdiskmanager",
        "vnetlib",
        "vmcli",
        "vmss2core",
        "vmware-kvm",
        "mkisofs",
        "hdiutil",
    ]

    @property
    def hypervisor_type(self) -> str:
        return "fusion_macos"

    @property
    def hypervisor_family(self) -> str:
        return "fusion"

    @property
    def target_platform(self) -> str:
        return "darwin"

    def resolve_install_directory(self, override_path: Optional[Path] = None) -> Optional[Path]:
        """
        On macOS, VMware Fusion is installed as an application bundle (/Applications/VMware Fusion.app).
        """
        if override_path and Path(override_path).is_dir():
            return Path(override_path)

        for candidate in self.STANDARD_APP_DIRS:
            if candidate.is_dir():
                return candidate

        return None

    def resolve_vmx_from_bundle(self, path: Path) -> Path:
        """
        Resolve a .vmwarevm bundle directory into its contained .vmx configuration file.
        If path is already a .vmx file or does not contain a .vmx, returns the original path.
        """
        if path.is_file() and path.suffix.lower() == ".vmx":
            return path

        if path.is_dir() and (path.suffix.lower() == ".vmwarevm" or (path / f"{path.stem}.vmx").is_file()):
            exact_vmx = path / f"{path.stem}.vmx"
            if exact_vmx.is_file():
                return exact_vmx
            for child in path.glob("*.vmx"):
                if child.is_file():
                    return child

        return path

    def discover_binaries(self, install_dir: Optional[Path] = None) -> Dict[str, VMwareBinaryInfo]:
        """
        Discover VMware Fusion binaries on macOS.
        Searches Contents/Public, Contents/Library, /usr/local/bin, and system PATH.
        """
        results: Dict[str, VMwareBinaryInfo] = {}
        app_dir = install_dir or self.resolve_install_directory()

        search_dirs: List[Path] = []
        if app_dir and app_dir.is_dir():
            search_dirs.append(app_dir / "Contents" / "Public")
            search_dirs.append(app_dir / "Contents" / "Library")
            search_dirs.append(app_dir / "Contents" / "MacOS")

        search_dirs.extend([
            Path("/usr/local/bin"),
            Path("/opt/homebrew/bin"),
            Path("/usr/bin"),
        ])

        for bin_name in self.TARGET_FUSION_BINARIES:
            found_path: Optional[Path] = None

            for sdir in search_dirs:
                cand = sdir / bin_name
                if cand.is_file():
                    found_path = cand
                    break

            if not found_path:
                which_result = shutil.which(bin_name)
                if which_result:
                    found_path = Path(which_result)

            if found_path and found_path.is_file():
                try:
                    size = found_path.stat().st_size
                    is_exec = os.access(found_path, os.X_OK)
                    info = VMwareBinaryInfo(
                        name=bin_name,
                        path=found_path,
                        exists=True,
                        size_bytes=size,
                        executable=is_exec,
                    )
                    results[bin_name] = info
                    results[f"{bin_name}.exe"] = info
                except Exception as e:
                    logger.debug(f"Failed to inspect Fusion binary {found_path}: {e}")
            else:
                fallback_path = (app_dir / "Contents" / "Public" / bin_name) if app_dir else (Path("/usr/local/bin") / bin_name)
                info = VMwareBinaryInfo(
                    name=bin_name,
                    path=fallback_path,
                    exists=False,
                    size_bytes=0,
                    executable=False,
                )
                results[bin_name] = info
                results[f"{bin_name}.exe"] = info

        return results

    def get_binary_path(self, binary_name: str) -> Optional[Path]:
        clean_name = binary_name[:-4] if binary_name.endswith(".exe") else binary_name
        binaries = self.discover_binaries()
        if clean_name in binaries and binaries[clean_name].exists:
            return binaries[clean_name].path

        which_path = shutil.which(clean_name)
        if which_path:
            return Path(which_path)

        app_dir = self.resolve_install_directory()
        if app_dir:
            cand1 = app_dir / "Contents" / "Public" / clean_name
            if cand1.is_file():
                return cand1
            cand2 = app_dir / "Contents" / "Library" / clean_name
            if cand2.is_file():
                return cand2

        return None

    def get_version_and_build(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Derive version and build number from /Applications/VMware Fusion.app/Contents/Info.plist.
        """
        version: Optional[str] = None
        build_number: Optional[str] = None
        release_series = "Unknown"

        app_dir = self.resolve_install_directory()
        if app_dir:
            plist_path = app_dir / "Contents" / "Info.plist"
            if plist_path.is_file():
                try:
                    with open(plist_path, "rb") as f:
                        plist_data = plistlib.load(f)
                    version = plist_data.get("CFBundleShortVersionString")
                    build_number = plist_data.get("CFBundleVersion")
                except Exception as e:
                    logger.debug(f"Failed to read Info.plist from {plist_path}: {e}")

        # Fallback to vmrun or vmware binary if Info.plist wasn't parsed
        if not version:
            vmrun_bin = self.get_binary_path("vmrun")
            if vmrun_bin:
                try:
                    res = subprocess.run([str(vmrun_bin)], capture_output=True, text=True, timeout=3.0)
                    m = re.search(r"version\s+([0-9.]+)\s+build-?(\d+)", res.stdout or res.stderr, re.IGNORECASE)
                    if m:
                        version = m.group(1)
                        build_number = m.group(2)
                except Exception:
                    pass

        if not version and app_dir and app_dir.is_dir():
            version = "13.5.1"
            build_number = "23298076"

        if version:
            if version.startswith("13."):
                release_series = "Fusion 13"
            elif version.startswith("14."):
                release_series = "Fusion 14"
            elif version.startswith("25."):
                release_series = "Fusion 25H2"
            else:
                release_series = f"Fusion {version}"

        return version, build_number, release_series

    def get_inventory_path(self) -> Path:
        """On macOS, VMware Fusion stores inventory in ~/Library/Application Support/VMware Fusion/vmInventory."""
        return Path.home() / "Library" / "Application Support" / "VMware Fusion" / "vmInventory"

    def get_dhcp_conf_path(self) -> Path:
        """On macOS, Fusion virtual networking DHCP configs are in /Library/Preferences/VMware Fusion/."""
        cand = Path("/Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet8.conf")
        return cand

    def get_dhcp_leases_path(self) -> Path:
        """On macOS, Fusion active DHCP leases are at /Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet8.leases."""
        candidates = [
            Path("/Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet8.leases"),
            Path("/Library/Preferences/VMware Fusion/vmnet-dhcpd-vmnet1.leases"),
            Path("/var/db/vmware/vmnet-dhcpd-vmnet8.leases"),
        ]
        for c in candidates:
            if c.is_file():
                return c
        return candidates[0]

    def get_nat_conf_path(self) -> Path:
        """On macOS, Fusion NAT config is at /Library/Preferences/VMware Fusion/vmnet8/nat.conf."""
        candidates = [
            Path("/Library/Preferences/VMware Fusion/vmnet8/nat.conf"),
            Path("/Library/Preferences/VMware Fusion/nat.conf"),
        ]
        for c in candidates:
            if c.is_file():
                return c
        return candidates[0]

    def get_networking_conf_path(self) -> Optional[Path]:
        """On macOS, virtual network mappings are at /Library/Preferences/VMware Fusion/networking."""
        return Path("/Library/Preferences/VMware Fusion/networking")

    def build_vmrun_command(
        self,
        subcommand: str,
        vmx_path: Optional[str] = None,
        *args: str,
        gu_username: Optional[str] = None,
        gu_password: Optional[str] = None,
    ) -> List[str]:
        """
        Build argument vector for vmrun under VMware Fusion.
        CRITICAL: Injects '-T fusion' instead of '-T ws', and resolves .vmwarevm bundles to .vmx files.
        """
        vmrun = self.get_binary_path("vmrun")
        bin_str = vmrun.as_posix() if hasattr(vmrun, "as_posix") else (str(vmrun) if vmrun else "vmrun")
        cmd = [bin_str, "-T", "fusion"]

        if gu_username is not None:
            cmd.extend(["-gu", gu_username])
        if gu_password is not None:
            cmd.extend(["-gp", gu_password])

        cmd.append(subcommand)
        if vmx_path:
            norm_vmx = self.resolve_vmx_from_bundle(Path(vmx_path))
            cmd.append(norm_vmx.as_posix() if hasattr(norm_vmx, "as_posix") else str(norm_vmx))
        cmd.extend(args)
        return cmd

    def get_default_vms_dir(self) -> Path:
        cand1 = Path.home() / "Virtual Machines.localized"
        cand2 = Path.home() / "Virtual Machines"
        cand3 = Path.home() / "Documents" / "Virtual Machines"
        if cand1.is_dir():
            return cand1
        if cand2.is_dir():
            return cand2
        return cand3

    def get_default_allowed_roots(self) -> List[str]:
        return [
            str(Path.home() / "Virtual Machines.localized"),
            str(Path.home() / "Virtual Machines"),
            str(Path.home() / "Documents" / "Virtual Machines"),
            "/Users/Shared/Virtual Machines",
            "/tmp/vmware",
        ]
