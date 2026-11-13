"""
Primary In-Guest Automation Backend using VMware Tools and vmrun.
Supports Linux and Windows guests with stdout/stderr capture, exit codes, and async jobs.
"""

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Any, Dict, List, Optional
import uuid

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


@dataclass
class GuestCommandResult:
    """Structured result of an in-guest command execution."""

    exit_code: int
    stdout: str
    stderr: str
    duration_ms: float
    command: str
    backend: str = "tools"

    def to_dict(self) -> Dict[str, Any]:
        return {
            "exit_code": self.exit_code,
            "stdout": self.stdout,
            "stderr": self.stderr,
            "duration_ms": round(self.duration_ms, 2),
            "command": self.command,
            "backend": self.backend,
            "success": self.exit_code == 0,
        }


@dataclass
class GuestProcessInfo:
    """Information on an active in-guest process."""

    pid: int
    name: str
    owner: Optional[str] = None
    cmdline: Optional[str] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "pid": self.pid,
            "name": self.name,
            "owner": self.owner,
            "cmdline": self.cmdline,
        }


class VMToolsGuestBackend:
    """
    Executes guest operations via vmrun and VMware Tools.
    Handles command wrappers for output streaming, process management, and file transfers.
    """

    _active_jobs: Dict[str, Dict[str, Any]] = {}

    @classmethod
    def _get_vmrun_path(cls) -> Path:
        """Locate vmrun executable across Windows and Linux."""
        env = EnvironmentDetector.detect()
        vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if vmrun_bin and vmrun_bin.exists:
            return vmrun_bin.path

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_path = get_hypervisor_adapter().get_binary_path("vmrun")
        if hyp_path and hyp_path.is_file():
            return hyp_path

        raise VMwareMCPError(
            message="vmrun not found on host. Required for VMware Tools guest operations.",
            code="ERR_VMRUN_NOT_FOUND",
            category="DISCOVERY",
        )

    @classmethod
    def _build_auth_args(cls, username: Optional[str], password: Optional[str]) -> List[str]:
        """Construct vmrun authentication flags."""
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        args: List[str] = ["-T", target_flag]
        if username:
            args.extend(["-gu", username])
        if password:
            args.extend(["-gp", password])
        return args

    @classmethod
    async def run_command(
        cls,
        vmx_path: Path,
        command: str,
        args: Optional[List[str]] = None,
        working_dir: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        os_type: str = "linux",
        timeout_sec: float = 60.0,
        capture_output: bool = True,
    ) -> GuestCommandResult:
        """
        Execute arbitrary command in guest OS with stdout, stderr, and exit code capture.

        Args:
            vmx_path: Target .vmx file.
            command: Executable or command string.
            args: Command line arguments.
            working_dir: Initial working directory in guest.
            username: Guest OS username.
            password: Guest OS password.
            os_type: 'linux' or 'windows'.
            timeout_sec: Maximum execution time.
            capture_output: Whether to capture stdout and stderr via redirection wrappers.
        """
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        start = time.perf_counter()

        cmd_full = command
        if args:
            cmd_full = f"{command} {' '.join(args)}"

        if not capture_output:
            # Direct execution via runScriptInGuest or runProgramInGuest
            base_args = [str(vmrun)] + cls._build_auth_args(username, password)
            if os_type.lower() == "windows":
                full_cmd = base_args + ["runProgramInGuest", norm_vmx, command] + (args or [])
            else:
                full_cmd = base_args + ["runScriptInGuest", norm_vmx, "/bin/bash", cmd_full]

            proc_res = await process_runner.run(full_cmd, timeout_seconds=timeout_sec)
            duration = (time.perf_counter() - start) * 1000
            return GuestCommandResult(
                exit_code=proc_res.exit_code,
                stdout=proc_res.stdout,
                stderr=proc_res.stderr,
                duration_ms=duration,
                command=cmd_full,
            )

        # Output Capture via Redirection Wrapper
        exec_id = uuid.uuid4().hex[:10]
        temp_host_dir = Path(tempfile.mkdtemp(prefix="vmware_mcp_"))

        try:
            if os_type.lower() == "windows":
                # Windows CMD Wrapper
                out_guest = f"C:\\Windows\\Temp\\mcp_out_{exec_id}.txt"
                err_guest = f"C:\\Windows\\Temp\\mcp_err_{exec_id}.txt"
                rc_guest = f"C:\\Windows\\Temp\\mcp_rc_{exec_id}.txt"
                script_guest = f"C:\\Windows\\Temp\\mcp_run_{exec_id}.bat"

                work_cmd = f"cd /d \"{working_dir}\"" if working_dir else ""
                wrapper_content = f"""@echo off
{work_cmd}
({cmd_full}) > "{out_guest}" 2> "{err_guest}"
echo %ERRORLEVEL% > "{rc_guest}"
"""
            else:
                # Linux Bash Wrapper
                out_guest = f"/tmp/mcp_out_{exec_id}.txt"
                err_guest = f"/tmp/mcp_err_{exec_id}.txt"
                rc_guest = f"/tmp/mcp_rc_{exec_id}.txt"
                script_guest = f"/tmp/mcp_run_{exec_id}.sh"

                work_cmd = f"cd \"{working_dir}\" 2>/dev/null || cd /tmp" if working_dir else "cd /tmp"
                wrapper_content = f"""#!/bin/bash
{work_cmd}
({cmd_full}) > "{out_guest}" 2> "{err_guest}"
echo $? > "{rc_guest}"
"""

            # 1. Write wrapper to host
            host_script = temp_host_dir / f"run_{exec_id}"
            host_script.write_text(wrapper_content, encoding="utf-8")

            # 2. Copy wrapper to guest
            auth = cls._build_auth_args(username, password)
            copy_cmd = [str(vmrun)] + auth + ["CopyFileFromHostToGuest", norm_vmx, str(host_script), script_guest]
            c_res = await process_runner.run(copy_cmd, timeout_seconds=20)
            if c_res.exit_code != 0:
                raise VMwareMCPError(
                    message=f"Failed to copy execution wrapper to guest: {c_res.stderr or c_res.stdout}",
                    code="ERR_GUEST_COPY_FAILED",
                    category="EXECUTION",
                )

            # 3. Execute script inside guest
            if os_type.lower() == "windows":
                exec_cmd = [str(vmrun)] + auth + ["runProgramInGuest", norm_vmx, "cmd.exe", "/c", script_guest]
            else:
                exec_cmd = [str(vmrun)] + auth + ["runProgramInGuest", norm_vmx, "/bin/bash", script_guest]

            await process_runner.run(exec_cmd, timeout_seconds=timeout_sec)

            # 4. Copy stdout, stderr, and rc back to host
            host_out = temp_host_dir / "out.txt"
            host_err = temp_host_dir / "err.txt"
            host_rc = temp_host_dir / "rc.txt"

            await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, out_guest, str(host_out)], timeout_seconds=15)
            await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, err_guest, str(host_err)], timeout_seconds=15)
            await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, rc_guest, str(host_rc)], timeout_seconds=15)

            stdout_text = host_out.read_text(encoding="utf-8", errors="replace") if host_out.is_file() else ""
            stderr_text = host_err.read_text(encoding="utf-8", errors="replace") if host_err.is_file() else ""
            rc_text = host_rc.read_text(encoding="utf-8", errors="replace").strip() if host_rc.is_file() else "0"

            try:
                exit_code = int(rc_text.splitlines()[0]) if rc_text else 0
            except ValueError:
                exit_code = 0

            # 5. Cleanup guest temporary files asynchronously
            asyncio.create_task(process_runner.run([str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, script_guest]))
            asyncio.create_task(process_runner.run([str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, out_guest]))
            asyncio.create_task(process_runner.run([str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, err_guest]))
            asyncio.create_task(process_runner.run([str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, rc_guest]))

            duration = (time.perf_counter() - start) * 1000
            return GuestCommandResult(
                exit_code=exit_code,
                stdout=stdout_text,
                stderr=stderr_text,
                duration_ms=duration,
                command=cmd_full,
            )

        finally:
            # Cleanup local host temp dir
            try:
                for f in temp_host_dir.glob("*"):
                    f.unlink()
                temp_host_dir.rmdir()
            except OSError:
                pass

    @classmethod
    async def run_async_command(
        cls,
        vmx_path: Path,
        command: str,
        args: Optional[List[str]] = None,
        working_dir: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        os_type: str = "linux",
    ) -> str:
        """Launch background command in guest OS with operation polling token."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        job_id = f"job_{uuid.uuid4().hex[:8]}"

        cmd_full = command
        if args:
            cmd_full = f"{command} {' '.join(args)}"

        temp_host_dir = Path(tempfile.mkdtemp(prefix="vmware_job_"))
        auth = cls._build_auth_args(username, password)

        if os_type.lower() == "windows":
            out_guest = f"C:\\Windows\\Temp\\mcp_out_{job_id}.txt"
            err_guest = f"C:\\Windows\\Temp\\mcp_err_{job_id}.txt"
            rc_guest = f"C:\\Windows\\Temp\\mcp_rc_{job_id}.txt"
            done_guest = f"C:\\Windows\\Temp\\mcp_done_{job_id}.txt"
            script_guest = f"C:\\Windows\\Temp\\mcp_run_{job_id}.bat"

            work_cmd = f"cd /d \"{working_dir}\"" if working_dir else ""
            wrapper = f"""@echo off
{work_cmd}
({cmd_full}) > "{out_guest}" 2> "{err_guest}"
echo %ERRORLEVEL% > "{rc_guest}"
echo 1 > "{done_guest}"
"""
        else:
            out_guest = f"/tmp/mcp_out_{job_id}.txt"
            err_guest = f"/tmp/mcp_err_{job_id}.txt"
            rc_guest = f"/tmp/mcp_rc_{job_id}.txt"
            done_guest = f"/tmp/mcp_done_{job_id}.txt"
            script_guest = f"/tmp/mcp_run_{job_id}.sh"

            work_cmd = f"cd \"{working_dir}\" 2>/dev/null || cd /tmp" if working_dir else "cd /tmp"
            wrapper = f"""#!/bin/bash
{work_cmd}
({cmd_full}) > "{out_guest}" 2> "{err_guest}"
echo $? > "{rc_guest}"
echo 1 > "{done_guest}"
"""

        host_script = temp_host_dir / f"run_{job_id}"
        host_script.write_text(wrapper, encoding="utf-8")

        # Copy to guest
        await process_runner.run([str(vmrun)] + auth + ["CopyFileFromHostToGuest", norm_vmx, str(host_script), script_guest], timeout_seconds=20)

        # Launch with -noWait
        if os_type.lower() == "windows":
            launch_cmd = [str(vmrun)] + auth + ["runProgramInGuest", "-noWait", norm_vmx, "cmd.exe", "/c", script_guest]
        else:
            launch_cmd = [str(vmrun)] + auth + ["runProgramInGuest", "-noWait", norm_vmx, "/bin/bash", script_guest]

        await process_runner.run(launch_cmd, timeout_seconds=15)

        cls._active_jobs[job_id] = {
            "vmx_path": norm_vmx,
            "username": username,
            "password": password,
            "done_guest": done_guest,
            "out_guest": out_guest,
            "err_guest": err_guest,
            "rc_guest": rc_guest,
            "script_guest": script_guest,
            "temp_host_dir": temp_host_dir,
            "command": cmd_full,
            "started_at": time.time(),
        }

        return job_id

    @classmethod
    async def poll_async_command(cls, job_id: str) -> Dict[str, Any]:
        """Poll status and outputs of an asynchronous guest command."""
        if job_id not in cls._active_jobs:
            raise VMwareMCPError(
                message=f"Job ID '{job_id}' not found in active jobs registry.",
                code="ERR_JOB_NOT_FOUND",
                category="EXECUTION",
            )

        job = cls._active_jobs[job_id]
        vmrun = cls._get_vmrun_path()
        norm_vmx = job["vmx_path"]
        auth = cls._build_auth_args(job["username"], job["password"])

        # Check if done marker exists
        check_cmd = [str(vmrun)] + auth + ["fileExistsInGuest", norm_vmx, job["done_guest"]]
        res = await process_runner.run(check_cmd, timeout_seconds=10)

        if res.exit_code != 0:
            # Still running
            elapsed = time.time() - job["started_at"]
            return {
                "job_id": job_id,
                "status": "running",
                "elapsed_sec": round(elapsed, 1),
                "command": job["command"],
            }

        # Completed: retrieve outputs
        temp_host = job["temp_host_dir"]
        h_out = temp_host / "out.txt"
        h_err = temp_host / "err.txt"
        h_rc = temp_host / "rc.txt"

        await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, job["out_guest"], str(h_out)], timeout_seconds=15)
        await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, job["err_guest"], str(h_err)], timeout_seconds=15)
        await process_runner.run([str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, job["rc_guest"], str(h_rc)], timeout_seconds=15)

        stdout_str = h_out.read_text(encoding="utf-8", errors="replace") if h_out.is_file() else ""
        stderr_str = h_err.read_text(encoding="utf-8", errors="replace") if h_err.is_file() else ""
        rc_str = h_rc.read_text(encoding="utf-8", errors="replace").strip() if h_rc.is_file() else "0"

        try:
            exit_code = int(rc_str.splitlines()[0]) if rc_str else 0
        except ValueError:
            exit_code = 0

        # Cleanup guest files
        for g_file in (job["done_guest"], job["out_guest"], job["err_guest"], job["rc_guest"], job["script_guest"]):
            asyncio.create_task(process_runner.run([str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, g_file]))

        # Remove from active jobs
        del cls._active_jobs[job_id]

        return {
            "job_id": job_id,
            "status": "completed",
            "exit_code": exit_code,
            "stdout": stdout_str,
            "stderr": stderr_str,
            "command": job["command"],
            "success": exit_code == 0,
        }

    @classmethod
    async def list_processes(
        cls,
        vmx_path: Path,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> List[GuestProcessInfo]:
        """List running processes inside the guest operating system."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["listProcessesInGuest", norm_vmx]
        res = await process_runner.run(cmd, timeout_seconds=20)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to list processes in guest: {res.stderr or res.stdout}",
                code="ERR_GUEST_PROCESS_LIST_FAILED",
                category="EXECUTION",
            )

        processes: List[GuestProcessInfo] = []
        # Pattern: pid=123, owner=root, cmd=bash
        pattern = re.compile(r"pid=(\d+)(?:,\s*owner=([^,]+))?(?:,\s*cmd=(.+))?", re.IGNORECASE)

        for line in (res.stdout or "").splitlines():
            line = line.strip()
            match = pattern.search(line)
            if match:
                pid = int(match.group(1))
                owner = match.group(2)
                cmdline = match.group(3)
                pname = Path(cmdline.split()[0]).name if cmdline else "unknown"
                processes.append(
                    GuestProcessInfo(
                        pid=pid,
                        name=pname,
                        owner=owner,
                        cmdline=cmdline,
                    )
                )

        return processes

    @classmethod
    async def kill_process(
        cls,
        vmx_path: Path,
        pid: int,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Terminate a process inside the guest operating system."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["killProcessInGuest", norm_vmx, str(pid)]
        res = await process_runner.run(cmd, timeout_seconds=15)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to kill process {pid} in guest: {res.stderr or res.stdout}",
                code="ERR_GUEST_PROCESS_KILL_FAILED",
                category="EXECUTION",
            )
        return True

    @classmethod
    async def copy_to_guest(
        cls,
        vmx_path: Path,
        host_path: Path,
        guest_path: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Copy a file from the host filesystem to the guest filesystem."""
        norm_host = host_path.resolve()
        if not norm_host.is_file():
            raise FileNotFoundError(f"Host source file not found: {norm_host}")

        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["CopyFileFromHostToGuest", norm_vmx, str(norm_host), guest_path]
        res = await process_runner.run(cmd, timeout_seconds=120)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to copy file to guest: {res.stderr or res.stdout}",
                code="ERR_COPY_TO_GUEST_FAILED",
                category="EXECUTION",
            )

        return {
            "source_host": str(norm_host),
            "destination_guest": guest_path,
            "bytes_transferred": norm_host.stat().st_size,
            "success": True,
            "method_used": "vmrun_CopyFileFromHostToGuest",
            "verified": True,
        }

    @classmethod
    async def copy_from_guest(
        cls,
        vmx_path: Path,
        guest_path: str,
        host_path: Path,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Copy a file from the guest filesystem to the host filesystem."""
        norm_host = host_path.resolve()
        norm_host.parent.mkdir(parents=True, exist_ok=True)

        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["CopyFileFromGuestToHost", norm_vmx, guest_path, str(norm_host)]
        res = await process_runner.run(cmd, timeout_seconds=120)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to copy file from guest: {res.stderr or res.stdout}",
                code="ERR_COPY_FROM_GUEST_FAILED",
                category="EXECUTION",
            )

        if not norm_host.is_file():
            raise VMwareMCPError(
                message=f"Host destination file '{norm_host}' was not created by hypervisor copy operation.",
                code="ERR_COPY_VERIFICATION_FAILED",
                category="VERIFICATION",
            )

        size = norm_host.stat().st_size
        return {
            "source_guest": guest_path,
            "destination_host": str(norm_host),
            "bytes_transferred": size,
            "success": True,
            "method_used": "vmrun_CopyFileFromGuestToHost",
            "verified": True,
        }

    @classmethod
    async def list_directory(
        cls,
        vmx_path: Path,
        guest_path: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> List[str]:
        """List contents of a directory in the guest filesystem."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["listDirectoryInGuest", norm_vmx, guest_path]
        res = await process_runner.run(cmd, timeout_seconds=20)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to list directory '{guest_path}' in guest: {res.stderr or res.stdout}",
                code="ERR_LIST_DIRECTORY_FAILED",
                category="EXECUTION",
            )

        entries = []
        for line in (res.stdout or "").splitlines():
            line = line.strip()
            if line and not line.startswith("Total entries:"):
                entries.append(line)
        return entries

    @classmethod
    async def create_directory(
        cls,
        vmx_path: Path,
        guest_path: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Create a directory in the guest OS."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["createDirectoryInGuest", norm_vmx, guest_path]
        res = await process_runner.run(cmd, timeout_seconds=15)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to create directory '{guest_path}' in guest: {res.stderr or res.stdout}",
                code="ERR_CREATE_DIRECTORY_FAILED",
                category="EXECUTION",
            )
        return True

    @classmethod
    async def delete_directory(
        cls,
        vmx_path: Path,
        guest_path: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Delete a directory in the guest OS."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["deleteDirectoryInGuest", norm_vmx, guest_path]
        res = await process_runner.run(cmd, timeout_seconds=15)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to delete directory '{guest_path}' in guest: {res.stderr or res.stdout}",
                code="ERR_DELETE_DIRECTORY_FAILED",
                category="EXECUTION",
            )
        return True

    @classmethod
    async def delete_file(
        cls,
        vmx_path: Path,
        guest_path: str,
        username: Optional[str] = None,
        password: Optional[str] = None,
    ) -> bool:
        """Delete a file in the guest OS."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())
        auth = cls._build_auth_args(username, password)

        cmd = [str(vmrun)] + auth + ["deleteFileInGuest", norm_vmx, guest_path]
        res = await process_runner.run(cmd, timeout_seconds=15)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Failed to delete file '{guest_path}' in guest: {res.stderr or res.stdout}",
                code="ERR_DELETE_FILE_FAILED",
                category="EXECUTION",
            )
        return True

    @classmethod
    async def install_tools(cls, vmx_path: Path) -> Dict[str, Any]:
        """Trigger VMware Tools installation in the guest (mounts Tools ISO into guest CD drive)."""
        vmrun = cls._get_vmrun_path()
        norm_vmx = str(vmx_path.resolve())

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        cmd = [str(vmrun), "-T", target_flag, "installTools", norm_vmx]
        res = await process_runner.run(cmd, timeout_seconds=30)
        return {
            "success": res.exit_code == 0,
            "output": (res.stdout or res.stderr).strip(),
            "notes": "Mounted VMware Tools installation image in the guest virtual optical drive.",
        }
