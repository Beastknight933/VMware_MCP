"""
Tests for Windows Host Bridge: Server, Client, Authentication, and Subsystems (Phase 9).
"""

import asyncio
import json
import pytest
import time
from pathlib import Path

from vmware_mcp.bridge.auth import (
    generate_bridge_token,
    load_or_create_bridge_token,
    sign_request_payload,
    verify_request_auth,
)
from vmware_mcp.bridge.client import (
    LocalHostBridge,
    RemoteHostBridgeClient,
    get_host_bridge,
    reset_host_bridge,
)
from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.bridge.handlers.gui_handler import GUIBridgeHandler
from vmware_mcp.bridge.protocol import (
    ERR_SESSION_ZERO,
    ERR_UNAUTHORIZED,
    ERR_UNSUPPORTED_CAPABILITY,
    make_error_response,
    make_success_response,
)
from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.exceptions import (
    VMwareBridgeAuthenticationError,
    VMwareSecurityError,
    VMwareSessionZeroError,
    VMwareUnsupportedCapabilityError,
)


# ---------------------------------------------------------------------------
# 1. Pairing Token & HMAC Signature Tests
# ---------------------------------------------------------------------------

def test_bridge_token_generation_and_persistence(tmp_path):
    token = generate_bridge_token()
    assert isinstance(token, str)
    assert len(token) == 64

    token_file = tmp_path / "bridge_token.json"
    saved_token = load_or_create_bridge_token(token_file)
    assert len(saved_token) == 64
    assert token_file.is_file()

    # Second load must return the identical token
    reloaded_token = load_or_create_bridge_token(token_file)
    assert reloaded_token == saved_token


def test_hmac_request_signing_and_verification():
    token = generate_bridge_token()
    body = b'{"jsonrpc": "2.0", "method": "bridge.ping", "id": 1}'

    ts, sig = sign_request_payload(token, body)
    assert isinstance(ts, int)
    assert isinstance(sig, str)
    assert len(sig) == 64

    # Verification must succeed with valid credentials
    verified = verify_request_auth(
        expected_token=token,
        body_bytes=body,
        timestamp_header=str(ts),
        signature_header=sig,
    )
    assert verified is True

    # Tampered body must fail
    tampered_body = b'{"jsonrpc": "2.0", "method": "bridge.ping", "id": 2}'
    with pytest.raises(VMwareBridgeAuthenticationError):
        verify_request_auth(
            expected_token=token,
            body_bytes=tampered_body,
            timestamp_header=str(ts),
            signature_header=sig,
        )

    # Expired timestamp (replay attack) must fail
    old_ts = ts - 120
    _, old_sig = sign_request_payload(token, body, timestamp=old_ts)
    with pytest.raises(VMwareBridgeAuthenticationError) as exc_info:
        verify_request_auth(
            expected_token=token,
            body_bytes=body,
            timestamp_header=str(old_ts),
            signature_header=old_sig,
            max_skew_sec=60,
        )
    assert "expired or skewed" in str(exc_info.value)


def test_bearer_token_direct_verification():
    token = generate_bridge_token()
    body = b'{"test": 1}'

    assert verify_request_auth(token, body, token_header=token) is True
    assert verify_request_auth(token, body, token_header=f"Bearer {token}") is True

    with pytest.raises(VMwareBridgeAuthenticationError):
        verify_request_auth(token, body, token_header="invalid_token")


# ---------------------------------------------------------------------------
# 2. Local In-Process Host Bridge Tests (Native Windows Deployment)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_local_host_bridge_ping_and_capabilities():
    client = LocalHostBridge()
    ping_res = await client.ping()
    assert ping_res["status"] == "healthy"
    assert ping_res["deployment_mode"] == "native_windows"
    assert "session_id" in ping_res

    caps = await client.get_capabilities()
    assert caps["protocol_version"] == "2.0"
    assert caps["deployment_mode"] == "native_windows"
    assert "gui" in caps["subsystems"]
    assert "process" in caps["subsystems"]
    assert "system" in caps["subsystems"]


