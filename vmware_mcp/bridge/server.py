"""
Windows Host Bridge Server: Interactive Desktop User-Session Daemon.
Listens on Windows Named Pipe and authenticated HTTP, dispatching to subsystem handlers.
"""

import asyncio
import json
from typing import Any, Callable, Dict, Optional, Tuple

from vmware_mcp.bridge.auth import (
    load_or_create_bridge_token,
    verify_request_auth,
)
from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.bridge.handlers.gui_handler import GUIBridgeHandler
from vmware_mcp.bridge.handlers.process_handler import ProcessBridgeHandler
from vmware_mcp.bridge.handlers.system_handler import SystemBridgeHandler
from vmware_mcp.bridge.handlers.vmware_handler import VMwareBridgeHandler
from vmware_mcp.bridge.protocol import (
    ERR_INTERNAL_ERROR,
    ERR_INVALID_PARAMS,
    ERR_INVALID_REQUEST,
    ERR_METHOD_NOT_FOUND,
    ERR_SECURITY_VIOLATION,
    ERR_SESSION_ZERO,
    ERR_UNAUTHORIZED,
    ERR_UNSUPPORTED_CAPABILITY,
    make_error_response,
    make_success_response,
)
from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.exceptions import (
    VMwareBridgeAuthenticationError,
    VMwareMCPError,
    VMwareSecurityError,
    VMwareSessionZeroError,
    VMwareUnsupportedCapabilityError,
)
from vmware_mcp.logging import logger


