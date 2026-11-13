"""
Structured Logging with Credential Redaction for VMware MCP.
"""

import logging
import re
import sys
from typing import Any, Dict

# Regex patterns for sensitive credentials in CLI arguments and headers
_SENSITIVE_PATTERNS = [
    (re.compile(r"(-gp\s+)(\S+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(-vp\s+)(\S+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(--password[=\s]+)(\S+)", re.IGNORECASE), r"\1[REDACTED]"),
    (re.compile(r"(Basic\s+)[A-Za-z0-9+/=]+", re.IGNORECASE), r"\1[REDACTED]"),
]


def redact_sensitive_data(text: str) -> str:
    """Scrub sensitive credentials such as passwords and auth tokens from log strings."""
    if not isinstance(text, str):
        return text
    result = text
    for pattern, replacement in _SENSITIVE_PATTERNS:
        result = pattern.sub(replacement, result)
    return result


class RedactingFormatter(logging.Formatter):
    """Logging formatter that automatically redacts credentials and formats log records."""

    def format(self, record: logging.LogRecord) -> str:
        original = super().format(record)
        return redact_sensitive_data(original)


def setup_logger(name: str = "vmware_mcp", level: str = "INFO") -> logging.Logger:
    """
    Configure and return a structured logger.
    CRITICAL: Logs are directed strictly to stderr to prevent corrupting stdio JSON-RPC MCP framing.
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    # Avoid duplicate handlers if already configured
    if not logger.handlers:
        handler = logging.StreamHandler(sys.stderr)
        formatter = RedactingFormatter(
            fmt="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
        )
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    return logger


# Global default logger instance
logger = setup_logger()
