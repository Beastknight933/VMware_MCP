"""
Host Bridge Client Abstraction: In-process LocalHostBridge, NamedPipeBridgeClient, and RemoteHostBridgeClient.
Provides unified dispatch across Native Windows and Docker container deployments.
"""

from abc import ABC, abstractmethod
import asyncio
import json
import urllib.error
import urllib.request
from typing import Any, Dict, List, Optional, Union

from vmware_mcp.bridge.auth import sign_request_payload
from vmware_mcp.bridge.handlers.gui_handler import GUIBridgeHandler
from vmware_mcp.bridge.handlers.network_handler import NetworkBridgeHandler
from vmware_mcp.bridge.handlers.process_handler import ProcessBridgeHandler
from vmware_mcp.bridge.handlers.system_handler import SystemBridgeHandler
from vmware_mcp.bridge.handlers.vmware_handler import VMwareBridgeHandler
from vmware_mcp.bridge.pipe import NamedPipeBridgeClient, HAS_WIN32_PIPE
from vmware_mcp.bridge.protocol import (
    ERR_DESKTOP_LOCKED,
    ERR_SESSION_ZERO,
    ERR_TIMEOUT,
    ERR_UNAUTHORIZED,
    ERR_UNSUPPORTED_CAPABILITY,
)
from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.exceptions import (
    VMwareBridgeAuthenticationError,
    VMwareBridgeError,
    VMwareDesktopLockedError,
    VMwareMCPError,
    VMwareSecurityError,
    VMwareSessionZeroError,
    VMwareTimeoutError,
    VMwareUnsupportedCapabilityError,
)
from vmware_mcp.logging import logger


