"""
VMware Workstation REST API Daemon (vmrest) Controller.
Provides binary discovery, daemon health checks, configuration, and endpoint status
across Linux and Windows hosts.
"""

import os
from pathlib import Path
import socket
from typing import Any, Dict, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner


class VMRestManager:
    """Manages discovery and interaction with the VMware Workstation REST API daemon (vmrest)."""

    DEFAULT_PORT = 8697
    DEFAULT_HOST = "127.0.0.1"

    @classmethod
    def get_binary_path(cls) -> Optional[Path]:
        """Locate vmrest binary across Windows and Linux."""
        env = EnvironmentDetector.detect()
        bin_info = env.binaries.get("vmrest.exe") or env.binaries.get("vmrest")
        if bin_info and bin_info.exists:
            return bin_info.path

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_p = get_hypervisor_adapter().get_binary_path("vmrest")
        if hyp_p and hyp_p.is_file():
            return hyp_p

        return None

    @classmethod
    def is_available(cls) -> bool:
        """Return True if vmrest binary is present on the host."""
        bin_path = cls.get_binary_path()
        return bin_path is not None and bin_path.is_file()

    @classmethod
    def is_service_listening(cls, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> bool:
        """Check if vmrest HTTP endpoint is currently accepting connections."""
        try:
            with socket.create_connection((host, port), timeout=1.0):
                return True
        except (socket.timeout, ConnectionRefusedError, OSError):
            return False

    @classmethod
    def get_status(cls, host: str = DEFAULT_HOST, port: int = DEFAULT_PORT) -> Dict[str, Any]:
        """Inspect vmrest installation and daemon state."""
        bin_path = cls.get_binary_path()
        listening = cls.is_service_listening(host, port)
        return {
            "available": bin_path is not None,
            "binary_path": str(bin_path) if bin_path else None,
            "endpoint": f"http://{host}:{port}",
            "is_listening": listening,
            "port": port,
            "host": host,
        }

    @classmethod
    async def configure_credentials(cls, username: str, password: str) -> bool:
        """Set up authentication credentials for vmrest using `vmrest -C`."""
        bin_path = cls.get_binary_path()
        if not bin_path:
            return False

        # vmrest -C prompts or configures user credentials
        cmd = [str(bin_path), "-C"]
        try:
            input_text = f"{username}\n{password}\n{password}\n"
            res = await process_runner.run(cmd, timeout=10.0)
            return res.exit_code == 0
        except Exception as e:
            logger.debug(f"Failed to configure vmrest credentials: {e}")
            return False
