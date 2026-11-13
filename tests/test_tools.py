"""
Unit Tests for Foundational Discovery & Health Tools (vmware_mcp.tools).
"""

import json
import pytest

from vmware_mcp.server import create_server


@pytest.mark.asyncio
async def test_tool_detect_installation():
    """Verify vmware_detect_installation tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_detect_installation", {"force_refresh": True})
    assert res.is_error is False
    assert len(res.content) > 0

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["is_installed"] is True
    assert "25." in data["version"]
    assert "vmrun.exe" in data["available_binaries"]


@pytest.mark.asyncio
async def test_tool_get_version():
    """Verify vmware_get_version tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_get_version", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["version"] == "25.0.1"
    assert data["build_number"] == "25219725"
    assert data["release_series"] == "25H2"
    assert data["is_supported_version"] is True


@pytest.mark.asyncio
async def test_tool_list_services():
    """Verify vmware_list_services tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_list_services", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["total_services"] >= 4
    assert data["running_services"] > 0
    assert len(data["services"]) >= 4


@pytest.mark.asyncio
async def test_tool_get_capabilities():
    """Verify vmware_get_capabilities tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_get_capabilities", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["capabilities"]["dict_tool_available"] is True
    assert data["capabilities"]["vmrun_available"] is True
    assert data["capabilities"]["vmcli_available"] is True
    assert len(data["summary"]) > 0


@pytest.mark.asyncio
async def test_tool_health_check():
    """Verify vmware_health diagnostic check."""
    server = create_server()
    res = await server.call_tool("vmware_health", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["overall_status"] in ("HEALTHY", "DEGRADED")
    assert data["installation_valid"] is True
    assert data["is_operational"] is True


@pytest.mark.asyncio
async def test_tool_host_information():
    """Verify vmware_get_host_information tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_get_host_information", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert data["os_platform"] == "Windows"
    assert "vmware_install_path" in data
    assert isinstance(data["running_vms"], list)


@pytest.mark.asyncio
async def test_tool_diagnostics():
    """Verify vmware_get_diagnostics tool execution."""
    server = create_server()
    res = await server.call_tool("vmware_get_diagnostics", {})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert "audit_log_path" in data
    assert "available_binaries" in data
    assert "services_state" in data
