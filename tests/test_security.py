"""
Unit and Integration Tests for Phase 8 Security Hardening and Guardrails.
Verifies read-only mode, confirmation gates, path traversal defenses, DOS device rejection,
command execution whitelisting, and secret redaction.
"""

from pathlib import Path
import tempfile
import pytest

from vmware_mcp.config import VMwareMCPConfig, reset_config
from vmware_mcp.exceptions import (
    VMwareConfirmationRequiredError,
    VMwarePathTraversalError,
    VMwareReadOnlyError,
    VMwareSecurityError,
)
from vmware_mcp.security.host_guard import HostGuard
from vmware_mcp.security.path_guard import PathGuard
from vmware_mcp.security.permissions import OperationType, PermissionController
from vmware_mcp.security.redactor import SecretRedactor
from vmware_mcp.vm.provision import ProvisioningEngine


def test_permission_controller_read_only_mode():
    """Verify that read-only mode blocks mutating and destructive operations."""
    reset_config(VMwareMCPConfig(read_only_mode=True))

    # Read operation allowed
    PermissionController.check_permission("get_info", OperationType.READ)

    # Mutation blocked
    with pytest.raises(VMwareReadOnlyError) as exc_mutate:
        PermissionController.check_permission("power_on", OperationType.MUTATE)
    assert exc_mutate.value.code == "ERR_READ_ONLY_MODE"
    assert "READ-ONLY" in exc_mutate.value.message

    # Destructive blocked
    with pytest.raises(VMwareReadOnlyError) as exc_destruct:
        PermissionController.check_permission("delete_vm", OperationType.DESTRUCTIVE, confirmation_token="CONFIRM_DELETE")
    assert exc_destruct.value.code == "ERR_READ_ONLY_MODE"

    reset_config()  # Restore default


def test_permission_controller_confirmation_required():
    """Verify destructive operations enforce explicit confirmation tokens."""
    reset_config(VMwareMCPConfig(read_only_mode=False, require_confirmation_for_destructive=True))

    # Destructive without confirmation raises error
    with pytest.raises(VMwareConfirmationRequiredError) as exc_conf:
        PermissionController.check_permission("delete_vm", OperationType.DESTRUCTIVE, confirmation_token=None)
    assert exc_conf.value.code == "ERR_CONFIRMATION_REQUIRED"

    # Destructive with incorrect token raises error
    with pytest.raises(VMwareConfirmationRequiredError):
        PermissionController.check_permission("delete_vm", OperationType.DESTRUCTIVE, confirmation_token="wrong_token")

    # Destructive with correct token succeeds
    PermissionController.check_permission("delete_vm", OperationType.DESTRUCTIVE, confirmation_token="CONFIRM_DELETE")

    reset_config()


def test_path_guard_null_byte_rejection():
    """Verify rejection of null-byte poison attacks."""
    with pytest.raises(VMwareSecurityError) as exc_info:
        PathGuard.sanitize_path("C:\\Virtual Machines\\Ubuntu\x00.vmx")
    assert exc_info.value.code == "ERR_NULL_BYTE_DETECTED"


def test_path_guard_reserved_dos_device_names():
    """Verify rejection of reserved Windows DOS device names."""
    reserved_samples = ["CON", "NUL.txt", "aux.vmx", "COM1", "lpt3.vmdk"]
    for sample in reserved_samples:
        with pytest.raises(VMwareSecurityError) as exc_info:
            PathGuard.sanitize_path(f"C:\\Virtual Machines\\{sample}")
        assert exc_info.value.code == "ERR_RESERVED_DEVICE_NAME"


