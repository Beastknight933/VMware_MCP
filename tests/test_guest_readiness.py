"""
Unit Tests for Guest Readiness and Missing Prerequisites Discovery.
"""

from pathlib import Path
import pytest

from vmware_mcp.guest.readiness import GuestReadinessChecker


SAMPLE_OFFLINE_VMX = """config.version = "8"
virtualHW.version = "21"
displayName = "OfflineReadinessVM"
guestOS = "ubuntu-64"
memsize = "2048"
numvcpus = "2"
"""


@pytest.fixture
def offline_vmx(tmp_path: Path) -> Path:
    vmx = tmp_path / "offline_vm.vmx"
    vmx.write_text(SAMPLE_OFFLINE_VMX, encoding="utf-8")
    return vmx


@pytest.mark.asyncio
async def test_offline_vm_readiness(offline_vmx: Path):
    """Verify offline VM correctly identifies powered-off status and supplies remediation."""
    report = await GuestReadinessChecker.check_readiness(offline_vmx)
    assert report.is_ready_for_interaction is False
    assert report.power_state == "off"
    assert report.tools_running is False
    assert len(report.missing_prerequisites) >= 1
    assert any("powered" in m.lower() for m in report.missing_prerequisites)
    assert len(report.remediation_steps) >= 1
    assert any("vm_power_on" in r for r in report.remediation_steps)
