"""
Unit Tests for Windows Services Inspector (vmware_mcp.discovery.services).
"""

from vmware_mcp.discovery.services import ServiceDetector, VMwareServiceInfo


def test_query_active_service():
    """Verify querying an active VMware service on the host."""
    info = ServiceDetector.query_service("VMAuthdService", "VMware Authorization Service", True)
    assert isinstance(info, VMwareServiceInfo)
    assert info.service_name == "VMAuthdService"
    assert info.status in ("RUNNING", "STOPPED")


def test_query_non_existent_service():
    """Verify handling of completely non-existent service."""
    info = ServiceDetector.query_service("FakeNonExistentServiceXYZ", "Fake", False)
    assert info.status in ("NOT_INSTALLED", "QUERY_ERROR", "FAILED 1060")
    assert info.is_running is False


def test_list_all_vmware_services():
    """Verify querying all recognized VMware services."""
    services = ServiceDetector.list_vmware_services()
    assert len(services) >= 4

    service_names = [s.service_name for s in services]
    assert "VMAuthdService" in service_names
    assert "VMnetDHCP" in service_names
    assert "VMware NAT Service" in service_names

    # Check that at least one essential service is running on this active system
    running_services = [s for s in services if s.is_running]
    assert len(running_services) > 0
