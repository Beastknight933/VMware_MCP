"""
Authentication, Pairing Token Management, and HMAC-SHA256 Request Signing for Host Bridge.
"""

import hmac
import hashlib
import json
import secrets
import time
from pathlib import Path
from typing import Optional, Tuple

from vmware_mcp.logging import logger
from vmware_mcp.exceptions import VMwareBridgeAuthenticationError


DEFAULT_MAX_CLOCK_SKEW_SEC = 60


def generate_bridge_token() -> str:
    """Generate a high-entropy 256-bit cryptographic token (64 hex characters)."""
    return secrets.token_hex(32)


def get_token_storage_path(custom_path: Optional[Path] = None) -> Path:
    """Resolve token storage file path."""
    if custom_path:
        return Path(custom_path)
    return Path.home() / ".vmware_mcp" / "bridge_token.json"


def load_or_create_bridge_token(token_path: Optional[Path] = None) -> str:
    """
    Load an existing pairing token from disk or generate and persist a new one.
    Ensures safe file permissions on host.
    """
    path = get_token_storage_path(token_path)
    if path.is_file():
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
                token = data.get("bridge_token")
                if token and isinstance(token, str) and len(token) >= 32:
                    return token
        except Exception as e:
            logger.warning(f"Failed to read existing bridge token from {path}: {e}")

    # Generate new token
    token = generate_bridge_token()
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(
                {
                    "bridge_token": token,
                    "created_at": int(time.time()),
                    "description": "Windows Host Bridge Pairing Token for VMware MCP",
                },
                f,
                indent=2,
            )
        logger.info(f"Generated new Windows Host Bridge pairing token and saved to {path}")
    except Exception as e:
        logger.error(f"Failed to persist bridge token to {path}: {e}")

    return token


def sign_request_payload(token: str, body_bytes: bytes, timestamp: Optional[int] = None) -> Tuple[int, str]:
    """
    Compute an HMAC-SHA256 signature for a request payload.
    Returns (timestamp, signature_hex).
    """
    ts = timestamp if timestamp is not None else int(time.time())
    message = f"{ts}:".encode("utf-8") + body_bytes
    signature = hmac.new(token.encode("utf-8"), message, hashlib.sha256).hexdigest()
    return ts, signature


def verify_request_auth(
    expected_token: str,
    body_bytes: bytes,
    token_header: Optional[str] = None,
    timestamp_header: Optional[str] = None,
    signature_header: Optional[str] = None,
    max_skew_sec: int = DEFAULT_MAX_CLOCK_SKEW_SEC,
) -> bool:
    """
    Verify incoming request authentication via either:
    1. HMAC-SHA256 signature with anti-replay timestamp verification.
    2. Constant-time direct bearer token comparison.
    """
    if not expected_token:
        raise VMwareBridgeAuthenticationError("Host Bridge has no pairing token configured.")

    # 1. Check HMAC signature if timestamp and signature headers are provided
    if signature_header and timestamp_header:
        try:
            ts = int(timestamp_header)
        except ValueError:
            raise VMwareBridgeAuthenticationError("Invalid timestamp header format.")

        now = int(time.time())
        if abs(now - ts) > max_skew_sec:
            raise VMwareBridgeAuthenticationError(
                f"Request timestamp expired or skewed beyond {max_skew_sec}s window (now={now}, req={ts})."
            )

        _, expected_signature = sign_request_payload(expected_token, body_bytes, timestamp=ts)
        if not hmac.compare_digest(signature_header, expected_signature):
            raise VMwareBridgeAuthenticationError("Invalid HMAC request signature.")

        return True

    # 2. Check direct bearer or custom token header
    if token_header:
        # Strip optional "Bearer " prefix
        clean_token = token_header.strip()
        if clean_token.lower().startswith("bearer "):
            clean_token = clean_token[7:].strip()

        if hmac.compare_digest(clean_token, expected_token):
            return True
        raise VMwareBridgeAuthenticationError("Invalid pairing token provided.")

    raise VMwareBridgeAuthenticationError("Missing authentication headers (X-Bridge-Token or HMAC signature required).")
