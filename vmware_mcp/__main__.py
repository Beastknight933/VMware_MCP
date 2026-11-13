"""
Command-Line Entrypoint for Universal VMware Workstation MCP Server.
"""

import argparse
from pathlib import Path
import sys

from vmware_mcp.config import get_config, reset_config
from vmware_mcp.logging import logger, setup_logger
from vmware_mcp.server import create_server
from vmware_mcp.transports import run_transport


def parse_arguments() -> argparse.Namespace:
    """Parse command line flags."""
    parser = argparse.ArgumentParser(
        prog="vmware-mcp",
        description="Universal VMware Workstation Pro 25H2 Model Context Protocol (MCP) Server",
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
        help="Explicit directory path to VMware Workstation installation",
    )
    parser.add_argument(
        "--version",
        action="version",
        version="%(prog)s 0.1.0 (Phase 1 Baseline)",
    )
    return parser.parse_args()


def main() -> None:
    """Server execution entrypoint."""
    args = parse_arguments()

    # Apply CLI overrides to configuration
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
