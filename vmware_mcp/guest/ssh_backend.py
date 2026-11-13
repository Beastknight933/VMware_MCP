"""
Alternative In-Guest Communication Backend via SSH / SFTP.
Provides network-level command execution, streaming, and file management for Linux guests.
"""

import asyncio
from pathlib import Path
import time
from typing import Any, Dict, List, Optional
import paramiko

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.guest.tools_backend import GuestCommandResult
from vmware_mcp.logging import logger


class SSHGuestBackend:
    """Executes commands and transfers files via SSH2/SFTP for network-connected Linux and Windows guests."""

    @classmethod
    def _create_client(
        cls,
        ip_address: str,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        timeout_sec: float = 10.0,
    ) -> paramiko.SSHClient:
        """Create and authenticate a paramiko SSHClient."""
        client = paramiko.SSHClient()
        client.set_missing_host_key_policy(paramiko.AutoAddPolicy())

        try:
            client.connect(
                hostname=ip_address,
                port=22,
                username=username,
                password=password,
                key_filename=key_path,
                timeout=timeout_sec,
                allow_agent=False,
                look_for_keys=False,
            )
            return client
        except Exception as e:
            client.close()
            raise VMwareMCPError(
                message=f"SSH connection to {username}@{ip_address}:22 failed: {e}",
                code="ERR_SSH_CONNECTION_FAILED",
                category="NETWORK",
            )

    @classmethod
    async def run_command(
        cls,
        ip_address: str,
        command: str,
        args: Optional[List[str]] = None,
        working_dir: Optional[str] = None,
        username: str = "root",
        password: Optional[str] = None,
        key_path: Optional[str] = None,
        timeout_sec: float = 60.0,
    ) -> GuestCommandResult:
        """Execute command over SSH with stdout, stderr, and exit status capture."""
        start = time.perf_counter()

        cmd_full = command
        if args:
            cmd_full = f"{command} {' '.join(args)}"

        if working_dir:
            cmd_full = f"cd \"{working_dir}\" && {cmd_full}"

        def _exec():
            client = cls._create_client(ip_address, username, password, key_path, timeout_sec=min(timeout_sec, 15.0))
            try:
                stdin, stdout, stderr = client.exec_command(cmd_full, timeout=timeout_sec)
                out_str = stdout.read().decode("utf-8", errors="replace")
                err_str = stderr.read().decode("utf-8", errors="replace")
                exit_code = stdout.channel.recv_exit_status()
                return exit_code, out_str, err_str
            finally:
                client.close()

        loop = asyncio.get_running_loop()
        exit_code, out_str, err_str = await loop.run_in_executor(None, _exec)
        duration = (time.perf_counter() - start) * 1000

        return GuestCommandResult(
            exit_code=exit_code,
            stdout=out_str,
            stderr=err_str,
            duration_ms=duration,
            command=cmd_full,
            backend="ssh",
        )

    @classmethod
    async def copy_to_guest(
        cls,
        ip_address: str,
        host_path: Path,
        guest_path: str,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Upload file via SFTP."""
        norm_host = host_path.resolve()
        if not norm_host.is_file():
            raise FileNotFoundError(f"Host source file not found: {norm_host}")

        def _upload():
            client = cls._create_client(ip_address, username, password, key_path)
            try:
                sftp = client.open_sftp()
                sftp.put(str(norm_host), guest_path)
                sftp.close()
            finally:
                client.close()

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, _upload)

        return {
            "source_host": str(norm_host),
            "destination_guest": guest_path,
            "bytes_transferred": norm_host.stat().st_size,
            "backend": "ssh",
            "success": True,
        }

    @classmethod
    async def copy_from_guest(
        cls,
        ip_address: str,
        guest_path: str,
        host_path: Path,
        username: str,
        password: Optional[str] = None,
        key_path: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Download file via SFTP."""
        norm_host = host_path.resolve()
        norm_host.parent.mkdir(parents=True, exist_ok=True)

        def _download():
            client = cls._create_client(ip_address, username, password, key_path)
            try:
                sftp = client.open_sftp()
                sftp.get(guest_path, str(norm_host))
                sftp.close()
            finally:
                client.close()

        loop = asyncio.get_running_loop()
        await loop.run_in_executor(None, _download)

        size = norm_host.stat().st_size if norm_host.is_file() else 0
        return {
            "source_guest": guest_path,
            "destination_host": str(norm_host),
            "bytes_transferred": size,
            "backend": "ssh",
            "success": True,
        }
