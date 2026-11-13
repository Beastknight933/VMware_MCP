"""
Virtual Network Adapter (vNIC) Management for VMware Workstation.
"""

from pathlib import Path
import re
from typing import List, Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.hw.models import NetworkAdapterConfig, NetworkType
from vmware_mcp.vmx.config_engine import ChangePreviewResult, VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class NetworkAdapterManager:
    """Manages virtual network adapters (vNICs), virtual networks (VMnet), MAC addressing, and drivers."""

    VALID_VIRTUAL_DEVS = {"e1000", "e1000e", "vmxnet3"}
    VALID_CONN_TYPES = {"nat", "bridged", "hostonly", "custom"}

    @classmethod
    def list_adapters(cls, vmx_path: Path) -> List[NetworkAdapterConfig]:
        """Inspect and return all configured virtual network adapters in the VM."""
        entries = VMXParser.parse_file(vmx_path)
        adapters: List[NetworkAdapterConfig] = []

        # VMware supports ethernet0 through ethernet9
        for i in range(10):
            pfx = f"ethernet{i}"
            is_present = entries.get(f"{pfx}.present", "FALSE").upper() == "TRUE"
            conn_type = entries.get(f"{pfx}.connectiontype", "nat").lower()

            if is_present or f"{pfx}.connectiontype" in entries or f"{pfx}.virtualdev" in entries:
                vdev = entries.get(f"{pfx}.virtualdev", "e1000e")
                vnet = entries.get(f"{pfx}.vnet")
                addr_type = entries.get(f"{pfx}.addresstype", "generated").lower()

                mac_address = (
                    entries.get(f"{pfx}.address")
                    or entries.get(f"{pfx}.generatedaddress")
                    or entries.get(f"{pfx}.vpxaddress")
                )

                start_conn = entries.get(f"{pfx}.startconnected", "TRUE").upper() == "TRUE"
                wake_on_lan = entries.get(f"{pfx}.wakeonpckreceive", "FALSE").upper() == "TRUE"

                adapters.append(
                    NetworkAdapterConfig(
                        index=i,
                        connection_type=NetworkType(conn_type if conn_type in cls.VALID_CONN_TYPES else "nat"),
                        vnet=vnet,
                        virtual_dev=vdev,
                        mac_address_type=addr_type,
                        mac_address=mac_address,
                        present=is_present,
                        start_connected=start_conn,
                        wake_on_pck_recv=wake_on_lan,
                    )
                )

        return adapters

    @classmethod
    async def set_adapter(
        cls,
        vmx_path: Path,
        index: int,
        connection_type: Optional[str] = None,
        vnet: Optional[str] = None,
        virtual_dev: Optional[str] = None,
        mac_address_type: Optional[str] = None,
        mac_address: Optional[str] = None,
        start_connected: Optional[bool] = None,
        present: bool = True,
        wake_on_pck_recv: Optional[bool] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure or add a virtual network adapter.

        Args:
            vmx_path: Target .vmx file.
            index: Network adapter index (0-9 for ethernet0 - ethernet9).
            connection_type: Mode ('nat', 'bridged', 'hostonly', 'custom').
            vnet: Virtual network switch name (e.g. 'vmnet1', 'vmnet8') when custom or hostonly.
            virtual_dev: Virtual NIC driver ('e1000', 'e1000e', 'vmxnet3').
            mac_address_type: 'generated' or 'static'.
            mac_address: Custom MAC address if static (format: 00:50:56:xx:xx:xx).
            start_connected: Whether adapter connects at VM power on.
            present: Whether network adapter is present.
            wake_on_pck_recv: Enable Wake on LAN / packet receive.
            dry_run: Preview changes without modifying configuration.
            force: Bypass validation.
        """
        if index < 0 or index > 9:
            raise VMwareMCPError(
                message=f"Invalid network adapter index {index}. Supported range is 0-9.",
                code="ERR_INVALID_ADAPTER_INDEX",
                category="CONFIGURATION",
            )

        pfx = f"ethernet{index}"
        changes: dict[str, Optional[str]] = {
            f"{pfx}.present": "TRUE" if present else "FALSE",
        }

        if connection_type is not None:
            c_type = connection_type.lower().strip()
            if c_type not in cls.VALID_CONN_TYPES:
                raise VMwareMCPError(
                    message=f"Invalid connection type '{connection_type}'. Must be one of: {cls.VALID_CONN_TYPES}",
                    code="ERR_INVALID_CONNECTION_TYPE",
                    category="CONFIGURATION",
                )
            changes[f"{pfx}.connectiontype"] = c_type

        if vnet is not None:
            changes[f"{pfx}.vnet"] = vnet

        if virtual_dev is not None:
            v_dev = virtual_dev.lower().strip()
            if v_dev not in cls.VALID_VIRTUAL_DEVS:
                raise VMwareMCPError(
                    message=f"Invalid virtual device '{virtual_dev}'. Supported: {cls.VALID_VIRTUAL_DEVS}",
                    code="ERR_INVALID_VIRTUAL_DEV",
                    category="CONFIGURATION",
                )
            changes[f"{pfx}.virtualdev"] = v_dev

        if mac_address_type is not None:
            m_type = mac_address_type.lower().strip()
            if m_type == "static":
                if not mac_address:
                    raise VMwareMCPError(
                        message="mac_address is required when mac_address_type='static'.",
                        code="ERR_MISSING_STATIC_MAC",
                        category="CONFIGURATION",
                    )
                # Verify MAC format
                if not re.match(r"^([0-9A-Fa-f]{2}[:-]){5}([0-9A-Fa-f]{2})$", mac_address):
                    raise VMwareMCPError(
                        message=f"Invalid MAC address format: '{mac_address}'. Expected XX:XX:XX:XX:XX:XX.",
                        code="ERR_INVALID_MAC_FORMAT",
                        category="CONFIGURATION",
                    )
                changes[f"{pfx}.addresstype"] = "static"
                changes[f"{pfx}.address"] = mac_address.replace("-", ":").upper()
                changes[f"{pfx}.generatedaddress"] = None
            elif m_type == "generated":
                changes[f"{pfx}.addresstype"] = "generated"
                changes[f"{pfx}.address"] = None

        if start_connected is not None:
            changes[f"{pfx}.startconnected"] = "TRUE" if start_connected else "FALSE"

        if wake_on_pck_recv is not None:
            changes[f"{pfx}.wakeonpckreceive"] = "TRUE" if wake_on_pck_recv else "FALSE"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def remove_adapter(
        cls,
        vmx_path: Path,
        index: int,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Disable and remove a virtual network adapter.

        Args:
            vmx_path: Target .vmx file.
            index: Network adapter index (0-9).
            dry_run: Preview changes without modifying configuration.
            force: Bypass validation.
        """
        pfx = f"ethernet{index}"
        changes: dict[str, Optional[str]] = {
            f"{pfx}.present": "FALSE",
            f"{pfx}.startconnected": "FALSE",
            f"{pfx}.connectiontype": None,
            f"{pfx}.virtualdev": None,
            f"{pfx}.vnet": None,
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )
