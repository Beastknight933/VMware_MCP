"""
MCP Tools for Virtual Network Adapters (vNICs) and Network Modes.
"""

from pathlib import Path
import time
from typing import Any, Dict, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.hw.network import NetworkAdapterManager
from vmware_mcp.vm.resolver import VMResolver


def register_network_tools(server: Any) -> None:
    """Register virtual network adapter management tools."""

    @server.tool(
        name="hw_list_network_adapters",
        description="Inspect and list all virtual network adapters (vNICs, ethernet0-9), network modes, and MAC addresses.",
    )
    async def hw_list_network_adapters(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """List network adapters."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = NetworkAdapterManager.list_adapters(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            serialized = [a.model_dump() for a in res]
            audit_logger.record_event("hw_list_network_adapters", {"identifier": identifier}, duration, True, serialized)
            return {"vmx_path": str(vmx_path), "adapters": serialized}
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_list_network_adapters", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_set_network_adapter",
        description="Configure or add a virtual network adapter (NAT, Bridged, Host-Only, Custom VMnet, vmxnet3/e1000e, static/generated MAC).",
    )
    async def hw_set_network_adapter(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        index: int = Field(default=0, description="Adapter index (0 for ethernet0, 1 for ethernet1, up to 9)"),
        connection_type: Optional[str] = Field(default=None, description="Mode: 'nat', 'bridged', 'hostonly', 'custom'"),
        vnet: Optional[str] = Field(default=None, description="Virtual network switch binding (e.g. 'vmnet1', 'vmnet8')"),
        virtual_dev: Optional[str] = Field(default=None, description="Adapter driver model ('e1000', 'e1000e', 'vmxnet3')"),
        mac_address_type: Optional[str] = Field(default=None, description="'generated' or 'static'"),
        mac_address: Optional[str] = Field(default=None, description="Static MAC address (e.g. '00:50:56:12:34:56')"),
        start_connected: Optional[bool] = Field(default=None, description="Connect adapter automatically on VM power on"),
        present: bool = Field(default=True, description="Whether network adapter is enabled"),
        wake_on_pck_recv: Optional[bool] = Field(default=None, description="Enable Wake-on-LAN / packet receive"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass non-critical validation rules"),
    ) -> Dict[str, Any]:
        """Configure network adapter."""
        start = time.perf_counter()
        params = {
            "identifier": identifier,
            "index": index,
            "connection_type": connection_type,
            "vnet": vnet,
            "virtual_dev": virtual_dev,
            "mac_address_type": mac_address_type,
            "dry_run": dry_run,
        }
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await NetworkAdapterManager.set_adapter(
                vmx_path=vmx_path,
                index=index,
                connection_type=connection_type,
                vnet=vnet,
                virtual_dev=virtual_dev,
                mac_address_type=mac_address_type,
                mac_address=mac_address,
                start_connected=start_connected,
                present=present,
                wake_on_pck_recv=wake_on_pck_recv,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_network_adapter", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_set_network_adapter", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="hw_remove_network_adapter",
        description="Disable and remove a virtual network adapter from the virtual machine.",
    )
    async def hw_remove_network_adapter(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        index: int = Field(description="Adapter index to remove (0-9)"),
        dry_run: bool = Field(default=False, description="Preview configuration changes without modifying disk"),
        force: bool = Field(default=False, description="Bypass validation rules"),
    ) -> Dict[str, Any]:
        """Remove network adapter."""
        start = time.perf_counter()
        params = {"identifier": identifier, "index": index, "dry_run": dry_run}
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            preview = await NetworkAdapterManager.remove_adapter(
                vmx_path=vmx_path,
                index=index,
                dry_run=dry_run,
                force=force,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_remove_network_adapter", params, duration, True, preview.to_dict())
            return preview.to_dict()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("hw_remove_network_adapter", params, duration, False, error={"message": str(e)})
            raise
