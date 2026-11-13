"""
VMware Workstation Pro on Linux Hypervisor Backend.
Handles native Linux filesystem paths, /etc/vmware configs, and ELF binary resolution.
"""

import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Dict, List, Optional, Tuple

from vmware_mcp.discovery.filesystem import VMwareBinaryInfo
from vmware_mcp.hypervisor.base import HypervisorAdapter
from vmware_mcp.logging import logger


class WorkstationLinuxBackend(HypervisorAdapter):
    """Hypervisor adapter for VMware Workstation Pro on Linux hosts."""

    STANDARD_LIB_DIRS = [
        Path("/usr/lib/vmware"),
        Path("/usr/lib/vmware/bin"),
        Path("/opt/vmware/lib"),
    ]

    TARGET_LINUX_BINARIES = [
        "vmrun",
        "vmware",
        "vmware-vdiskmanager",
        "dictTool",
        "vmrest",
        "vmss2core",
        "vmcli",
        "vmware-tray",
        "mkisofs",
        "genisoimage",
        "xorrisofs",
        "7za",
        "7z",
    ]

    @property
    def hypervisor_type(self) -> str:
        return "workstation_linux"

    @property
    def hypervisor_family(self) -> str:
        return "workstation"

    @property
    def target_platform(self) -> str:
        return "linux"

    def resolve_install_directory(self, override_path: Optional[Path] = None) -> Optional[Path]:
        """
        On Linux, VMware installs components across /usr/bin, /usr/lib/vmware, and /etc/vmware.
        The primary library / installation directory is /usr/lib/vmware.
        """
        if override_path and Path(override_path).is_dir():
            return Path(override_path)

        for candidate in self.STANDARD_LIB_DIRS:
            if candidate.is_dir():
                return candidate

        # If /usr/bin/vmware exists, consider /usr/lib/vmware or /usr/bin as root
        if Path("/usr/bin/vmware").is_file():
            return Path("/usr/lib/vmware") if Path("/usr/lib/vmware").is_dir() else Path("/usr/bin")

        return None

    def discover_binaries(self, install_dir: Optional[Path] = None) -> Dict[str, VMwareBinaryInfo]:
        """
        Discover VMware binaries on Linux. Searches /usr/bin, /usr/lib/vmware/bin,
        and standard system PATH.
        """
        results: Dict[str, VMwareBinaryInfo] = {}
        search_dirs = [
            Path("/usr/bin"),
            Path("/usr/lib/vmware/bin"),
            Path("/usr/local/bin"),
        ]
        if install_dir and install_dir.is_dir():
            search_dirs.insert(0, install_dir)
            if (install_dir / "bin").is_dir():
                search_dirs.insert(0, install_dir / "bin")

        for bin_name in self.TARGET_LINUX_BINARIES:
            found_path: Optional[Path] = None

            # 1. Search search_dirs
            for sdir in search_dirs:
                cand = sdir / bin_name
                if cand.is_file():
                    found_path = cand
                    break

            # 2. Check system PATH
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
                    # Alias with .exe for cross-platform lookup compatibility
                    results[f"{bin_name}.exe"] = info
                except Exception as e:
                    logger.debug(f"Failed to inspect binary {found_path}: {e}")
            else:
                info = VMwareBinaryInfo(
                    name=bin_name,
                    path=Path("/usr/bin") / bin_name,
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

        # Direct which lookup
        which_path = shutil.which(clean_name)
        if which_path:
            return Path(which_path)

        # Check /usr/lib/vmware/bin
        lib_cand = Path(f"/usr/lib/vmware/bin/{clean_name}")
        if lib_cand.is_file():
            return lib_cand

        return None

    def get_version_and_build(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """
        Derive version and build number from /etc/vmware/config, package manager, or vmware binary.
        """
        version: Optional[str] = None
        build_number: Optional[str] = None
        release_series = "Unknown"

        # 1. Parse /etc/vmware/config
        cfg_file = Path("/etc/vmware/config")
        if cfg_file.is_file():
            try:
                content = cfg_file.read_text(encoding="utf-8", errors="replace")
                v_match = re.search(r'player\.product\.version\s*=\s*"([^"]+)"', content)
                if not v_match:
                    v_match = re.search(r'product\.version\s*=\s*"([^"]+)"', content)
                if v_match:
                    version = v_match.group(1).strip()

                b_match = re.search(r'player\.product\.buildNumber\s*=\s*"([^"]+)"', content)
                if not b_match:
                    b_match = re.search(r'product\.buildNumber\s*=\s*"([^"]+)"', content)
                if b_match:
                    build_number = b_match.group(1).strip()
            except Exception as e:
                logger.debug(f"Failed to read /etc/vmware/config: {e}")

        # 2. Try vmware -v / --version
        if not version:
            vmware_bin = self.get_binary_path("vmware")
            if vmware_bin:
                try:
                    res = subprocess.run([str(vmware_bin), "-v"], capture_output=True, text=True, timeout=3.0)
                    # Example output: "VMware Workstation 25.0.1 build-25219725"
                    m = re.search(r"VMware\s+Workstation\s+([0-9.]+)\s+build-?(\d+)", res.stdout, re.IGNORECASE)
                    if m:
                        version = m.group(1)
                        build_number = m.group(2)
                except Exception:
                    pass

        # Default fallback if on Linux with Workstation installed
        if not version:
            if Path("/usr/bin/vmware").is_file() or Path("/usr/bin/vmrun").is_file():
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
        """On Linux, Workstation stores inventory in ~/.vmware/inventory.vmls."""
        return Path.home() / ".vmware" / "inventory.vmls"

    def get_dhcp_conf_path(self) -> Path:
        """On Linux, DHCP configuration is at /etc/vmware/vmnetdhcp.conf."""
        return Path("/etc/vmware/vmnetdhcp.conf")

    def get_dhcp_leases_path(self) -> Path:
        """
        On Linux, active DHCP leases are at /etc/vmware/vmnet-dhcpd-vmnet8.leases
        or /etc/vmware/vmnet-dhcpd.leases or /var/lib/vmware/dhcpd.leases.
        """
        candidates = [
            Path("/etc/vmware/vmnet-dhcpd-vmnet8.leases"),
            Path("/etc/vmware/vmnet-dhcpd.leases"),
            Path("/var/lib/vmware/dhcpd.leases"),
            Path("/etc/vmware/vmnetdhcp.leases"),
        ]
        for c in candidates:
            if c.is_file():
                return c
        return candidates[0]

    def get_nat_conf_path(self) -> Path:
        """On Linux, NAT configuration is at /etc/vmware/vmnet8/nat/nat.conf or /etc/vmware/nat.conf."""
        candidates = [
            Path("/etc/vmware/vmnet8/nat/nat.conf"),
            Path("/etc/vmware/nat.conf"),
            Path("/etc/vmware/vmnetnat.conf"),
        ]
        for c in candidates:
            if c.is_file():
                return c
        return candidates[0]

    def get_networking_conf_path(self) -> Optional[Path]:
        """On Linux, virtual network definitions are stored in /etc/vmware/networking."""
        return Path("/etc/vmware/networking")

    def build_vmrun_command(
        self,
        subcommand: str,
        vmx_path: Optional[str] = None,
        *args: str,
        gu_username: Optional[str] = None,
        gu_password: Optional[str] = None,
    ) -> List[str]:
        vmrun = self.get_binary_path("vmrun")
        bin_str = vmrun.as_posix() if hasattr(vmrun, "as_posix") else (str(vmrun) if vmrun else "vmrun")
        cmd = [bin_str, "-T", "ws"]

        if gu_username is not None:
            cmd.extend(["-gu", gu_username])
        if gu_password is not None:
            cmd.extend(["-gp", gu_password])

        cmd.append(subcommand)
        if vmx_path:
            vmx_p = Path(vmx_path)
            cmd.append(vmx_p.as_posix())
        cmd.extend(args)
        return cmd

    def get_default_vms_dir(self) -> Path:
        cand1 = Path.home() / "vmware"
        cand2 = Path.home() / "Documents" / "Virtual Machines"
        if cand1.is_dir():
            return cand1
        return cand2

    def get_default_allowed_roots(self) -> List[str]:
        return [
            str(Path.home() / "vmware"),
            str(Path.home() / "Documents" / "Virtual Machines"),
            "/var/lib/vmware/Virtual Machines",
            "/var/lib/vmware/vms",
            "/tmp/vmware",
        ]
