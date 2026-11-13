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

    # Explicit whitelist of approved VMware, Windows, and Linux hypervisor and diagnostic binaries
    AUTHORIZED_BINARIES = {
        # VMware Core Executables
        "vmrun.exe",
        "vmrun",
        "vmcli.exe",
        "vmcli",
        "dicttool.exe",
        "dicttool",
        "vmware-vdiskmanager.exe",
        "vmware-vdiskmanager",
        "vmware.exe",
        "vmware",
        "vmware-tray.exe",
        "vmware-tray",
        "vmrest.exe",
        "vmrest",
        "vmss2core.exe",
        "vmss2core",
        "vnetlib64.exe",
        "vnetlib.exe",
        "vmware-networks",
        "vmware-usbarbitrator",

        # ISO and Archive Utilities
        "mkisofs.exe",
        "mkisofs",
        "genisoimage",
        "xorrisofs",
        "7za.exe",
        "7za",
        "7z.exe",
        "7z",

        # Windows Host Utilities
        "powershell.exe",
        "cmd.exe",
        "net.exe",
        "sc.exe",

        # Linux Host & Init / D-Bus Utilities
        "systemctl",
        "journalctl",
        "ip",
        "loginctl",
        "dbus-send",
        "gdbus",
        "qdbus",
        "secret-tool",
        "dpkg",
        "rpm",
        "pacman",

        # Linux Display and GUI Automation Utilities (X11 & Wayland)
        "wmctrl",
        "xdotool",
        "xclip",
        "xsel",
        "maim",
        "scrot",
        "import",
        "ydotool",
        "wtype",
        "wl-copy",
        "wl-paste",
        "grim",
        "spectacle",
        "gnome-screenshot",

        # macOS Utilities & GUI Automation (Fusion & Aqua)
        "osascript",
        "screencapture",
        "pbcopy",
        "pbpaste",
        "security",
        "launchctl",
        "ifconfig",
        "open",
        "hdiutil",
        "cliclick",
        "sw_vers",
        "pgrep",
        "defaults",

        # Common Diagnostic and Runtime Utilities
        "ping.exe",
        "ping",
        "python.exe",
        "python",
        "python3.exe",
        "python3",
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
