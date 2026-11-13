"""
Host Command Execution Authorization and Arbitrary Binary Invocation Defense.
"""

from pathlib import Path
from typing import List, Optional

from vmware_mcp.config import get_config
from vmware_mcp.exceptions import VMwareSecurityError
from vmware_mcp.logging import logger


class HostGuard:
    """Enforces strict binary authorization preventing arbitrary host command execution."""

    # Explicit whitelist of approved VMware and Windows diagnostic binaries
    AUTHORIZED_BINARIES = {
        "vmrun.exe",
        "vmcli.exe",
        "dicttool.exe",
        "vmware-vdiskmanager.exe",
        "vmware.exe",
        "vmware-tray.exe",
        "vmss2core.exe",
        "mkisofs.exe",
        "powershell.exe",
        "cmd.exe",
        "net.exe",
        "sc.exe",
        "ping.exe",
        "python.exe",
        "python3.exe",
    }

    @classmethod
    def validate_command_binary(cls, binary_path: str) -> None:
        """
        Validate that the target executable is within the sanctioned whitelist.

        Raises:
            VMwareSecurityError: If an unauthorized executable is invoked without explicit config authorization.
        """
        config = get_config()
        if config.enable_host_execution:
            return  # Explicit host execution permission granted

        bin_name = Path(binary_path).name.lower()
        bin_with_exe = bin_name if bin_name.endswith(".exe") else f"{bin_name}.exe"

        if bin_name not in cls.AUTHORIZED_BINARIES and bin_with_exe not in cls.AUTHORIZED_BINARIES:
            logger.error(f"Security: Blocked execution of unauthorized host binary '{binary_path}'")
            raise VMwareSecurityError(
                message=f"Unauthorized host command execution blocked: Executable '{bin_name}' is not in the sanctioned hypervisor whitelist.",
                code="ERR_UNAUTHORIZED_HOST_EXECUTION",
                details={
                    "attempted_binary": binary_path,
                    "authorized_binaries": sorted(list(cls.AUTHORIZED_BINARIES)),
                },
                remediation="Only VMware hypervisor tools and approved system diagnostic utilities may be invoked by the MCP server.",
            )
