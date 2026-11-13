"""
Host Operating System Abstraction Layer for VMware MCP.
Supports Windows, Linux, and macOS natively.
"""

import sys
from typing import Optional

from vmware_mcp.host.base import HostOSAdapter, HostSessionInfo, ServiceStatus
from vmware_mcp.host.darwin import DarwinHostAdapter
from vmware_mcp.host.linux import LinuxHostAdapter
from vmware_mcp.host.windows import WindowsHostAdapter

_host_adapter_instance: Optional[HostOSAdapter] = None


def get_host_adapter() -> HostOSAdapter:
    """Resolve and return the singleton host operating system adapter."""
    global _host_adapter_instance
    if _host_adapter_instance is None:
        if sys.platform.startswith("darwin"):
            _host_adapter_instance = DarwinHostAdapter()
        elif sys.platform.startswith("linux"):
            _host_adapter_instance = LinuxHostAdapter()
        elif sys.platform.startswith("win"):
            _host_adapter_instance = WindowsHostAdapter()
        else:
            # Fallback to Linux adapter for POSIX / container environments
            _host_adapter_instance = LinuxHostAdapter()
    return _host_adapter_instance


def set_host_adapter(adapter: Optional[HostOSAdapter]) -> None:
    """Explicitly set or reset the host adapter instance (used for testing)."""
    global _host_adapter_instance
    _host_adapter_instance = adapter


__all__ = [
    "HostOSAdapter",
    "HostSessionInfo",
    "ServiceStatus",
    "WindowsHostAdapter",
    "LinuxHostAdapter",
    "get_host_adapter",
    "set_host_adapter",
]
