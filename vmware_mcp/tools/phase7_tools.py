"""
MCP Tools for Autonomous VMware Workflows and Multi-Subsystem Diagnostics (Phase 7).
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.diagnostics.folder_analyzer import VMFolderAnalyzer
from vmware_mcp.diagnostics.host_diagnostics import HostVirtualizationDiagnostics
from vmware_mcp.diagnostics.log_analyzer import VMwareLogAnalyzer
from vmware_mcp.diagnostics.network_diagnostics import VMNetworkDiagnostics
from vmware_mcp.diagnostics.vm_reporter import VMComprehensiveReporter
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.workflow.orchestrator import WorkflowOrchestrator


def register_phase7_tools(server: Any) -> None:
    """Register Autonomous Workflows and Deep Diagnostics tools."""

    # ==========================================
    # WORKFLOW ENGINE TOOLS
    # ==========================================

    @server.tool(
        name="workflow_clone_and_reconfigure",
        description="Autonomous workflow: Clones an existing VM (full or linked) and applies hardware reconfigurations with postcondition verification.",
    )
    async def workflow_clone_and_reconfigure(
        source_identifier: str = Field(description="Source VM display name, UUID, or .vmx path"),
        new_vm_name: str = Field(description="Name for new cloned virtual machine"),
        clone_type: str = Field(default="full", description="Clone mode: 'full' or 'linked'"),
        new_cpus: Optional[int] = Field(default=None, description="Optional new vCPU count"),
        new_memory_mb: Optional[int] = Field(default=None, description="Optional new RAM in Megabytes"),
        new_network_type: Optional[str] = Field(default=None, description="Optional new network mode: 'nat', 'bridged', 'hostonly'"),
    ) -> Dict[str, Any]:
        """Clone and reconfigure VM workflow."""
        start = time.perf_counter()
        params = {"source": source_identifier, "new_name": new_vm_name, "clone_type": clone_type}
        try:
            report = await WorkflowOrchestrator.clone_and_reconfigure(
                source_identifier=source_identifier,
                new_vm_name=new_vm_name,
                clone_type=clone_type,
                new_cpus=new_cpus,
                new_memory_mb=new_memory_mb,
                new_network_type=new_network_type,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_clone_and_reconfigure", params, duration, report.success, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_clone_and_reconfigure", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="workflow_run_in_guest_and_collect",
        description="Autonomous workflow: Powers on VM, executes command inside guest OS, and transfers generated output file back to host.",
    )
    async def workflow_run_in_guest_and_collect(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        command: str = Field(description="Command to execute inside guest"),
        guest_file_path: str = Field(description="Path to output file generated inside guest (e.g. /tmp/report.json)"),
        host_destination_path: str = Field(description="Destination file path on host"),
        args: Optional[List[str]] = Field(default=None, description="Optional command arguments"),
    ) -> Dict[str, Any]:
        """Run command in guest and collect file workflow."""
        start = time.perf_counter()
        params = {"identifier": identifier, "command": command, "guest_file": guest_file_path, "host_dest": host_destination_path}
        try:
            report = await WorkflowOrchestrator.run_in_guest_and_collect(
                identifier=identifier,
                command=command,
                guest_file_path=guest_file_path,
                host_destination_path=host_destination_path,
                args=args,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_run_in_guest_and_collect", params, duration, report.success, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_run_in_guest_and_collect", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="workflow_safe_guest_mutate",
        description="Autonomous workflow: Creates a pre-mutation safety snapshot, runs in-guest commands, and reverts snapshot on failure.",
    )
    async def workflow_safe_guest_mutate(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        mutation_name: str = Field(description="Descriptive name for the operation (e.g. 'kernel_update', 'config_edit')"),
        command: str = Field(description="Command or script to execute inside guest"),
        args: Optional[List[str]] = Field(default=None, description="Optional command arguments"),
        rollback_on_failure: bool = Field(default=True, description="Automatically revert to snapshot if command exits non-zero"),
    ) -> Dict[str, Any]:
        """Safe in-guest mutation workflow."""
        start = time.perf_counter()
        params = {"identifier": identifier, "mutation_name": mutation_name, "command": command}
        try:
            report = await WorkflowOrchestrator.safe_guest_mutate(
                identifier=identifier,
                mutation_name=mutation_name,
                command=command,
                args=args,
                rollback_on_failure=rollback_on_failure,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_safe_guest_mutate", params, duration, report.success, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_safe_guest_mutate", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="workflow_install_guest_software",
        description="Autonomous workflow: Detects guest package manager (apt, dnf, pacman, winget) and installs packages with verification.",
    )
    async def workflow_install_guest_software(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        packages: List[str] = Field(description="List of package names to install (e.g. ['nginx', 'curl', 'git'])"),
    ) -> Dict[str, Any]:
        """Install software in guest workflow."""
        start = time.perf_counter()
        params = {"identifier": identifier, "packages": packages}
        try:
            report = await WorkflowOrchestrator.install_guest_software(
                identifier=identifier,
                packages=packages,
            )
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_install_guest_software", params, duration, report.success, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_install_guest_software", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="workflow_recover_failed_install",
        description="Autonomous workflow: Detects interrupted or failed VM installations, purges stale locks, and resets installer media.",
    )
    async def workflow_recover_failed_install(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Recover failed installation workflow."""
        start = time.perf_counter()
        params = {"identifier": identifier}
        try:
            report = await WorkflowOrchestrator.recover_failed_install(identifier=identifier)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_recover_failed_install", params, duration, report.success, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("workflow_recover_failed_install", params, duration, False, error={"message": str(e)})
            raise

    # ==========================================
    # DEEP DIAGNOSTICS TOOLS
    # ==========================================

    @server.tool(
        name="diagnose_vm_logs",
        description="Analyze vmware.log / mksSandbox.log for hypervisor crashes, WHP coexistence, storage locks, and failure patterns.",
    )
    async def diagnose_vm_logs(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        max_lines: int = Field(default=3000, description="Maximum recent log lines to audit"),
    ) -> Dict[str, Any]:
        """Diagnose VM logs."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            log_file = vmx_path.parent / "vmware.log"
            report = VMwareLogAnalyzer.analyze_log(log_file, max_lines=max_lines)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_vm_logs", {"identifier": identifier}, duration, True, {"errors": report.error_count})
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_vm_logs", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="diagnose_inspect_vm_folder",
        description="Inspect a VM directory on host disk, explaining every file's role, measuring disk footprints, and finding stale locks.",
    )
    async def diagnose_inspect_vm_folder(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Inspect VM directory on disk."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            report = await VMFolderAnalyzer.inspect_folder(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_inspect_vm_folder", {"identifier": identifier}, duration, True, {"total_gb": report.total_size_gb})
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_inspect_vm_folder", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="diagnose_full_vm_report",
        description="Generate a complete multi-subsystem diagnostic audit of a virtual machine (combines VMX, hardware, storage chains, network, and logs).",
    )
    async def diagnose_full_vm_report(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Generate comprehensive VM audit report."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            report = await VMComprehensiveReporter.generate_report(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_full_vm_report", {"identifier": identifier}, duration, True, {"health": report.overall_health})
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_full_vm_report", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="diagnose_vm_network",
        description="Diagnose why a virtual machine cannot access the network or internet, performing root-cause analysis across VMX, services, and DHCP.",
    )
    async def diagnose_vm_network(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Diagnose VM network issues."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            report = await VMNetworkDiagnostics.diagnose(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_vm_network", {"identifier": identifier}, duration, True, {"healthy": report.is_healthy})
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_vm_network", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="diagnose_host_virtualization",
        description="Audit host platform virtualization health: Hyper-V/WHP coexistence, VMware services, and disk capacity on storage drives.",
    )
    async def diagnose_host_virtualization() -> Dict[str, Any]:
        """Audit host virtualization platform."""
        start = time.perf_counter()
        try:
            report = HostVirtualizationDiagnostics.diagnose()
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_host_virtualization", {}, duration, True, {"healthy": report.healthy})
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("diagnose_host_virtualization", {}, duration, False, error={"message": str(e)})
            raise
