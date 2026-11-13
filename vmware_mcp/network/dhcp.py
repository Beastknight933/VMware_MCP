"""
DHCP Configuration and Lease Parser for VMware Virtual Networks (VMnetDHCP).
"""

from datetime import datetime, timezone
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.logging import logger
from vmware_mcp.network.models import DHCPLeaseInfo


DEFAULT_VMNETDHCP_CONF = Path(r"C:\ProgramData\VMware\vmnetdhcp.conf")
DEFAULT_VMNETDHCP_LEASES = Path(r"C:\ProgramData\VMware\vmnetdhcp.leases")


class DHCPManager:
    """Inspects and parses VMware DHCP server configurations and active leases."""

    @classmethod
    def get_default_lease_file(cls) -> Path:
        """Resolve DHCP leases file across Windows and Linux."""
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_path = get_hypervisor_adapter().get_dhcp_leases_path()
        if hyp_path.is_file():
            return hyp_path
        if DEFAULT_VMNETDHCP_LEASES.is_file():
            return DEFAULT_VMNETDHCP_LEASES
        return hyp_path

    @classmethod
    def get_default_conf_file(cls) -> Path:
        """Resolve DHCP config file across Windows and Linux."""
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_path = get_hypervisor_adapter().get_dhcp_conf_path()
        if hyp_path.is_file():
            return hyp_path
        if DEFAULT_VMNETDHCP_CONF.is_file():
            return DEFAULT_VMNETDHCP_CONF
        return hyp_path

    @classmethod
    def parse_leases(cls, lease_file: Optional[Path] = None) -> List[DHCPLeaseInfo]:
        """
        Parse all leases from vmnetdhcp.leases.
        Resolves duplicate IP leases by keeping the most recent valid lease.
        """
        path = lease_file or cls.get_default_lease_file()
        if not path.is_file():
            logger.debug(f"DHCP lease file does not exist: {path}")
            return []

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Could not read DHCP lease file {path}: {e}")
            return []

        # Matches: lease <ip> { ... }
        lease_blocks = re.findall(r"lease\s+([0-9.]+)\s*\{([^}]+)\}", content)
        leases_by_ip: Dict[str, DHCPLeaseInfo] = {}

        now_utc = datetime.now(timezone.utc)

        for ip, body in lease_blocks:
            mac_match = re.search(r"hardware\s+ethernet\s+([0-9a-fA-F:]+);", body)
            if not mac_match:
                continue
            mac = mac_match.group(1).lower().strip()

            host_match = re.search(r'client-hostname\s+"([^"]+)";', body)
            hostname = host_match.group(1) if host_match else None

            starts_match = re.search(r"starts\s+\d+\s+([0-9/]+ [0-9:]+);", body)
            ends_match = re.search(r"ends\s+\d+\s+([0-9/]+ [0-9:]+);", body)

            starts_str = starts_match.group(1) if starts_match else None
            ends_str = ends_match.group(1) if ends_match else None

            is_active = True
            if ends_str:
                try:
                    ends_dt = datetime.strptime(ends_str, "%Y/%m/%d %H:%M:%S").replace(tzinfo=timezone.utc)
                    is_active = ends_dt > now_utc
                except Exception:
                    is_active = True

            leases_by_ip[ip] = DHCPLeaseInfo(
                ip_address=ip,
                mac_address=mac,
                client_hostname=hostname,
                starts=starts_str,
                ends=ends_str,
                is_active=is_active,
            )

        return list(leases_by_ip.values())

    @classmethod
    def get_active_leases(cls, lease_file: Optional[Path] = None) -> List[DHCPLeaseInfo]:
        """Return only currently active (unexpired) DHCP leases."""
        all_leases = cls.parse_leases(lease_file)
        return [l for l in all_leases if l.is_active]

    @classmethod
    def find_lease_by_mac(cls, mac: str, lease_file: Optional[Path] = None) -> Optional[DHCPLeaseInfo]:
        """Lookup DHCP lease by guest MAC address (supports hyphen or colon delimiters)."""
        norm_mac = mac.lower().replace("-", ":").strip()
        for lease in cls.parse_leases(lease_file):
            if lease.mac_address.lower() == norm_mac:
                return lease
        return None

    @classmethod
    def parse_dhcp_conf(cls, conf_file: Optional[Path] = None) -> Dict[str, Dict[str, Any]]:
        """
        Parse subnets and address ranges assigned to virtual networks in vmnetdhcp.conf.
        Returns a dict keyed by segment or subnet, e.g. {'1': {'subnet': '192.168.20.0', ...}}.
        """
        path = conf_file or cls.get_default_conf_file()
        if not path.is_file():
            return {}

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Could not read DHCP config file {path}: {e}")
            return {}

        results: Dict[str, Dict[str, Any]] = {}

        # Look for:
        # # Virtual ethernet segment <N>
        # subnet <ip> netmask <mask> {
        #   range <start> <end>;
        # }
        segments = re.findall(
            r"#\s*Virtual\s+ethernet\s+segment\s+(\d+).*?subnet\s+([0-9.]+)\s+netmask\s+([0-9.]+)\s*\{([^}]+)\}",
            content,
            re.DOTALL | re.IGNORECASE,
        )

        for seg_id, subnet, netmask, body in segments:
            vmnet_name = f"vmnet{seg_id}"
            range_match = re.search(r"range\s+([0-9.]+)\s+([0-9.]+);", body)
            r_start = range_match.group(1) if range_match else None
            r_end = range_match.group(2) if range_match else None

            dns_match = re.search(r"option\s+domain-name-servers\s+([0-9.]+);", body)
            dns = dns_match.group(1) if dns_match else None

            results[vmnet_name] = {
                "subnet": subnet,
                "netmask": netmask,
                "range_start": r_start,
                "range_end": r_end,
                "dns": dns,
            }

        return results
