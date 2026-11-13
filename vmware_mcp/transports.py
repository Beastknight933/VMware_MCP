"""
Transport Layer for VMware MCP Server (stdio and Streamable HTTP).
"""

import asyncio
from typing import Optional
from mcp.server.mcpserver import MCPServer

from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.logging import logger


async def start_stdio_transport(server: MCPServer) -> None:
    """Launch the MCP server using standard I/O (stdio) transport."""
    logger.info("Starting VMware MCP server over stdio transport...")
    await server.run_stdio_async()


async def start_streamable_http_transport(
    server: MCPServer,
    host: Optional[str] = None,
    port: Optional[int] = None,
    path: str = "/mcp",
) -> None:
    """Launch the MCP server using Streamable HTTP transport."""
    config = get_config()
    bind_host = host or config.http_host
    bind_port = port or config.http_port

    logger.info(f"Starting VMware MCP server over Streamable HTTP transport at http://{bind_host}:{bind_port}{path}...")
    await server.run_streamable_http_async(
        host=bind_host,
        port=bind_port,
        streamable_http_path=path,
    )


def run_transport(server: MCPServer, config: Optional[VMwareMCPConfig] = None) -> None:
    """Synchronous entrypoint to run the configured transport mode."""
    cfg = config or get_config()

    if cfg.transport.lower() == "http":
        asyncio.run(start_streamable_http_transport(server, cfg.http_host, cfg.http_port))
    else:
        asyncio.run(start_stdio_transport(server))
