"""
Unit Tests for VM Identifier and Path Resolution (vmware_mcp.vm.resolver).
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.vm.resolver import VMResolver


def test_resolve_exact_path():
    """Verify resolving an existing direct .vmx file path."""
    with tempfile.NamedTemporaryFile(suffix=".vmx") as tf:
        path = Path(tf.name).resolve()
        resolved = VMResolver.resolve_vmx(str(path))
        assert resolved == path


def test_resolve_by_inventory_name():
    """Verify resolving by registered inventory name (e.g. Ubuntu 64-bit on live host)."""
    try:
        resolved = VMResolver.resolve_vmx("Ubuntu 64-bit")
        assert resolved.is_file()
        assert resolved.suffix.lower() == ".vmx"
    except VMwareMCPError:
        pytest.skip("Ubuntu 64-bit not present in live inventory.")


def test_resolve_non_existent():
    """Verify that resolving a non-existent identifier raises structured error."""
    with pytest.raises(VMwareMCPError) as exc_info:
        VMResolver.resolve_vmx("NonExistentVM_123456789")
    assert exc_info.value.code == "ERR_VM_NOT_FOUND"
    assert "could not be located" in exc_info.value.message
