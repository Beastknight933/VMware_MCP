"""
Host Endpoint Discovery and Container Environment Detection for VMware MCP.
Resolves reachable host endpoints (host.docker.internal, gateway IP, loopback)
when running in Docker container deployments.
"""

import os
from pathlib import Path
import socket
import struct
import urllib.error
import urllib.request
from typing import List, Optional

from vmware_mcp.logging import logger


def is_container_environment() -> bool:
    """
    Detect whether the current process is executing inside a Docker or container runtime.
    """
    if os.environ.get("VMWARE_MCP_DEPLOYMENT_MODE", "").lower() == "docker":
        return True

    # Standard Docker environment indicators
    if Path("/.dockerenv").is_file():
        return True

    # Check Linux cgroups for container markers
    cgroup_path = Path("/proc/1/cgroup")
    if cgroup_path.is_file():
        try:
            content = cgroup_path.read_text(encoding="utf-8", errors="replace")
            if "docker" in content or "containerd" in content or "kubepods" in content:
                return True
        except Exception:
            pass

    return False


def get_default_gateway_ip() -> Optional[str]:
    """
    Inspect the host network routing table (/proc/net/route) on Linux/Docker
    to resolve the default network gateway IP address.
    """
    route_file = Path("/proc/net/route")
    if not route_file.is_file():
        return None

    try:
        with open(route_file, "r", encoding="utf-8") as f:
            for line in f:
                fields = line.strip().split()
                if len(fields) >= 3 and fields[1] == "00000000":
                    gateway_hex = fields[2]
                    # Gateway hex is stored in little-endian network byte order
                    gateway_ip = socket.inet_ntoa(struct.pack("<L", int(gateway_hex, 16)))
                    return gateway_ip
    except Exception as e:
        logger.debug(f"Failed to inspect /proc/net/route for default gateway: {e}")

    return None


def get_candidate_bridge_urls(
    configured_url: Optional[str] = None,
    port: int = 8698,
) -> List[str]:
    """
    Generate prioritized list of candidate URLs for the Windows Host Bridge.
    """
    candidates: List[str] = []

    # 1. Configured URL or VMWARE_MCP_BRIDGE_URL environment variable
    env_url = os.environ.get("VMWARE_MCP_BRIDGE_URL")
    primary_url = configured_url or env_url
    if primary_url:
        primary_clean = primary_url.rstrip("/")
        if primary_clean not in candidates:
            candidates.append(primary_clean)

    # 2. Docker Desktop standard host alias
    docker_internal = f"http://host.docker.internal:{port}"
    if docker_internal not in candidates:
        candidates.append(docker_internal)

    # 3. Explicit gateway environment overrides
    env_gateway = os.environ.get("HOST_GATEWAY") or os.environ.get("DOCKER_HOST_ADDR") or os.environ.get("HOST_IP")
    if env_gateway:
        gw_url = f"http://{env_gateway}:{port}"
        if gw_url not in candidates:
            candidates.append(gw_url)

    # 4. Detected default gateway from container network route table
    detected_gw = get_default_gateway_ip()
    if detected_gw and detected_gw != "0.0.0.0":
        gw_url = f"http://{detected_gw}:{port}"
        if gw_url not in candidates:
            candidates.append(gw_url)

    # 5. Localhost / loopback (for host networking or local development)
    loopback_url = f"http://127.0.0.1:{port}"
    if loopback_url not in candidates:
        candidates.append(loopback_url)

    return candidates


def probe_bridge_endpoint(url: str, timeout_sec: float = 0.5) -> bool:
    """
    Quickly probe a candidate bridge URL to verify if /health is reachable and returns HTTP 200.
    """
    health_url = f"{url.rstrip('/')}/health"
    try:
        req = urllib.request.Request(health_url, headers={"User-Agent": "vmware-mcp-discovery/1.0"})
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            return resp.status == 200
    except Exception:
        return False


def resolve_active_bridge_url(
    configured_url: Optional[str] = None,
    port: int = 8698,
    probe_candidates: bool = True,
    timeout_sec: float = 0.5,
) -> str:
    """
    Resolve the active, verified Windows Host Bridge URL.
    Probes candidates in priority order and returns the first healthy endpoint.
    If none are currently reachable, returns the highest-priority candidate.
    """
    candidates = get_candidate_bridge_urls(configured_url=configured_url, port=port)

    if not probe_candidates or not candidates:
        return candidates[0] if candidates else f"http://host.docker.internal:{port}"

    for candidate in candidates:
        if probe_bridge_endpoint(candidate, timeout_sec=timeout_sec):
            logger.info(f"Discovered active Windows Host Bridge endpoint: {candidate}")
            return candidate

    fallback = candidates[0]
    logger.debug(f"No responding bridge endpoint found during discovery probe. Using fallback: {fallback}")
    return fallback
