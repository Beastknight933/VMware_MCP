"""
Secure Subprocess Management and Execution Engine for VMware MCP.
"""

import asyncio
from dataclasses import dataclass
import os
from pathlib import Path
import subprocess
import time
from typing import Dict, List, Optional

from vmware_mcp.config import get_config
from vmware_mcp.exceptions import VMwareExecutionError, VMwareTimeoutError
from vmware_mcp.logging import logger, redact_sensitive_data


@dataclass
class ProcessResult:
    """Encapsulates the outcome of an asynchronous subprocess execution."""

    args: List[str]
    exit_code: int
    stdout: str
    stderr: str
    duration_ms: float

    @property
    def success(self) -> bool:
        """Returns True if the process completed with returncode 0."""
        return self.exit_code == 0

    @property
    def command_str(self) -> str:
        """String representation of the command with sensitive tokens masked."""
        return redact_sensitive_data(" ".join(self.args))


class ProcessRunner:
    """
    Subprocess execution manager that executes CLI commands safely via argument vectors,
    enforcing deterministic timeouts and process-tree termination.
    """

    def __init__(self):
        self._locks: Dict[str, asyncio.Lock] = {}
        self._global_lock = asyncio.Lock()

    async def get_vm_lock(self, vmx_path: Optional[str]) -> asyncio.Lock:
        """Obtain a per-VM mutex to prevent concurrent mutations on the same VM."""
        if not vmx_path:
            return asyncio.Lock()  # Non-VM command, unrestricted
        norm_path = os.path.normcase(os.path.abspath(vmx_path))
        async with self._global_lock:
            if norm_path not in self._locks:
                self._locks[norm_path] = asyncio.Lock()
            return self._locks[norm_path]

    async def run(
        self,
        args: List[str],
        timeout: Optional[float] = None,
        cwd: Optional[Path] = None,
        env: Optional[Dict[str, str]] = None,
        check: bool = False,
        vmx_lock_target: Optional[str] = None,
    ) -> ProcessResult:
        """
        Execute an executable with explicit argument vector (shell=False).

        Args:
            args: Command and arguments as list of strings (NO shell string interpolation).
            timeout: Maximum execution time in seconds. Defaults to config.default_timeout_sec.
            cwd: Optional working directory.
            env: Optional environment variables dictionary.
            check: If True, raises VMwareExecutionError on non-zero exit code.
            vmx_lock_target: Optional VMX file path to lock against concurrency conflicts.
        """
        config = get_config()
        timeout_sec = timeout if timeout is not None else config.default_timeout_sec

        if not args:
            raise ValueError("Command arguments cannot be empty.")

        # Security check: Validate binary against sanctioned whitelist
        from vmware_mcp.security.host_guard import HostGuard
        HostGuard.validate_command_binary(args[0])

        lock = await self.get_vm_lock(vmx_lock_target)

        async with lock:
            cmd_display = redact_sensitive_data(" ".join(args))
            logger.debug(f"Executing: {cmd_display} (timeout: {timeout_sec}s)")

            # Merge environment safely
            process_env = os.environ.copy()
            if env:
                process_env.update(env)

            start_time = time.perf_counter()
            process = None

            try:
                # Critical safety: shell=False prevents shell injection attacks
                process = await asyncio.create_subprocess_exec(
                    *args,
                    stdout=asyncio.subprocess.PIPE,
                    stderr=asyncio.subprocess.PIPE,
                    cwd=str(cwd) if cwd else None,
                    env=process_env,
                )

                try:
                    stdout_bytes, stderr_bytes = await asyncio.wait_for(
                        process.communicate(),
                        timeout=timeout_sec,
                    )
                except asyncio.TimeoutError:
                    logger.warning(f"Process timed out after {timeout_sec}s: {cmd_display}. Killing process tree...")
                    self._kill_process_tree(process.pid)
                    try:
                        await asyncio.wait_for(process.wait(), timeout=5.0)
                    except asyncio.TimeoutError:
                        pass
                    raise VMwareTimeoutError(
                        command=cmd_display,
                        timeout_sec=timeout_sec,
                    )

                duration_ms = (time.perf_counter() - start_time) * 1000

                # Decode output with multi-encoding fallback
                stdout = self._decode_output(stdout_bytes)
                stderr = self._decode_output(stderr_bytes)
                exit_code = process.returncode or 0

                logger.debug(f"Completed in {duration_ms:.1f}ms (exit code {exit_code}): {cmd_display}")

                result = ProcessResult(
                    args=args,
                    exit_code=exit_code,
                    stdout=stdout,
                    stderr=stderr,
                    duration_ms=duration_ms,
                )

                if check and not result.success:
                    raise VMwareExecutionError(
                        command=cmd_display,
                        exit_code=result.exit_code,
                        stdout=result.stdout,
                        stderr=result.stderr,
                    )

                return result

            except (VMwareTimeoutError, VMwareExecutionError):
                raise
            except Exception as e:
                duration_ms = (time.perf_counter() - start_time) * 1000
                logger.error(f"Execution failed for '{cmd_display}': {e}")
                if process and process.returncode is None:
                    self._kill_process_tree(process.pid)
                raise VMwareExecutionError(
                    command=cmd_display,
                    exit_code=-1,
                    stdout="",
                    stderr=str(e),
                )

    def _kill_process_tree(self, pid: int) -> None:
        """Kill a process and all its child processes on Windows using taskkill."""
        try:
            if os.name == "nt":
                subprocess.run(
                    ["taskkill", "/F", "/T", "/PID", str(pid)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            else:
                os.kill(pid, 9)
        except Exception as e:
            logger.warning(f"Failed to kill process tree for PID {pid}: {e}")

    def _decode_output(self, data: Optional[bytes]) -> str:
        """Decode raw process output attempting UTF-8, CP1252, and Latin-1."""
        if not data:
            return ""
        for encoding in ("utf-8", "cp1252", "latin-1"):
            try:
                return data.decode(encoding)
            except UnicodeDecodeError:
                continue
        return data.decode("utf-8", errors="replace")


# Global singleton instance
process_runner = ProcessRunner()
