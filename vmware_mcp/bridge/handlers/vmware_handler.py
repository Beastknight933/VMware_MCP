"""
VMware Subsystem Bridge Handler: Dispatches approved VMware CLI tools through HostGuard and ProcessRunner.
"""

from typing import Any, Dict, List, Optional

from vmware_mcp.process import ProcessRunner
from vmware_mcp.security.host_guard import HostGuard
from vmware_mcp.config import get_config


class VMwareBridgeHandler:
    """Dispatches approved hypervisor CLI commands with security guardrails."""

    async def execute_tool(
        self,
        binary_path: str,
        args: List[str],
        timeout_sec: Optional[float] = None,
        lock_id: Optional[str] = None,
    ) -> Dict[str, Any]:
        """
        Execute an authorized hypervisor binary on the Windows host.
        Enforces HostGuard binary whitelisting and argument vector execution (shell=False).
        """
        # Validate binary authorization
        HostGuard.validate_command_binary(binary_path)

        cfg = get_config()
        effective_timeout = timeout_sec if timeout_sec is not None else cfg.default_timeout_sec

        result = await ProcessRunner.run(
            args=[binary_path, *args],
            timeout_sec=effective_timeout,
            lock_id=lock_id,
        )

        return result.to_dict()
