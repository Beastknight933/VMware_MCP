"""
Centralized Configuration for VMware MCP Server.
"""

from pathlib import Path
from typing import List, Optional
from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class VMwareMCPConfig(BaseSettings):
    """Configuration options for VMware MCP Server with environment variable support."""

    model_config = SettingsConfigDict(
        env_prefix="VMWARE_MCP_",
        case_sensitive=False,
        extra="ignore",
    )

    # Server Identity
    server_name: str = Field(default="universal-vmware-mcp", description="Name of the MCP server")
    server_version: str = Field(default="0.1.0", description="Version of the MCP server")

    # Paths & Directory Overrides
    vmware_install_path: Optional[Path] = Field(
        default=None,
        description="Explicit override path to VMware Workstation installation directory",
    )
    default_vms_dir: Path = Field(
        default_factory=lambda: Path.home() / "Documents" / "Virtual Machines",
        description="Default directory where user VMs are stored",
    )
    allowed_roots: List[str] = Field(
        default_factory=lambda: [
            str(Path.home() / "Documents" / "Virtual Machines"),
            str(Path.home() / "Virtual Machines"),
            str(Path.home() / "vmware"),
            "C:\\Virtual Machines",
            "D:\\Virtual Machines",
            "/var/lib/vmware/Virtual Machines",
            "/var/lib/vmware/vms",
            "/tmp/vmware",
        ],
        description="Permitted root directory paths for virtual machine operations (path traversal guard)",
    )

    # Security & Permission Controls (Phase 8)
    read_only_mode: bool = Field(
        default=False,
        description="Whether server operates in read-only mode, blocking all mutating operations",
    )
    require_confirmation_for_destructive: bool = Field(
        default=True,
        description="Require explicit confirmation tokens for destructive operations (e.g. VM deletion)",
    )
    enable_host_execution: bool = Field(
        default=False,
        description="Strictly prevent arbitrary host command execution unless explicitly authorized",
    )
    enforce_path_containment: bool = Field(
        default=True,
        description="Enforce strict boundary checks preventing path traversal outside allowed roots",
    )

    # Execution & Timeout Controls
    default_timeout_sec: float = Field(
        default=30.0,
        description="Default timeout in seconds for hypervisor CLI commands",
    )
    extended_timeout_sec: float = Field(
        default=120.0,
        description="Extended timeout for heavy operations like VM boot or snapshot operations",
    )
    max_concurrent_processes: int = Field(
        default=4,
        description="Maximum concurrent subprocesses allowed",
    )

    # Logging & Audit
    log_level: str = Field(
        default="INFO",
        description="Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )
    log_file: Optional[Path] = Field(
        default_factory=lambda: Path.home() / ".vmware_mcp" / "logs" / "server.log",
        description="Optional file destination for persistent server logs",
    )
    audit_log_enabled: bool = Field(
        default=True,
        description="Whether to record structured JSONL audit logs of all tool executions",
    )
    audit_log_path: Path = Field(
        default_factory=lambda: Path.home() / ".vmware_mcp" / "logs" / "audit.jsonl",
        description="Filesystem location for the append-only audit log",
    )

    # Transport settings (for HTTP / SSE fallback)
    transport: str = Field(
        default="stdio",
        description="Transport mode: 'stdio' or 'http'",
    )
    http_host: str = Field(
        default="127.0.0.1",
        description="Bind host when running under Streamable HTTP transport",
    )
    http_port: int = Field(
        default=8000,
        description="Bind port when running under Streamable HTTP transport",
    )

    # Deployment Mode & Windows Host Bridge Settings (Phase 9 & 10)
    deployment_mode: str = Field(
        default="native_windows",
        description="Deployment mode: 'native_windows' (reference) or 'docker'",
    )
    bridge_url: str = Field(
        default="http://127.0.0.1:8698",
        description="URL for remote Windows Host Bridge when running in container mode",
    )
    bridge_pipe_name: str = Field(
        default=r"\\.\pipe\vmware_mcp_bridge",
        description="Windows Named Pipe path for local host bridge communication",
    )
    bridge_token: Optional[str] = Field(
        default=None,
        description="Pairing authentication token for Windows Host Bridge",
    )
    bridge_token_file: Path = Field(
        default_factory=lambda: Path.home() / ".vmware_mcp" / "bridge_token.json",
        description="Filesystem location for persistent bridge pairing token storage",
    )
    bridge_host: str = Field(
        default="127.0.0.1",
        description="Bind host for the Windows Host Bridge HTTP server",
    )
    bridge_port: int = Field(
        default=8698,
        description="Bind port for the Windows Host Bridge HTTP server",
    )
    bridge_timeout_sec: float = Field(
        default=30.0,
        description="Timeout in seconds for Host Bridge IPC calls",
    )

    def get_effective_bridge_token(self) -> Optional[str]:
        """
        Resolve the effective bridge pairing token using multi-tier secret discovery:
        1. Direct configuration or environment variable `VMWARE_MCP_BRIDGE_TOKEN`.
        2. Configured token file `VMWARE_MCP_BRIDGE_TOKEN_FILE`.
        3. Standard Docker secret mounts (`/run/secrets/bridge_token`, `/run/secrets/vmware_mcp_bridge_token`).
        4. User profile persistent token storage (`~/.vmware_mcp/bridge_token.json`).
        """
        import json

        # 1. Direct configured value
        if self.bridge_token and self.bridge_token.strip():
            return self.bridge_token.strip()

        # Candidate secret files to check in order of priority
        candidates: List[Path] = []
        if self.bridge_token_file:
            candidates.append(Path(self.bridge_token_file))

        # Standard container secret mounts
        candidates.extend([
            Path("/run/secrets/bridge_token"),
            Path("/run/secrets/vmware_mcp_bridge_token"),
            Path.home() / ".vmware_mcp" / "bridge_token.json",
        ])

        for path in candidates:
            try:
                if path.is_file():
                    content = path.read_text(encoding="utf-8").strip()
                    if not content:
                        continue
                    if content.startswith("{"):
                        data = json.loads(content)
                        tok = data.get("bridge_token") or data.get("token")
                        if tok and isinstance(tok, str) and tok.strip():
                            return tok.strip()
                    else:
                        # Plain text token file (common in Docker secrets)
                        return content
            except Exception:
                continue

        return None


# Singleton instance
_config_instance: Optional[VMwareMCPConfig] = None


def get_config() -> VMwareMCPConfig:
    """Retrieve or initialize the global configuration singleton."""
    global _config_instance
    if _config_instance is None:
        _config_instance = VMwareMCPConfig()
    return _config_instance


def reset_config(new_config: Optional[VMwareMCPConfig] = None) -> VMwareMCPConfig:
    """Reset or override configuration (primarily for testing)."""
    global _config_instance
    _config_instance = new_config or VMwareMCPConfig()
    return _config_instance
