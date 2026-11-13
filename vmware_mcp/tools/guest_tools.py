"""
MCP Tools for In-Guest Operating System Automation and Remote Operations.
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.guest.credentials import CredentialVault
from vmware_mcp.guest.manager import GuestManager
from vmware_mcp.guest.readiness import GuestReadinessChecker
from vmware_mcp.guest.tools_backend import VMToolsGuestBackend
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vm.state import StateInspector


def register_guest_tools(server: Any) -> None:
    """Register all in-guest automation, process, file, and system administration tools."""

    @server.tool(
        name="guest_check_readiness",
        description="Discover if in-guest execution is ready, check VMware Tools status, IP discovery, SSH, WinRM, and diagnose missing prerequisites.",
    )
    async def guest_check_readiness(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Check guest automation readiness."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestReadinessChecker.check_readiness(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_check_readiness", {"identifier": identifier}, duration, True, res.to_dict())
            return res.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_check_readiness", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_set_credential",
        description="Store encrypted guest operating system credentials in the isolated credential vault. Never leaks passwords in logs.",
    )
    async def guest_set_credential(
        profile_name: str = Field(description="Unique profile identifier (e.g. 'ubuntu_root', 'win_admin', 'default')"),
        username: str = Field(description="Username inside the guest operating system"),
        password: Optional[str] = Field(default=None, description="Plaintext password inside guest (immediately encrypted with AES-128-CBC)"),
        private_key_path: Optional[str] = Field(default=None, description="Path to SSH private key file on host"),
        os_type: str = Field(default="auto", description="Guest OS type: 'linux', 'windows', or 'auto'"),
        auth_mechanism: str = Field(default="tools", description="Preferred backend: 'tools', 'ssh', 'winrm', or 'auto'"),
        associated_vms: Optional[List[str]] = Field(default=None, description="List of VM names or paths to automatically bind to this profile"),
    ) -> Dict[str, Any]:
        """Store guest credentials."""
        start = time.perf_counter()
        params = {"profile_name": profile_name, "username": username, "os_type": os_type, "auth_mechanism": auth_mechanism}
        try:
            profile = CredentialVault.store_credential(
                profile_name=profile_name,
                username=username,
                password=password,
                private_key_path=private_key_path,
                os_type=os_type,
                auth_mechanism=auth_mechanism,
                associated_vms=associated_vms,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_set_credential", params, duration, True, profile.model_dump())
            return profile.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_set_credential", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_list_credentials",
        description="List stored guest operating system credential profiles with passwords safely redacted.",
    )
    async def guest_list_credentials() -> Dict[str, Any]:
        """List stored guest profiles."""
        start = time.perf_counter()
        try:
            profiles = CredentialVault.list_credentials()
            duration = (time.perf_counter() - start) * 1000
            serialized = [p.model_dump() for p in profiles]
            audit_logger.record_event("guest_list_credentials", {}, duration, True, serialized)
            return {"profiles": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_credentials", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_remove_credential",
        description="Remove a guest credential profile from the vault.",
    )
    async def guest_remove_credential(
        profile_name: str = Field(description="Profile name to remove"),
    ) -> Dict[str, Any]:
        """Remove guest credential profile."""
        start = time.perf_counter()
        try:
            removed = CredentialVault.remove_credential(profile_name)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_remove_credential", {"profile_name": profile_name}, duration, True, {"removed": removed})
            return {"profile_name": profile_name, "removed": removed}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_remove_credential", {"profile_name": profile_name}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_exec",
        description="Execute an arbitrary command inside a Linux or Windows guest with working directory support, stdout, stderr, and exit code capture.",
    )
    async def guest_exec(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        command: str = Field(description="Executable name or shell command to run"),
        args: Optional[List[str]] = Field(default=None, description="Command arguments"),
        working_dir: Optional[str] = Field(default=None, description="Initial working directory inside guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile to use"),
        username: Optional[str] = Field(default=None, description="Ad-hoc guest OS username"),
        password: Optional[str] = Field(default=None, description="Ad-hoc guest OS password"),
        backend: str = Field(default="auto", description="Execution backend: 'auto', 'tools', 'ssh', or 'winrm'"),
        timeout_sec: float = Field(default=60.0, description="Execution timeout in seconds"),
    ) -> Dict[str, Any]:
        """Execute command in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "command": command, "working_dir": working_dir, "backend": backend}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.exec(
                vmx_path=vmx_path,
                command=command,
                args=args,
                working_dir=working_dir,
                profile_name=profile_name,
                username=username,
                password=password,
                backend=backend,
                timeout_sec=timeout_sec,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_exec", params, duration, True, res.to_dict())
            return res.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_exec", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_exec_script",
        description="Execute a multi-line script (bash, sh, PowerShell, or batch) inside the guest OS.",
    )
    async def guest_exec_script(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        script_content: str = Field(description="Full text of script to execute"),
        interpreter: Optional[str] = Field(default=None, description="Interpreter path (e.g. '/bin/bash', 'powershell.exe')"),
        working_dir: Optional[str] = Field(default=None, description="Working directory inside guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Ad-hoc guest username"),
        password: Optional[str] = Field(default=None, description="Ad-hoc guest password"),
        backend: str = Field(default="auto", description="Backend ('auto', 'tools', 'ssh', 'winrm')"),
        timeout_sec: float = Field(default=60.0, description="Execution timeout in seconds"),
    ) -> Dict[str, Any]:
        """Execute script in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "interpreter": interpreter, "backend": backend}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.exec_script(
                vmx_path=vmx_path,
                script_content=script_content,
                interpreter=interpreter,
                working_dir=working_dir,
                profile_name=profile_name,
                username=username,
                password=password,
                backend=backend,
                timeout_sec=timeout_sec,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_exec_script", params, duration, True, res.to_dict())
            return res.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_exec_script", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_start_process",
        description="Launch an asynchronous long-running process in the guest and receive a polling job ID.",
    )
    async def guest_start_process(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        command: str = Field(description="Command or program to start in background"),
        args: Optional[List[str]] = Field(default=None, description="Command arguments"),
        working_dir: Optional[str] = Field(default=None, description="Working directory in guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Start async process in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "command": command}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            auth = GuestManager._resolve_auth(vmx_path, profile_name, username, password)
            os_type = GuestManager._detect_os_type(vmx_path)
            job_id = await VMToolsGuestBackend.run_async_command(
                vmx_path=vmx_path,
                command=command,
                args=args,
                working_dir=working_dir,
                username=auth["username"],
                password=auth["password"],
                os_type=os_type,
            )
            duration = (time.perf_counter() - start) * 1000
            res = {"job_id": job_id, "status": "started", "command": command}
            audit_logger.record_event("guest_start_process", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_start_process", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_poll_process",
        description="Poll status, exit code, stdout, and stderr of a background command started with guest_start_process.",
    )
    async def guest_poll_process(
        job_id: str = Field(description="Job identifier returned by guest_start_process"),
    ) -> Dict[str, Any]:
        """Poll background job status."""
        start = time.perf_counter()
        try:
            res = await VMToolsGuestBackend.poll_async_command(job_id)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_poll_process", {"job_id": job_id}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_poll_process", {"job_id": job_id}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_list_processes",
        description="List all active processes running inside the guest operating system (PID, name, owner, command line).",
    )
    async def guest_list_processes(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """List running guest processes."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            processes = await GuestManager.list_processes(vmx_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            serialized = [p.to_dict() for p in processes]
            audit_logger.record_event("guest_list_processes", {"identifier": identifier}, duration, True, serialized)
            return {"total_processes": len(serialized), "processes": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_processes", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_kill_process",
        description="Terminate a process inside the guest operating system by PID.",
    )
    async def guest_kill_process(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        pid: int = Field(description="Process ID to terminate"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Terminate guest process."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            success = await GuestManager.kill_process(vmx_path, pid, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            res = {"pid": pid, "killed": success}
            audit_logger.record_event("guest_kill_process", {"identifier": identifier, "pid": pid}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_kill_process", {"identifier": identifier, "pid": pid}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_get_os_info",
        description="Inspect guest operating system details (distribution, kernel, architecture, and hostname).",
    )
    async def guest_get_os_info(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Inspect guest OS information."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.get_os_info(vmx_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_get_os_info", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_get_os_info", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_get_ip_address",
        description="Retrieve the IP address of the guest virtual machine via VMware Tools or DHCP lease correlation.",
    )
    async def guest_get_ip_address(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        wait_for_ip: bool = Field(default=True, description="Whether to wait up to timeout_sec for IP assignment"),
        timeout_sec: float = Field(default=30.0, description="Timeout in seconds when waiting for IP"),
    ) -> Dict[str, Any]:
        """Retrieve guest IP address."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            state = await StateInspector.inspect(vmx_path)

            if not state.ip_address and wait_for_ip and state.power_state == "on":
                # Poll StateInspector
                deadline = time.time() + timeout_sec
                while time.time() < deadline:
                    await asyncio.sleep(2.0)
                    state = await StateInspector.inspect(vmx_path)
                    if state.ip_address:
                        break

            duration = (time.perf_counter() - start) * 1000
            res = {
                "vmx_path": str(vmx_path),
                "ip_address": state.ip_address,
                "power_state": state.power_state,
                "has_ip": state.ip_address is not None,
            }
            audit_logger.record_event("guest_get_ip_address", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_get_ip_address", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_get_disk_usage",
        description="Inspect guest filesystem partitions, mount points, and available disk capacity.",
    )
    async def guest_get_disk_usage(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Inspect guest disk space."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.get_disk_usage(vmx_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_get_disk_usage", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_get_disk_usage", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_list_users",
        description="Inspect user accounts and shell configurations in the guest OS.",
    )
    async def guest_list_users(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """List guest users."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.list_users(vmx_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_users", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_users", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_list_services",
        description="Inspect running system services in the guest OS (systemd / Windows Services).",
    )
    async def guest_list_services(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """List running guest services."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.list_services(vmx_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_services", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_services", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_copy_to",
        description="Copy a file from the Windows host filesystem into the guest virtual machine filesystem.",
    )
    async def guest_copy_to(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        host_path: str = Field(description="Source file path on the host"),
        guest_path: str = Field(description="Destination path inside the guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Copy file from host to guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "host_path": host_path, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            h_path = Path(host_path).resolve()
            res = await GuestManager.copy_to(vmx_path, h_path, guest_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_copy_to", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_copy_to", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_copy_from",
        description="Copy a file from the guest virtual machine filesystem to the Windows host filesystem.",
    )
    async def guest_copy_from(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Source file path inside the guest"),
        host_path: str = Field(description="Destination path on the host"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Copy file from guest to host."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path, "host_path": host_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            h_path = Path(host_path).resolve()
            res = await GuestManager.copy_from(vmx_path, guest_path, h_path, profile_name, username, password)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_copy_from", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_copy_from", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_read_file",
        description="Read text contents of a file inside the guest filesystem.",
    )
    async def guest_read_file(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Path to file in guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
        max_bytes: int = Field(default=1048576, description="Maximum bytes to read (default 1MB)"),
    ) -> Dict[str, Any]:
        """Read file in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            content = await GuestManager.read_file(vmx_path, guest_path, profile_name, username, password, max_bytes)
            duration = (time.perf_counter() - start) * 1000
            res = {"guest_path": guest_path, "content": content, "size_bytes": len(content.encode("utf-8"))}
            audit_logger.record_event("guest_read_file", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_read_file", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_write_file",
        description="Create or overwrite/append text content in a file inside the guest filesystem.",
    )
    async def guest_write_file(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Path to file in guest"),
        content: str = Field(description="Text content to write"),
        append: bool = Field(default=False, description="Whether to append to existing content"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Write file in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path, "append": append}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await GuestManager.write_file(vmx_path, guest_path, content, profile_name, username, password, append)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_write_file", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_write_file", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_list_directory",
        description="List files and subdirectories inside a guest directory.",
    )
    async def guest_list_directory(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Directory path inside guest"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """List directory in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            auth = GuestManager._resolve_auth(vmx_path, profile_name, username, password)
            entries = await VMToolsGuestBackend.list_directory(vmx_path, guest_path, auth["username"], auth["password"])
            duration = (time.perf_counter() - start) * 1000
            res = {"guest_path": guest_path, "total_entries": len(entries), "entries": entries}
            audit_logger.record_event("guest_list_directory", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_list_directory", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_create_directory",
        description="Create a directory inside the guest virtual machine.",
    )
    async def guest_create_directory(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Directory path to create"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Create directory in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            auth = GuestManager._resolve_auth(vmx_path, profile_name, username, password)
            created = await VMToolsGuestBackend.create_directory(vmx_path, guest_path, auth["username"], auth["password"])
            duration = (time.perf_counter() - start) * 1000
            res = {"guest_path": guest_path, "created": created}
            audit_logger.record_event("guest_create_directory", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_create_directory", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_delete_file",
        description="Delete a file inside the guest operating system.",
    )
    async def guest_delete_file(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="File path in guest to delete"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Delete file in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            auth = GuestManager._resolve_auth(vmx_path, profile_name, username, password)
            deleted = await VMToolsGuestBackend.delete_file(vmx_path, guest_path, auth["username"], auth["password"])
            duration = (time.perf_counter() - start) * 1000
            res = {"guest_path": guest_path, "deleted": deleted}
            audit_logger.record_event("guest_delete_file", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_delete_file", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_delete_directory",
        description="Delete a directory inside the guest operating system.",
    )
    async def guest_delete_directory(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        guest_path: str = Field(description="Directory path in guest to delete"),
        profile_name: Optional[str] = Field(default=None, description="Stored credential profile"),
        username: Optional[str] = Field(default=None, description="Guest username"),
        password: Optional[str] = Field(default=None, description="Guest password"),
    ) -> Dict[str, Any]:
        """Delete directory in guest."""
        start = time.perf_counter()
        params = {"identifier": identifier, "guest_path": guest_path}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            auth = GuestManager._resolve_auth(vmx_path, profile_name, username, password)
            deleted = await VMToolsGuestBackend.delete_directory(vmx_path, guest_path, auth["username"], auth["password"])
            duration = (time.perf_counter() - start) * 1000
            res = {"guest_path": guest_path, "deleted": deleted}
            audit_logger.record_event("guest_delete_directory", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_delete_directory", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_tools_status",
        description="Inspect VMware Tools installation and execution status ('running', 'installed', 'uninstalled').",
    )
    async def guest_tools_status(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect VMware Tools status."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            readiness = await GuestReadinessChecker.check_readiness(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            res = {
                "vmx_path": str(vmx_path),
                "tools_status": readiness.tools_status,
                "tools_installed": readiness.tools_installed,
                "tools_running": readiness.tools_running,
            }
            audit_logger.record_event("guest_tools_status", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_tools_status", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="guest_tools_install",
        description="Trigger VMware Tools installation (mounts the VMware Tools ISO image to the guest virtual CD drive).",
    )
    async def guest_tools_install(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Trigger Tools installation ISO mount."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await VMToolsGuestBackend.install_tools(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_tools_install", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("guest_tools_install", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise
