"""
Standalone Health Check Utility and CLI for VMware MCP Container Runtime.
Used by Docker HEALTHCHECK directives, Kubernetes liveness probes, and monitoring agents.
"""

import argparse
import json
import sys
import urllib.error
import urllib.request


def check_health(url: str = "http://127.0.0.1:8000/health", timeout_sec: float = 3.0) -> int:
    """
    Query the MCP server /health endpoint.
    Returns 0 if healthy (HTTP 200), 1 otherwise.
    """
    req = urllib.request.Request(
        url,
        headers={"User-Agent": "vmware-mcp-healthcheck/1.0", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            if resp.status == 200:
                data = json.loads(resp.read().decode("utf-8"))
                status = data.get("status")
                if status in ("healthy", "ok"):
                    sys.stdout.write(f"HEALTHCHECK OK: {data.get('server', 'vmware-mcp')} is {status}\n")
                    return 0
                else:
                    sys.stderr.write(f"HEALTHCHECK DEGRADED: status={status}\n")
                    return 1
            else:
                sys.stderr.write(f"HEALTHCHECK FAILED: HTTP {resp.status}\n")
                return 1
    except urllib.error.HTTPError as e:
        sys.stderr.write(f"HEALTHCHECK HTTP ERROR: {e.code} {e.reason}\n")
        return 1
    except urllib.error.URLError as e:
        sys.stderr.write(f"HEALTHCHECK CONNECTION ERROR: {e.reason}\n")
        return 1
    except Exception as e:
        sys.stderr.write(f"HEALTHCHECK EXCEPTION: {e}\n")
        return 1


def main() -> None:
    parser = argparse.ArgumentParser(description="VMware MCP Health Check CLI")
    parser.add_argument(
        "--url",
        default="http://127.0.0.1:8000/health",
        help="Health check endpoint URL (default: http://127.0.0.1:8000/health)",
    )
    parser.add_argument(
        "--timeout",
        type=float,
        default=3.0,
        help="Request timeout in seconds (default: 3.0)",
    )
    args = parser.parse_args()
    code = check_health(url=args.url, timeout_sec=args.timeout)
    sys.exit(code)


if __name__ == "__main__":
    main()
