"""
Command-Line Entrypoint for Universal VMware Desktop Hypervisor MCP Server.
Supports running the MCP server, pre-flight diagnostics (doctor), client configuration generation,
and user service installation/uninstallation.
"""

import argparse
from pathlib import Path
import sys

from vmware_mcp.config import get_config
from vmware_mcp.logging import logger, setup_logger
from vmware_mcp.server import create_server
from vmware_mcp.transports import run_transport


def _run_doctor(args: list[str]) -> None:
    """Run pre-flight health and diagnostic checks."""
    from vmware_mcp.doctor import run_doctor
    parser = argparse.ArgumentParser(prog="vmware-mcp doctor", description="Pre-flight diagnostic health checks")
    parser.add_argument("--json", action="store_true", help="Output results as JSON")
    parser.add_argument("--no-color", action="store_true", help="Disable colored output")
    parsed = parser.parse_args(args)
    sys.exit(run_doctor(output_json=parsed.json, use_color=not parsed.no_color))


def _run_config_client(args: list[str]) -> None:
    """Generate or write client configurations."""
    from vmware_mcp.client_config import generate_config, write_config_file
    import json
    parser = argparse.ArgumentParser(prog="vmware-mcp config-client", description="Generate MCP client configurations")
    parser.add_argument("--client", choices=["antigravity", "codex", "claude", "generic"], default="antigravity")
    parser.add_argument("--transport", choices=["stdio", "http"], default="stdio")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--python-path", default=None)
    parser.add_argument("--write", action="store_true", help="Write configuration to standard client file")
    parser.add_argument("--path", type=Path, default=None, help="Custom destination path")
    parsed = parser.parse_args(args)

    cfg = generate_config(
        client=parsed.client,
        transport=parsed.transport,
        host=parsed.host,
        port=parsed.port,
        python_path=parsed.python_path,
    )
    if parsed.write:
        dest = write_config_file(client=parsed.client, config_dict=cfg, target_path=parsed.path)
        print(f"Successfully configured {parsed.client} at: {dest}")
    else:
        print(json.dumps(cfg, indent=2))
    sys.exit(0)


def _run_service_install(args: list[str]) -> None:
    """Install non-elevated user service."""
    from vmware_mcp.service_installer import ServiceInstaller
    parser = argparse.ArgumentParser(prog="vmware-mcp install-service", description="Install user background service")
    parser.add_argument("--transport", choices=["http", "stdio"], default="http")
    parser.add_argument("--port", type=int, default=8000)
    parser.add_argument("--python-path", default=None)
    parser.add_argument("--no-start", action="store_true", help="Do not immediately enable/start the service")
    parsed = parser.parse_args(args)

    installer = ServiceInstaller()
    path = installer.install(
        transport=parsed.transport,
        port=parsed.port,
        python_path=parsed.python_path,
        enable_and_start=not parsed.no_start,
    )
    print(f"User service installed at: {path}")
    sys.exit(0)


def _run_service_uninstall(args: list[str]) -> None:
    """Uninstall user service."""
    from vmware_mcp.service_installer import ServiceInstaller
    installer = ServiceInstaller()
    removed = installer.uninstall()
    if removed:
        print("User service successfully uninstalled.")
    else:
        print("User service was not installed or already removed.")
    sys.exit(0)


def parse_server_arguments(args: list[str]) -> argparse.Namespace:
    """Parse server command line flags."""
    parser = argparse.ArgumentParser(
        prog="vmware-mcp",
        description="Universal VMware Desktop Hypervisor Model Context Protocol (MCP) Server",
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
        "--log-level",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        default="INFO",
        help="Logging verbosity (default: INFO)",
    )
    parser.add_argument(
        "--install-path",
        type=Path,
        default=None,
        help="Explicit directory path to VMware installation",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.2.0 (Phase 15 Universal Desktop)",
    )
    return parser.parse_args(args)


def main() -> None:
    """Main CLI entrypoint routing commands."""
    argv = sys.argv[1:]

    if argv and argv[0] == "doctor":
        _run_doctor(argv[1:])
    elif argv and argv[0] == "config-client":
        _run_config_client(argv[1:])
    elif argv and argv[0] == "install-service":
        _run_service_install(argv[1:])
    elif argv and argv[0] == "uninstall-service":
        _run_service_uninstall(argv[1:])
    elif argv and argv[0] == "run":
        args = parse_server_arguments(argv[1:])
    else:
        args = parse_server_arguments(argv)

    # Server execution
    config = get_config()
    config.transport = args.transport
    config.http_host = args.host
    config.http_port = args.port
    config.log_level = args.log_level
    if args.install_path:
        config.vmware_install_path = args.install_path

    setup_logger(level=config.log_level, log_file=config.log_file)

    try:
        server = create_server(config)
        run_transport(server, config)
    except KeyboardInterrupt:
        logger.info("Server terminated by user (KeyboardInterrupt).")
        sys.exit(0)
    except Exception as e:
        logger.critical(f"Server encountered fatal error: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    main()
