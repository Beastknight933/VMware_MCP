"""
JSON-RPC 2.0 Protocol Specifications and Error Codes for Windows Host Bridge.
"""

from typing import Any, Dict, Optional, Union
from pydantic import BaseModel, Field


# Standard JSON-RPC 2.0 & Domain Error Codes
ERR_PARSE_ERROR = -32700
ERR_INVALID_REQUEST = -32600
ERR_METHOD_NOT_FOUND = -32601
ERR_INVALID_PARAMS = -32602
ERR_INTERNAL_ERROR = -32603

# Custom Domain Error Codes
ERR_UNSUPPORTED_CAPABILITY = -32001
ERR_UNAUTHORIZED = -32002
ERR_SECURITY_VIOLATION = -32003
ERR_TIMEOUT = -32004
ERR_EXECUTION_FAILED = -32005
ERR_SESSION_ZERO = -32006
ERR_DESKTOP_LOCKED = -32007

BRIDGE_PROTOCOL_VERSION = "2.0"


class BridgeRequest(BaseModel):
    """JSON-RPC 2.0 Request Envelope."""

    jsonrpc: str = Field(default=BRIDGE_PROTOCOL_VERSION)
    method: str = Field(description="Remote procedure name to invoke on the bridge")
    params: Dict[str, Any] = Field(default_factory=dict, description="Named parameters for the method")
    id: Optional[Union[str, int]] = Field(default=None, description="Request identifier for RPC correlation")


class BridgeErrorPayload(BaseModel):
    """JSON-RPC 2.0 Error Envelope."""

    code: int = Field(description="Numeric error code")
    message: str = Field(description="Short human-readable error description")
    data: Optional[Dict[str, Any]] = Field(default=None, description="Detailed diagnostic payload")


class BridgeResponse(BaseModel):
    """JSON-RPC 2.0 Response Envelope."""

    jsonrpc: str = Field(default=BRIDGE_PROTOCOL_VERSION)
    result: Optional[Any] = Field(default=None, description="Method execution result if successful")
    error: Optional[BridgeErrorPayload] = Field(default=None, description="Error details if execution failed")
    id: Optional[Union[str, int]] = Field(default=None, description="Correlated request identifier")

    @property
    def is_success(self) -> bool:
        """Return True if execution succeeded and no error is present."""
        return self.error is None


def make_success_response(request_id: Optional[Union[str, int]], result: Any) -> Dict[str, Any]:
    """Construct a standardized JSON-RPC 2.0 success response dictionary."""
    return {
        "jsonrpc": BRIDGE_PROTOCOL_VERSION,
        "result": result,
        "error": None,
        "id": request_id,
    }


def make_error_response(
    request_id: Optional[Union[str, int]],
    code: int,
    message: str,
    data: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """Construct a standardized JSON-RPC 2.0 error response dictionary."""
    return {
        "jsonrpc": BRIDGE_PROTOCOL_VERSION,
        "result": None,
        "error": {
            "code": code,
            "message": message,
            "data": data or {},
        },
        "id": request_id,
    }
