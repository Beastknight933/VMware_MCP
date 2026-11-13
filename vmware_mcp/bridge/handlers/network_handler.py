"""
Network Subsystem Bridge Handler: VMnet adapter inspection, DHCP leases, NAT diagnostics.
"""

from pathlib import Path
import re
import shutil
import subprocess
from typing import Any, Dict, List, Optional

from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.discovery import VMnetDiscovery
from vmware_mcp.network.nat import NATManager
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger


class NetworkBridgeHandler:
    """Inspects host VMware networking, virtual adapters, DHCP leases, and NAT configuration."""

    async def list_vmnet_adapters(self) -> List[Dict[str, Any]]:
        """Discover and enumerate all VMware virtual network adapters (VMnet) on the host."""
        try:
            adapters = await VMnetDiscovery.discover_all_vmnets()
            return [a.model_dump() for a in adapters]
        except Exception as e:
            logger.error(f"Failed to discover VMnet adapters: {e}")
            raise VMwareMCPError(f"VMnet adapter discovery failed: {e}")

    async def read_dhcp_leases(self) -> List[Dict[str, Any]]:
        """Read and parse all active IP leases assigned by the VMware DHCP service."""
        try:
            leases = DHCPManager.parse_leases()
            return [l.model_dump() for l in leases]
        except Exception as e:
            logger.error(f"Failed to read DHCP leases: {e}")
            raise VMwareMCPError(f"DHCP lease reading failed: {e}")

    async def get_nat_config(self) -> Dict[str, Any]:
        """Parse host vmnetnat.conf port forwarding and NAT gateway settings."""
        try:
            config = NATManager.get_nat_configuration()
            return config.model_dump()
        except Exception as e:
            logger.warning(f"Failed to retrieve NAT configuration: {e}")
            return {"error": str(e), "port_forwarding": []}

    async def test_connectivity(self, target_ip: str, count: int = 2, timeout_sec: float = 2.0) -> Dict[str, Any]:
        """Perform ICMP ping from the Windows host to a guest or network IP."""
        # Sanitize target_ip
        if not re.match(r"^[a-zA-Z0-9.\-_:]+$", target_ip):
            raise VMwareMCPError(f"Invalid target IP or hostname '{target_ip}'.")

        ping_bin = shutil.which("ping.exe") or "ping.exe"
        try:
            res = subprocess.run(
                [ping_bin, "-n", str(count), "-w", str(int(timeout_sec * 1000)), target_ip],
                capture_output=True,
                text=True,
                timeout=timeout_sec * count + 2.0,
                check=False,
            )
            is_reachable = res.returncode == 0 and "TTL=" in res.stdout
            return {
                "target_ip": target_ip,
                "reachable": is_reachable,
                "exit_code": res.returncode,
                "output": res.stdout.strip(),
            }
        except subprocess.TimeoutExpired:
            return {"target_ip": target_ip, "reachable": False, "error": "Ping timed out"}
        except Exception as e:
            raise VMwareMCPError(f"Connectivity test failed: {e}")
