"""
Abstract Base Class and Contracts for Hypervisor Adapters.
Encapsulates hypervisor binary resolution, configuration layouts, CLI argument generation,
and version metadata across VMware Workstation (Windows/Linux) and VMware Fusion (macOS).
"""

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

from vmware_mcp.discovery.filesystem import VMwareBinaryInfo


class HypervisorAdapter(ABC):
    """
    Abstract interface for hypervisor product and platform integration.
    Abstracts platform-specific installation paths, CLI names, configuration locations,
    and CLI command formulations.
    """

    @property
    @abstractmethod
    def hypervisor_type(self) -> str:
        """Identifier for hypervisor and host combination (e.g. 'workstation_linux', 'workstation_windows')."""
        pass

    @property
    @abstractmethod
    def hypervisor_family(self) -> str:
        """Product family: 'workstation', 'fusion', or 'player'."""
        pass

    @property
    @abstractmethod
    def target_platform(self) -> str:
        """Target host OS platform: 'windows', 'linux', or 'darwin'."""
        pass

    @abstractmethod
    def resolve_install_directory(self, override_path: Optional[Path] = None) -> Optional[Path]:
        """Resolve hypervisor installation root directory."""
        pass

    @abstractmethod
    def discover_binaries(self, install_dir: Optional[Path] = None) -> Dict[str, VMwareBinaryInfo]:
        """Discover and inspect hypervisor binaries (vmrun, vmware, vmcli, dictTool, vmrest, etc.)."""
        pass

    @abstractmethod
    def get_binary_path(self, binary_name: str) -> Optional[Path]:
        """Locate specific binary executable path, trying platform extensions and search paths."""
        pass

    @abstractmethod
    def get_version_and_build(self) -> Tuple[Optional[str], Optional[str], Optional[str]]:
        """Return (version, build_number, release_series)."""
        pass

    @abstractmethod
    def get_inventory_path(self) -> Path:
        """Return path to the hypervisor GUI inventory file (inventory.vmls)."""
        pass

    @abstractmethod
    def get_dhcp_conf_path(self) -> Path:
        """Return path to DHCP configuration file (vmnetdhcp.conf)."""
        pass

    @abstractmethod
    def get_dhcp_leases_path(self) -> Path:
        """Return path to DHCP active leases file."""
        pass

    @abstractmethod
    def get_nat_conf_path(self) -> Path:
        """Return path to NAT configuration file (vmnetnat.conf / nat.conf)."""
        pass

    @abstractmethod
    def get_networking_conf_path(self) -> Optional[Path]:
        """Return path to virtual networking definition file (e.g. /etc/vmware/networking)."""
        pass

    @abstractmethod
    def build_vmrun_command(
        self,
        subcommand: str,
        vmx_path: Optional[str] = None,
        *args: str,
        gu_username: Optional[str] = None,
        gu_password: Optional[str] = None,
    ) -> List[str]:
        """
        Build argument vector for vmrun command.
        Automatically injects -T ws or -T fusion and handles credentials.
        """
        pass

    @abstractmethod
    def get_default_vms_dir(self) -> Path:
        """Default directory where virtual machines are located."""
        pass

    @abstractmethod
    def get_default_allowed_roots(self) -> List[str]:
        """Default allowed root directories for virtual machines."""
        pass
