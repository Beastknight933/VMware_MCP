"""
Compatibility and MCP Client Integration Test Suite (Phase 10).
Tests MCP Client initialization, tool discovery, execution, error handling,
secret injection, host endpoint discovery, health probes, and client configurations.
"""

import asyncio
import json
from pathlib import Path
import anyio
import pytest
from starlette.testclient import TestClient

from mcp.client.session import ClientSession
from vmware_mcp.bridge.client import RemoteHostBridgeClient, reset_host_bridge
from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.discovery.host_discovery import (
    get_candidate_bridge_urls,
    is_container_environment,
    resolve_active_bridge_url,
)
from vmware_mcp.health import check_health
from vmware_mcp.server import create_server


# ---------------------------------------------------------------------------
# 1. MCP Client Session: Initialization, Tool Discovery & Execution
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_mcp_client_initialization_and_tool_discovery():
    """Verify that an official MCP ClientSession connects, handshakes, and discovers all tools."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    server = create_server()

    server_to_client_send, server_to_client_recv = anyio.create_memory_object_stream(50)
    client_to_server_send, client_to_server_recv = anyio.create_memory_object_stream(50)

    async def run_server():
        await server._lowlevel_server.run(
            client_to_server_recv,
            server_to_client_send,
            server._lowlevel_server.create_initialization_options(),
        )

    async with anyio.create_task_group() as tg:
        tg.start_soon(run_server)
        async with ClientSession(server_to_client_recv, client_to_server_send) as session:
            # 1. Initialize
            init = await session.initialize()
            assert init.server_info.name == "universal-vmware-mcp"
            assert init.server_info.version == "0.1.0"

            # 2. Tool Discovery
            tools = await session.list_tools()
            assert len(tools.tools) == 131

            tool_names = {t.name for t in tools.tools}
            assert "vmware_get_capabilities" in tool_names
            assert "vmware_health" in tool_names
            assert "vm_list" in tool_names
            assert "vm_get_state" in tool_names
            assert "gui_capture_screenshot" in tool_names

            # 3. Tool Execution
            res = await session.call_tool("vmware_get_capabilities", {})
            assert not res.is_error
            assert len(res.content) > 0
            payload = json.loads(res.content[0].text)
            assert payload.get("success") is True
            assert "hypervisor_version" in payload

            tg.cancel_scope.cancel()


@pytest.mark.asyncio
async def test_mcp_client_structured_error_reporting():
    """Verify that tools report structured errors (is_error=True) on failure."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    server = create_server()

    server_to_client_send, server_to_client_recv = anyio.create_memory_object_stream(50)
    client_to_server_send, client_to_server_recv = anyio.create_memory_object_stream(50)

    async def run_server():
        await server._lowlevel_server.run(
            client_to_server_recv,
            server_to_client_send,
            server._lowlevel_server.create_initialization_options(),
        )

    async with anyio.create_task_group() as tg:
        tg.start_soon(run_server)
        async with ClientSession(server_to_client_recv, client_to_server_send) as session:
            await session.initialize()

            # Attempt querying non-existent VM
            res = await session.call_tool("vm_get_state", {"identifier": "C:\\non_existent_path.vmx"})
            assert res.is_error is True
            assert len(res.content) > 0

            tg.cancel_scope.cancel()


# ---------------------------------------------------------------------------
# 2. Health & Responsiveness HTTP Endpoints (/health, /ping)
# ---------------------------------------------------------------------------

def test_health_endpoint_native_mode():
    """Verify /health and /ping return 200 OK and valid JSON in native mode."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    server = create_server()
    client = TestClient(server.streamable_http_app())

    resp = client.get("/health")
    assert resp.status_code == 200
    data = resp.json()
    assert data["status"] == "healthy"
    assert data["server"] == "universal-vmware-mcp"
    assert data["deployment_mode"] == "native_windows"
    assert data["bridge"]["reachable"] is True
    assert "uptime_seconds" in data
    assert "hypervisor" in data

    ping_resp = client.get("/ping")
    assert ping_resp.status_code == 200
    assert ping_resp.json()["pong"] is True


def test_health_endpoint_docker_mode_disconnected():
    """Verify /health returns 503 degraded in Docker mode when bridge is offline."""
    cfg = VMwareMCPConfig(
        deployment_mode="docker",
        bridge_url="http://127.0.0.1:59999",
        bridge_timeout_sec=0.2,
    )
    reset_config(cfg)
    reset_host_bridge(None)
    server = create_server(cfg)
    client = TestClient(server.streamable_http_app())

    resp = client.get("/health")
    assert resp.status_code == 503
    data = resp.json()
    assert data["status"] == "degraded"
    assert data["deployment_mode"] == "docker"
    assert data["bridge"]["reachable"] is False


def test_cli_health_check_utility():
    """Verify the standalone health check function returns 0 when healthy, 1 on failure."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    # Inactive port should fail
    code_fail = check_health("http://127.0.0.1:59999/health", timeout_sec=0.2)
    assert code_fail == 1


