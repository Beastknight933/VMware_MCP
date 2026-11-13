"""
Unified Guest Operating System Orchestrator.
Dispatches commands across VMware Tools, SSH, and WinRM with automatic backend selection.
"""

from pathlib import Path
import tempfile
from typing import Any, Dict, List, Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.guest.credentials import CredentialVault
from vmware_mcp.guest.readiness import GuestReadinessChecker, GuestReadinessReport
from vmware_mcp.guest.ssh_backend import SSHGuestBackend
from vmware_mcp.guest.tools_backend import GuestCommandResult, GuestProcessInfo, VMToolsGuestBackend
from vmware_mcp.guest.winrm_backend import WinRMGuestBackend
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser


class GuestManager:
    """High-level orchestrator for in-guest operations, file management, and system inspection."""

    @classmethod
    def _detect_os_type(cls, vmx_path: Path, override_type: Optional[str] = None) -> str:
        """Determine if guest is Linux or Windows based on VMX guestOS string or override."""
        if override_type and override_type.lower() in ("linux", "windows"):
            return override_type.lower()

        entries = VMXParser.parse_file(vmx_path)
        guest_os = entries.get("guestOS", "").lower()

        if "windows" in guest_os or "win" in guest_os:
            return "windows"
        return "linux"

    @classmethod
    def _resolve_auth(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Resolve guest credentials from explicit parameters or encrypted CredentialVault."""
        if username:
            return {
                "username": username,
                "password": password,
                "private_key_path": key_path,
                "profile_name": profile_name or "adhoc",
            }

        cred = CredentialVault.get_credential(profile_name=profile_name, vm_identifier=str(vmx_path))
        if cred:
            return {
                "username": cred["username"],
                "password": cred["password"],
                "private_key_path": cred["private_key_path"],
                "profile_name": cred["profile_name"],
            }

        # Fallback to guest user environment or default if none stored
        return {
            "username": None,
            "password": None,
            "private_key_path": None,
            "profile_name": "anonymous",
        }

    @classmethod
    async def exec(
        cls,
        vmx_path: Path,
        command: str,
        args: Optional[List[str]] = None,
        working_dir: Optional[str] = None,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        backend: str = "auto",
        timeout_sec: float = 60.0,
    ) -> GuestCommandResult:
        """Execute arbitrary command in guest using optimal backend."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("guest_exec", OperationType.MUTATE)

        auth = cls._resolve_auth(vmx_path, profile_name, username, password)
        os_type = cls._detect_os_type(vmx_path)
        norm_vmx = vmx_path.resolve()

        chosen_backend = backend.lower()
        if chosen_backend == "auto":
            readiness = await GuestReadinessChecker.check_readiness(norm_vmx)
            chosen_backend = readiness.recommended_backend
            if chosen_backend == "none":
                chosen_backend = "tools"  # fallback attempt

        if chosen_backend == "ssh":
            state = await StateInspector.inspect(norm_vmx)
            if not state.ip_address:
                raise VMwareMCPError(
                    message="Cannot use SSH backend: Guest IP address is unresolved.",
                    code="ERR_IP_UNRESOLVED",
                    category="NETWORK",
                )
            return await SSHGuestBackend.run_command(
                ip_address=state.ip_address,
                command=command,
                args=args,
                working_dir=working_dir,
                username=auth["username"] or "root",
                password=auth["password"],
                key_path=auth["private_key_path"],
                timeout_sec=timeout_sec,
            )

        elif chosen_backend == "winrm":
            state = await StateInspector.inspect(norm_vmx)
            if not state.ip_address:
                raise VMwareMCPError(
                    message="Cannot use WinRM backend: Guest IP address is unresolved.",
                    code="ERR_IP_UNRESOLVED",
                    category="NETWORK",
                )
            return await WinRMGuestBackend.run_command(
                ip_address=state.ip_address,
                command=command,
                args=args,
                working_dir=working_dir,
                username=auth["username"] or "Administrator",
                password=auth["password"],
                timeout_sec=timeout_sec,
            )

        else:
            # VMware Tools backend (default)
            return await VMToolsGuestBackend.run_command(
                vmx_path=norm_vmx,
                command=command,
                args=args,
                working_dir=working_dir,
                username=auth["username"],
                password=auth["password"],
                os_type=os_type,
                timeout_sec=timeout_sec,
                capture_output=True,
            )

    @classmethod
    async def exec_script(
        cls,
        vmx_path: Path,
        script_content: str,
        interpreter: Optional[str] = None,
        working_dir: Optional[str] = None,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        backend: str = "auto",
        timeout_sec: float = 60.0,
    ) -> GuestCommandResult:
        """Execute arbitrary multi-line script in guest OS."""
        os_type = cls._detect_os_type(vmx_path)
        temp_dir = Path(tempfile.mkdtemp(prefix="vmware_mcp_script_"))

        try:
            if os_type == "windows":
                ext = ".bat" if not interpreter or "cmd" in interpreter else ".ps1"
                local_file = temp_dir / f"script{ext}"
                local_file.write_text(script_content, encoding="utf-8")
                guest_dest = f"C:\\Windows\\Temp\\mcp_script{ext}"
                await cls.copy_to(vmx_path, local_file, guest_dest, profile_name, username, password)

                runner = interpreter or ("powershell.exe -File" if ext == ".ps1" else "cmd.exe /c")
                return await cls.exec(
                    vmx_path=vmx_path,
                    command=f"{runner} {guest_dest}",
                    working_dir=working_dir,
                    profile_name=profile_name,
                    username=username,
                    password=password,
                    backend=backend,
                    timeout_sec=timeout_sec,
                )
            else:
                local_file = temp_dir / "script.sh"
                local_file.write_text(f"#!/bin/bash\n{script_content}\n", encoding="utf-8")
                guest_dest = "/tmp/mcp_script.sh"
                await cls.copy_to(vmx_path, local_file, guest_dest, profile_name, username, password)

                runner = interpreter or "/bin/bash"
                return await cls.exec(
                    vmx_path=vmx_path,
                    command=f"{runner} {guest_dest}",
                    working_dir=working_dir,
                    profile_name=profile_name,
                    username=username,
                    password=password,
                    backend=backend,
                    timeout_sec=timeout_sec,
                )
        finally:
            try:
                for f in temp_dir.glob("*"):
                    f.unlink()
                temp_dir.rmdir()
            except OSError:
                pass

    @classmethod
    async def copy_to(
        cls,
        vmx_path: Path,
        host_path: Path,
        guest_path: str,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Copy file from host to guest."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        from vmware_mcp.security.path_guard import PathGuard
        PermissionController.check_permission("guest_copy_to", OperationType.MUTATE)
        PathGuard.validate_contained_path(host_path, must_exist=True)

        auth = cls._resolve_auth(vmx_path, profile_name, username, password)
        return await VMToolsGuestBackend.copy_to_guest(
            vmx_path=vmx_path,
            host_path=host_path,
            guest_path=guest_path,
            username=auth["username"],
            password=auth["password"],
        )

    @classmethod
    async def copy_from(
        cls,
        vmx_path: Path,
        guest_path: str,
        host_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Copy file from guest to host."""
        from vmware_mcp.security.path_guard import PathGuard
        PathGuard.validate_contained_path(host_path)

        auth = cls._resolve_auth(vmx_path, profile_name, username, password)
        return await VMToolsGuestBackend.copy_from_guest(
            vmx_path=vmx_path,
            guest_path=guest_path,
            host_path=host_path,
            username=auth["username"],
            password=auth["password"],
        )

    @classmethod
    async def read_file(
        cls,
        vmx_path: Path,
        guest_path: str,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        max_bytes: int = 1048576,
    ) -> str:
        """Read text contents of a file inside the guest filesystem."""
        temp_dir = Path(tempfile.mkdtemp(prefix="vmware_mcp_read_"))
        temp_host = temp_dir / "target.txt"

        try:
            await cls.copy_from(vmx_path, guest_path, temp_host, profile_name, username, password)
            if not temp_host.is_file():
                raise FileNotFoundError(f"Could not retrieve file '{guest_path}' from guest.")
            with open(temp_host, "rb") as f:
                content_bytes = f.read(max_bytes)
            return content_bytes.decode("utf-8", errors="replace")
        finally:
            try:
                temp_host.unlink(missing_ok=True)
                temp_dir.rmdir()
            except OSError:
                pass

    @classmethod
    async def write_file(
        cls,
        vmx_path: Path,
        guest_path: str,
        content: str,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        append: bool = False,
    ) -> Dict[str, Any]:
        """Create or update a text file in the guest."""
        if append:
            existing = ""
            try:
                existing = await cls.read_file(vmx_path, guest_path, profile_name, username, password)
            except Exception:
                pass
            content = existing + content

        temp_dir = Path(tempfile.mkdtemp(prefix="vmware_mcp_write_"))
        temp_host = temp_dir / "write.txt"
        try:
            temp_host.write_text(content, encoding="utf-8")
            res = await cls.copy_to(vmx_path, temp_host, guest_path, profile_name, username, password)
            return {"guest_path": guest_path, "bytes_written": len(content.encode("utf-8")), "success": True}
        finally:
            try:
                temp_host.unlink(missing_ok=True)
                temp_dir.rmdir()
            except OSError:
                pass

    @classmethod
    async def list_processes(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> List[GuestProcessInfo]:
        """List active processes inside the guest."""
        auth = cls._resolve_auth(vmx_path, profile_name, username, password)
        return await VMToolsGuestBackend.list_processes(
            vmx_path=vmx_path,
            username=auth["username"],
            password=auth["password"],
        )

    @classmethod
    async def kill_process(
        cls,
        vmx_path: Path,
        pid: int,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Kill a running process in the guest."""
        from vmware_mcp.security.permissions import OperationType, PermissionController
        PermissionController.check_permission("guest_kill_process", OperationType.MUTATE)

        auth = cls._resolve_auth(vmx_path, profile_name, username, password)
        return await VMToolsGuestBackend.kill_process(
            vmx_path=vmx_path,
            pid=pid,
            username=auth["username"],
            password=auth["password"],
        )

    @classmethod
    async def get_os_info(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Retrieve OS distribution, kernel, architecture, and hostname from guest."""
        os_type = cls._detect_os_type(vmx_path)

        if os_type == "windows":
            cmd = "powershell.exe -NoProfile -Command \"@{ HostName = $env:COMPUTERNAME; OS = (Get-CimInstance Win32_OperatingSystem).Caption; Version = [System.Environment]::OSVersion.VersionString; Arch = $env:PROCESSOR_ARCHITECTURE } | ConvertTo-Json\""
            res = await cls.exec(vmx_path, cmd, profile_name=profile_name, username=username, password=password)
            return {"os_type": "windows", "raw_output": res.stdout.strip(), "success": res.success}
        else:
            cmd = "uname -s -r -m && cat /etc/os-release 2>/dev/null | grep -E '^(PRETTY_NAME|NAME|VERSION)=' || true"
            res = await cls.exec(vmx_path, cmd, profile_name=profile_name, username=username, password=password)
            return {"os_type": "linux", "details": res.stdout.strip(), "success": res.success}

    @classmethod
    async def get_disk_usage(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Inspect storage space, partitions, and mount points inside the guest."""
        os_type = cls._detect_os_type(vmx_path)
        cmd = "Get-PSDrive -PSProvider FileSystem | Format-Table" if os_type == "windows" else "df -h"
        res = await cls.exec(vmx_path, cmd, profile_name=profile_name, username=username, password=password)
        return {"os_type": os_type, "disk_usage": res.stdout.strip(), "success": res.success}

    @classmethod
    async def list_services(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Inspect running services in guest OS (systemd / Windows Services)."""
        os_type = cls._detect_os_type(vmx_path)
        cmd = "Get-Service | Where-Object Status -eq 'Running' | Select-Object -First 30 Name, DisplayName | Format-Table" if os_type == "windows" else "systemctl list-units --type=service --state=running --no-pager | head -n 35"
        res = await cls.exec(vmx_path, cmd, profile_name=profile_name, username=username, password=password)
        return {"os_type": os_type, "services": res.stdout.strip(), "success": res.success}

    @classmethod
    async def list_users(
        cls,
        vmx_path: Path,
        profile_name: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Inspect user accounts in guest OS."""
        os_type = cls._detect_os_type(vmx_path)
        cmd = "Get-LocalUser | Select-Object Name, Enabled, Description | Format-Table" if os_type == "windows" else "cut -d: -f1,3,6,7 /etc/passwd | head -n 35"
        res = await cls.exec(vmx_path, cmd, profile_name=profile_name, username=username, password=password)
        return {"os_type": os_type, "users": res.stdout.strip(), "success": res.success}
