"""
Host-to-Guest Network Reachability, Port Probing, and MAC/IP Resolution.
"""

import asyncio
from pathlib import Path
import re
import socket
import time
from typing import Dict, List, Optional, Tuple

from vmware_mcp.logging import logger
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.models import ConnectivityTestResult
from vmware_mcp.process import process_runner
from vmware_mcp.vmx.parser import VMXParser


class ConnectivityTester:
    """Tests ICMP reachability, TCP service ports, and resolves MAC to IP addresses."""

    @classmethod
    async def resolve_mac_to_ip(cls, mac: str) -> Optional[str]:
        """
        Resolve a virtual network adapter MAC to an active IP address.
        First checks VMware DHCP leases, then falls back to Windows ARP / neighbor table.
        """
        norm_mac = mac.lower().replace("-", ":").strip()

        # 1. Check VMware DHCP leases
        lease = DHCPManager.find_lease_by_mac(norm_mac)
        if lease:
            return lease.ip_address

        # 2. Check Windows ARP table via Get-NetNeighbor
        cmd = [
            "powershell",
            "-NoProfile",
            "-NonInteractive",
            "-Command",
            f"Get-NetNeighbor | Where-Object {{ $_.LinkLayerAddress -replace '-', ':' -eq '{norm_mac}' }} | "
            "Select-Object -ExpandProperty IPAddress -First 1",
        ]
        res = await process_runner.run(cmd, timeout=5.0)
        if res.exit_code == 0 and res.stdout.strip():
            found_ip = res.stdout.strip().splitlines()[0].strip()
            if found_ip:
                return found_ip

        return None

    @classmethod
    async def ping_ip(cls, ip: str, timeout_sec: float = 2.0) -> Tuple[bool, Optional[float]]:
        """
        Send ICMP echo request using Windows ping.exe.
        Returns: (is_reachable, latency_ms)
        """
        ms_timeout = int(timeout_sec * 1000)
        cmd = ["ping", "-n", "1", "-w", str(ms_timeout), ip]
        start = time.perf_counter()
        res = await process_runner.run(cmd, timeout=timeout_sec + 2.0)
        duration = (time.perf_counter() - start) * 1000

        if res.exit_code == 0:
            # Extract latency: time=Xms or time<1ms
            m = re.search(r"time[<=](\d+)ms", res.stdout, re.IGNORECASE)
            lat = float(m.group(1)) if m else duration
            return True, lat

        return False, None

    @classmethod
    async def test_tcp_port(cls, ip: str, port: int, timeout_sec: float = 2.0) -> bool:
        """Attempt TCP connection handshake to a specific target port."""
        try:
            conn = asyncio.open_connection(ip, port)
            reader, writer = await asyncio.wait_for(conn, timeout=timeout_sec)
            writer.close()
            await writer.wait_closed()
            return True
        except Exception:
            return False

    @classmethod
    async def test_connectivity(
        cls,
        target_ip: str,
        ports_to_probe: Optional[List[int]] = None,
        timeout_sec: float = 3.0,
    ) -> ConnectivityTestResult:
        """
        Comprehensive reachability test against an IP address.
        Tests ICMP ping and specified TCP ports (default: 22, 80, 443, 5985).
        """
        ports = ports_to_probe or [22, 80, 443, 5985]
        ping_ok, latency = await cls.ping_ip(target_ip, timeout_sec=min(timeout_sec, 2.0))

        port_results: Dict[int, bool] = {}
        for p in ports:
            port_results[p] = await cls.test_tcp_port(target_ip, p, timeout_sec=1.5)

        is_reachable = ping_ok or any(port_results.values())
        diags: List[str] = []

        if ping_ok:
            diags.append(f"ICMP ping responded (latency {latency:.1f}ms).")
        else:
            diags.append("ICMP ping failed (target may drop ICMP or be offline).")

        open_list = [str(p) for p, ok in port_results.items() if ok]
        if open_list:
            diags.append(f"Open TCP ports detected: {', '.join(open_list)}.")
        else:
            diags.append("No tested TCP ports responded.")

        return ConnectivityTestResult(
            target=target_ip,
            is_reachable=is_reachable,
            ping_success=ping_ok,
            latency_ms=latency,
            open_ports=port_results,
            diagnostics=diags,
        )

    @classmethod
    async def test_vm_connectivity(
        cls,
        vmx_path: Path,
        ports_to_probe: Optional[List[int]] = None,
    ) -> ConnectivityTestResult:
        """
        Resolve VM's network adapters, discover its active IP, and run reachability tests.
        """
        norm_vmx = vmx_path.resolve()
        entries = VMXParser.parse_file(norm_vmx)

        # Find MAC addresses from VMX
        macs: List[str] = []
        for i in range(4):
            gen_mac = entries.get(f"ethernet{i}.generatedAddress")
            static_mac = entries.get(f"ethernet{i}.address")
            if gen_mac:
                macs.append(gen_mac)
            elif static_mac:
                macs.append(static_mac)

        ip: Optional[str] = None
        for m in macs:
            ip = await cls.resolve_mac_to_ip(m)
            if ip:
                break

        if not ip:
            return ConnectivityTestResult(
                target=norm_vmx.name,
                is_reachable=False,
                ping_success=False,
                latency_ms=None,
                open_ports={},
                diagnostics=[f"Could not resolve an IP address for VM '{norm_vmx.stem}'. Checked MACs: {macs}."],
            )

        return await cls.test_connectivity(ip, ports_to_probe=ports_to_probe)
