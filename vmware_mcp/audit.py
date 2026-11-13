"""
Structured Append-Only JSONL Audit Logger for VMware MCP.
"""

from datetime import datetime, timezone
import json
from pathlib import Path
import threading
from typing import Any, Dict, Optional
import uuid

from vmware_mcp.config import get_config
from vmware_mcp.logging import logger, redact_sensitive_data


class AuditLogger:
    """Thread-safe append-only audit logger writing JSON Lines records."""

    def __init__(self, log_path: Optional[Path] = None, enabled: Optional[bool] = None):
        config = get_config()
        self.log_path = log_path or config.audit_log_path
        self.enabled = enabled if enabled is not None else config.audit_log_enabled
        self._lock = threading.Lock()

        if self.enabled:
            try:
                self.log_path.parent.mkdir(parents=True, exist_ok=True)
            except Exception as e:
                logger.warning(f"Could not initialize audit log directory: {e}")
                self.enabled = False

    def _sanitize_dict(self, data: Any) -> Any:
        """Recursively redact sensitive strings within parameter dictionaries."""
        if isinstance(data, dict):
            sanitized = {}
            for k, v in data.items():
                if any(secret_term in k.lower() for secret_term in ("pass", "token", "secret", "cred", "key")):
                    sanitized[k] = "[REDACTED]"
                else:
                    sanitized[k] = self._sanitize_dict(v)
            return sanitized
        elif isinstance(data, list):
            return [self._sanitize_dict(item) for item in data]
        elif isinstance(data, str):
            return redact_sensitive_data(data)
        return data

    def record_event(
        self,
        tool_name: str,
        parameters: Dict[str, Any],
        duration_ms: float,
        success: bool,
        result_summary: Optional[Dict[str, Any]] = None,
        error: Optional[Dict[str, Any]] = None,
        metadata: Optional[Dict[str, Any]] = None,
    ) -> Optional[str]:
        """Record an audit trail event as a single JSON line."""
        if not self.enabled:
            return None

        event_id = f"aud_{uuid.uuid4().hex[:12]}"
        timestamp = datetime.now(timezone.utc).isoformat()

        record = {
            "timestamp": timestamp,
            "event_id": event_id,
            "tool_name": tool_name,
            "parameters": self._sanitize_dict(parameters),
            "duration_ms": round(duration_ms, 2),
            "success": success,
            "result_summary": self._sanitize_dict(result_summary) if result_summary else None,
            "error": error,
            "metadata": metadata or {},
        }

        try:
            line = json.dumps(record, ensure_ascii=False)
            with self._lock:
                with open(self.log_path, "a", encoding="utf-8") as f:
                    f.write(line + "\n")
            return event_id
        except Exception as e:
            logger.error(f"Failed to write audit event: {e}")
            return None


# Global singleton instance
audit_logger = AuditLogger()
