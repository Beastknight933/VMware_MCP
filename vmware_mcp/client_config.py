"""
Cross-Platform MCP Client Configuration Generator.

Generates verified configuration manifests for:
- Google Antigravity
- OpenAI Codex
- Claude Code & Claude Desktop
- Generic MCP clients (stdio & Streamable HTTP / SSE)
"""

import argparse
import json
import os
from pathlib import Path
import sys
from typing import Any, Dict, Optional


def get_default_python_path() -> str:
    """Return the absolute path to the active Python interpreter."""
    return str(Path(sys.executable).resolve())


def get_default_config_path(client: str) -> Optional[Path]:
    """Resolve the standard configuration file path for the given MCP client."""
    client_lower = client.lower()
    home = Path.home()

    if client_lower == "antigravity":
        return home / ".antigravity" / "mcp_config.json"

    elif client_lower == "codex":
        return home / ".codex" / "config.json"

    elif client_lower in ("claude", "claude_desktop"):
        if sys.platform.startswith("win"):
            appdata = os.environ.get("APPDATA")
            base = Path(appdata) if appdata else home / "AppData" / "Roaming"
            return base / "Claude" / "claude_desktop_config.json"
        elif sys.platform.startswith("darwin"):
            return home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
        else:
            # Linux XDG
            config_home = os.environ.get("XDG_CONFIG_HOME")
            base = Path(config_home) if config_home else home / ".config"
            return base / "Claude" / "claude_desktop_config.json"

    elif client_lower == "claude_code":
        return home / ".claude.json"

    return None


def generate_config(
    client: str,
    transport: str = "stdio",
    host: str = "127.0.0.1",
    port: int = 8000,
    python_path: Optional[str] = None,
    server_key: str = "vmware",
) -> Dict[str, Any]:
    """
    Generate client configuration dictionary.

    Args:
        client: Target client ('antigravity', 'codex', 'claude', 'generic')
        transport: 'stdio' or 'http'
        host: Hostname/IP for HTTP transport
        port: Port number for HTTP transport
        python_path: Optional path to Python interpreter (defaults to sys.executable)
        server_key: Key name in mcpServers dictionary

    Returns:
        Structured configuration dictionary
    """
    client_lower = client.lower()
    py_exec = python_path or get_default_python_path()
    endpoint_url = f"http://{host}:{port}/mcp"

    if transport == "http":
        server_def = {
            "url": endpoint_url,
            "transport": "sse",
            "description": "Universal VMware Desktop Hypervisor MCP Server",
        }
    else:
        server_def = {
            "command": py_exec,
            "args": ["-m", "vmware_mcp", "--transport", "stdio"],
            "env": {
                "PYTHONUNBUFFERED": "1",
                "VMWARE_MCP_LOG_LEVEL": "INFO",
            },
        }

    if client_lower == "codex":
        # Codex uses mcpServers top-level structure
        return {
            "mcpServers": {
                server_key: server_def
            }
        }
    elif client_lower in ("claude", "claude_desktop", "claude_code"):
        return {
            "mcpServers": {
                server_key: server_def
            }
        }
    elif client_lower == "antigravity":
        return {
            "mcpServers": {
                server_key: server_def
            }
        }
    else:
        # Generic
        return {
            "mcpServers": {
                server_key: server_def
            }
        }


def write_config_file(
    client: str,
    config_dict: Dict[str, Any],
    target_path: Optional[Path] = None,
    merge: bool = True,
) -> Path:
    """
    Write or merge configuration dictionary to client configuration file.

    Args:
        client: Client name to resolve standard path if target_path is None
        config_dict: Configuration structure to write
        target_path: Explicit file path override
        merge: If True, preserves existing servers in target file

    Returns:
        The Path written to
    """
    dest_path = target_path or get_default_config_path(client)
    if not dest_path:
        raise ValueError(f"No default configuration path found for client: '{client}'.")

    dest_path.parent.mkdir(parents=True, exist_ok=True)

    final_dict = dict(config_dict)

    if merge and dest_path.is_file():
        try:
            with open(dest_path, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
            if isinstance(existing_data, dict):
                # Merge mcpServers
                if "mcpServers" in existing_data and "mcpServers" in final_dict:
                    existing_data["mcpServers"].update(final_dict["mcpServers"])
                    final_dict = existing_data
                else:
                    existing_data.update(final_dict)
                    final_dict = existing_data
        except Exception:
            # Fall back to overwriting if existing file is invalid JSON
            pass

    with open(dest_path, "w", encoding="utf-8") as f:
        json.dump(final_dict, f, indent=2)

    return dest_path


def parse_arguments() -> argparse.Namespace:
    """Parse command line flags."""
    parser = argparse.ArgumentParser(
        prog="vmware-mcp config-client",
        description="Generate client configurations for Universal VMware Desktop Hypervisor MCP",
    )
    parser.add_argument(
        "--client",
        choices=["antigravity", "codex", "claude", "generic"],
        default="antigravity",
        help="Target MCP client (default: antigravity)",
    )
    parser.add_argument(
        "--transport",
        choices=["stdio", "http"],
        default="stdio",
        help="Communication transport (default: stdio)",
    )
    parser.add_argument(
        "--host",
        default="127.0.0.1",
        help="Bind host for HTTP transport (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8000,
        help="Bind port for HTTP transport (default: 8000)",
    )
    parser.add_argument(
        "--python-path",
        default=None,
        help="Explicit Python interpreter path (default: current interpreter)",
    )
    parser.add_argument(
        "--write",
        action="store_true",
        help="Write configuration directly to the client's standard configuration file",
    )
    parser.add_argument(
        "--path",
        type=Path,
        default=None,
        help="Custom file path when writing configuration",
    )
    return parser.parse_args()


def main() -> int:
    """CLI entrypoint."""
    args = parse_arguments()
    config = generate_config(
        client=args.client,
        transport=args.transport,
        host=args.host,
        port=args.port,
        python_path=args.python_path,
    )

    if args.write:
        try:
            written_path = write_config_file(
                client=args.client,
                config_dict=config,
                target_path=args.path,
                merge=True,
            )
            print(f"Successfully configured {args.client} at: {written_path}")
            return 0
        except Exception as e:
            print(f"Error writing configuration: {e}", file=sys.stderr)
            return 1
    else:
        print(json.dumps(config, indent=2))
        return 0


if __name__ == "__main__":
    sys.exit(main())
