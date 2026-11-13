"""
Process and Service Subsystem Bridge Handler: Supervises host processes and services.
"""

import csv
import io
from pathlib import Path
import re
import shutil
import subprocess
import time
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

    async def inspect_vm_process(self, vmx_path: str) -> Optional[Dict[str, Any]]:
        """
        Locate the specific vmware-vmx.exe process hosting the given VMX file.
        Extracts command line and process metrics.
        """
        norm_vmx = str(Path(vmx_path).resolve()).lower()
        powershell_path = shutil.which("powershell.exe") or "powershell.exe"
        try:
            ps_cmd = (
                "Get-CimInstance Win32_Process -Filter \"Name = 'vmware-vmx.exe'\" | "
                "Select-Object ProcessId, CommandLine, WorkingSetSize | ConvertTo-Json -Compress"
            )
            res = subprocess.run(
                [powershell_path, "-NoProfile", "-Command", ps_cmd],
                capture_output=True,
                text=True,
                timeout=10.0,
                check=False,
            )
            if not res.stdout.strip():
                return None

            import json
            data = json.loads(res.stdout.strip())
            items = data if isinstance(data, list) else [data]

            for item in items:
                cmd_line = str(item.get("CommandLine", "")).lower()
                if norm_vmx in cmd_line:
                    return {
                        "image_name": "vmware-vmx.exe",
                        "pid": item.get("ProcessId"),
                        "command_line": item.get("CommandLine"),
                        "working_set_bytes": item.get("WorkingSetSize"),
                        "vmx_path": vmx_path,
                    }
            return None
        except Exception as e:
            logger.debug(f"Could not inspect Win32_Process for {vmx_path}: {e}")
            return None

    async def get_service_status(self, service_name: Optional[str] = None) -> List[Dict[str, Any]]:
        """Query status of specific or all VMware Windows services."""
        if service_name:
            disp = service_name
            for s_name, d_name, _ in ServiceDetector.KNOWN_SERVICES:
                if s_name.lower() == service_name.lower():
                    disp = d_name
                    break
            info = ServiceDetector.query_service(service_name, disp, is_essential=False)
            return [info.to_dict()]
        return [s.to_dict() for s in ServiceDetector.list_vmware_services()]

    async def control_service(self, service_name: str, action: str) -> Dict[str, Any]:
        """Start, stop, or restart a recognized VMware Windows service."""
        valid_names = {s[0].lower() for s in ServiceDetector.KNOWN_SERVICES}
        if service_name.lower() not in valid_names:
            raise VMwareSecurityError(
                f"Unauthorized service control: '{service_name}' is not an approved VMware service.",
                code="ERR_SECURITY_VIOLATION",
            )

        sc_path = shutil.which("sc.exe") or "sc.exe"
        act = action.lower()
        if act not in ("start", "stop", "restart"):
            raise VMwareMCPError(f"Invalid service action '{action}'. Must be 'start', 'stop', or 'restart'.")

        if act == "restart":
            # Stop then start
            subprocess.run([sc_path, "stop", service_name], capture_output=True, timeout=10.0, check=False)
            time.sleep(1.0)
            res = subprocess.run([sc_path, "start", service_name], capture_output=True, text=True, timeout=15.0, check=False)
            return {
                "success": res.returncode == 0,
                "service_name": service_name,
                "action": "restart",
                "exit_code": res.returncode,
                "output": res.stdout.strip() or res.stderr.strip(),
            }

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
