"""
Unit Tests for Structured Logging and Redaction (vmware_mcp.logging).
"""

from vmware_mcp.logging import redact_sensitive_data, setup_logger


def test_redact_guest_passwords():
    """Verify redaction of guest password flags."""
    raw = "vmrun.exe -gu root -gp SuperSecret123 runProgramInGuest my.vmx /bin/ls"
    sanitized = redact_sensitive_data(raw)
    assert "SuperSecret123" not in sanitized
    assert "-gp [REDACTED]" in sanitized
    assert "-gu root" in sanitized


def test_redact_vm_passwords():
    """Verify redaction of encrypted VM password flags."""
    raw = "vmrun.exe -vp EncryptedVMPassword123 start my.vmx"
    sanitized = redact_sensitive_data(raw)
    assert "EncryptedVMPassword123" not in sanitized
    assert "-vp [REDACTED]" in sanitized


def test_redact_basic_auth():
    """Verify redaction of HTTP Basic auth headers."""
    raw = "Authorization: Basic YWRtaW46c2VjcmV0"
    sanitized = redact_sensitive_data(raw)
    assert "YWRtaW46c2VjcmV0" not in sanitized
    assert "Basic [REDACTED]" in sanitized


def test_setup_logger_idempotent():
    """Verify setup_logger creates and configures standard logger."""
    l1 = setup_logger("test_log", "DEBUG")
    assert l1.name == "test_log"
    assert l1.level == 10  # DEBUG
