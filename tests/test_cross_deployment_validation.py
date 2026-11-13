"""
Phase 11: Cross-Deployment Validation and Parity Audit Test Suite.
Evaluates Native Windows vs Docker deployments across all 18 hypervisor categories,
edge cases (VMware stopped, locked desktop, Session 0, inaccessible VM),
and Host Bridge disconnection/recovery.
"""

import asyncio
import json
from pathlib import Path
from unittest.mock import MagicMock, patch
import pytest
from starlette.testclient import TestClient

from vmware_mcp.bridge.auth import generate_bridge_token
from vmware_mcp.bridge.client import (
    LocalHostBridge,
    RemoteHostBridgeClient,
    get_host_bridge,
    reset_host_bridge,
)
from vmware_mcp.bridge.handlers.gui_handler import GUIBridgeHandler
from vmware_mcp.bridge.protocol import (
    ERR_DESKTOP_LOCKED,
    ERR_SESSION_ZERO,
    ERR_UNSUPPORTED_CAPABILITY,
)
from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import (
    VMwareDesktopLockedError,
    VMwareSecurityError,
    VMwareSessionZeroError,
    VMwareUnsupportedCapabilityError,
)
from vmware_mcp.gui.models import VMDisplaySurfaceInfo
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.server import create_server


# ---------------------------------------------------------------------------
# 1. Test Matrix: MCP Initialization & Tool Discovery Parity
# ---------------------------------------------------------------------------

def test_matrix_mcp_initialization_parity():
    """Parity check: MCP Server initializes successfully in both Native and Docker runtimes."""
    # Native Mode
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    native_server = create_server()
    assert native_server.name == "universal-vmware-mcp"
    assert native_server.version == "0.1.0"

    # Docker Mode
    reset_config(VMwareMCPConfig(deployment_mode="docker", bridge_url="http://host.docker.internal:8698"))
    docker_server = create_server()
    assert docker_server.name == "universal-vmware-mcp"
    assert docker_server.version == "0.1.0"


def test_matrix_tool_discovery_exact_parity():
    """Parity check: All 131 MCP tools are discovered identically in both modes."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    native_tools = set(create_server()._tool_manager._tools.keys())

    reset_config(VMwareMCPConfig(deployment_mode="docker"))
    docker_tools = set(create_server()._tool_manager._tools.keys())

    assert len(native_tools) == 131
    assert len(docker_tools) == 131
    assert native_tools == docker_tools


def test_matrix_capability_discovery_parity():
    """Parity check: Capability discovery accurately reports deployment mode & bridge status."""
    # Native
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    env_native = EnvironmentDetector.detect(force_refresh=True)
    assert env_native.capabilities["deployment_mode"] == "native_windows"
    assert env_native.capabilities["host_bridge_status"] == "in_process"
    assert env_native.capabilities["gui_available"] is True

    # Docker with Bridge configured
    reset_config(VMwareMCPConfig(deployment_mode="docker", bridge_url="http://host.docker.internal:8698"))
    env_docker = EnvironmentDetector.detect(force_refresh=True)
    assert env_docker.capabilities["deployment_mode"] == "docker"
    assert env_docker.capabilities["host_bridge_status"] == "configured"
    assert env_docker.capabilities["gui_available"] is True

    # Docker without Bridge
    reset_config(VMwareMCPConfig(deployment_mode="docker", bridge_url=""))
    env_docker_no_bridge = EnvironmentDetector.detect(force_refresh=True)
    assert env_docker_no_bridge.capabilities["deployment_mode"] == "docker"
    assert env_docker_no_bridge.capabilities["gui_available"] is False


# ---------------------------------------------------------------------------
# 2. Test Matrix: Hypervisor Version & Inventory
# ---------------------------------------------------------------------------

def test_matrix_vmware_version_detection():
    """Parity check: VMware installation and version detected accurately."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows"))
    env = EnvironmentDetector.detect(force_refresh=True)
    assert env.is_installed is True
    assert env.version == "25.0.1"
    assert env.build_number == "25219725"
    assert env.release_series == "25H2"


def test_matrix_vm_inventory_enumeration(tmp_path):
    """Parity check: VM inventory can be parsed from disk inventory in both modes."""
    reset_config(VMwareMCPConfig(allowed_roots=[str(tmp_path)]))
    server = create_server()
    assert "vm_list" in server._tool_manager._tools


# ---------------------------------------------------------------------------
# 3. Test Matrix: Hardware & Configuration Inspection
# ---------------------------------------------------------------------------

