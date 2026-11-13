"""
Unit Tests for Central MCP Server Lifecycle & Registration (vmware_mcp.server).
"""

import pytest

from vmware_mcp.server import create_server


@pytest.mark.asyncio
async def test_server_creation_and_metadata():
    """Verify server initialization and metadata."""
    server = create_server()
    assert server.name == "universal-vmware-mcp"
    assert "VMware Workstation Pro 25H2" in server.instructions


@pytest.mark.asyncio
async def test_server_list_tools():
    """Verify that all foundational tools are registered with schemas."""
    server = create_server()
    tools = await server.list_tools()

    tool_names = {t.name for t in tools}
    expected_tools = {
        "vmware_detect_installation",
        "vmware_get_version",
        "vmware_list_services",
        "vmware_get_capabilities",
        "vmware_health",
        "vmware_get_host_information",
        "vmware_get_diagnostics",
    }

    assert expected_tools.issubset(tool_names)

    # Validate input schema structure for each tool
    for t in tools:
        assert hasattr(t, "input_schema")
        assert t.input_schema.get("type") == "object"
