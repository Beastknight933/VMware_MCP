"""
Virtual Machine Directory File Inspection, Role Categorization, and Lock Detection Engine.
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.diagnostics.models import VMFolderInspectionReport
from vmware_mcp.logging import logger
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser


class VMFolderAnalyzer:
    """Explains every file in a VM folder, analyzes disk consumption, and spots stale locks."""

    FILE_ROLES: Dict[str, str] = {
        ".vmx": "Primary virtual machine configuration dictionary",
        ".vmxf": "Supplemental team and inventory metadata (XML)",
        ".vmdk": "Virtual hard disk descriptor or storage extent slice",
        ".nvram": "Virtual BIOS / UEFI non-volatile memory (NVRAM)",
        ".vmsd": "Snapshot metadata index and hierarchy tree",
        ".vmss": "Suspended virtual machine memory checkpoint file",
        ".vmem": "Virtual machine guest physical memory backing store",
        ".log": "Hypervisor runtime execution transcript",
        ".scoreboard": "MKS and hypervisor shared memory telemetry table",
        ".lck": "Active file lock directory preventing concurrent mutation",
    }

    @classmethod
    async def inspect_folder(cls, vmx_path: Path) -> VMFolderInspectionReport:
        """Inspect all files in a VM directory and report sizes, roles, and locks."""
        norm_vmx = vmx_path.resolve()
        folder = norm_vmx.parent
        vm_name = norm_vmx.stem

        try:
            entries = VMXParser.parse_file(norm_vmx)
            vm_name = entries.get("displayName", vm_name)
        except Exception:
            pass

        st = await StateInspector.inspect(norm_vmx)
        is_running = st.power_state == "on"

        files_info: List[Dict[str, Any]] = []
        total_size = 0
        snapshot_count = 0
        stale_locks: List[str] = []
        recs: List[str] = []

        for p in folder.iterdir():
            try:
                if p.is_dir():
                    if p.name.endswith(".lck"):
                        stale = not is_running
                        if stale:
                            stale_locks.append(p.name)
                        files_info.append({
                            "name": p.name,
                            "type": "directory",
                            "role": cls.FILE_ROLES.get(".lck", "Lock directory"),
                            "size_bytes": 0,
                            "is_stale_lock": stale,
                        })
                    continue

                size = p.stat().st_size
                total_size += size
                ext = p.suffix.lower()

                # Determine specific role
                role = cls.FILE_ROLES.get(ext, "Supplemental VM file")
                if ext == ".vmdk":
                    if re.search(r"-\d{6}\.vmdk$", p.name):
                        role = "Snapshot delta disk extent (redo log)"
                        snapshot_count += 1
                    elif re.search(r"-s\d{3}\.vmdk$", p.name):
                        role = "Split virtual disk storage slice (2GB max extent)"

                files_info.append({
                    "name": p.name,
                    "type": "file",
                    "extension": ext,
                    "role": role,
                    "size_bytes": size,
                    "size_mb": round(size / (1024 * 1024), 2),
                })
            except Exception as e:
                logger.debug(f"Error inspecting file {p}: {e}")

        total_gb = round(total_size / (1024 ** 3), 2)

        if stale_locks:
            recs.append(f"Found {len(stale_locks)} stale lock directories while VM is powered off ({', '.join(stale_locks)}). Remove locks if VM fails to start.")

        if snapshot_count > 3:
            recs.append(f"VM has {snapshot_count} snapshot delta disks. Consolidating snapshots will improve I/O performance and reclaim disk space.")

        return VMFolderInspectionReport(
            folder_path=str(folder),
            vm_name=vm_name,
            total_size_bytes=total_size,
            total_size_gb=total_gb,
            files=files_info,
            stale_locks=stale_locks,
            snapshot_count=snapshot_count,
            recommendations=recs,
        )
