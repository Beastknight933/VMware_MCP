"""
CLI Entrypoint for the Windows Host Bridge Daemon.
Run in the interactive Windows desktop user session (Session 1+).
"""

import argparse
import asyncio
import sys

from vmware_mcp.bridge.auth import generate_bridge_token, load_or_create_bridge_token
from vmware_mcp.bridge.session import get_current_session_id
from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.config import get_config
from vmware_mcp.logging import logger, setup_logger


def parse_args():
    parser = argparse.ArgumentParser(
        prog="vmware-host-bridge",
        description="Windows Host Bridge Daemon for Universal VMware MCP Server",
    )
    parser.add_argument(
        "--host",
        type=str,
        default="127.0.0.1",
        help="Host address to bind HTTP server (default: 127.0.0.1)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=8698,
        help="Port to bind HTTP server (default: 8698)",
    )
    parser.add_argument(
        "--token",
        type=str,
        default=None,
        help="Explicit pairing authentication token override",
    )
    parser.add_argument(
        "--generate-token",
        action="store_true",
        help="Generate a new cryptographic pairing token and display it, then exit",
    )
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        choices=["DEBUG", "INFO", "WARNING", "ERROR"],
        help="Logging verbosity level",
    )
    return parser.parse_args()


async def run_server(host: str, port: int, token: str):
    server = WindowsHostBridgeServer(token=token)
    await server.start(host=host, port=port)

    # Output banner
    print("=" * 70)
    print(" UNIVERSAL VMWARE WORKSTATION MCP - WINDOWS HOST BRIDGE DAEMON")
    print("=" * 70)
    print(f" Status:       ACTIVE")
    print(f" Listen URL:   http://{host}:{port}")
    print(f" Session ID:   {server.session_id} ({'Interactive Session 1+' if server.is_interactive else 'WARNING: Session 0 Isolated'})")
    print(f" Pairing Token: {token}")
    print("=" * 70)
    print("Press Ctrl+C to terminate bridge daemon.")

    try:
        # Keep running
        while True:
            await asyncio.sleep(3600)
    except (asyncio.CancelledError, KeyboardInterrupt):
        logger.info("Termination signal received. Shutting down Windows Host Bridge...")
    finally:
        await server.stop()


def main():
    args = parse_args()
    setup_logger(level=args.log_level)

    if args.generate_token:
        new_token = generate_bridge_token()
        print(f"Generated new pairing token: {new_token}")
        sys.exit(0)

    session_id = get_current_session_id()
    if session_id == 0:
        logger.error(
            "CRITICAL: Windows Host Bridge is running in Windows Session 0! "
            "Session 0 isolation prevents GUI automation, window handles, and screenshot capture. "
            "Run this process from an interactive Windows desktop user session (Session 1+)."
        )

    cfg = get_config()
    token = args.token or cfg.bridge_token or load_or_create_bridge_token(cfg.bridge_token_file)

    try:
        asyncio.run(run_server(host=args.host, port=args.port, token=token))
    except KeyboardInterrupt:
        print("\nWindows Host Bridge daemon terminated by user.")


if __name__ == "__main__":
    main()
