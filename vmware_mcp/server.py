"""
Central MCP Server Factory and Tool Registrar.
"""

from typing import Optional
from mcp.server.mcpserver import MCPServer

from vmware_mcp.config import VMwareMCPConfig, get_config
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
