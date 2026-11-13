"""
Host Bridge Subsystem Handlers Package.
"""

from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.bridge.handlers.gui_handler import GUIBridgeHandler
from vmware_mcp.bridge.handlers.process_handler import ProcessBridgeHandler
from vmware_mcp.bridge.handlers.system_handler import SystemBridgeHandler
from vmware_mcp.bridge.handlers.vmware_handler import VMwareBridgeHandler

__all__ = [
    "GUIBridgeHandler",
    "ProcessBridgeHandler",
    "SystemBridgeHandler",
    "VMwareBridgeHandler",
    "get_current_session_id",
]
