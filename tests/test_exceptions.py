"""
Unit Tests for Structured Exceptions (vmware_mcp.exceptions).
"""

from vmware_mcp.exceptions import (
    VMwareBinaryNotFoundError,
    VMwareDiscoveryError,
    VMwareExecutionError,
    VMwareMCPError,
    VMwareSecurityError,
    VMwareServiceError,
    VMwareTimeoutError,
)


def test_base_vmware_error_to_dict():
    """Verify base exception dictionary serialization."""
    err = VMwareMCPError(
        message="Test error message",
        code="ERR_TEST",
        category="TEST_CATEGORY",
        details={"foo": "bar"},
        remediation="Fix foo",
    )
    data = err.to_dict()
    assert data["success"] is False
    assert data["error"]["code"] == "ERR_TEST"
    assert data["error"]["category"] == "TEST_CATEGORY"
    assert data["error"]["message"] == "Test error message"
    assert data["error"]["details"] == {"foo": "bar"}
    assert data["error"]["remediation"] == "Fix foo"


def test_binary_not_found_error():
    """Verify binary not found error attributes."""
    err = VMwareBinaryNotFoundError("dictTool.exe", ["C:\\Path1", "C:\\Path2"])
    data = err.to_dict()
    assert data["error"]["code"] == "ERR_BINARY_NOT_FOUND"
    assert "dictTool.exe" in data["error"]["message"]
    assert data["error"]["details"]["binary_name"] == "dictTool.exe"


def test_execution_error():
    """Verify command execution error formatting."""
    err = VMwareExecutionError(
        command="vmrun list",
        exit_code=1,
        stdout="",
        stderr="Error: VM not found",
    )
    data = err.to_dict()
    assert data["error"]["code"] == "ERR_COMMAND_FAILED"
    assert data["error"]["details"]["exit_code"] == 1


def test_timeout_error():
    """Verify timeout error formatting."""
    err = VMwareTimeoutError(command="vmrun start test.vmx", timeout_sec=15.0)
    data = err.to_dict()
    assert data["error"]["code"] == "ERR_OPERATION_TIMEOUT"
    assert data["error"]["details"]["timeout_sec"] == 15.0
