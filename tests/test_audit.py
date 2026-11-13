"""
Unit Tests for Append-Only Audit Logger (vmware_mcp.audit).
"""

import json
from pathlib import Path
import tempfile
import pytest

from vmware_mcp.audit import AuditLogger


def test_audit_record_creation():
    """Verify that audit records are written as valid JSON lines."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        log_file = Path(tmp_dir) / "audit.jsonl"
        auditor = AuditLogger(log_path=log_file, enabled=True)

        event_id = auditor.record_event(
            tool_name="test_tool",
            parameters={"target": "C:\\test.vmx", "guest_password": "HiddenSecretPassword"},
            duration_ms=123.45,
            success=True,
            result_summary={"status": "OK"},
        )

        assert event_id is not None
        assert log_file.is_file()

        lines = log_file.read_text(encoding="utf-8").strip().splitlines()
        assert len(lines) == 1

        record = json.loads(lines[0])
        assert record["event_id"] == event_id
        assert record["tool_name"] == "test_tool"
        assert record["success"] is True
        assert record["duration_ms"] == 123.45
        # Verify credential scrubbing in audit log
        assert record["parameters"]["guest_password"] == "[REDACTED]"
        assert record["parameters"]["target"] == "C:\\test.vmx"


def test_audit_disabled():
    """Verify that no file is written when audit logger is disabled."""
    with tempfile.TemporaryDirectory() as tmp_dir:
        log_file = Path(tmp_dir) / "audit.jsonl"
        auditor = AuditLogger(log_path=log_file, enabled=False)

        event_id = auditor.record_event(
            tool_name="test_tool",
            parameters={},
            duration_ms=10.0,
            success=True,
        )

        assert event_id is None
        assert not log_file.exists()
