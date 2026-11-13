"""
Windows Named Pipe IPC Server and Client for VMware Host Bridge.
Provides zero-latency, authenticated, secure local communication on Windows.
"""

import asyncio
import json
import threading
import time
from typing import Any, Callable, Coroutine, Dict, Optional

try:
    import win32pipe
    import win32file
    import win32security
    import pywintypes
    HAS_WIN32_PIPE = True
except ImportError:
    win32pipe = None
    win32file = None
    win32security = None
    pywintypes = None
    HAS_WIN32_PIPE = False

from vmware_mcp.bridge.protocol import (
    ERR_INTERNAL_ERROR,
    ERR_INVALID_REQUEST,
    ERR_UNAUTHORIZED,
    make_error_response,
)
from vmware_mcp.bridge.auth import verify_request_auth
from vmware_mcp.exceptions import (
    VMwareBridgeAuthenticationError,
    VMwareBridgeError,
    VMwareMCPError,
    VMwareUnsupportedCapabilityError,
)
from vmware_mcp.logging import logger

DEFAULT_PIPE_NAME = r"\\.\pipe\vmware_mcp_bridge"
BUFFER_SIZE = 1024 * 1024  # 1MB buffer for large payloads (e.g. screenshots)


class NamedPipeServer:
    r"""
    Multi-client Windows Named Pipe server.
    Accepts local IPC requests over \\.\pipe\vmware_mcp_bridge.
    """

    def __init__(
        self,
        pipe_name: str = DEFAULT_PIPE_NAME,
        dispatch_func: Optional[Callable[[Dict[str, Any]], Coroutine[Any, Any, Dict[str, Any]]]] = None,
        auth_token: Optional[str] = None,
        require_auth: bool = True,
    ):
        self.pipe_name = pipe_name
        self.dispatch_func = dispatch_func
        self.auth_token = auth_token
        self.require_auth = require_auth

        self._running = False
        self._thread: Optional[threading.Thread] = None
        self._stop_event = threading.Event()
        self._loop: Optional[asyncio.AbstractEventLoop] = None

    def start(self, loop: Optional[asyncio.AbstractEventLoop] = None) -> None:
        """Start the Named Pipe server worker thread."""
        if not HAS_WIN32_PIPE:
            raise VMwareUnsupportedCapabilityError(
                capability="windows_named_pipe",
                deployment_mode="non_windows",
                remediation="Windows Named Pipes are only supported natively on Windows hosts.",
            )

        if self._running:
            return

        self._loop = loop or asyncio.get_event_loop()
        self._running = True
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._server_worker, name="NamedPipeServerWorker", daemon=True)
        self._thread.start()
        logger.info(f"Windows Named Pipe Server listening on {self.pipe_name}")

    def stop(self) -> None:
        """Signal the Named Pipe server to stop and wait for worker exit."""
        self._running = False
        self._stop_event.set()

        # Connect a dummy client to unblock ConnectNamedPipe
        try:
            if HAS_WIN32_PIPE:
                handle = win32file.CreateFile(
                    self.pipe_name,
                    win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                    0,
                    None,
                    win32file.OPEN_EXISTING,
                    0,
                    None,
                )
                win32file.CloseHandle(handle)
        except Exception:
            pass

        if self._thread and self._thread.is_alive():
            self._thread.join(timeout=2.0)
        logger.info("Windows Named Pipe Server stopped.")

    def _create_security_attributes(self):
        """Construct Windows security descriptor restricting access to the current user."""
        try:
            sd = win32security.SECURITY_DESCRIPTOR()
            sd.Initialize()
            # Set discretionary ACL to grant full access to current process token user
            user_sid = win32security.GetTokenInformation(
                win32security.OpenProcessToken(win32file.GetCurrentProcess(), win32security.TOKEN_QUERY),
                win32security.TokenUser,
            )[0]

            dacl = win32security.ACL()
            dacl.Initialize()
            dacl.AddAccessAllowedAce(
                win32security.ACL_REVISION,
                win32file.GENERIC_READ | win32file.GENERIC_WRITE,
                user_sid,
            )
            sd.SetSecurityDescriptorDacl(True, dacl, False)

            sa = win32security.SECURITY_ATTRIBUTES()
            sa.SECURITY_DESCRIPTOR = sd
            sa.bInheritHandle = False
            return sa
        except Exception as e:
            logger.debug(f"Default security attributes used for named pipe: {e}")
            return None

    def _server_worker(self) -> None:
        """Background thread serving client connections on the named pipe."""
        sa = self._create_security_attributes()

        while self._running and not self._stop_event.is_set():
            pipe_handle = None
            try:
                pipe_handle = win32pipe.CreateNamedPipe(
                    self.pipe_name,
                    win32pipe.PIPE_ACCESS_DUPLEX,
                    win32pipe.PIPE_TYPE_MESSAGE | win32pipe.PIPE_READMODE_MESSAGE | win32pipe.PIPE_WAIT,
                    win32pipe.PIPE_UNLIMITED_INSTANCES,
                    BUFFER_SIZE,
                    BUFFER_SIZE,
                    5000,
                    sa,
                )

                # Wait for a client to connect
                win32pipe.ConnectNamedPipe(pipe_handle, None)

                if self._stop_event.is_set() or not self._running:
                    win32file.CloseHandle(pipe_handle)
                    break

                # Handle client in a thread pool worker to maintain server responsiveness
                threading.Thread(
                    target=self._handle_client_connection,
                    args=(pipe_handle,),
                    daemon=True,
                ).start()

            except Exception as e:
                if self._running:
                    logger.debug(f"Named pipe connection cycle exception: {e}")
                if pipe_handle:
                    try:
                        win32file.CloseHandle(pipe_handle)
                    except Exception:
                        pass
                time.sleep(0.05)

    def _handle_client_connection(self, pipe_handle: Any) -> None:
        """Process messages for an accepted pipe client connection."""
        try:
            chunks = []
            while True:
                hr, data = win32file.ReadFile(pipe_handle, 65536)
                chunks.append(data)
                if hr == 0:  # Completed message
                    break

            raw_bytes = b"".join(chunks)
            if not raw_bytes:
                return

            # Parse JSON-RPC request
            try:
                req_dict = json.loads(raw_bytes.decode("utf-8"))
            except Exception as e:
                err_resp = make_error_response(None, ERR_INVALID_REQUEST, f"JSON parse error: {e}")
                win32file.WriteFile(pipe_handle, json.dumps(err_resp).encode("utf-8"))
                return

            # Check Authentication if required
            if self.require_auth and self.auth_token:
                # Token can be passed in request params: params.__auth_token
                token_val = req_dict.get("params", {}).get("__auth_token") if isinstance(req_dict.get("params"), dict) else None
                try:
                    verify_request_auth(
                        expected_token=self.auth_token,
                        body_bytes=raw_bytes,
                        token_header=token_val,
                    )
                except VMwareBridgeAuthenticationError as e:
                    err_resp = make_error_response(req_dict.get("id"), ERR_UNAUTHORIZED, str(e))
                    win32file.WriteFile(pipe_handle, json.dumps(err_resp).encode("utf-8"))
                    return

            # Dispatch RPC asynchronously on the event loop
            if self.dispatch_func and self._loop and self._loop.is_running():
                future = asyncio.run_coroutine_threadsafe(self.dispatch_func(req_dict), self._loop)
                res_dict = future.result(timeout=60.0)
            else:
                res_dict = make_error_response(req_dict.get("id"), ERR_INTERNAL_ERROR, "Dispatcher unavailable.")

            resp_bytes = json.dumps(res_dict).encode("utf-8")
            win32file.WriteFile(pipe_handle, resp_bytes)
            win32file.FlushFileBuffers(pipe_handle)

        except Exception as e:
            logger.debug(f"Error handling named pipe client: {e}")
        finally:
            try:
                win32pipe.DisconnectNamedPipe(pipe_handle)
            except Exception:
                pass
            try:
                win32file.CloseHandle(pipe_handle)
            except Exception:
                pass


