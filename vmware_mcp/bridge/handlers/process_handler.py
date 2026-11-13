"""
Process and Service Subsystem Bridge Handler: Supervises host processes and services.
"""

import csv
import io
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.services import ServiceDetector
from vmware_mcp.exceptions import VMwareMCPError, VMwareSecurityError
from vmware_mcp.logging import logger


class ProcessBridgeHandler:
    """Supervises host VMware processes and Windows services."""

    KNOWN_HYPERVISOR_PROCESSES = {
        "vmware.exe",
        "vmware-vmx.exe",
        "vmware-authd.exe",
        "vmware-usbarbitrator64.exe",
        "vmware-tray.exe",
        "vmnetdhcp.exe",
        "vmnat.exe",
        "vmrest.exe",
    }

    async def list_hypervisor_processes(self) -> List[Dict[str, Any]]:
        """Enumerate running VMware hypervisor and daemon processes."""
        tasklist_path = shutil.which("tasklist.exe") or "tasklist.exe"
        try:
            res = subprocess.run(
                [tasklist_path, "/FO", "CSV", "/NH"],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            processes = []
            reader = csv.reader(io.StringIO(res.stdout))
            for row in reader:
                if len(row) >= 5:
                    image_name = row[0].strip()
                    if image_name.lower() in self.KNOWN_HYPERVISOR_PROCESSES or "vmware" in image_name.lower():
                        try:
                            pid = int(row[1].strip())
                            session_num = int(row[3].strip())
                        except ValueError:
                            pid = -1
                            session_num = -1

                        processes.append({
                            "image_name": image_name,
                            "pid": pid,
                            "session_name": row[2].strip(),
                            "session_id": session_num,
                            "mem_usage": row[4].strip(),
                            "is_interactive": session_num > 0,
                        })
            return processes
        except Exception as e:
            logger.error(f"Failed to enumerate host processes: {e}")
            raise VMwareMCPError(f"Process enumeration failed: {e}")

    async def get_service_status(self, service_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """Query status of specific or all VMware Windows services."""
        if service_name:
            # Check known services
            disp = service_name
            for s_name, d_name, _ in ServiceDetector.KNOWN_SERVICES:
                if s_name.lower() == service_name.lower():
                    disp = d_name
                    break
            info = ServiceDetector.query_service(service_name, disp, is_essential=False)
            return [info.to_dict()]
        return [s.to_dict() for s in ServiceDetector.list_vmware_services()]

    async def control_service(self, service_name: str, action: str) -> Dict[str, Any]:
        """Start or stop a recognized VMware Windows service."""
        # Validate that service is in whitelist
        valid_names = {s[0].lower() for s in ServiceDetector.KNOWN_SERVICES}
        if service_name.lower() not in valid_names:
            raise VMwareSecurityError(
                f"Unauthorized service control: '{service_name}' is not an approved VMware service.",
                code="ERR_SECURITY_VIOLATION",
            )

        sc_path = shutil.which("sc.exe") or "sc.exe"
        act = action.lower()
        if act not in ("start", "stop"):
            raise VMwareMCPError(f"Invalid service action '{action}'. Must be 'start' or 'stop'.")

        try:
            res = subprocess.run(
                [sc_path, act, service_name],
                capture_output=True,
                text=True,
                timeout=15.0,
                check=False,
            )
            success = res.returncode == 0
            return {
                "success": success,
                "service_name": service_name,
                "action": act,
                "exit_code": res.returncode,
                "output": res.stdout.strip() or res.stderr.strip(),
            }
        except Exception as e:
            raise VMwareMCPError(f"Failed to control service '{service_name}': {e}")
