"""
Architecture Compatibility Validator for Apple Silicon (ARM64) and Intel/AMD (x86_64).
Enforces hypervisor hardware compatibility boundaries across host platforms and virtual machine guest OS targets.
"""

from pathlib import Path
import re
from typing import Optional

from vmware_mcp.exceptions import VMwareArchitectureIncompatibleError
from vmware_mcp.logging import logger
from vmware_mcp.vmx.parser import VMXParser


class ArchitectureValidator:
    """
    Validates CPU and guest OS architecture compatibility.
    Specifically guarantees Apple Silicon (ARM64) Macs running VMware Fusion
    do not attempt to virtualize unsupported x86/x86_64 guest operating systems.
    """

    ARM_GUEST_SUBSTRINGS = ["arm64", "aarch64", "-arm", "arm"]
    
    # Common x86/x64 VMware guestOS identifiers
    X86_GUEST_IDENTIFIERS = [
        "ubuntu-64", "ubuntu", "debian10-64", "debian11-64", "debian12-64",
        "windows9-64", "windows8-64", "windows7-64", "winxppro-64", "winxppro",
        "winvista-64", "win2000", "rhel8-64", "rhel7-64", "centos7-64",
        "fedora-64", "other-64", "other26xlinux-64", "darwin18-64", "darwin19-64"
    ]

    @classmethod
    def detect_vm_architecture(cls, vmx_path: Path) -> str:
        """
        Inspect VMX configuration to identify target guest operating system architecture.
        Returns 'arm64' or 'x86_64'.
        """
        try:
            if vmx_path.is_file():
                entries = VMXParser.parse_file(vmx_path)
                guest_os = entries.get("guestOS", "").lower()
                virtual_arch = entries.get("virtualHW.architecture", "").lower()

                if virtual_arch in ("arm64", "aarch64"):
                    return "arm64"

                if any(sub in guest_os for sub in cls.ARM_GUEST_SUBSTRINGS):
                    return "arm64"

                if guest_os:
                    return "x86_64"
        except Exception as e:
            logger.debug(f"Could not parse VMX file for architecture detection ({vmx_path}): {e}")

        # Default fallback
        return "x86_64"

    @classmethod
    def validate_compatibility(cls, vmx_path: Path, host_arch: Optional[str] = None) -> None:
        """
        Validate whether the VM's guest architecture is supported on the host CPU architecture.

        Raises:
            VMwareArchitectureIncompatibleError: If host cannot virtualize the guest architecture.
        """
        from vmware_mcp.host import get_host_adapter
        host = get_host_adapter()
        target_host_arch = host_arch or host.cpu_architecture

        vm_arch = cls.detect_vm_architecture(vmx_path)

        # Apple Silicon (ARM64) host running x86 VM
        if target_host_arch == "arm64" and vm_arch != "arm64":
            raise VMwareArchitectureIncompatibleError(
                vmx_path=str(vmx_path),
                vm_arch=vm_arch,
                host_arch=target_host_arch,
                remediation=(
                    "Apple Silicon (ARM64) Macs running VMware Fusion do not support x86/x64 guest virtualization "
                    "because hardware-assisted x86 virtualization is absent on ARM64 silicon. "
                    "Deploy an ARM64-native virtual machine (e.g. Windows 11 ARM64, Ubuntu ARM64)."
                ),
            )

        # Intel/AMD (x86_64) host running ARM64 VM
        if target_host_arch in ("x86_64", "amd64") and vm_arch == "arm64":
            raise VMwareArchitectureIncompatibleError(
                vmx_path=str(vmx_path),
                vm_arch=vm_arch,
                host_arch=target_host_arch,
                remediation=(
                    "x86_64 host hardware running VMware Workstation does not support ARM64 guest virtualization. "
                    "Deploy an x86_64 compatible virtual machine."
                ),
            )