def test_path_guard_directory_traversal():
    """Verify containment check detects and blocks path traversal outside allowed roots."""
    with tempfile.TemporaryDirectory() as temp_dir:
        allowed_root = Path(temp_dir) / "AllowedVMs"
        allowed_root.mkdir()

        reset_config(VMwareMCPConfig(
            enforce_path_containment=True,
            allowed_roots=[str(allowed_root)],
        ))

        # Path inside allowed root passes
        inside_path = allowed_root / "MyVM" / "MyVM.vmx"
        inside_path.parent.mkdir()
        inside_path.write_text("config = 1")
        validated = PathGuard.validate_contained_path(inside_path, allowed_roots=[str(allowed_root)])
        assert validated == inside_path.resolve()

        # Path outside allowed root raises traversal error
        outside_path = Path("C:/Windows/System32/drivers/etc/hosts")
        with pytest.raises(VMwarePathTraversalError) as exc_info:
            PathGuard.validate_contained_path(outside_path, allowed_roots=[str(allowed_root)])
        assert exc_info.value.code == "ERR_PATH_TRAVERSAL"

    reset_config()


def test_path_guard_vm_directory_containment():
    """Verify target file must reside strictly inside designated VM directory."""
    with tempfile.TemporaryDirectory() as temp_dir:
        vm_dir = Path(temp_dir) / "Ubuntu"
        vm_dir.mkdir()
        vm_file = vm_dir / "Ubuntu.vmx"

        # Valid containment
        res = PathGuard.validate_vm_directory_containment(vm_file, vm_dir)
        assert res == vm_file.resolve()

        # Outside containment
        rogue_file = Path(temp_dir) / "OtherVM" / "danger.vmdk"
        with pytest.raises(VMwareSecurityError) as exc_info:
            PathGuard.validate_vm_directory_containment(rogue_file, vm_dir)
        assert exc_info.value.code == "ERR_UNSAFE_VM_CONTAINMENT"


def test_host_guard_authorized_binaries():
    """Verify host binary execution authorization whitelist."""
    # Whitelisted binaries pass
    HostGuard.validate_command_binary("C:\\Program Files (x86)\\VMware\\VMware Workstation\\vmrun.exe")
    HostGuard.validate_command_binary("vmcli.exe")
    HostGuard.validate_command_binary("python.exe")

    # Unsanctioned binary raises error
    with pytest.raises(VMwareSecurityError) as exc_info:
        HostGuard.validate_command_binary("C:\\Windows\\System32\\nc.exe")
    assert exc_info.value.code == "ERR_UNAUTHORIZED_HOST_EXECUTION"


def test_secret_redactor_payloads():
    """Verify secret redaction across nested dictionaries, private keys, and auth headers."""
    payload = {
        "vm_name": "Ubuntu_Prod",
        "guest_password": "supersecretpassword123",
        "nested": {
            "api_token": "bearer_abc123xyz",
            "safe_value": 42,
        },
        "items": [
            {"ssh_key": "-----BEGIN RSA PRIVATE KEY-----\nMIIEowIBAAKCAQEA...\n-----END RSA PRIVATE KEY-----"},
            "Header: Basic YWRtaW46cGFzc3dvcmQ=",
        ],
    }

    sanitized = SecretRedactor.redact(payload)

    assert sanitized["vm_name"] == "Ubuntu_Prod"
    assert sanitized["guest_password"] == "[REDACTED]"
    assert sanitized["nested"]["api_token"] == "[REDACTED]"
    assert sanitized["nested"]["safe_value"] == 42
    assert sanitized["items"][0]["ssh_key"] == "[REDACTED]"
    assert "Basic [REDACTED]" in sanitized["items"][1]


@pytest.mark.asyncio
async def test_protected_critical_root_deletion():
    """Verify refusal to delete system or home roots during VM deletion."""
    with pytest.raises(VMwareSecurityError) as exc_info:
        # Fake VMX pointing directly to system root parent
        fake_root_vmx = Path("C:/Windows/fake.vmx")
        await ProvisioningEngine.delete_vm(fake_root_vmx, confirm_destruction=True, target_name_match="fake")
    assert exc_info.value.code == "ERR_PROTECTED_ROOT_DELETION"
