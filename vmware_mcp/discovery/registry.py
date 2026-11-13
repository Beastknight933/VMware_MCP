"""
Windows Registry Inspection for VMware Workstation.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import Optional
import winreg

from vmware_mcp.logging import logger


@dataclass
class VMwareRegistryInfo:
    """Encapsulates registry findings for VMware Workstation."""

    install_path: Optional[Path] = None
    install_path64: Optional[Path] = None
    product_version: Optional[str] = None
    product_code: Optional[str] = None
    registered_hive: Optional[str] = None


class RegistryDetector:
    """Detects VMware Workstation configuration from the Windows Registry."""

    # Standard registry keys for 32-bit (WOW64) and 64-bit views
    REG_KEYS = [
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\WOW6432Node\VMware, Inc.\VMware Workstation", "HKLM_WOW6432"),
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\VMware, Inc.\VMware Workstation", "HKLM_64"),
        (winreg.HKEY_CURRENT_USER, r"SOFTWARE\VMware, Inc.\VMware Workstation", "HKCU"),
    ]

    @classmethod
    def detect(cls) -> VMwareRegistryInfo:
        """Scan Windows registry hives and extract VMware Workstation metadata."""
        info = VMwareRegistryInfo()

        for hive, subkey, hive_name in cls.REG_KEYS:
            try:
                with winreg.OpenKey(hive, subkey, 0, winreg.KEY_READ) as key:
                    info.registered_hive = hive_name

                    # InstallPath
                    try:
                        val, _ = winreg.QueryValueEx(key, "InstallPath")
                        if val and not info.install_path:
                            info.install_path = Path(val.strip().rstrip("\\"))
                    except OSError:
                        pass

                    # InstallPath64
                    try:
                        val, _ = winreg.QueryValueEx(key, "InstallPath64")
                        if val and not info.install_path64:
                            info.install_path64 = Path(val.strip().rstrip("\\"))
                    except OSError:
                        pass

                    # ProductVersion
                    try:
                        val, _ = winreg.QueryValueEx(key, "ProductVersion")
                        if val and not info.product_version:
                            info.product_version = str(val).strip()
                    except OSError:
                        pass

                    # ProductCode
                    try:
                        val, _ = winreg.QueryValueEx(key, "ProductCode")
                        if val and not info.product_code:
                            info.product_code = str(val).strip()
                    except OSError:
                        pass

                    if info.install_path:
                        logger.debug(f"Detected VMware installation in registry ({hive_name}): {info.install_path}")
                        break

            except OSError:
                continue

        return info
