"""
Structured Logging with Credential Redaction for VMware MCP.
"""

import logging
from logging.handlers import RotatingFileHandler
from pathlib import Path
import re
import sys
from typing import Any, Dict, Optional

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


def setup_logger(
    name: str = "vmware_mcp",
    level: str = "INFO",
    log_file: Optional[Path] = None,
) -> logging.Logger:
    """
    Configure and return a structured logger.
    CRITICAL: Console logs are directed strictly to stderr to prevent corrupting stdio JSON-RPC MCP framing.
    Optionally appends to a persistent rotating file log.
    """
    logger = logging.getLogger(name)
    logger.setLevel(getattr(logging, level.upper(), logging.INFO))

    formatter = RedactingFormatter(
        fmt="[%(asctime)s] [%(levelname)s] [%(name)s] %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S",
    )

    # Ensure stderr stream handler exists
    has_stream_handler = any(isinstance(h, logging.StreamHandler) and not isinstance(h, RotatingFileHandler) for h in logger.handlers)
    if not has_stream_handler:
        handler = logging.StreamHandler(sys.stderr)
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    # Attach file handler if requested and not already present
    if log_file:
        try:
            log_path = Path(log_file)
            log_path.parent.mkdir(parents=True, exist_ok=True)
            has_file_handler = any(isinstance(h, RotatingFileHandler) and getattr(h, "baseFilename", None) == str(log_path.resolve()) for h in logger.handlers)
            if not has_file_handler:
                file_handler = RotatingFileHandler(
                    filename=str(log_path),
                    maxBytes=10 * 1024 * 1024,  # 10 MB per log segment
                    backupCount=5,
                    encoding="utf-8",
                )
                file_handler.setFormatter(formatter)
                logger.addHandler(file_handler)
        except Exception:
            # Graceful fallback to stderr if file cannot be created
            pass

    return logger


# Global default logger instance
logger = setup_logger()
