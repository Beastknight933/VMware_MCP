"""
Tests for Docker Deployment & Dual-Mode Integration (Phase 10).
Verifies unified tool registry, dynamic capabilities in native vs docker mode,
and structured ERR_UNSUPPORTED_CAPABILITY error handling when bridge is absent.
"""

from pathlib import Path
import pytest
import yaml

from vmware_mcp.bridge.client import RemoteHostBridgeClient, reset_host_bridge
from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareUnsupportedCapabilityError
from vmware_mcp.server import create_server
from vmware_mcp.tools.base import CapabilitiesResponse, CapabilityFlags


# ---------------------------------------------------------------------------
# 1. Dynamic Capability Registry Tests (Native vs Docker)
# ---------------------------------------------------------------------------

def test_capabilities_in_native_windows_mode():
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    env = EnvironmentDetector.detect(force_refresh=True)

    assert env.capabilities["deployment_mode"] == "native_windows"
    assert env.capabilities["host_bridge_status"] == "in_process"
    assert env.capabilities["gui_available"] is True

    caps = CapabilityFlags(**env.capabilities)
    assert caps.deployment_mode == "native_windows"
    assert caps.host_bridge_status == "in_process"
    assert caps.gui_available is True


def test_capabilities_in_docker_container_mode():
    reset_config(
        VMwareMCPConfig(
            deployment_mode="docker",
            bridge_url="http://host.docker.internal:8698",
        )
    )
    env = EnvironmentDetector.detect(force_refresh=True)

    assert env.capabilities["deployment_mode"] == "docker"
    assert env.capabilities["host_bridge_status"] == "configured"
    assert env.capabilities["gui_available"] is True

    # When bridge_url is empty in docker mode, gui_available must be False
    reset_config(
        VMwareMCPConfig(
            deployment_mode="docker",
            bridge_url="",
        )
    )
    env_no_bridge = EnvironmentDetector.detect(force_refresh=True)
    assert env_no_bridge.capabilities["deployment_mode"] == "docker"
    assert env_no_bridge.capabilities["gui_available"] is False


# ---------------------------------------------------------------------------
# 2. Unified Tool Surface Across Deployment Modes
# ---------------------------------------------------------------------------

def test_unified_tool_registry_identical_in_both_modes():
    # Build server in native mode
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    native_server = create_server()
    native_tool_names = set(native_server._tool_manager._tools.keys())

    # Build server in docker mode
    reset_config(VMwareMCPConfig(deployment_mode="docker"))
    docker_server = create_server()
    docker_tool_names = set(docker_server._tool_manager._tools.keys())

    # Tool names and count must be 100% identical
    assert len(native_tool_names) == len(docker_tool_names)
    assert native_tool_names == docker_tool_names
    assert len(native_tool_names) >= 20


# ---------------------------------------------------------------------------
# 3. Disconnected Bridge Error Handling (Never Simulated Success)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_disconnected_bridge_raises_unsupported_capability():
    # Configure docker deployment pointing to an inactive local port
    cfg = VMwareMCPConfig(
        deployment_mode="docker",
        bridge_url="http://127.0.0.1:58999",
        bridge_timeout_sec=0.5,
    )
    reset_config(cfg)
    client = RemoteHostBridgeClient(bridge_url=cfg.bridge_url, timeout_sec=0.5)

    with pytest.raises(VMwareUnsupportedCapabilityError) as exc_info:
        await client.call_method("gui.capture_screen", {"vmx_path": "C:\\test.vmx"})

    err = exc_info.value.to_dict()["error"]
    assert err["code"] == "ERR_UNSUPPORTED_CAPABILITY"
    assert err["category"] == "CAPABILITY"
    assert "remediation" in err
    assert "Windows Host Bridge" in err["remediation"]
    assert exc_info.value.details["deployment_mode"] == "docker"


# ---------------------------------------------------------------------------
# 4. Production Container Artifact Verification
# ---------------------------------------------------------------------------

def test_dockerfile_compliance():
    repo_root = Path(__file__).resolve().parent.parent
    dockerfile_path = repo_root / "Dockerfile"
    assert dockerfile_path.is_file(), "Dockerfile must exist at repository root."

    content = dockerfile_path.read_text(encoding="utf-8")
    assert "FROM python:3.12-slim" in content
    assert "EXPOSE 8000" in content
    assert "USER mcpuser" in content
    assert "VMWARE_MCP_DEPLOYMENT_MODE=docker" in content
    assert 'ENTRYPOINT ["python", "-m", "vmware_mcp", "--transport", "http"]' in content


def test_docker_compose_compliance():
    repo_root = Path(__file__).resolve().parent.parent
    compose_path = repo_root / "docker-compose.yml"
    assert compose_path.is_file(), "docker-compose.yml must exist at repository root."

    content = compose_path.read_text(encoding="utf-8")
    compose_data = yaml.safe_load(content)

    assert "services" in compose_data
    assert "vmware-mcp" in compose_data["services"]
    svc = compose_data["services"]["vmware-mcp"]
    assert "8000:8000" in svc["ports"]
    assert "host.docker.internal:host-gateway" in svc["extra_hosts"]


def test_dockerignore_compliance():
    repo_root = Path(__file__).resolve().parent.parent
    dockerignore_path = repo_root / ".dockerignore"
    assert dockerignore_path.is_file(), ".dockerignore must exist at repository root."

    content = dockerignore_path.read_text(encoding="utf-8")
    assert "__pycache__" in content
    assert ".git" in content
    assert ".pytest_cache" in content
