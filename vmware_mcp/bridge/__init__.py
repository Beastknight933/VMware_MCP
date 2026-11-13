"""
Windows Host Bridge Package.
Exposes authenticated IPC server and client interfaces for host GUI, process, and system integration.
"""

from vmware_mcp.bridge.protocol import (
    BridgeRequest,
    BridgeResponse,
    ERR_UNSUPPORTED_CAPABILITY,
    ERR_UNAUTHORIZED,
    ERR_SESSION_ZERO,
)
from vmware_mcp.bridge.auth import (
    generate_bridge_token,
    load_or_create_bridge_token,
    sign_request_payload,
    verify_request_auth,
)
from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.bridge.pipe import (
    NamedPipeServer,
    NamedPipeBridgeClient,
    DEFAULT_PIPE_NAME,
    HAS_WIN32_PIPE,
)
from vmware_mcp.bridge.client import (
    HostBridgeClient,
    LocalHostBridge,
    RemoteHostBridgeClient,
    get_host_bridge,
    reset_host_bridge,
)

__all__ = [
    "BridgeRequest",
    "BridgeResponse",
    "ERR_UNSUPPORTED_CAPABILITY",
    "ERR_UNAUTHORIZED",
    "ERR_SESSION_ZERO",
    "generate_bridge_token",
    "load_or_create_bridge_token",
    "sign_request_payload",
    "verify_request_auth",
    "WindowsHostBridgeServer",
    "NamedPipeServer",
    "NamedPipeBridgeClient",
    "DEFAULT_PIPE_NAME",
    "HAS_WIN32_PIPE",
    "HostBridgeClient",
    "LocalHostBridge",
    "RemoteHostBridgeClient",
    "get_host_bridge",
    "reset_host_bridge",
]
