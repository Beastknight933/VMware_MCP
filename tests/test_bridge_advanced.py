"""
Advanced Tests for Phase 9 Windows Host Bridge:
Named Pipes, Operation Cancellation, Multi-VM Surface Resolution, Network Subsystem,
Controlled File Operations, Clipboard, and Security Guardrails.
"""

import asyncio
import json
import pytest
from pathlib import Path

from vmware_mcp.bridge.auth import generate_bridge_token
from vmware_mcp.bridge.pipe import NamedPipeBridgeClient, NamedPipeServer, HAS_WIN32_PIPE
from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.exceptions import (
    VMwareBridgeAuthenticationError,
    VMwareMCPError,
    VMwareSecurityError,
)
from vmware_mcp.gui.window import VMWindowController


# ---------------------------------------------------------------------------
# 1. Windows Named Pipe Native IPC Tests
# ---------------------------------------------------------------------------

@pytest.mark.skipif(not HAS_WIN32_PIPE, reason="Windows Named Pipes require Windows pywin32 environment")
@pytest.mark.asyncio
async def test_named_pipe_server_and_client_roundtrip(tmp_path):
    token = generate_bridge_token()
    pipe_name = r"\\.\pipe\test_vmware_mcp_pipe_" + token[:8]

    cfg = VMwareMCPConfig(
        bridge_pipe_name=pipe_name,
        bridge_token=token,
        allowed_roots=[str(tmp_path)],
    )

    server = WindowsHostBridgeServer(config=cfg, token=token)
    # Start named pipe only
    await server.start(pipe_name=pipe_name, enable_pipe=True, enable_http=False)

    try:
        client = NamedPipeBridgeClient(pipe_name=pipe_name, token=token, timeout_sec=5.0)

        # 1. Health check over pipe
        ping_res = await client.ping()
        assert ping_res["status"] == "healthy"
        assert ping_res["session_id"] == server.session_id

        # 2. Capabilities over pipe
        caps = await client.get_capabilities()
        assert "gui.resolve_vm_surface" in caps["supported_methods"]
        assert "network.list_adapters" in caps["supported_methods"]

        # 3. System host info over pipe
        info = await client.call_method("system.host_info")
        assert "os_name" in info
        assert "session_id" in info

        # 4. Controlled file write & read over pipe
        test_file = tmp_path / "pipe_test.txt"
        w_res = await client.call_method(
            "system.file_write",
            {"file_path": str(test_file), "content": "Named Pipe IPC Data"},
        )
        assert w_res["success"] is True

        r_res = await client.call_method("system.file_read", {"file_path": str(test_file)})
        assert r_res["content"] == "Named Pipe IPC Data"

    finally:
        await server.stop()


@pytest.mark.skipif(not HAS_WIN32_PIPE, reason="Windows Named Pipes require Windows pywin32 environment")
@pytest.mark.asyncio
async def test_named_pipe_authentication_rejection():
    token = generate_bridge_token()
    pipe_name = r"\\.\pipe\test_vmware_pipe_auth_" + token[:8]

    server = WindowsHostBridgeServer(token=token)
    await server.start(pipe_name=pipe_name, enable_pipe=True, enable_http=False)

    try:
        # Client with INVALID token
        bad_client = NamedPipeBridgeClient(
            pipe_name=pipe_name,
            token="invalid_token_99999999999999999999999999999999",
            timeout_sec=5.0,
        )

        with pytest.raises(VMwareBridgeAuthenticationError):
            await bad_client.call_method("system.host_info")

    finally:
        await server.stop()


# ---------------------------------------------------------------------------
# 2. Operation Cancellation and Timeout Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bridge_operation_cancellation():
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    # Register dummy slow method for cancellation testing
    async def _slow_op():
        await asyncio.sleep(10.0)
        return {"done": True}

    server._methods["test.slow"] = _slow_op

    # Start slow task
    req_task = asyncio.create_task(
        server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "test.slow",
            "params": {},
            "id": "cancel_test_123",
        })
    )

    await asyncio.sleep(0.05)
    # Cancel task
    cancel_res = await server._rpc_cancel("cancel_test_123")
    assert cancel_res["cancelled"] is True

    # Await completed task response
    resp = await req_task
    assert resp["error"] is not None
    assert "cancelled" in resp["error"]["message"]