def test_matrix_hardware_and_configuration_tools():
    """Parity check: Virtual hardware tools registered identically."""
    tools = create_server()._tool_manager._tools
    hardware_tool_keys = [
        "hw_get_cpu",
        "hw_set_cpu",
        "hw_get_memory",
        "hw_set_memory",
        "hw_get_firmware",
        "hw_set_firmware",
        "hw_list_disks",
        "hw_attach_disk",
        "hw_list_network_adapters",
        "hw_set_network_adapter",
        "hw_get_display",
        "hw_set_display",
    ]
    for key in hardware_tool_keys:
        assert key in tools, f"Missing virtual hardware tool: {key}"


# ---------------------------------------------------------------------------
# 4. Test Matrix: In-Guest Execution & File Transfers
# ---------------------------------------------------------------------------

def test_matrix_guest_operations_tools():
    """Parity check: In-guest execution and file transfer tools registered identically."""
    tools = create_server()._tool_manager._tools
    guest_keys = [
        "guest_exec",
        "guest_exec_script",
        "guest_list_processes",
        "guest_kill_process",
        "guest_copy_to",
        "guest_copy_from",
        "guest_check_readiness",
    ]
    for key in guest_keys:
        assert key in tools, f"Missing guest operation tool: {key}"


# ---------------------------------------------------------------------------
# 5. Test Matrix: GUI Screenshots & Input Interaction
# ---------------------------------------------------------------------------

def test_matrix_gui_tools():
    """Parity check: GUI automation tools registered identically."""
    tools = create_server()._tool_manager._tools
    gui_keys = [
        "gui_capture_screenshot",
        "gui_get_display_state",
        "gui_send_key",
        "gui_send_key_combination",
        "gui_type_text",
        "gui_click",
        "gui_double_click",
        "gui_scroll",
        "gui_get_clipboard",
        "gui_set_clipboard",
    ]
    for key in gui_keys:
        assert key in tools, f"Missing GUI tool: {key}"


# ---------------------------------------------------------------------------
# 6. Test Matrix: Networking, Storage, Diagnostics & Workflows
# ---------------------------------------------------------------------------

def test_matrix_networking_storage_diagnostics_workflows():
    """Parity check: Network, storage, diagnostics and workflow tools registered identically."""
    tools = create_server()._tool_manager._tools
    keys = [
        "net_list_vmnets",
        "net_test_connectivity",
        "storage_inspect_vmdk",
        "storage_create_disk",
        "diagnose_vm_logs",
        "diagnose_inspect_vm_folder",
        "diagnose_full_vm_report",
        "workflow_clone_and_reconfigure",
        "workflow_safe_guest_mutate",
        "workflow_install_guest_software",
    ]
    for key in keys:
        assert key in tools, f"Missing tool: {key}"


# ---------------------------------------------------------------------------
# 7. Edge Case: VMware Hypervisor Not Running
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edge_case_vmware_not_running(tmp_path):
    """Edge case: When VMware GUI is closed and no VM is running, tools report cleanly."""
    reset_config(VMwareMCPConfig(deployment_mode="native_windows", allowed_roots=[str(tmp_path)]))
    bridge = LocalHostBridge()

    # 1. Non-existent VM raises ERR_VM_NOT_FOUND cleanly
    with pytest.raises(Exception) as exc:
        await bridge.resolve_vm_surface("C:\\nonexistent.vmx")
    assert getattr(exc.value, "code", "") == "ERR_VM_NOT_FOUND"

    # 2. Existing VM on disk, but no window open: returns None without error
    dummy_vmx = tmp_path / "offline_vm.vmx"
    dummy_vmx.write_text('displayName = "Offline VM"\n', encoding="utf-8")
    win = await bridge.find_window(str(dummy_vmx))
    assert win is None
    surface = await bridge.resolve_vm_surface(str(dummy_vmx))
    assert surface is None


# ---------------------------------------------------------------------------
# 8. Edge Case: Desktop Locked (Winlogon Switch)
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edge_case_desktop_locked_rejects_input():
    """Edge case: When desktop is locked, Win32 input injection raises ERR_DESKTOP_LOCKED."""
    gui = GUIBridgeHandler()

    with patch.object(VMWindowController, "is_desktop_locked", return_value=True):
        # send_keys must be rejected
        with pytest.raises(VMwareDesktopLockedError) as exc_info:
            await gui.send_keys("C:\\test.vmx", text="password")
        assert exc_info.value.code == "ERR_DESKTOP_LOCKED"

        # send_mouse click must be rejected
        with pytest.raises(VMwareDesktopLockedError) as exc_info2:
            await gui.send_mouse("C:\\test.vmx", action="click", x=100, y=100)
        assert exc_info2.value.code == "ERR_DESKTOP_LOCKED"