@pytest.mark.asyncio
async def test_local_host_bridge_subsystem_methods(tmp_path):
    # Configure path confinement with tmp_path
    reset_config(VMwareMCPConfig(allowed_roots=[str(tmp_path)]))
    client = LocalHostBridge()

    # System telemetry
    host_info = await client.call_method("system.host_info")
    assert "os_name" in host_info
    assert "session_id" in host_info

    # File proxy write & read within allowed roots
    test_file = tmp_path / "bridge_test.txt"
    write_res = await client.call_method(
        "system.file_write",
        {"file_path": str(test_file), "content": "Hello Host Bridge"},
    )
    assert write_res["success"] is True

    read_res = await client.call_method("system.file_read", {"file_path": str(test_file)})
    assert read_res["content"] == "Hello Host Bridge"

    # Process supervision
    processes = await client.list_hypervisor_processes()
    assert isinstance(processes, list)

    services = await client.get_service_status()
    assert isinstance(services, list)


@pytest.mark.asyncio
async def test_pathguard_containment_in_bridge(tmp_path):
    reset_config(VMwareMCPConfig(allowed_roots=[str(tmp_path)]))
    client = LocalHostBridge()

    # Attempt to read outside allowed roots
    with pytest.raises(VMwareSecurityError):
        await client.call_method("system.file_read", {"file_path": "C:\\Windows\\System32\\drivers\\etc\\hosts"})


# ---------------------------------------------------------------------------
# 3. Session 0 Isolation Enforcement Tests
# ---------------------------------------------------------------------------

def test_session_zero_isolation_enforcement(monkeypatch):
    # Simulate Session 0
    monkeypatch.setattr("vmware_mcp.bridge.handlers.gui_handler.get_current_session_id", lambda: 0)

    gui = GUIBridgeHandler()
    with pytest.raises(VMwareSessionZeroError) as exc_info:
        gui._assert_interactive_session("test_operation")

    assert exc_info.value.code == "ERR_SESSION_ZERO_ISOLATION"


# ---------------------------------------------------------------------------
# 4. Host Bridge Server & Remote Client Integration Tests (Docker Mode)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bridge_server_and_remote_client_roundtrip(tmp_path):
    token = generate_bridge_token()
    port = 8699  # Ephemeral test port
    host = "127.0.0.1"

    cfg = VMwareMCPConfig(
        bridge_host=host,
        bridge_port=port,
        bridge_token=token,
        bridge_url=f"http://{host}:{port}",
        allowed_roots=[str(tmp_path)],
    )

    server = WindowsHostBridgeServer(config=cfg, token=token)
    await server.start(host=host, port=port)

    try:
        client = RemoteHostBridgeClient(bridge_url=f"http://{host}:{port}", token=token, timeout_sec=5.0)

        # 1. Unauthenticated ping endpoint
        ping_res = await client.ping()
        assert ping_res["status"] == "healthy"

        # 2. Capabilities endpoint
        caps = await client.get_capabilities()
        assert "supported_methods" in caps
        assert "gui.capture_screen" in caps["supported_methods"]

        # 3. Authenticated RPC dispatch (system.host_info)
        info = await client.call_method("system.host_info")
        assert "os_name" in info
        assert "session_id" in info

        # 4. Authenticated RPC file operations
        test_file = tmp_path / "remote_bridge.txt"
        w_res = await client.call_method(
            "system.file_write",
            {"file_path": str(test_file), "content": "Remote Bridge Data"},
        )
        assert w_res["success"] is True

        r_res = await client.call_method("system.file_read", {"file_path": str(test_file)})
        assert r_res["content"] == "Remote Bridge Data"

        # 5. Process enumeration
        procs = await client.list_hypervisor_processes()
        assert isinstance(procs, list)

    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_remote_client_authentication_rejection():
    token = generate_bridge_token()
    port = 8697
    host = "127.0.0.1"

    server = WindowsHostBridgeServer(token=token)
    await server.start(host=host, port=port)

    try:
        # Client with WRONG token
        wrong_client = RemoteHostBridgeClient(
            bridge_url=f"http://{host}:{port}",
            token="invalid_token_1234567890abcdef1234567890abcdef",
            timeout_sec=5.0,
        )

        with pytest.raises(VMwareBridgeAuthenticationError):
            await wrong_client.call_method("system.host_info")

    finally:
        await server.stop()


@pytest.mark.asyncio
async def test_remote_client_unreachable_bridge_error():
    # Client pointing to unused port
    unreachable_client = RemoteHostBridgeClient(
        bridge_url="http://127.0.0.1:59999",
        token="some_token",
        timeout_sec=1.0,
    )

    with pytest.raises(VMwareUnsupportedCapabilityError) as exc_info:
        await unreachable_client.call_method("system.host_info")

    assert exc_info.value.code == "ERR_UNSUPPORTED_CAPABILITY"
    assert "remediation" in exc_info.value.to_dict()["error"]
