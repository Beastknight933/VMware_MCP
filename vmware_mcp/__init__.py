"""
Universal VMware Workstation Model Context Protocol (MCP) Platform.
"""

from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.discovery.detector import EnvironmentDetector, VMwareEnvironment
from vmware_mcp.server import create_server

__version__ = "0.1.0"
__all__ = [
    "create_server",
    "get_config",
    "VMwareMCPConfig",
    "EnvironmentDetector",
    "VMwareEnvironment",
]
