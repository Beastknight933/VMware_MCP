"""
Alternative In-Guest Communication Backend via Windows Remote Management (WinRM).
Leverages PowerShell Remoting on the Windows host to execute commands inside Windows guests.
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional

from vmware_mcp.guest.tools_backend import GuestCommandResult
from vmware_mcp.process import process_runner


class WinRMGuestBackend:
    """Executes commands on Windows virtual machines via PowerShell Remoting / WinRM."""

    @classmethod
    async def run_command(
        cls,
        ip_address: str,
        command: str,
        args: Optional[List[str]] = None,
        working_dir: Optional[str] = None,
        username: str = "Administrator",
        password: Optional[str] = None,
        timeout_sec: float = 60.0,
    ) -> GuestCommandResult:
        """Execute command over WinRM using host PowerShell remoting."""
        start = time.perf_counter()

        cmd_full = command
        if args:
            cmd_full = f"{command} {' '.join(args)}"

        pass_clause = ""
        if password:
            # Escape single quotes in password
            safe_pass = password.replace("'", "''")
            pass_clause = f"$sec = ConvertTo-SecureString '{safe_pass}' -AsPlainText -Force; $cred = New-Object System.Management.Automation.PSCredential('{username}', $sec);"
        else:
            pass_clause = f"$cred = New-Object System.Management.Automation.PSCredential('{username}', (New-Object System.Security.SecureString));"

        work_clause = f"Set-Location '{working_dir}';" if working_dir else ""

        ps_script = f"""
$ErrorActionPreference = 'Continue'
{pass_clause}
$sessOpt = New-PSSessionOption -SkipCACheck -SkipCNCheck -SkipRevocationCheck
$res = Invoke-Command -ComputerName '{ip_address}' -Credential $cred -SessionOption $sessOpt -ScriptBlock {{
    {work_clause}
    Invoke-Expression '{cmd_full}'
}} 2>&1
$res | Out-String
"""

        cmd = [
            "powershell.exe",
            "-NoProfile",
            "-NonInteractive",
            "-ExecutionPolicy",
            "Bypass",
            "-Command",
            ps_script,
        ]

        proc_res = await process_runner.run(cmd, timeout_seconds=timeout_sec)
        duration = (time.perf_counter() - start) * 1000

        return GuestCommandResult(
            exit_code=proc_res.exit_code,
            stdout=proc_res.stdout,
            stderr=proc_res.stderr,
            duration_ms=duration,
            command=cmd_full,
            backend="winrm",
        )