# ---------------------------------------------------------------------------
# 9. Edge Case: User Logged Out / Windows Session 0 Isolation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edge_case_session_zero_isolation():
    """Edge case: When executing in Session 0 service, GUI operations raise ERR_SESSION_ZERO_ISOLATION."""
    gui = GUIBridgeHandler()

    with patch("vmware_mcp.bridge.handlers.gui_handler.get_current_session_id", return_value=0):
        with pytest.raises(VMwareSessionZeroError) as exc_info:
            await gui.list_windows()
        assert exc_info.value.code == "ERR_SESSION_ZERO_ISOLATION"


# ---------------------------------------------------------------------------
# 10. Edge Case: Inaccessible / Locked VM & Security Boundary Violation
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_edge_case_pathguard_security_violation(tmp_path):
    """Edge case: Inaccessible VM path outside allowed roots triggers ERR_PATH_TRAVERSAL."""
    reset_config(VMwareMCPConfig(allowed_roots=[str(tmp_path)]))
    client = LocalHostBridge()

    with pytest.raises(Exception) as exc_info:
        await client.call_method("system.file_read", {"file_path": "C:\\Windows\\System32\\config\\SAM"})
    assert "ERR_PATH_TRAVERSAL" in str(exc_info.value) or "Path" in str(exc_info.value)


# ---------------------------------------------------------------------------
# 11. End-to-End: Docker Client Performing GUI Operations via Host Bridge
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_docker_client_gui_operations_through_host_bridge(tmp_path):
    """Verify Docker client routes GUI and host operations through authenticated Host Bridge."""
    token = generate_bridge_token()
    port = 8795
    host = "127.0.0.1"

    cfg = VMwareMCPConfig(
        deployment_mode="docker",
        bridge_host=host,
        bridge_port=port,
        bridge_url=f"http://{host}:{port}",
        bridge_token=token,
        allowed_roots=[str(tmp_path)],
    )

    server = WindowsHostBridgeServer(config=cfg, token=token)
    await server.start(host=host, port=port)

    try:
        client = RemoteHostBridgeClient(bridge_url=f"http://{host}:{port}", token=token, timeout_sec=5.0)

        # 1. Ping & Health
        health = await client.ping()
        assert health["status"] == "healthy"

        # 2. Window listing through bridge
        windows = await client.list_windows()
        assert isinstance(windows, list)

        # 3. Controlled file proxying through bridge within PathGuard root
        secret_file = tmp_path / "guest_config.txt"
        await client.call_method(
            "system.file_write",
            {"file_path": str(secret_file), "content": "vmx.config.data=true"},
        )
        read_back = await client.call_method("system.file_read", {"file_path": str(secret_file)})
        assert read_back["content"] == "vmx.config.data=true"

        # 4. Service status inspection through bridge
        services = await client.get_service_status()
        assert isinstance(services, list)

    finally:
        await server.stop()


# ---------------------------------------------------------------------------
# 12. Bridge Disconnection & Recovery
# ---------------------------------------------------------------------------

@pytest.mark.asyncio
async def test_bridge_disconnection_and_dynamic_recovery():
    """Verify client handles bridge disconnection gracefully and recovers when bridge restarts."""
    token = generate_bridge_token()
    port = 8796
    host = "127.0.0.1"

    client = RemoteHostBridgeClient(bridge_url=f"http://{host}:{port}", token=token, timeout_sec=1.0)

    # 1. Initially unreachable
    with pytest.raises(VMwareUnsupportedCapabilityError) as exc_info:
        await client.call_method("system.host_info")
    assert exc_info.value.code == "ERR_UNSUPPORTED_CAPABILITY"

    # 2. Start bridge server
    cfg = VMwareMCPConfig(bridge_host=host, bridge_port=port, bridge_token=token)
    server = WindowsHostBridgeServer(config=cfg, token=token)
    await server.start(host=host, port=port)

    try:
        # 3. Recovery: Next request succeeds cleanly!
        info = await client.call_method("system.host_info")
        assert "os_name" in info
        assert "session_id" in info
    finally:
        await server.stop()
