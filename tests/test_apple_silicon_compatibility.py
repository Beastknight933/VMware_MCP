"""
Unit Tests for Apple Silicon (ARM64) vs Intel (x86_64) Architecture Compatibility.
Verifies ArchitectureValidator, hardware boundary enforcement, and integration
with LifecycleEngine and ProvisioningEngine.
"""

from pathlib import Path
import pytest
from unittest.mock import AsyncMock, MagicMock, patch

from vmware_mcp.exceptions import VMwareArchitectureIncompatibleError
from vmware_mcp.hypervisor.architecture import ArchitectureValidator
from vmware_mcp.vm.lifecycle import LifecycleEngine
from vmware_mcp.vm.provision import ProvisioningEngine
from vmware_mcp.vmx.parser import VMXParser


# ==============================================================================
# 1. Architecture Detection from VMX
# ==============================================================================

def test_detect_arm64_guest_architecture(tmp_path):
    """Verify detecting ARM64 guest OS from VMX configuration."""
    vmx_file = tmp_path / "UbuntuARM.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Ubuntu ARM64",
        "guestOS": "ubuntu-arm64",
        "virtualHW.architecture": "arm64",
    })

    arch = ArchitectureValidator.detect_vm_architecture(vmx_file)
    assert arch == "arm64"


def test_detect_x86_guest_architecture(tmp_path):
    """Verify detecting x86_64 guest OS from VMX configuration."""
    vmx_file = tmp_path / "Windows10x64.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Windows 10 Pro",
        "guestOS": "windows9-64",
    })

    arch = ArchitectureValidator.detect_vm_architecture(vmx_file)
    assert arch == "x86_64"


# ==============================================================================
# 2. Hardware Compatibility Validation
# ==============================================================================

def test_apple_silicon_host_rejects_x86_vm(tmp_path):
    """
    CRITICAL: Verify that an Apple Silicon (ARM64) host running VMware Fusion
    rejects an x86/x64 guest VM with ERR_ARCHITECTURE_INCOMPATIBLE.
    """
    vmx_file = tmp_path / "LegacyUbuntu.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Legacy Ubuntu x86",
        "guestOS": "ubuntu-64",
    })

    with pytest.raises(VMwareArchitectureIncompatibleError) as exc_info:
        ArchitectureValidator.validate_compatibility(vmx_file, host_arch="arm64")

    err = exc_info.value
    assert err.code == "ERR_ARCHITECTURE_INCOMPATIBLE"
    assert err.category == "ARCHITECTURE"
    assert err.details["host_arch"] == "arm64"
    assert err.details["vm_arch"] == "x86_64"
    assert "Apple Silicon" in err.remediation


def test_apple_silicon_host_allows_arm64_vm(tmp_path):
    """Verify Apple Silicon host cleanly allows ARM64 virtual machines."""
    vmx_file = tmp_path / "Windows11ARM.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Windows 11 ARM",
        "guestOS": "windows11-arm64",
    })

    # Should not raise exception
    ArchitectureValidator.validate_compatibility(vmx_file, host_arch="arm64")


def test_x86_host_rejects_arm64_vm(tmp_path):
    """Verify x86_64 host rejects ARM64 virtual machine."""
    vmx_file = tmp_path / "UbuntuARM.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Ubuntu ARM",
        "guestOS": "ubuntu-arm64",
    })

    with pytest.raises(VMwareArchitectureIncompatibleError) as exc_info:
        ArchitectureValidator.validate_compatibility(vmx_file, host_arch="x86_64")

    assert exc_info.value.code == "ERR_ARCHITECTURE_INCOMPATIBLE"
    assert exc_info.value.details["host_arch"] == "x86_64"
    assert exc_info.value.details["vm_arch"] == "arm64"


# ==============================================================================
# 3. Integration with LifecycleEngine.power_on
# ==============================================================================

@pytest.mark.asyncio
async def test_lifecycle_power_on_blocks_incompatible_architecture(tmp_path):
    """Verify LifecycleEngine.power_on checks architecture before hypervisor invocation."""
    vmx_file = tmp_path / "IncompatibleVM.vmx"
    VMXParser.write_file(vmx_file, {
        "displayName": "Incompatible x86 VM",
        "guestOS": "windows8-64",
    })

    from vmware_mcp.host import set_host_adapter
    from vmware_mcp.host.darwin import DarwinHostAdapter
    darwin_host = DarwinHostAdapter()

    set_host_adapter(darwin_host)
    try:
        with patch("platform.machine", return_value="arm64"):
            with pytest.raises(VMwareArchitectureIncompatibleError) as exc_info:
                await LifecycleEngine.power_on(vmx_file)

            assert exc_info.value.code == "ERR_ARCHITECTURE_INCOMPATIBLE"
    finally:
        set_host_adapter(None)


# ==============================================================================
# 4. Integration with ProvisioningEngine.create_vm
# ==============================================================================

@pytest.mark.asyncio
async def test_provisioning_create_vm_blocks_x86_on_apple_silicon(tmp_path):
    """Verify ProvisioningEngine.create_vm blocks non-ARM guest on Apple Silicon."""
    from vmware_mcp.host import set_host_adapter
    from vmware_mcp.host.darwin import DarwinHostAdapter
    darwin_host = DarwinHostAdapter()

    set_host_adapter(darwin_host)
    try:
        with patch("platform.machine", return_value="arm64"):
            with pytest.raises(VMwareArchitectureIncompatibleError) as exc_info:
                await ProvisioningEngine.create_vm(
                    name="BadArchVM",
                    guest_os="ubuntu-64",  # Incompatible with ARM64
                    target_dir=tmp_path,
                )

            assert exc_info.value.code == "ERR_ARCHITECTURE_INCOMPATIBLE"
    finally:
        set_host_adapter(None)