class WindowsHostBridgeServer:
    """
    Host Bridge Daemon running within the user's interactive Windows desktop session.
    Provides authenticated IPC for GUI automation, process monitoring, and host integrations.
    """

    def __init__(self, config: Optional[VMwareMCPConfig] = None, token: Optional[str] = None):
        self.config = config or get_config()
        self.token = token or self.config.bridge_token or load_or_create_bridge_token(self.config.bridge_token_file)
        self.session_id = get_current_session_id()
        self.is_interactive = self.session_id > 0

        # Subsystem Handlers
        self.gui_handler = GUIBridgeHandler()
        self.process_handler = ProcessBridgeHandler()
        self.system_handler = SystemBridgeHandler()
        self.vmware_handler = VMwareBridgeHandler()

        # Method Dispatch Map
        self._methods: Dict[str, Callable] = {
            # Meta
            "bridge.ping": self._rpc_ping,
            "bridge.capabilities": self._rpc_capabilities,
            # GUI Subsystem
            "gui.list_windows": self.gui_handler.list_windows,
            "gui.find_window": self.gui_handler.find_window_for_vm,
            "gui.focus_window": self.gui_handler.focus_window,
            "gui.capture_screen": self.gui_handler.capture_screen,
            "gui.send_keys": self.gui_handler.send_keys,
            "gui.send_mouse": self.gui_handler.send_mouse,
            "gui.clipboard_read": self.gui_handler.clipboard_read,
            "gui.clipboard_write": self.gui_handler.clipboard_write,
            "gui.get_display_state": self.gui_handler.get_display_state,
            # Process & Services Subsystem
            "process.list_hypervisor": self.process_handler.list_hypervisor_processes,
            "process.service_status": self.process_handler.get_service_status,
            "process.control_service": self.process_handler.control_service,
            # System & Filesystem Subsystem
            "system.host_info": self.system_handler.get_host_info,
            "system.read_dhcp_leases": self.system_handler.read_dhcp_leases,
            "system.file_exists": self.system_handler.file_exists,
            "system.file_read": self.system_handler.file_read,
            "system.file_write": self.system_handler.file_write,
            # VMware CLI Subsystem
            "vmware.execute": self.vmware_handler.execute_tool,
        }

        self._http_server: Optional[asyncio.Server] = None
        self._running = False

        if not self.is_interactive:
            logger.warning(
                f"Windows Host Bridge started in non-interactive Session {self.session_id} (Session 0). "
                "Win32 GUI and Display interactions will be blocked due to Windows Session 0 isolation."
            )
        else:
            logger.info(f"Windows Host Bridge initialized in interactive desktop session {self.session_id}.")

    async def _rpc_ping(self) -> Dict[str, Any]:
        """Respond to ping health checks."""
        return {
            "status": "healthy",
            "session_id": self.session_id,
            "is_interactive": self.is_interactive,
            "server_version": self.config.server_version,
        }

    async def _rpc_capabilities(self) -> Dict[str, Any]:
        """Expose current bridge capabilities."""
        return {
            "protocol_version": "2.0",
            "deployment_mode": "windows_host_bridge",
            "session_id": self.session_id,
            "is_interactive": self.is_interactive,
            "gui_available": self.is_interactive,
            "supported_methods": sorted(list(self._methods.keys())),
            "subsystems": {
                "gui": self.is_interactive,
                "process": True,
                "system": True,
                "vmware": True,
            },
        }

    async def dispatch_rpc(self, raw_request: Dict[str, Any]) -> Dict[str, Any]:
        """Dispatch a single JSON-RPC 2.0 request dict and return response dict."""
        if not isinstance(raw_request, dict):
            return make_error_response(None, ERR_INVALID_REQUEST, "Invalid request envelope.")

        req_id = raw_request.get("id")
        method_name = raw_request.get("method")
        params = raw_request.get("params", {})

        if not method_name or not isinstance(method_name, str):
            return make_error_response(req_id, ERR_INVALID_REQUEST, "Missing or invalid 'method' parameter.")

        if not isinstance(params, dict):
            return make_error_response(req_id, ERR_INVALID_PARAMS, "'params' must be a JSON object.")

        handler = self._methods.get(method_name)
        if not handler:
            return make_error_response(
                req_id,
                ERR_METHOD_NOT_FOUND,
                f"Method '{method_name}' not found on Windows Host Bridge.",
            )

        try:
            # Call handler method (supports both async and sync)
            if asyncio.iscoroutinefunction(handler):
                result = await handler(**params)
            else:
                result = handler(**params)
            return make_success_response(req_id, result)

        except VMwareSessionZeroError as e:
            return make_error_response(req_id, ERR_SESSION_ZERO, e.message, e.to_dict()["error"])
        except VMwareUnsupportedCapabilityError as e:
            return make_error_response(req_id, ERR_UNSUPPORTED_CAPABILITY, e.message, e.to_dict()["error"])
        except VMwareSecurityError as e:
            return make_error_response(req_id, ERR_SECURITY_VIOLATION, e.message, e.to_dict()["error"])
        except VMwareBridgeAuthenticationError as e:
            return make_error_response(req_id, ERR_UNAUTHORIZED, e.message, e.to_dict()["error"])
        except TypeError as e:
            logger.warning(f"Parameter mismatch for '{method_name}': {e}")
            return make_error_response(req_id, ERR_INVALID_PARAMS, f"Invalid parameters for '{method_name}': {e}")
        except VMwareMCPError as e:
            logger.warning(f"Bridge method '{method_name}' raised error: {e}")
            return make_error_response(req_id, ERR_INTERNAL_ERROR, e.message, e.to_dict()["error"])
        except Exception as e:
            logger.exception(f"Unhandled exception in bridge method '{method_name}': {e}")
            return make_error_response(req_id, ERR_INTERNAL_ERROR, f"Internal execution error: {e}")

    async def _handle_http_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter) -> None:
        """Process incoming HTTP connection with request authentication."""
        try:
            # Read request line
            request_line = await reader.readline()
            if not request_line:
                writer.close()
                await writer.wait_closed()
                return

            line_str = request_line.decode("utf-8", errors="replace").strip()
            parts = line_str.split()
            if len(parts) < 2:
                writer.close()
                await writer.wait_closed()
                return

            http_method, path = parts[0], parts[1]

            # Read headers
            headers: Dict[str, str] = {}
            while True:
                header_line = await reader.readline()
                if not header_line or header_line == b"\r\n" or header_line == b"\n":
                    break
                h_str = header_line.decode("utf-8", errors="replace").strip()
                if ":" in h_str:
                    k, v = h_str.split(":", 1)
                    headers[k.strip().lower()] = v.strip()

            # Handle unauthenticated GET health/capabilities endpoints
            if http_method == "GET" and (path == "/" or path == "/health"):
                body_bytes = json.dumps(await self._rpc_ping()).encode("utf-8")
                self._send_http_response(writer, 200, "OK", "application/json", body_bytes)
                return

            if http_method == "GET" and path == "/capabilities":
                body_bytes = json.dumps(await self._rpc_capabilities()).encode("utf-8")
                self._send_http_response(writer, 200, "OK", "application/json", body_bytes)
                return

            # Expect POST for RPC
            if http_method != "POST":
                self._send_http_response(
                    writer, 405, "Method Not Allowed", "application/json",
                    json.dumps({"error": "Only POST /rpc is supported."}).encode("utf-8")
                )
                return

            content_length = int(headers.get("content-length", 0))
            if content_length <= 0:
                self._send_http_response(
                    writer, 400, "Bad Request", "application/json",
                    json.dumps({"error": "Missing Content-Length."}).encode("utf-8")
                )
                return

            body = await reader.readexactly(content_length)

            # Authenticate request
            token_header = headers.get("x-bridge-token") or headers.get("authorization")
            timestamp_header = headers.get("x-bridge-timestamp")
            signature_header = headers.get("x-bridge-signature")

            try:
                verify_request_auth(
                    expected_token=self.token,
                    body_bytes=body,
                    token_header=token_header,
                    timestamp_header=timestamp_header,
                    signature_header=signature_header,
                )
            except VMwareBridgeAuthenticationError as e:
                resp = make_error_response(None, ERR_UNAUTHORIZED, str(e))
                self._send_http_response(writer, 401, "Unauthorized", "application/json", json.dumps(resp).encode("utf-8"))
                return

            # Parse JSON-RPC payload
            try:
                rpc_req = json.loads(body.decode("utf-8"))
            except Exception as e:
                resp = make_error_response(None, ERR_INVALID_REQUEST, f"JSON parse error: {e}")
                self._send_http_response(writer, 400, "Bad Request", "application/json", json.dumps(resp).encode("utf-8"))
                return

            # Dispatch
            rpc_res = await self.dispatch_rpc(rpc_req)
            resp_bytes = json.dumps(rpc_res).encode("utf-8")
            self._send_http_response(writer, 200, "OK", "application/json", resp_bytes)

        except asyncio.IncompleteReadError:
            pass
        except Exception as e:
            logger.error(f"Error handling HTTP bridge client: {e}")
            try:
                err_resp = make_error_response(None, ERR_INTERNAL_ERROR, f"Server error: {e}")
                self._send_http_response(writer, 500, "Internal Server Error", "application/json", json.dumps(err_resp).encode("utf-8"))
            except Exception:
                pass
        finally:
            try:
                writer.close()
                await writer.wait_closed()
            except Exception:
                pass

    def _send_http_response(
        self,
        writer: asyncio.StreamWriter,
        status_code: int,
        status_text: str,
        content_type: str,
        body: bytes,
    ) -> None:
        """Send formatted HTTP response to client."""
        header_text = (
            f"HTTP/1.1 {status_code} {status_text}\r\n"
            f"Content-Type: {content_type}\r\n"
            f"Content-Length: {len(body)}\r\n"
            f"Connection: close\r\n"
            f"\r\n"
        )
        writer.write(header_text.encode("utf-8") + body)

    async def start(self, host: Optional[str] = None, port: Optional[int] = None) -> None:
        """Start the Host Bridge daemon server on HTTP and start accepting connections."""
        bind_host = host or self.config.bridge_host
        bind_port = port or self.config.bridge_port

        self._running = True
        self._http_server = await asyncio.start_server(
            self._handle_http_client,
            host=bind_host,
            port=bind_port,
        )

        addrs = ", ".join(str(sock.getsockname()) for sock in self._http_server.sockets)
        logger.info(f"Windows Host Bridge listening on HTTP: {addrs} (Interactive: {self.is_interactive})")

    async def stop(self) -> None:
        """Stop the Host Bridge daemon server."""
        self._running = False
        if self._http_server:
            self._http_server.close()
            await self._http_server.wait_closed()
            self._http_server = None
        logger.info("Windows Host Bridge server stopped.")
