"""
Central MCP Server Factory and Tool Registrar.
"""

import time
from typing import Optional
from mcp.server.mcpserver import MCPServer
from starlette.requests import Request
from starlette.responses import JSONResponse, Response

from vmware_mcp.bridge.client import get_host_bridge
from vmware_mcp.config import VMwareMCPConfig, get_config
from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.logging import logger, setup_logger
from vmware_mcp.tools.discovery_tools import register_discovery_tools
from vmware_mcp.tools.guest_tools import register_guest_tools
from vmware_mcp.tools.gui_tools import register_gui_tools
from vmware_mcp.tools.hw_compute_tools import register_compute_tools
from vmware_mcp.tools.hw_device_tools import register_device_tools
from vmware_mcp.tools.hw_network_tools import register_network_tools
from vmware_mcp.tools.hw_storage_tools import register_storage_tools
from vmware_mcp.tools.phase6_tools import register_phase6_tools
from vmware_mcp.tools.phase7_tools import register_phase7_tools
from vmware_mcp.tools.vm_lifecycle_tools import register_lifecycle_tools
from vmware_mcp.tools.vm_management_tools import register_management_tools
from vmware_mcp.tools.vm_snapshot_tools import register_snapshot_tools


def create_server(config: Optional[VMwareMCPConfig] = None) -> MCPServer:
    """
    Construct and configure the central MCP Server instance.
    Registers all modular toolsets without vendor-specific agent dependencies.
    """
    cfg = config or get_config()
    setup_logger(level=cfg.log_level, log_file=cfg.log_file)

    logger.info(f"Initializing {cfg.server_name} v{cfg.server_version}...")

    server = MCPServer(
        name=cfg.server_name,
        version=cfg.server_version,
        instructions=(
            "Universal VMware Workstation MCP Server providing automated hypervisor lifecycle, "
            "configuration management, storage, networking, in-guest execution, screen capture, "
            "and health diagnostics for VMware Workstation Pro 25H2 on Windows."
        ),
    )

    _server_start_time = time.time()

    @server.custom_route("/health", methods=["GET", "HEAD"])
    async def health_check_route(request: Request) -> Response:
        """Structured health check endpoint for container runtimes, Kubernetes probes, and load balancers."""
        uptime = round(time.time() - _server_start_time, 2)
        is_healthy = True
        bridge_info: dict = {
            "deployment_mode": cfg.deployment_mode,
            "configured_url": cfg.bridge_url,
        }

        if cfg.deployment_mode.lower() == "docker":
            try:
                bridge = get_host_bridge(cfg)
                t0 = time.time()
                ping_res = await bridge.ping()
                latency_ms = round((time.time() - t0) * 1000, 2)
                bridge_info["reachable"] = True
                bridge_info["latency_ms"] = latency_ms
                bridge_info["status"] = ping_res.get("status", "ok")
            except Exception as e:
                bridge_info["reachable"] = False
                bridge_info["error"] = str(e)
                is_healthy = False
        else:
            bridge_info["reachable"] = True
            bridge_info["type"] = "in_process_local"

        env = EnvironmentDetector.detect()
        hypervisor_info = {
            "installed": env.is_installed,
            "version": env.version,
            "build_number": env.build_number,
            "release_series": env.release_series,
        }

        payload = {
            "status": "healthy" if is_healthy else "degraded",
            "server": cfg.server_name,
            "version": cfg.server_version,
            "deployment_mode": cfg.deployment_mode,
            "uptime_seconds": uptime,
            "bridge": bridge_info,
            "hypervisor": hypervisor_info,
        }
        status_code = 200 if is_healthy else 503
        return JSONResponse(payload, status_code=status_code)

    @server.custom_route("/ping", methods=["GET"])
    async def ping_route(request: Request) -> Response:
        """Lightweight responsiveness probe."""
        return JSONResponse({"status": "ok", "pong": True, "server": cfg.server_name})

    # 1. Register Foundational Discovery & Diagnostics (Phase 1)
    register_discovery_tools(server)

    # 2. Register VM Management & Provisioning (Phase 2)
    register_management_tools(server)

    # 3. Register VM Lifecycle & Power Controls (Phase 2)
    register_lifecycle_tools(server)

    # 4. Register VM Snapshot Management (Phase 2)
    register_snapshot_tools(server)

    # 5. Register Hardware: Compute, Memory & Firmware (Phase 3)
    register_compute_tools(server)

    # 6. Register Hardware: Storage, Disks & Media (Phase 3)
    register_storage_tools(server)

    # 7. Register Hardware: Virtual Network Adapters (Phase 3)
    register_network_tools(server)

    # 8. Register Hardware: Display, Audio, USB, Ports, HGFS & Direct VMX (Phase 3)
    register_device_tools(server)

    # 9. Register Guest OS Operations & In-Guest Automation (Phase 4)
    register_guest_tools(server)

    # 10. Register GUI, Display & Input Automation (Phase 5)
    register_gui_tools(server)

    # 11. Register Networking, Storage & Automated Installation (Phase 6)
    register_phase6_tools(server)

    # 12. Register Autonomous Workflows & Diagnostics (Phase 7)
    register_phase7_tools(server)

    logger.info("Registered all VMware hypervisor, virtual hardware, in-guest, GUI, networking, storage, automated installation, workflows, and diagnostic tools.")
    return server
