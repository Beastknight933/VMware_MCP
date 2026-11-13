"""
System and Filesystem Subsystem Bridge Handler: Host info, DHCP leases, PathGuard-confined file proxy.
"""

import os
import platform
from pathlib import Path
from typing import Any, Dict, List, Optional

from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.security.path_guard import PathGuard
from vmware_mcp.bridge.handlers.gui_handler import get_current_session_id
from vmware_mcp.exceptions import VMwareMCPError


class SystemBridgeHandler:
    """Provides host telemetry, network lease snooping, and secure path-confined file I/O."""

    async def get_host_info(self) -> Dict[str, Any]:
        """Query host operating system, architecture, and current session environment."""
        session_id = get_current_session_id()
        return {
            "os_name": os.name,
            "platform": platform.platform(),
            "system": platform.system(),
            "release": platform.release(),
            "version": platform.version(),
            "architecture": platform.architecture()[0],
            "machine": platform.machine(),
            "processor": platform.processor(),
            "session_id": session_id,
            "is_interactive_session": session_id > 0,
        }

    async def read_dhcp_leases(self) -> List[Dict[str, Any]]:
        """Read and parse current VMware DHCP leases on the host."""
        leases = DHCPManager.parse_leases()
        return [l.model_dump() for l in leases]

    async def file_exists(self, file_path: str) -> bool:
        """Check if a path exists on the host, subject to PathGuard boundary validation."""
        path = PathGuard.validate_contained_path(file_path)
        return path.exists()

    async def file_read(self, file_path: str, max_bytes: int = 10 * 1024 * 1024) -> Dict[str, Any]:
        """Read text or binary file from the host, strictly confined to PathGuard roots."""
        path = PathGuard.validate_contained_path(file_path)
        if not path.is_file():
            raise VMwareMCPError(f"Target path '{file_path}' does not exist or is not a regular file.")

        stat = path.stat()
        if stat.st_size > max_bytes:
            raise VMwareMCPError(
                f"File size ({stat.st_size} bytes) exceeds maximum allowable transfer limit ({max_bytes} bytes)."
            )

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
            return {
                "file_path": str(path),
                "size_bytes": stat.st_size,
                "content": content,
                "encoding": "utf-8",
            }
        except Exception as e:
            raise VMwareMCPError(f"Failed to read file '{file_path}': {e}")

    async def file_write(self, file_path: str, content: str, overwrite: bool = True) -> Dict[str, Any]:
        """Write text file on the host, strictly confined to PathGuard roots."""
        path = PathGuard.validate_contained_path(file_path)
        if path.exists() and not overwrite:
            raise VMwareMCPError(f"Target file '{file_path}' exists and overwrite is set to False.")

        try:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(content, encoding="utf-8")
            return {
                "file_path": str(path),
                "bytes_written": len(content.encode("utf-8")),
                "success": True,
            }
        except Exception as e:
            raise VMwareMCPError(f"Failed to write file '{file_path}': {e}")