class NamedPipeBridgeClient:
    """
    Windows Named Pipe Client for communicating with the Windows Host Bridge.
    Native high-speed IPC client for local Windows processes.
    """

    def __init__(
        self,
        pipe_name: str = DEFAULT_PIPE_NAME,
        token: Optional[str] = None,
        timeout_sec: float = 30.0,
    ):
        self.pipe_name = pipe_name
        self.token = token
        self.timeout_sec = timeout_sec

    def is_available(self) -> bool:
        """Check if named pipes are supported and pipe exists."""
        if not HAS_WIN32_PIPE:
            return False
        try:
            win32pipe.WaitNamedPipe(self.pipe_name, 100)
            return True
        except Exception:
            return False

    async def call_method(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Invoke a remote procedure over Windows Named Pipe asynchronously."""
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._sync_call, method, params)

    def _sync_call(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        if not HAS_WIN32_PIPE:
            raise VMwareUnsupportedCapabilityError(
                capability="windows_named_pipe",
                deployment_mode="non_windows",
                remediation="Named pipe client requires Windows environment.",
            )

        payload_params = dict(params or {})
        if self.token:
            payload_params["__auth_token"] = self.token

        req = {
            "jsonrpc": "2.0",
            "method": method,
            "params": payload_params,
            "id": 1,
        }
        body_bytes = json.dumps(req).encode("utf-8")

        timeout_ms = int(self.timeout_sec * 1000)
        try:
            # Wait for pipe availability
            win32pipe.WaitNamedPipe(self.pipe_name, timeout_ms)

            # Atomic duplex call
            resp_bytes = win32pipe.CallNamedPipe(
                self.pipe_name,
                body_bytes,
                BUFFER_SIZE,
                timeout_ms,
            )
            resp_dict = json.loads(resp_bytes.decode("utf-8"))

            error = resp_dict.get("error")
            if error:
                err_code = error.get("code")
                err_msg = error.get("message", "Bridge execution error")
                err_data = error.get("data", {})
                if err_code == ERR_UNAUTHORIZED:
                    raise VMwareBridgeAuthenticationError(message=err_msg, details=err_data)
                raise VMwareMCPError(f"Host Bridge Named Pipe Error [{err_code}]: {err_msg}", details=err_data)

            return resp_dict.get("result")

        except pywintypes.error as e:
            # Windows error 2 = ERROR_FILE_NOT_FOUND (pipe not created/daemon not running)
            if e.winerror == 2:
                raise VMwareUnsupportedCapabilityError(
                    capability="windows_host_bridge",
                    deployment_mode="native_windows",
                    details={"pipe_name": self.pipe_name, "winerror": e.winerror},
                    remediation=(
                        f"Windows Host Bridge daemon is not running on {self.pipe_name}. "
                        "Launch the bridge from an interactive desktop session: `python -m vmware_mcp.bridge`"
                    ),
                )
            raise VMwareBridgeError(f"Named Pipe communication error: {e.strerror} (code {e.winerror})")
        except Exception as e:
            if isinstance(e, VMwareMCPError):
                raise
            raise VMwareBridgeError(f"Named pipe RPC failed: {e}")

    async def ping(self) -> Dict[str, Any]:
        return await self.call_method("bridge.ping")

    async def get_capabilities(self) -> Dict[str, Any]:
        return await self.call_method("bridge.capabilities")
