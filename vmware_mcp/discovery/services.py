"""
Windows Services Inspector for VMware Daemons.
"""

from dataclasses import dataclass
import re
import shutil
import subprocess
from typing import List, Optional

from vmware_mcp.logging import logger


@dataclass
class VMwareServiceInfo:
    """Status details for a VMware Windows service."""

    service_name: str
    display_name: str
    status: str
    is_running: bool
    is_essential: bool

    def to_dict(self) -> dict:
        return {
            "service_name": self.service_name,
            "display_name": self.display_name,
            "status": self.status,
            "is_running": self.is_running,
            "is_essential": self.is_essential,
        }


class ServiceDetector:
    """Inspects the state of VMware-related Windows services using sc.exe."""

    KNOWN_SERVICES = [
        ("VMAuthdService", "VMware Authorization Service", True),
        ("VMnetDHCP", "VMware DHCP Service", True),
        ("VMware NAT Service", "VMware NAT Service", True),
        ("VMUSBArbService", "VMware USB Arbitration Service", False),
        ("VmwareAutostartService", "VMware Autostart Service", False),
    ]

    @classmethod
    def query_service(cls, service_name: str, display_name: str, is_essential: bool) -> VMwareServiceInfo:
        """Query single service status via sc.exe query."""
        sc_path = shutil.which("sc.exe") or "sc.exe"
        try:
            res = subprocess.run(
                [sc_path, "query", service_name],
                capture_output=True,
                text=True,
                timeout=5.0,
                check=False,
            )
            output = res.stdout

            # Match: STATE : 4  RUNNING
            state_match = re.search(r"STATE\s*:\s*\d+\s+([A-Z_]+)", output)
            if state_match:
                state_str = state_match.group(1).strip()
                is_running = state_str == "RUNNING"
                return VMwareServiceInfo(
                    service_name=service_name,
                    display_name=display_name,
                    status=state_str,
                    is_running=is_running,
                    is_essential=is_essential,
                )

            # Check if service does not exist (error 1060)
            if "1060" in output or "FAILED 1060" in output or res.returncode != 0:
                return VMwareServiceInfo(
                    service_name=service_name,
                    display_name=display_name,
                    status="NOT_INSTALLED",
                    is_running=False,
                    is_essential=is_essential,
                )

            return VMwareServiceInfo(
                service_name=service_name,
                display_name=display_name,
                status="UNKNOWN",
                is_running=False,
                is_essential=is_essential,
            )

        except Exception as e:
            logger.warning(f"Failed to query service '{service_name}': {e}")
            return VMwareServiceInfo(
                service_name=service_name,
                display_name=display_name,
                status="QUERY_ERROR",
                is_running=False,
                is_essential=is_essential,
            )

    @classmethod
    def list_vmware_services(cls) -> List[VMwareServiceInfo]:
        """Query all known VMware Windows services."""
        return [
            cls.query_service(svc_name, disp_name, essential)
            for svc_name, disp_name, essential in cls.KNOWN_SERVICES
        ]