class HostBridgeClient(ABC):
    """Abstract interface for communicating with host capabilities."""

    @abstractmethod
    async def ping(self) -> Dict[str, Any]:
        """Perform health check on the bridge."""
        pass

    @abstractmethod
    async def get_capabilities(self) -> Dict[str, Any]:
        """Query supported capabilities and subsystem availability."""
        pass

    @abstractmethod
    async def call_method(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        """Invoke a remote procedure on the bridge."""
        pass

    # High-level convenience methods: GUI & Windowing
    async def list_windows(self) -> List[Dict[str, Any]]:
        return await self.call_method("gui.list_windows", {})

    async def resolve_vm_surface(self, identifier: str) -> Optional[Dict[str, Any]]:
        return await self.call_method("gui.resolve_vm_surface", {"identifier": identifier})

    async def find_window(self, vmx_path: str, title_fragment: Optional[str] = None) -> Optional[Dict[str, Any]]:
        return await self.call_method("gui.find_window", {"vmx_path": vmx_path, "title_fragment": title_fragment})

    async def focus_window(self, hwnd: int) -> bool:
        return await self.call_method("gui.focus_window", {"hwnd": hwnd})

    async def focus_vm(self, identifier: str) -> Dict[str, Any]:
        return await self.call_method("gui.focus_vm", {"identifier": identifier})

    async def set_window_state(self, hwnd: int, state: str) -> Dict[str, Any]:
        return await self.call_method("gui.set_window_state", {"hwnd": hwnd, "state": state})

    async def capture_screen(
        self,
        vmx_path: str,
        output_path: Optional[str] = None,
        backend: str = "auto",
        prefer_mks: bool = True,
        include_base64: bool = True,
    ) -> Dict[str, Any]:
        return await self.call_method(
            "gui.capture_screen",
            {
                "vmx_path": vmx_path,
                "output_path": output_path,
                "backend": backend,
                "prefer_mks": prefer_mks,
                "include_base64": include_base64,
            },
        )

    async def send_keys(
        self,
        vmx_path: str,
        text: Optional[str] = None,
        keys: Optional[List[str]] = None,
        hwnd: Optional[int] = None,
    ) -> Dict[str, Any]:
        return await self.call_method(
            "gui.send_keys",
            {
                "vmx_path": vmx_path,
                "text": text,
                "keys": keys,
                "hwnd": hwnd,
            },
        )

    async def send_mouse(
        self,
        vmx_path: str,
        action: str,
        x: Optional[int] = None,
        y: Optional[int] = None,
        button: str = "left",
        scroll_delta: int = 0,
        hwnd: Optional[int] = None,
    ) -> Dict[str, Any]:
        return await self.call_method(
            "gui.send_mouse",
            {
                "vmx_path": vmx_path,
                "action": action,
                "x": x,
                "y": y,
                "button": button,
                "scroll_delta": scroll_delta,
                "hwnd": hwnd,
            },
        )

    async def clipboard_read(self) -> Dict[str, Any]:
        return await self.call_method("gui.clipboard_read", {})

    async def clipboard_write(self, text: str) -> Dict[str, Any]:
        return await self.call_method("gui.clipboard_write", {"text": text})

    async def clipboard_clear(self) -> Dict[str, Any]:
        return await self.call_method("gui.clipboard_clear", {})

    async def get_display_state(self, vmx_path: str) -> Dict[str, Any]:
        return await self.call_method("gui.get_display_state", {"vmx_path": vmx_path})

    # High-level convenience methods: Processes & Services
    async def list_hypervisor_processes(self) -> List[Dict[str, Any]]:
        return await self.call_method("process.list_hypervisor", {})

    async def inspect_vm_process(self, vmx_path: str) -> Optional[Dict[str, Any]]:
        return await self.call_method("process.inspect_vm_process", {"vmx_path": vmx_path})

    async def get_service_status(self, service_name: Optional[str] = None) -> List[Dict[str, Any]]:
        return await self.call_method("process.service_status", {"service_name": service_name})

    async def control_service(self, service_name: str, action: str) -> Dict[str, Any]:
        return await self.call_method("process.control_service", {"service_name": service_name, "action": action})

    # High-level convenience methods: System & Filesystem
    async def get_host_info(self) -> Dict[str, Any]:
        return await self.call_method("system.host_info", {})

    async def read_dhcp_leases(self) -> List[Dict[str, Any]]:
        return await self.call_method("system.read_dhcp_leases", {})

    async def file_exists(self, file_path: str) -> bool:
        return await self.call_method("system.file_exists", {"file_path": file_path})

    async def file_stat(self, file_path: str) -> Dict[str, Any]:
        return await self.call_method("system.file_stat", {"file_path": file_path})

    async def file_list(self, dir_path: str) -> List[Dict[str, Any]]:
        return await self.call_method("system.file_list", {"dir_path": dir_path})

    async def file_read(self, file_path: str, max_bytes: int = 10 * 1024 * 1024) -> Dict[str, Any]:
        return await self.call_method("system.file_read", {"file_path": file_path, "max_bytes": max_bytes})

    async def file_write(self, file_path: str, content: str, overwrite: bool = True) -> Dict[str, Any]:
        return await self.call_method(
            "system.file_write",
            {"file_path": file_path, "content": content, "overwrite": overwrite},
        )

    async def file_delete(self, file_path: str) -> Dict[str, Any]:
        return await self.call_method("system.file_delete", {"file_path": file_path})

    # High-level convenience methods: Network Subsystem
    async def list_vmnet_adapters(self) -> List[Dict[str, Any]]:
        return await self.call_method("network.list_adapters", {})

    async def get_nat_config(self) -> Dict[str, Any]:
        return await self.call_method("network.get_nat_config", {})

    async def test_connectivity(self, target_ip: str, count: int = 2) -> Dict[str, Any]:
        return await self.call_method("network.test_connectivity", {"target_ip": target_ip, "count": count})

    # High-level convenience methods: VMware CLI Subsystem
    async def execute_vmware(
        self,
        binary_path: str,
        args: List[str],
        timeout_sec: Optional[float] = None,
    ) -> Dict[str, Any]:
        return await self.call_method(
            "vmware.execute",
            {"binary_path": binary_path, "args": args, "timeout_sec": timeout_sec},
        )

    async def cancel(self, request_id: Union[str, int]) -> Dict[str, Any]:
        return await self.call_method("bridge.cancel", {"request_id": request_id})


class LocalHostBridge(HostBridgeClient):
    """
    In-Process Local Host Bridge implementation for Native Windows deployment.
    Direct Python dispatch with zero network latency and maximum fidelity.
    """

    def __init__(self, config: Optional[VMwareMCPConfig] = None):
        self.config = config or get_config()
        self.session_id = get_current_session_id()
        self.is_interactive = self.session_id > 0
        self.start_time = asyncio.get_event_loop().time() if asyncio.get_event_loop().is_running() else 0.0

        self.gui_handler = GUIBridgeHandler()
        self.process_handler = ProcessBridgeHandler()
        self.system_handler = SystemBridgeHandler()
        self.network_handler = NetworkBridgeHandler()
        self.vmware_handler = VMwareBridgeHandler()

    async def ping(self) -> Dict[str, Any]:
        return {
            "status": "healthy",
            "deployment_mode": "native_windows",
            "session_id": self.session_id,
            "is_interactive": self.is_interactive,
            "server_version": self.config.server_version,
            "transport": "in_process",
        }

    async def get_capabilities(self) -> Dict[str, Any]:
        return {
            "protocol_version": "2.0",
            "deployment_mode": "native_windows",
            "session_id": self.session_id,
            "is_interactive": self.is_interactive,
            "gui_available": self.is_interactive,
            "subsystems": {
                "gui": self.is_interactive,
                "process": True,
                "system": True,
                "network": True,
                "vmware": True,
            },
        }

    async def call_method(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        p = params or {}
        # Direct in-process dispatch
        if method in ("bridge.ping", "bridge.health"):
            return await self.ping()
        elif method == "bridge.capabilities":
            return await self.get_capabilities()
        elif method == "bridge.cancel":
            return {"cancelled": False, "reason": "In-process execution does not require remote task cancellation."}
        elif method == "gui.list_windows":
            return await self.gui_handler.list_windows(**p)
        elif method == "gui.resolve_vm_surface":
            return await self.gui_handler.resolve_vm_surface(**p)
        elif method == "gui.find_window":
            return await self.gui_handler.find_window_for_vm(**p)
        elif method == "gui.focus_window":
            return await self.gui_handler.focus_window(**p)
        elif method == "gui.focus_vm":
            return await self.gui_handler.focus_vm(**p)
        elif method == "gui.set_window_state":
            return await self.gui_handler.set_window_state(**p)
        elif method == "gui.capture_screen":
            return await self.gui_handler.capture_screen(**p)
        elif method == "gui.send_keys":
            return await self.gui_handler.send_keys(**p)
        elif method == "gui.send_mouse":
            return await self.gui_handler.send_mouse(**p)
        elif method == "gui.clipboard_read":
            return await self.gui_handler.clipboard_read()
        elif method == "gui.clipboard_write":
            return await self.gui_handler.clipboard_write(**p)
        elif method == "gui.clipboard_clear":
            return await self.gui_handler.clipboard_clear()
        elif method == "gui.get_display_state":
            return await self.gui_handler.get_display_state(**p)
        elif method == "process.list_hypervisor":
            return await self.process_handler.list_hypervisor_processes()
        elif method == "process.inspect_vm_process":
            return await self.process_handler.inspect_vm_process(**p)
        elif method == "process.service_status":
            return await self.process_handler.get_service_status(**p)
        elif method == "process.control_service":
            return await self.process_handler.control_service(**p)
        elif method == "system.host_info":
            return await self.system_handler.get_host_info()
        elif method == "system.read_dhcp_leases":
            return await self.system_handler.read_dhcp_leases()
        elif method == "system.file_exists":
            return await self.system_handler.file_exists(**p)
        elif method == "system.file_stat":
            return await self.system_handler.file_stat(**p)
        elif method == "system.file_list":
            return await self.system_handler.file_list(**p)
        elif method == "system.file_read":
            return await self.system_handler.file_read(**p)
        elif method == "system.file_write":
            return await self.system_handler.file_write(**p)
        elif method == "system.file_delete":
            return await self.system_handler.file_delete(**p)
        elif method == "network.list_adapters":
            return await self.network_handler.list_vmnet_adapters()
        elif method == "network.read_dhcp_leases":
            return await self.network_handler.read_dhcp_leases()
        elif method == "network.get_nat_config":
            return await self.network_handler.get_nat_config()
        elif method == "network.test_connectivity":
            return await self.network_handler.test_connectivity(**p)
        elif method == "vmware.execute":
            return await self.vmware_handler.execute_tool(**p)
        else:
            raise VMwareMCPError(f"Unknown bridge method '{method}'.")


class RemoteHostBridgeClient(HostBridgeClient):
    """
    Remote Host Bridge Client for Docker container deployments.
    Communicates with the host bridge via authenticated HTTP and HMAC-SHA256 request signing.
    """

    def __init__(
        self,
        bridge_url: str = "http://127.0.0.1:8698",
        token: Optional[str] = None,
        timeout_sec: float = 30.0,
    ):
        self.bridge_url = bridge_url.rstrip("/")
        self.token = token
        self.timeout_sec = timeout_sec

    def _sync_http_request(
        self,
        endpoint: str,
        method: str = "GET",
        body_bytes: Optional[bytes] = None,
        headers: Optional[Dict[str, str]] = None,
        max_retries: int = 1,
    ) -> Dict[str, Any]:
        """Perform a synchronous HTTP request with timeout and automatic retry on connection hiccups."""
        import time

        url = f"{self.bridge_url}{endpoint}"
        hdrs = headers or {}

        req = urllib.request.Request(url, data=body_bytes, headers=hdrs, method=method)
        attempts = 0
        while True:
            attempts += 1
            try:
                with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
                    resp_bytes = resp.read()
                    return json.loads(resp_bytes.decode("utf-8"))
            except urllib.error.HTTPError as e:
                err_body = e.read().decode("utf-8", errors="replace")
                try:
                    err_json = json.loads(err_body)
                    return err_json
                except Exception:
                    raise VMwareBridgeError(f"Host Bridge HTTP error {e.code}: {e.reason}")
            except urllib.error.URLError as e:
                if attempts <= max_retries:
                    time.sleep(0.3)
                    continue
                raise VMwareUnsupportedCapabilityError(
                    capability="windows_host_bridge",
                    deployment_mode="docker",
                    details={"bridge_url": self.bridge_url, "error": str(e.reason)},
                    remediation=(
                        "Windows Host Bridge daemon is not reachable at "
                        f"{self.bridge_url}. Launch the bridge on the Windows desktop: "
                        "`python -m vmware_mcp.bridge`"
                    ),
                )
            except Exception as e:
                if attempts <= max_retries:
                    time.sleep(0.3)
                    continue
                raise VMwareBridgeError(f"Host Bridge communication failed: {e}")

    async def ping(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._sync_http_request, "/health", "GET")

    async def get_capabilities(self) -> Dict[str, Any]:
        loop = asyncio.get_running_loop()
        return await loop.run_in_executor(None, self._sync_http_request, "/capabilities", "GET")

    async def call_method(self, method: str, params: Optional[Dict[str, Any]] = None) -> Any:
        loop = asyncio.get_running_loop()
        payload = {
            "jsonrpc": "2.0",
            "method": method,
            "params": params or {},
            "id": 1,
        }
        body_bytes = json.dumps(payload).encode("utf-8")

        headers = {
            "Content-Type": "application/json",
        }

        # Sign request if pairing token is available
        if self.token:
            ts, sig = sign_request_payload(self.token, body_bytes)
            headers["X-Bridge-Timestamp"] = str(ts)
            headers["X-Bridge-Signature"] = sig
            headers["X-Bridge-Token"] = self.token

        resp_dict = await loop.run_in_executor(
            None,
            self._sync_http_request,
            "/rpc",
            "POST",
            body_bytes,
            headers,
        )

        error = resp_dict.get("error")
        if error:
            err_code = error.get("code")
            err_msg = error.get("message", "Bridge execution error")
            err_data = error.get("data", {})

            if err_code == ERR_SESSION_ZERO:
                raise VMwareSessionZeroError(operation=method, details=err_data)
            elif err_code == ERR_DESKTOP_LOCKED:
                raise VMwareDesktopLockedError(operation=method, details=err_data)
            elif err_code == ERR_UNSUPPORTED_CAPABILITY:
                raise VMwareUnsupportedCapabilityError(
                    capability=method,
                    deployment_mode="docker",
                    details=err_data,
                )
            elif err_code == ERR_UNAUTHORIZED:
                raise VMwareBridgeAuthenticationError(message=err_msg, details=err_data)
            elif err_code == ERR_TIMEOUT:
                raise VMwareTimeoutError(command=method, timeout_sec=self.timeout_sec)
            elif err_code in (-32600, -32601, -32602):
                raise VMwareMCPError(f"RPC Error [{err_code}]: {err_msg}", details=err_data)
            else:
                raise VMwareMCPError(f"Host Bridge Error [{err_code}]: {err_msg}", details=err_data)

        return resp_dict.get("result")


_bridge_client_instance: Optional[HostBridgeClient] = None


def get_host_bridge(config: Optional[VMwareMCPConfig] = None) -> HostBridgeClient:
    """Retrieve or initialize the active HostBridgeClient singleton."""
    global _bridge_client_instance
    if _bridge_client_instance is not None:
        return _bridge_client_instance

    cfg = config or get_config()
    if cfg.deployment_mode.lower() == "docker":
        from vmware_mcp.discovery.host_discovery import resolve_active_bridge_url
        effective_url = resolve_active_bridge_url(
            configured_url=cfg.bridge_url,
            port=cfg.bridge_port,
            probe_candidates=False,  # Lazy probe on demand to avoid blocking initialization
        )
        effective_token = cfg.get_effective_bridge_token()
        _bridge_client_instance = RemoteHostBridgeClient(
            bridge_url=effective_url,
            token=effective_token,
            timeout_sec=cfg.bridge_timeout_sec,
        )
    else:
        _bridge_client_instance = LocalHostBridge(config=cfg)

    return _bridge_client_instance


def reset_host_bridge(client: Optional[HostBridgeClient] = None) -> HostBridgeClient:
    """Reset or override active host bridge client (primarily for testing)."""
    global _bridge_client_instance
    _bridge_client_instance = client
    return _bridge_client_instance or get_host_bridge()
