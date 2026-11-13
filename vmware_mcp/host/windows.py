"""
Native Windows Host Operating System Adapter.
Integrates with Win32 APIs, sc.exe, PowerShell, and Windows Credential Manager.
"""

import getpass
import os
from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from vmware_mcp.host.base import HostOSAdapter, HostSessionInfo, ServiceStatus
from vmware_mcp.logging import logger


class WindowsHostAdapter(HostOSAdapter):
    """Host adapter implementation for Microsoft Windows."""

    @property
    def platform_name(self) -> str:
        return "windows"

    def get_session_info(self) -> HostSessionInfo:
        """Inspect Windows user session via ProcessIdToSessionId and desktop lock state."""
        from vmware_mcp.discovery.session import get_current_session_id
        session_id = get_current_session_id()
        is_interactive = session_id > 0
        is_locked = self.is_desktop_locked()

        return HostSessionInfo(
            session_id=session_id,
            user=os.environ.get("USERNAME", getpass.getuser()),
            is_interactive=is_interactive,
            is_locked=is_locked,
            session_type="winlogon",
            desktop_environment="windows",
            display=None,
            wayland_display=None,
        )

    def is_interactive(self) -> bool:
        """Return True if running in interactive Windows session (Session ID > 0)."""
        from vmware_mcp.discovery.session import get_current_session_id
        return get_current_session_id() > 0

    def is_desktop_locked(self) -> bool:
        """
        Check if the Windows workstation desktop is locked using OpenInputDesktop.
        """
        import ctypes
        user32 = ctypes.windll.user32
        DESKTOP_SWITCHDESKTOP = 0x0100
        h_desk = user32.OpenInputDesktop(0, False, DESKTOP_SWITCHDESKTOP)
        if not h_desk:
            return True
        user32.CloseDesktop(h_desk)
        return False

    def query_service(self, service_name: str, display_name: str = "", is_essential: bool = False) -> ServiceStatus:
        """Inspect status of a Windows service using sc.exe."""
        from vmware_mcp.discovery.services import ServiceDetector
        info = ServiceDetector.query_service(service_name, display_name or service_name, is_essential)
        return ServiceStatus(
            service_name=info.service_name,
            display_name=info.display_name,
            status=info.status,
            is_running=info.is_running,
            is_essential=info.is_essential,
        )

    def list_services(self) -> List[ServiceStatus]:
        """List all VMware Windows services."""
        from vmware_mcp.discovery.services import ServiceDetector
        infos = ServiceDetector.list_vmware_services()
        return [
            ServiceStatus(
                service_name=s.service_name,
                display_name=s.display_name,
                status=s.status,
                is_running=s.is_running,
                is_essential=s.is_essential,
            )
            for s in infos
        ]

    async def get_host_network_adapters(self) -> Dict[str, Dict[str, Any]]:
        """Query Windows host VMnet adapters via PowerShell."""
        from vmware_mcp.process import process_runner
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-NetAdapter | Where-Object { $_.Name -like '*VMnet*' -or $_.InterfaceDescription -like '*VMware*' } | "
            "Select-Object Name, InterfaceAlias, MacAddress, Status | ConvertTo-Json -Compress",
        ]
        res = await process_runner.run(cmd, timeout=8.0)
        adapters: Dict[str, Dict[str, Any]] = {}

        if res.exit_code == 0 and res.stdout.strip():
            import json
            try:
                data = json.loads(res.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    name = item.get("Name") or item.get("InterfaceAlias") or ""
                    m = re.search(r"vmnet(\d+)", name, re.IGNORECASE)
                    if m:
                        key = f"vmnet{m.group(1)}".lower()
                        adapters[key] = {
                            "alias": name,
                            "mac": item.get("MacAddress", "").replace("-", ":").lower(),
                            "status": item.get("Status", "Unknown"),
                            "ip": None,
                        }
            except Exception as e:
                logger.debug(f"Failed to parse Get-NetAdapter JSON: {e}")

        # Correlate IP addresses
        ip_cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            "Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.InterfaceAlias -like '*VMnet*' } | "
            "Select-Object InterfaceAlias, IPAddress | ConvertTo-Json -Compress",
        ]
        res_ip = await process_runner.run(ip_cmd, timeout=8.0)
        if res_ip.exit_code == 0 and res_ip.stdout.strip():
            import json
            try:
                data = json.loads(res_ip.stdout)
                if isinstance(data, dict):
                    data = [data]
                for item in data:
                    alias = item.get("InterfaceAlias", "")
                    ip = item.get("IPAddress", "")
                    m = re.search(r"vmnet(\d+)", alias, re.IGNORECASE)
                    if m:
                        key = f"vmnet{m.group(1)}".lower()
                        if key in adapters:
                            adapters[key]["ip"] = ip
            except Exception as e:
                logger.debug(f"Failed to parse Get-NetIPAddress JSON: {e}")

        return adapters

    def detect_packages(self) -> Dict[str, Any]:
        """Detect installed VMware software via Windows Registry."""
        from vmware_mcp.discovery.registry import RegistryDetector
        reg = RegistryDetector.detect()
        return {
            "manager": "windows_registry",
            "installed": reg.is_installed,
            "product_version": reg.product_version,
            "install_path": str(reg.install_path) if reg.install_path else None,
        }

    def get_credential(self, service: str, account: str) -> Optional[str]:
        """Retrieve credential via Windows Credential Manager or fallback vault."""
        target = f"{service}:{account}"
        try:
            import win32cred
            cred = win32cred.CredRead(target, win32cred.CRED_TYPE_GENERIC)
            return cred["CredentialBlob"].decode("utf-16")
        except Exception:
            # Fallback to local encrypted vault
            from vmware_mcp.guest.credentials import CredentialVault
            cred = CredentialVault.get_credential(profile_name=account)
            return cred.get("password") if cred else None

    def store_credential(self, service: str, account: str, secret: str) -> bool:
        """Store credential in Windows Credential Manager or fallback vault."""
        target = f"{service}:{account}"
        try:
            import win32cred
            cred = {
                "Type": win32cred.CRED_TYPE_GENERIC,
                "TargetName": target,
                "UserName": account,
                "CredentialBlob": secret.encode("utf-16"),
                "Persist": win32cred.CRED_PERSIST_LOCAL_MACHINE,
            }
            win32cred.CredWrite(cred)
            return True
        except Exception:
            from vmware_mcp.guest.credentials import CredentialVault
            CredentialVault.store_credential(profile_name=account, username=account, password=secret)
            return True

    def delete_credential(self, service: str, account: str) -> bool:
        """Delete credential from Windows Credential Manager or fallback vault."""
        target = f"{service}:{account}"
        try:
            import win32cred
            win32cred.CredDelete(target, win32cred.CRED_TYPE_GENERIC)
            return True
        except Exception:
            from vmware_mcp.guest.credentials import CredentialVault
            return CredentialVault.remove_credential(profile_name=account)
