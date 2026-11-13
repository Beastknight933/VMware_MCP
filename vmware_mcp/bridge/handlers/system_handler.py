"""
System and Filesystem Subsystem Bridge Handler: Host info, DHCP leases, PathGuard-confined file proxy.
"""

import os
from pathlib import Path
import platform
import time
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.session import get_current_session_id
from vmware_mcp.exceptions import VMwareMCPError, VMwareSecurityError
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.security.path_guard import PathGuard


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

    async def file_stat(self, file_path: str) -> Dict[str, Any]:
        """Query file metadata strictly bounded by PathGuard roots."""
        path = PathGuard.validate_contained_path(file_path)
        if not path.exists():
            raise VMwareMCPError(f"Target path '{file_path}' does not exist.")

        stat = path.stat()
        return {
            "file_path": str(path),
            "size_bytes": stat.st_size,
            "is_file": path.is_file(),
            "is_dir": path.is_dir(),
            "modified_time": stat.st_mtime,
            "created_time": stat.st_ctime,
        }

    async def file_list(self, dir_path: str) -> List[Dict[str, Any]]:
        """List files and subdirectories in a directory strictly bounded by PathGuard roots."""
        path = PathGuard.validate_contained_path(dir_path)
        if not path.is_dir():
            raise VMwareMCPError(f"Target path '{dir_path}' is not a directory.")

        results = []
        try:
            for item in path.iterdir():
                try:
                    st = item.stat()
                    results.append({
                        "name": item.name,
                        "path": str(item),
                        "is_file": item.is_file(),
                        "is_dir": item.is_dir(),
                        "size_bytes": st.st_size if item.is_file() else 0,
                    })
                except Exception:
                    pass
            return results
        except Exception as e:
            raise VMwareMCPError(f"Failed to list directory '{dir_path}': {e}")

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

    async def file_delete(self, file_path: str) -> Dict[str, Any]:
        """Delete a file strictly confined to PathGuard roots."""
        path = PathGuard.validate_contained_path(file_path)
        if not path.is_file():
            raise VMwareMCPError(f"Target path '{file_path}' does not exist or is not a file.")

        try:
            path.unlink()
            return {"file_path": str(path), "deleted": True}
        except Exception as e:
            raise VMwareMCPError(f"Failed to delete file '{file_path}': {e}")
