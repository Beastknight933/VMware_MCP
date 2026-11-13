"""
VMware NAT Configuration Engine and Port Forwarding Manager (vmnetnat.conf).
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.network.models import PortForwardRule


DEFAULT_VMNETNAT_CONF = Path(r"C:\ProgramData\VMware\vmnetnat.conf")


class NATManager:
    """Parses and manages VMware NAT network settings and inbound port forwarding."""

    @classmethod
    def get_default_conf_file(cls) -> Path:
        """Resolve NAT config file across Windows and Linux."""
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_path = get_hypervisor_adapter().get_nat_conf_path()
        if hyp_path.is_file():
            return hyp_path
        if DEFAULT_VMNETNAT_CONF.is_file():
            return DEFAULT_VMNETNAT_CONF
        return hyp_path

    @classmethod
    def parse_nat_conf(cls, conf_file: Optional[Path] = None) -> Dict[str, Any]:
        """Parse [host] section and global parameters from vmnetnat.conf."""
        path = conf_file or cls.get_default_conf_file()
        if not path.is_file():
            return {}

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Could not read NAT config {path}: {e}")
            return {}

        res: Dict[str, Any] = {
            "gateway_ip": None,
            "device": "vmnet8",
            "host_mac": None,
            "active_ftp": False,
        }

        host_section = re.search(r"\[host\](.*?)(?=\n\[|\Z)", content, re.DOTALL | re.IGNORECASE)
        if host_section:
            body = host_section.group(1)
            ip_m = re.search(r"^\s*ip\s*=\s*([^\s#]+)", body, re.MULTILINE)
            if ip_m:
                res["gateway_ip"] = ip_m.group(1)

            dev_m = re.search(r"^\s*device\s*=\s*([^\s#]+)", body, re.MULTILINE)
            if dev_m:
                res["device"] = dev_m.group(1)

            mac_m = re.search(r"^\s*hostMAC\s*=\s*([^\s#]+)", body, re.MULTILINE)
            if mac_m:
                res["host_mac"] = mac_m.group(1)

            ftp_m = re.search(r"^\s*activeFTP\s*=\s*([^\s#]+)", body, re.MULTILINE)
            if ftp_m:
                res["active_ftp"] = ftp_m.group(1) == "1"

        return res

    @classmethod
    def list_port_forward_rules(cls, conf_file: Optional[Path] = None) -> List[PortForwardRule]:
        """Extract all active port forwarding rules from [incomingtcp] and [incomingudp]."""
        path = conf_file or cls.get_default_conf_file()
        if not path.is_file():
            return []

        try:
            content = path.read_text(encoding="utf-8", errors="replace")
        except Exception as e:
            logger.warning(f"Could not read NAT config {path}: {e}")
            return []

        rules: List[PortForwardRule] = []

        for proto in ("tcp", "udp"):
            sec_name = f"incoming{proto}"
            sec_pattern = rf"\[{sec_name}\](.*?)(?=\n\[|\Z)"
            sec_match = re.search(sec_pattern, content, re.DOTALL | re.IGNORECASE)
            if not sec_match:
                continue

            lines = sec_match.group(1).splitlines()
            last_comment: Optional[str] = None

            for line in lines:
                s = line.strip()
                if not s:
                    continue
                if s.startswith("#"):
                    # Keep non-empty comments as possible description
                    c_text = s.lstrip("#").strip()
                    if c_text and not c_text.startswith("Use these") and not c_text.startswith("FTP"):
                        last_comment = c_text
                    continue

                # Match: <port> = <guest_ip>:<guest_port>
                m = re.match(r"^(\d+)\s*=\s*([0-9.]+):(\d+)(.*)$", s)
                if m:
                    h_port = int(m.group(1))
                    g_ip = m.group(2)
                    g_port = int(m.group(3))
                    inline_desc = m.group(4).strip().lstrip("#").strip()
                    desc = inline_desc or last_comment
                    rules.append(
                        PortForwardRule(
                            protocol=proto,
                            host_port=h_port,
                            guest_ip=g_ip,
                            guest_port=g_port,
                            description=desc,
                        )
                    )
                    last_comment = None

        return rules

    @classmethod
    def add_port_forward_rule(
        cls,
        protocol: str,
        host_port: int,
        guest_ip: str,
        guest_port: int,
        description: Optional[str] = None,
        conf_file: Optional[Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Add a TCP or UDP port forwarding rule to vmnetnat.conf.
        Validates port ranges and prevents duplicates.
        """
        proto = protocol.lower().strip()
        if proto not in ("tcp", "udp"):
            raise VMwareMCPError(
                message=f"Invalid port forwarding protocol '{protocol}'. Must be 'tcp' or 'udp'.",
                code="ERR_INVALID_PROTOCOL",
                category="CONFIGURATION",
            )

        if not (1 <= host_port <= 65535) or not (1 <= guest_port <= 65535):
            raise VMwareMCPError(
                message=f"Port numbers out of valid range (1-65535): host={host_port}, guest={guest_port}.",
                code="ERR_INVALID_PORT",
                category="CONFIGURATION",
            )

        path = conf_file or cls.get_default_conf_file()
        if not path.is_file():
            raise VMwareMCPError(
                message=f"NAT configuration file not found at {path}.",
                code="ERR_NAT_CONF_NOT_FOUND",
                category="ENVIRONMENT",
            )

        existing_rules = cls.list_port_forward_rules(path)
        for r in existing_rules:
            if r.protocol == proto and r.host_port == host_port:
                raise VMwareMCPError(
                    message=f"Conflict: Port forwarding rule for {proto.upper()} host port {host_port} already exists (-> {r.guest_ip}:{r.guest_port}).",
                    code="ERR_PORT_CONFLICT",
                    category="CONFIGURATION",
                )

        rule_line = f"{host_port} = {guest_ip}:{guest_port}"
        if description:
            rule_line += f" # {description}"

        content = path.read_text(encoding="utf-8", errors="replace")
        target_section = f"[incoming{proto}]"

        sec_idx = content.find(target_section)
        if sec_idx == -1:
            raise VMwareMCPError(
                message=f"Section {target_section} not found in {path}.",
                code="ERR_MALFORMED_NAT_CONF",
                category="CONFIGURATION",
            )

        # Insert after section header
        insertion_point = sec_idx + len(target_section)
        new_content = content[:insertion_point] + "\n" + rule_line + content[insertion_point:]

        if not dry_run:
            # Backup original
            backup = path.with_suffix(".conf.bak")
            backup.write_text(content, encoding="utf-8")
            path.write_text(new_content, encoding="utf-8")

        return {
            "protocol": proto,
            "host_port": host_port,
            "guest_ip": guest_ip,
            "guest_port": guest_port,
            "description": description,
            "dry_run": dry_run,
            "applied": not dry_run,
        }

    @classmethod
    def remove_port_forward_rule(
        cls,
        protocol: str,
        host_port: int,
        conf_file: Optional[Path] = None,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """Remove a port forwarding rule from vmnetnat.conf by protocol and host port."""
        proto = protocol.lower().strip()
        path = conf_file or cls.get_default_conf_file()
        if not path.is_file():
            raise VMwareMCPError(
                message=f"NAT configuration file not found at {path}.",
                code="ERR_NAT_CONF_NOT_FOUND",
                category="ENVIRONMENT",
            )

        content = path.read_text(encoding="utf-8", errors="replace")
        target_section = f"[incoming{proto}]"

        sec_match = re.search(rf"(\[{re.escape(target_section[1:-1])}\].*?)(?=\n\[|\Z)", content, re.DOTALL | re.IGNORECASE)
        if not sec_match:
            raise VMwareMCPError(
                message=f"Section {target_section} not found in {path}.",
                code="ERR_SECTION_NOT_FOUND",
                category="CONFIGURATION",
            )

        sec_body = sec_match.group(1)
        # Find line starting with `<host_port> =`
        pattern = rf"^\s*{host_port}\s*=.*(?:\r?\n)?"
        new_sec_body, count = re.subn(pattern, "", sec_body, flags=re.MULTILINE)

        if count == 0:
            raise VMwareMCPError(
                message=f"No {proto.upper()} forwarding rule found for host port {host_port}.",
                code="ERR_RULE_NOT_FOUND",
                category="CONFIGURATION",
            )

        new_content = content.replace(sec_body, new_sec_body, 1)

        if not dry_run:
            backup = path.with_suffix(".conf.bak")
            backup.write_text(content, encoding="utf-8")
            path.write_text(new_content, encoding="utf-8")

        return {
            "protocol": proto,
            "host_port": host_port,
            "removed": True,
            "dry_run": dry_run,
        }