@pytest.mark.asyncio
async def test_bridge_operation_timeout():
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    async def _timeout_op():
        await asyncio.sleep(5.0)
        return {"done": True}

    server._methods["test.timeout"] = _timeout_op

    resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "test.timeout",
        "params": {"__timeout_sec": 0.1},
        "id": "timeout_req_1",
    })

    assert resp["error"] is not None
    assert resp["error"]["code"] == -32004  # ERR_TIMEOUT
    assert "timed out" in resp["error"]["message"]


# ---------------------------------------------------------------------------
# 3. Multi-VM Display Surface Resolution Tests
# ---------------------------------------------------------------------------

def test_resolve_vm_surface_non_existent():
    # Attempting to resolve surface of an unopened VM returns None
    dummy_vmx = Path("C:\\Virtual Machines\\NonExistent\\NonExistent.vmx")
    surface = VMWindowController.resolve_vm_surface(dummy_vmx, "NonExistent")
    assert surface is None


# ---------------------------------------------------------------------------
# 4. Host Network Subsystem Inspection Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_network_subsystem_inspection():
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    # 1. VMnet adapters
    adapters_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "network.list_adapters",
        "params": {},
        "id": 1,
    })
    assert adapters_resp["result"] is not None
    assert isinstance(adapters_resp["result"], list)

    # 2. DHCP leases
    leases_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "network.read_dhcp_leases",
        "params": {},
        "id": 2,
    })
    assert leases_resp["result"] is not None
    assert isinstance(leases_resp["result"], list)

    # 3. NAT config
    nat_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "network.get_nat_config",
        "params": {},
        "id": 3,
    })
    assert nat_resp["result"] is not None

    # 4. Connectivity test (localhost loopback)
    ping_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "network.test_connectivity",
        "params": {"target_ip": "127.0.0.1", "count": 1},
        "id": 4,
    })
    assert ping_resp["result"] is not None
    assert ping_resp["result"]["reachable"] is True


# ---------------------------------------------------------------------------
# 5. Controlled Host File Operations & PathGuard Confinement Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_controlled_file_operations_in_bridge(tmp_path):
    reset_config(VMwareMCPConfig(allowed_roots=[str(tmp_path)]))
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    test_file = tmp_path / "sub_dir" / "test_file.txt"

    # 1. Write file
    w_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "system.file_write",
        "params": {"file_path": str(test_file), "content": "Sample file data"},
        "id": 1,
    })
    assert w_resp["result"]["success"] is True

    # 2. File stat
    s_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "system.file_stat",
        "params": {"file_path": str(test_file)},
        "id": 2,
    })
    assert s_resp["result"]["is_file"] is True
    assert s_resp["result"]["size_bytes"] == len("Sample file data")

    # 3. Directory listing
    l_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "system.file_list",
        "params": {"dir_path": str(tmp_path / "sub_dir")},
        "id": 3,
    })
    assert len(l_resp["result"]) == 1
    assert l_resp["result"][0]["name"] == "test_file.txt"

    # 4. File delete
    d_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "system.file_delete",
        "params": {"file_path": str(test_file)},
        "id": 4,
    })
    assert d_resp["result"]["deleted"] is True
    assert not test_file.exists()

    # 5. Security violation: attempt to access outside allowed roots
    sec_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "system.file_read",
        "params": {"file_path": "C:\\Windows\\System32\\calc.exe"},
        "id": 5,
    })
    assert sec_resp["error"] is not None
    assert sec_resp["error"]["code"] == -32003  # ERR_SECURITY_VIOLATION


# ---------------------------------------------------------------------------
# 6. Service Management Security Check
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_unauthorized_service_control_blocked():
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    # Attempt to control non-VMware service (e.g. Spooler)
    resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "process.control_service",
        "params": {"service_name": "Spooler", "action": "stop"},
        "id": 1,
    })
    assert resp["error"] is not None
    assert resp["error"]["code"] == -32003  # ERR_SECURITY_VIOLATION
    assert "Unauthorized service control" in resp["error"]["message"]


# ---------------------------------------------------------------------------
# 7. Clipboard Host Operations Tests
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_clipboard_operations():
    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    test_text = "VMware Host Bridge Clipboard Test 12345"

    w_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "gui.clipboard_write",
        "params": {"text": test_text},
        "id": 1,
    })
    assert w_resp["result"]["success"] is True

    r_resp = await server.dispatch_rpc({
        "jsonrpc": "2.0",
        "method": "gui.clipboard_read",
        "params": {},
        "id": 2,
    })
    assert r_resp["result"]["has_text"] is True
    assert r_resp["result"]["content"] == test_text
