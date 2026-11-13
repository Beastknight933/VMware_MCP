"""
Central MCP Server Factory and Tool Registrar.
"""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.logging import logger, setup_logger
from vmware_mcp.tools.discovery_tools import register_discovery_tools


def create_server(config: Optional[VMwareMCPConfig] = None) -> MCPServer:
    """
    Construct and configure the central MCP Server instance.
    Registers all modular toolsets without vendor-specific agent dependencies.
    """
    cfg = config or get_config()
    setup_logger(level=cfg.log_level)

    logger.info(f"Initializing {cfg.server_name} v{cfg.server_version}...")

    server = MCPServer(
        name=cfg.server_name,
        instructions=(
            "Universal VMware Workstation MCP Server providing automated hypervisor lifecycle, "
            "configuration management, storage, networking, in-guest execution, screen capture, "
            "and health diagnostics for VMware Workstation Pro 25H2 on Windows."
        ),
    )

    # Register modular tools
    register_discovery_tools(server)

    logger.info("Registered foundational discovery, health, and diagnostic tools.")
    return server
