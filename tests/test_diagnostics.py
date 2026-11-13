"""
Unit and Integration Tests for Phase 7 VMware Diagnostics Subsystem.
Verifies log parsing, folder inspection, network troubleshooting, host virtualization audits,
and overall health rating synthesis.
"""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from vmware_mcp.diagnostics.folder_analyzer import VMFolderAnalyzer
from vmware_mcp.diagnostics.host_diagnostics import HostVirtualizationDiagnostics
from vmware_mcp.diagnostics.log_analyzer import VMwareLogAnalyzer
from vmware_mcp.diagnostics.models import (
    LogAnalysisReport,
    VMFolderInspectionReport,
    VMNetworkDiagnosticReport,
)
from vmware_mcp.diagnostics.network_diagnostics import VMNetworkDiagnostics
from vmware_mcp.diagnostics.vm_reporter import VMComprehensiveReporter
from vmware_mcp.server import create_server


def test_log_analyzer_whp_and_errors(tmp_path):
    """Verify log analyzer detects WHP coexistence, errors, and generates remediation."""
    log_content = (
        "2026-11-13T10:00:00.123Z -vmx| I005: IOPL_Init: Hyper-V detected by CPUID\n"
        "2026-11-13T10:00:01.456Z -vmx| I005: Syncing WHP TSCs took 1234 us\n"
        "2026-11-13T10:00:05.789Z -vmx| W003: Disk: scsi0:0 Disk geometry mismatch\n"
        "2026-11-13T10:00:10.012Z -vmx| E001: Failed to open virtual disk: File locked\n"
    )
    log_file = tmp_path / "vmware.log"
    log_file.write_text(log_content, encoding="utf-8")

    report = VMwareLogAnalyzer.analyze_log(log_file, max_lines=100)

    assert report.total_lines == 4
    assert report.error_count == 1
    assert report.warning_count == 1
    assert report.whp_detected is True
    assert any("File locked" in f.message for f in report.findings)
    assert len(report.recommendations) > 0


def test_folder_analyzer_with_stale_locks(tmp_path):
    """Verify folder analyzer identifies file roles, footprints, and detects stale locks."""
    vmx_file = tmp_path / "TestVM.vmx"
    vmx_file.write_text('displayName = "TestVM"\n', encoding="utf-8")

    vmdk_file = tmp_path / "TestVM.vmdk"
    vmdk_file.write_bytes(b"0" * 1024)

    nvram_file = tmp_path / "TestVM.nvram"
    nvram_file.write_bytes(b"0" * 512)

    lck_dir = tmp_path / "TestVM.vmx.lck"
    lck_dir.mkdir()

    with patch("vmware_mcp.diagnostics.folder_analyzer.StateInspector.inspect", new_callable=AsyncMock) as mock_st:
        mock_state = MagicMock()
        mock_state.power_state = "off"
        mock_st.return_value = mock_state

        report = asyncio.run(VMFolderAnalyzer.inspect_folder(vmx_file))

        assert report.vm_name == "TestVM"
        assert report.folder_path == str(tmp_path)
        assert len(report.files) >= 3
        assert len(report.stale_locks) == 1
        assert "stale lock directories" in report.recommendations[0]


def test_network_diagnostics_detects_disconnected_vnic(tmp_path):
    """Verify network diagnostics flags disconnected virtual NICs."""
    vmx_file = tmp_path / "NetVM.vmx"
    vmx_file.write_text(
        'ethernet0.present = "TRUE"\n'
        'ethernet0.connectionType = "nat"\n'
        'ethernet0.startConnected = "FALSE"\n',
        encoding="utf-8",
    )

    with patch("vmware_mcp.diagnostics.network_diagnostics.VMXParser.parse_file") as mock_parse, \
         patch("vmware_mcp.diagnostics.network_diagnostics.ServiceDetector.query_service") as mock_svc:

        mock_parse.return_value = {
            "ethernet0.present": "TRUE",
            "ethernet0.connectionType": "nat",
            "ethernet0.startConnected": "FALSE",
        }
        mock_svc_info = MagicMock()
        mock_svc_info.is_running = True
        mock_svc_info.status = "RUNNING"
        mock_svc.return_value = mock_svc_info

        report = asyncio.run(VMNetworkDiagnostics.diagnose(vmx_file))

        assert report.adapter_configured is True
        assert report.start_connected is False
        assert any("startConnected = FALSE" in iss for iss in report.issues)


