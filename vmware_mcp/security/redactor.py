"""
Comprehensive Secret Masking, Credential Protection, and Sensitive Data Redaction Engine.
"""

import re
from typing import Any, Dict, List, Set, Union

from vmware_mcp.logging import redact_sensitive_data


class SecretRedactor:
    """Recursively redacts passwords, tokens, private keys, and credential headers across all payloads."""

    SENSITIVE_KEY_FRAGMENTS: Set[str] = {
        "pass",
        "password",
        "pwd",
        "secret",
        "token",
        "cred",
        "credential",
        "key",
        "auth",
        "bearer",
        "private_key",
        "vnc_password",
    }

    PRIVATE_KEY_REGEX = re.compile(
        r"-----BEGIN [A-Z ]+PRIVATE KEY-----[\s\S]+?-----END [A-Z ]+PRIVATE KEY-----",
        re.MULTILINE,
    )

    BASIC_AUTH_REGEX = re.compile(r"Basic\s+[A-Za-z0-9+/=]+", re.IGNORECASE)

    VMX_SECRET_REGEX = re.compile(
        r'(RemoteDisplay\.vnc\.password\s*=\s*)"[^"]+"',
        re.IGNORECASE,
    )

    @classmethod
    def redact_string(cls, text: str) -> str:
        """Redact known secret patterns within an arbitrary string."""
        if not text:
            return text

        # Base logger redaction for common password=... patterns
        cleaned = redact_sensitive_data(text)

        # Redact PEM/SSH private keys
        cleaned = cls.PRIVATE_KEY_REGEX.sub("-----BEGIN PRIVATE KEY-----\n[REDACTED PRIVATE KEY]\n-----END PRIVATE KEY-----", cleaned)

        # Redact Basic auth
        cleaned = cls.BASIC_AUTH_REGEX.sub("Basic [REDACTED]", cleaned)

        # Redact VMX passwords
        cleaned = cls.VMX_SECRET_REGEX.sub(r'\1"[REDACTED]"', cleaned)

        return cleaned

    @classmethod
    def redact(cls, data: Any) -> Any:
        """Recursively redact sensitive keys and values across dicts, lists, and strings."""
        if isinstance(data, dict):
            sanitized = {}
            for k, v in data.items():
                k_lower = str(k).lower()
                if any(frag in k_lower for frag in cls.SENSITIVE_KEY_FRAGMENTS):
                    sanitized[k] = "[REDACTED]"
                else:
                    sanitized[k] = cls.redact(v)
            return sanitized
        elif isinstance(data, list):
            return [cls.redact(item) for item in data]
        elif isinstance(data, tuple):
            return tuple(cls.redact(item) for item in data)
        elif isinstance(data, str):
            return cls.redact_string(data)
        return data
