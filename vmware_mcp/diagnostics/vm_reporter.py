"""
Comprehensive Multi-Subsystem Diagnostic Reporter for Virtual Machines.
Combines VMX, hardware topology, VMDK chains, snapshot hierarchy, disk folders, and log analytics into a unified audit.
"""

from pathlib import Path
from typing import Any, Dict, List

from vmware_mcp.diagnostics.folder_analyzer import VMFolderAnalyzer
from vmware_mcp.diagnostics.log_analyzer import VMwareLogAnalyzer
from vmware_mcp.diagnostics.models import FullVMDiagnosticReport
from vmware_mcp.diagnostics.network_diagnostics import VMNetworkDiagnostics
from vmware_mcp.storage.chain_validator import DiskChainValidator
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser


class VMComprehensiveReporter:
    """Produces unified end-to-end diagnostics for a virtual machine."""

    @classmethod
    async def generate_report(cls, vmx_path: Path) -> FullVMDiagnosticReport:
        """Run complete diagnostic audit across all subsystems for target VM."""
        norm_vmx = vmx_path.resolve()
        entries = VMXParser.parse_file(norm_vmx)
        vm_name = entries.get("displayName", norm_vmx.stem)

        # 1. State
        state = await StateInspector.inspect(norm_vmx)

        # 2. Hardware Summary
        hw_summary: Dict[str, Any] = {
            "cpus": int(entries.get("numvcpus", 1)),
            "cores_per_socket": int(entries.get("cpuid.coresPerSocket", 1)),
            "memory_mb": int(entries.get("memsize", 1024)),
            "firmware": entries.get("firmware", "bios"),
            "secure_boot": entries.get("uefi.secureboot.enabled", "FALSE").upper() == "TRUE",
            "virtual_hw_version": entries.get("virtualHW.version", "22"),
            "guest_os": entries.get("guestOS", "unknown"),
        }

        # 3. Storage & Chains
        storage_summary: Dict[str, Any] = {"disks": [], "chain_issues": []}
        for k, v in entries.items():
            if k.endswith(".filename") and v.lower().endswith(".vmdk"):
                disk_path = norm_vmx.parent / v if not Path(v).is_absolute() else Path(v)
                storage_summary["disks"].append({"node": k[:-9], "file": v, "exists": disk_path.is_file()})
                if disk_path.is_file():
                    try:
                        chain = DiskChainValidator.build_chain(disk_path)
                        if not chain.is_valid:
                            storage_summary["chain_issues"].extend(chain.issues)
                    except Exception:
                        pass

        # 4. Folder Inspection
        folder_rep = await VMFolderAnalyzer.inspect_folder(norm_vmx)

        # 5. Network Diagnosis
        net_rep = await VMNetworkDiagnostics.diagnose(norm_vmx)

        # 6. Log Analysis
        log_file = norm_vmx.parent / "vmware.log"
        log_rep = VMwareLogAnalyzer.analyze_log(log_file)

        # 7. Evaluate Health & Summary
        actionable: List[str] = []
        actionable.extend(net_rep.issues)
        actionable.extend(storage_summary["chain_issues"])
        if folder_rep.stale_locks:
            actionable.append(f"Stale locks present on disk: {', '.join(folder_rep.stale_locks)}")
        if log_rep.error_count > 0:
            actionable.append(f"{log_rep.error_count} error events recorded in vmware.log")

        if len(storage_summary["chain_issues"]) > 0 or (state.power_state != "on" and len(folder_rep.stale_locks) > 0):
            overall = "CRITICAL"
        elif len(actionable) > 0:
            overall = "DEGRADED"
        else:
            overall = "HEALTHY"

        return FullVMDiagnosticReport(
            vm_name=vm_name,
            vmx_path=str(norm_vmx),
            power_state=state.power_state,
            hardware=hw_summary,
            storage=storage_summary,
            networking=net_rep,
            folder=folder_rep,
            recent_logs=log_rep,
            overall_health=overall,
            actionable_summary=actionable,
        )