def test_host_virtualization_diagnostics():
    """Verify host platform virtualization audit and storage checks."""
    with patch("vmware_mcp.diagnostics.host_diagnostics.HyperVDetector.detect") as mock_hv, \
         patch("vmware_mcp.diagnostics.host_diagnostics.ServiceDetector.query_service") as mock_svc:

        mock_hv_info = MagicMock()
        mock_hv_info.is_hyperv_active = True
        mock_hv_info.whp_mode_active = True
        mock_hv.return_value = mock_hv_info

        mock_svc_info = MagicMock()
        mock_svc_info.is_running = True
        mock_svc_info.status = "RUNNING"
        mock_svc.return_value = mock_svc_info

        report = HostVirtualizationDiagnostics.diagnose()

        assert report.hyperv_active is True
        assert report.whp_mode_available is True
        assert len(report.vm_storage_volumes) > 0


def test_vm_comprehensive_reporter(tmp_path):
    """Verify comprehensive reporter integrates folder, logs, hardware and produces health rating."""
    vmx_file = tmp_path / "ReportVM.vmx"
    vmx_file.write_text('numvcpus = "2"\nmemsize = "2048"\n', encoding="utf-8")

    folder_rep = VMFolderInspectionReport(
        folder_path=str(tmp_path),
        vm_name="ReportVM",
        total_size_bytes=1024 * 1024 * 100,
        total_size_gb=0.1,
        files=[],
        stale_locks=[],
        snapshot_count=0,
        recommendations=[],
    )

    logs_rep = LogAnalysisReport(
        log_path=str(tmp_path / "vmware.log"),
        total_lines=10,
        error_count=0,
        warning_count=0,
        whp_detected=False,
        findings=[],
        recommendations=[],
    )

    net_rep = VMNetworkDiagnosticReport(
        vm_name="ReportVM",
        vmx_path=str(vmx_file),
        adapter_configured=True,
        connection_type="nat",
        start_connected=True,
        mac_address="00:50:56:11:22:33",
        assigned_ip="192.168.10.15",
        dhcp_service_running=True,
        nat_service_running=True,
        is_healthy=True,
        issues=[],
        recommendations=[],
    )

    with patch("vmware_mcp.diagnostics.vm_reporter.VMFolderAnalyzer.inspect_folder", new_callable=AsyncMock, return_value=folder_rep), \
         patch("vmware_mcp.diagnostics.vm_reporter.VMwareLogAnalyzer.analyze_log", return_value=logs_rep), \
         patch("vmware_mcp.diagnostics.vm_reporter.VMNetworkDiagnostics.diagnose", new_callable=AsyncMock, return_value=net_rep), \
         patch("vmware_mcp.diagnostics.vm_reporter.StateInspector.inspect", new_callable=AsyncMock) as mock_st, \
         patch("vmware_mcp.diagnostics.vm_reporter.VMXParser.parse_file", return_value={"numvcpus": "2", "memsize": "2048"}):

        st = MagicMock()
        st.power_state = "off"
        st.guest_os = "ubuntu-64"
        st.ip_address = None
        mock_st.return_value = st

        report = asyncio.run(VMComprehensiveReporter.generate_report(vmx_file))

        assert report.vm_name == "ReportVM"
        assert report.overall_health == "HEALTHY"
        assert report.power_state == "off"
        assert len(report.hardware) >= 2


def test_phase7_tool_registration():
    """Verify that all Phase 7 workflow and diagnostics tools are registered in the server."""
    server = create_server()
    tools = asyncio.run(server.list_tools())
    tool_names = {t.name for t in tools}

    expected_phase7_tools = {
        "workflow_clone_and_reconfigure",
        "workflow_run_in_guest_and_collect",
        "workflow_safe_guest_mutate",
        "workflow_install_guest_software",
        "workflow_recover_failed_install",
        "diagnose_vm_logs",
        "diagnose_inspect_vm_folder",
        "diagnose_full_vm_report",
        "diagnose_vm_network",
        "diagnose_host_virtualization",
    }

    for tool in expected_phase7_tools:
        assert tool in tool_names, f"Expected Phase 7 tool '{tool}' not found in registered tools"

    assert len(tool_names) >= 131
