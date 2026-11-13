"""
Unit Tests for Guest Credential Vault and Isolated Authentication Profiles.
"""

import pytest

from vmware_mcp.guest.credentials import CredentialVault, GuestCredentialProfile


@pytest.fixture(autouse=True)
def clean_vault():
    CredentialVault.clear()
    yield
    CredentialVault.clear()


def test_store_and_retrieve_guest_credentials():
    """Verify storing encrypted credentials and decrypting for execution."""
    profile = CredentialVault.store_credential(
        profile_name="cachyos_user",
        username="devuser",
        password="SuperSecretPassword123!",
        os_type="linux",
        auth_mechanism="tools",
        associated_vms=["C:\\VMs\\CachyOS\\CachyOS.vmx"],
    )

    assert profile.profile_name == "cachyos_user"
    assert profile.username == "devuser"
    assert profile.has_password is True
    # Ensure password attribute is NOT in profile model
    assert not hasattr(profile, "password")

    # Decrypt and retrieve
    cred = CredentialVault.get_credential("cachyos_user")
    assert cred is not None
    assert cred["username"] == "devuser"
    assert cred["password"] == "SuperSecretPassword123!"
    assert cred["os_type"] == "linux"


def test_vm_binding_resolution():
    """Verify credential lookup automatically resolves by VM path."""
    CredentialVault.store_credential(
        profile_name="win11_admin",
        username="Administrator",
        password="AdminPassword456!",
        os_type="windows",
        associated_vms=["C:\\Virtual Machines\\Win11\\Win11.vmx", "Windows11"],
    )

    # Lookup by VM path
    cred_by_path = CredentialVault.get_credential(vm_identifier="c:\\virtual machines\\win11\\win11.vmx")
    assert cred_by_path is not None
    assert cred_by_path["username"] == "Administrator"

    # Lookup by VM name
    cred_by_name = CredentialVault.get_credential(vm_identifier="windows11")
    assert cred_by_name is not None
    assert cred_by_name["username"] == "Administrator"


def test_redacted_listing():
    """Verify password strings are strictly excluded from list_credentials."""
    CredentialVault.store_credential(
        profile_name="secret_profile",
        username="root",
        password="TopSecretDoNotLeak789",
    )

    profiles = CredentialVault.list_credentials()
    assert len(profiles) == 1
    dump = profiles[0].model_dump()
    assert "password" not in dump
    assert "SuperSecret" not in str(dump)
    assert dump["has_password"] is True


def test_credential_removal():
    """Verify removing credential profile cleans up both vault and VM bindings."""
    CredentialVault.store_credential(
        profile_name="temp_profile",
        username="temp_user",
        password="TempPassword",
        associated_vms=["TempVM"],
    )

    assert CredentialVault.get_credential("temp_profile") is not None
    assert CredentialVault.get_credential(vm_identifier="TempVM") is not None

    removed = CredentialVault.remove_credential("temp_profile")
    assert removed is True

    assert CredentialVault.get_credential("temp_profile") is None
    assert CredentialVault.get_credential(vm_identifier="TempVM") is None