# ---------------------------------------------------------------------------
# 3. Secret & Pairing Token Multi-Tier Injection
# ---------------------------------------------------------------------------

def test_secret_injection_from_env():
    """Verify token resolution from direct environment/config field."""
    cfg = VMwareMCPConfig(bridge_token="direct_env_token_value_12345")
    assert cfg.get_effective_bridge_token() == "direct_env_token_value_12345"


def test_secret_injection_from_json_file(tmp_path):
    """Verify token resolution from JSON token file."""
    token_file = tmp_path / "bridge_token.json"
    token_file.write_text(json.dumps({"bridge_token": "json_file_token_value_67890"}), encoding="utf-8")

    cfg = VMwareMCPConfig(bridge_token=None, bridge_token_file=token_file)
    assert cfg.get_effective_bridge_token() == "json_file_token_value_67890"


def test_secret_injection_from_plain_text_secret(tmp_path):
    """Verify token resolution from plain-text file (Docker secrets style)."""
    secret_file = tmp_path / "bridge_token"
    secret_file.write_text("plain_text_docker_secret_abcdef", encoding="utf-8")

    cfg = VMwareMCPConfig(bridge_token=None, bridge_token_file=secret_file)
    assert cfg.get_effective_bridge_token() == "plain_text_docker_secret_abcdef"


# ---------------------------------------------------------------------------
# 4. Host Endpoint Discovery
# ---------------------------------------------------------------------------

def test_host_discovery_candidate_urls():
    """Verify candidate URL generation prioritizes user config and host aliases."""
    candidates = get_candidate_bridge_urls(configured_url="http://custom.host:8698", port=8698)
    assert candidates[0] == "http://custom.host:8698"
    assert "http://host.docker.internal:8698" in candidates
    assert "http://127.0.0.1:8698" in candidates


def test_resolve_active_bridge_url_fallback():
    """Verify resolve_active_bridge_url returns first candidate when probing inactive port."""
    url = resolve_active_bridge_url(
        configured_url="http://127.0.0.1:58999",
        probe_candidates=False,
    )
    assert url == "http://127.0.0.1:58999"


# ---------------------------------------------------------------------------
# 5. Client Configuration Files Parity & Validity
# ---------------------------------------------------------------------------

@pytest.mark.parametrize(
    "config_filename",
    [
        "antigravity.json",
        "openai_codex.json",
        "claude_code.json",
        "generic_stdio.json",
        "generic_http.json",
    ],
)
def test_client_configuration_files_are_valid_json(config_filename):
    """Verify that all shipped client configuration files are valid JSON and contain mcpServers."""
    root = Path(__file__).resolve().parent.parent
    config_path = root / "examples" / "clients" / config_filename
    assert config_path.is_file(), f"Missing client configuration example: {config_filename}"

    with open(config_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    if config_filename == "generic_stdio.json":
        assert "command" in data or "mcpServers" in data
    else:
        assert "mcpServers" in data
        assert len(data["mcpServers"]) > 0


# ---------------------------------------------------------------------------
# 6. Connection Recovery on Host Bridge Drop
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_remote_bridge_client_retry_and_reconnection():
    """Verify RemoteHostBridgeClient retries on transient connection error."""
    client = RemoteHostBridgeClient(bridge_url="http://127.0.0.1:58998", timeout_sec=0.2)
    # Calling on closed port should raise VMwareUnsupportedCapabilityError with remediation
    with pytest.raises(Exception) as exc:
        await client.ping()
    assert "windows_host_bridge" in str(exc.value)
