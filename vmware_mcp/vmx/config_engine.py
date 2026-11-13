"""
Structured VMX Configuration Engine with Validation, Dry-Run Previews, and dictTool Integration.
"""

from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
import shutil
from typing import Any, Dict, List, Optional, Tuple

from vmware_mcp.exceptions import VMwareMCPError, VMwareSecurityError
from vmware_mcp.logging import logger
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.dict_tool import dict_tool
from vmware_mcp.vmx.parser import VMXParser


@dataclass
class ChangeEntry:
    """Represents an individual configuration key modification."""

    key: str
    old_value: Optional[str]
    new_value: Optional[str]
    action: str  # "update", "add", "remove", "unchanged"


@dataclass
class ChangePreviewResult:
    """Result of a dry-run or applied configuration change."""

    vmx_path: str
    applied: bool
    dry_run: bool
    valid: bool
    changes: List[ChangeEntry]
    warnings: List[str]
    errors: List[str]
    backup_path: Optional[str] = None
    verification: Optional[Dict[str, bool]] = None

    def to_dict(self) -> Dict[str, Any]:
        return {
            "vmx_path": self.vmx_path,
            "applied": self.applied,
            "dry_run": self.dry_run,
            "valid": self.valid,
            "changes": [c.__dict__ for c in self.changes],
            "warnings": self.warnings,
            "errors": self.errors,
            "backup_path": self.backup_path,
            "verification": self.verification,
        }


class VMXConfigEngine:
    """
    Intelligent VMX mutation engine that never blindly rewrites configuration files,
    uses dictTool.exe for atomic updates, enforces device relationships, and verifies results.
    """

    OFFLINE_ONLY_KEYS = {
        "firmware",
        "virtualhw.version",
        "uefi.secureboot.enabled",
        "vtpm.present",
        "scsi0.virtualdev",
        "scsi1.virtualdev",
        "scsi2.virtualdev",
        "scsi3.virtualdev",
        "sata0.present",
        "nvme0.present",
        "ide0.present",
        "ide1.present",
    }

    @classmethod
    def create_backup(cls, vmx_path: Path) -> Path:
        """Create an automatic timestamped configuration backup before mutation."""
        ts = datetime.now(timezone.utc).strftime("%Y%m%d_%H%M%S")
        backup_dir = vmx_path.parent / "backups"
        try:
            backup_dir.mkdir(parents=True, exist_ok=True)
            backup_file = backup_dir / f"{vmx_path.stem}_{ts}.vmx.bak"
            shutil.copy2(vmx_path, backup_file)
        except OSError:
            # Fallback to local .bak
            backup_file = vmx_path.with_suffix(".vmx.bak")
            shutil.copy2(vmx_path, backup_file)

        logger.debug(f"Created configuration backup at: {backup_file}")
        return backup_file

    @classmethod
    def validate_changes(
        cls,
        current_entries: Dict[str, str],
        proposed_changes: Dict[str, Optional[str]],
        power_state: str,
    ) -> Tuple[bool, List[str], List[str]]:
        """
        Validate proposed configuration changes against power state and device dependencies.

        Returns:
            (is_valid, errors, warnings)
        """
        errors: List[str] = []
        warnings: List[str] = []

        is_running = power_state == "on"

        # 1. Power-state restrictions
        if is_running:
            for key in proposed_changes.keys():
                key_lower = key.lower()

                # Offline-only key modification check
                if any(key_lower == off_k or key_lower.startswith(f"{off_k}.") for off_k in cls.OFFLINE_ONLY_KEYS):
                    errors.append(f"Setting '{key}' cannot be modified while virtual machine is powered on. Power off VM first.")

                # Hot-add CPU check
                if key_lower == "numvcpus":
                    hotadd = current_entries.get("vcpu.hotadd", "FALSE").upper() == "TRUE"
                    if not hotadd:
                        errors.append("CPU count cannot be modified while VM is running (vcpu.hotadd is not enabled).")
                    else:
                        new_val = int(proposed_changes[key] or "0")
                        curr_val = int(current_entries.get("numvcpus", "1"))
                        if new_val < curr_val:
                            errors.append(f"Hot-CPU reduction ({curr_val} -> {new_val}) is unsupported on VMware Workstation.")

                # Hot-add RAM check
                if key_lower == "memsize":
                    hotadd = current_entries.get("mem.hotadd", "FALSE").upper() == "TRUE"
                    if not hotadd:
                        errors.append("Memory size cannot be modified while VM is running (mem.hotadd is not enabled).")
                    else:
                        new_val = int(proposed_changes[key] or "0")
                        curr_val = int(current_entries.get("memsize", "1024"))
                        if new_val < curr_val:
                            errors.append(f"Hot-Memory reduction ({curr_val}MB -> {new_val}MB) is unsupported on VMware Workstation.")

        # 2. CPU Topology validation
        merged = current_entries.copy()
        for k, v in proposed_changes.items():
            if v is None and k in merged:
                del merged[k]
            elif v is not None:
                merged[k] = v

        try:
            total_vcpus = int(merged.get("numvcpus", "1"))
            cores_per_socket = int(merged.get("cpuid.coresPerSocket", "1"))
            if total_vcpus <= 0:
                errors.append(f"numvcpus must be a positive integer, got {total_vcpus}.")
            if cores_per_socket <= 0:
                errors.append(f"cpuid.coresPerSocket must be a positive integer, got {cores_per_socket}.")
            if cores_per_socket > total_vcpus:
                errors.append(f"coresPerSocket ({cores_per_socket}) cannot exceed total vCPUs ({total_vcpus}).")
            elif total_vcpus % cores_per_socket != 0:
                errors.append(f"Total vCPUs ({total_vcpus}) must be cleanly divisible by coresPerSocket ({cores_per_socket}).")
        except ValueError:
            errors.append("numvcpus and cpuid.coresPerSocket must be valid integers.")

        # 3. Memory size validation
        try:
            memsize = int(merged.get("memsize", "1024"))
            if memsize < 4:
                errors.append(f"memsize ({memsize}MB) must be at least 4MB.")
            elif memsize % 4 != 0:
                warnings.append(f"memsize ({memsize}MB) is recommended to be a multiple of 4MB.")
            if memsize > 131072:  # 128 GB
                warnings.append(f"memsize ({memsize}MB) exceeds standard recommended host RAM.")
        except ValueError:
            errors.append("memsize must be a valid integer.")

        # 4. Storage controller dependency check
        for k, v in proposed_changes.items():
            k_lower = k.lower()
            # If attaching a disk, ensure controller is enabled
            if (":0" in k_lower or ":1" in k_lower or ":2" in k_lower or ":3" in k_lower) and k_lower.endswith(".filename"):
                controller = k.split(":")[0]
                ctrl_present = merged.get(f"{controller}.present", "FALSE").upper() == "TRUE"
                if not ctrl_present:
                    warnings.append(f"Attaching device to '{controller}' will require '{controller}.present' to be set to TRUE.")

        is_valid = len(errors) == 0
        return is_valid, errors, warnings

    @classmethod
    async def apply_changes(
        cls,
        vmx_path: Path,
        changes: Dict[str, Optional[str]],
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Preview or apply key-value updates to the VMX configuration safely.

        Args:
            vmx_path: Target .vmx file.
            changes: Dict of key -> value. (Setting value=None removes the key).
            dry_run: If True, simulates changes without writing to disk.
            force: If True, bypasses non-fatal validation errors.
        """
        norm_path = vmx_path.resolve()
        if not norm_path.is_file():
            raise FileNotFoundError(f"VMX file does not exist: {norm_path}")

        if not dry_run:
            from vmware_mcp.security.permissions import OperationType, PermissionController
            PermissionController.check_permission("vmx_apply_changes", OperationType.MUTATE)

        current_entries = VMXParser.parse_file(norm_path)
        state = await StateInspector.inspect(norm_path)

        # Build detailed diff list
        change_entries: List[ChangeEntry] = []
        for key, new_val in changes.items():
            old_val = current_entries.get(key)
            if new_val is None:
                if old_val is not None:
                    change_entries.append(ChangeEntry(key=key, old_value=old_val, new_value=None, action="remove"))
                else:
                    change_entries.append(ChangeEntry(key=key, old_value=None, new_value=None, action="unchanged"))
            elif old_val is None:
                change_entries.append(ChangeEntry(key=key, old_value=None, new_value=new_val, action="add"))
            elif str(old_val).strip('"') != str(new_val).strip('"'):
                change_entries.append(ChangeEntry(key=key, old_value=old_val, new_value=new_val, action="update"))
            else:
                change_entries.append(ChangeEntry(key=key, old_value=old_val, new_value=new_val, action="unchanged"))

        # Run Validation
        is_valid, errors, warnings = cls.validate_changes(current_entries, changes, state.power_state)

        if not is_valid and not force and not dry_run:
            raise VMwareMCPError(
                message=f"Configuration validation failed with {len(errors)} error(s): {'; '.join(errors)}",
                code="ERR_CONFIG_VALIDATION_FAILED",
                category="CONFIGURATION",
                details={"errors": errors, "warnings": warnings, "changes": [c.__dict__ for c in change_entries]},
                remediation="Correct invalid parameters or pass dry_run=True to inspect issues.",
            )

        if dry_run:
            logger.debug(f"Dry-run change preview generated for {norm_path.name}: {len(change_entries)} entries")
            return ChangePreviewResult(
                vmx_path=str(norm_path),
                applied=False,
                dry_run=True,
                valid=is_valid,
                changes=change_entries,
                warnings=warnings,
                errors=errors,
            )

        # Create Backup
        backup_file = cls.create_backup(norm_path)

        # Apply using dictTool as first-class engine, or atomic fallback
        verification_results: Dict[str, bool] = {}

        if dict_tool.is_available:
            for entry in change_entries:
                if entry.action == "remove":
                    await dict_tool.remove(norm_path, entry.key)
                elif entry.action in ("add", "update") and entry.new_value is not None:
                    await dict_tool.set(norm_path, entry.key, entry.new_value)

                # Verification
                if entry.action in ("add", "update") and entry.new_value is not None:
                    queried = await dict_tool.query(norm_path, entry.key)
                    verification_results[entry.key] = queried == entry.new_value
                elif entry.action == "remove":
                    queried = await dict_tool.query(norm_path, entry.key)
                    verification_results[entry.key] = queried is None
        else:
            # Fallback to atomic file writer
            updated_entries = current_entries.copy()
            for entry in change_entries:
                if entry.action == "remove":
                    updated_entries.pop(entry.key, None)
                elif entry.action in ("add", "update") and entry.new_value is not None:
                    updated_entries[entry.key] = entry.new_value

            VMXParser.write_file(norm_path, updated_entries, make_backup=False)
            re_parsed = VMXParser.parse_file(norm_path)
            for entry in change_entries:
                if entry.action in ("add", "update"):
                    verification_results[entry.key] = re_parsed.get(entry.key) == entry.new_value
                elif entry.action == "remove":
                    verification_results[entry.key] = entry.key not in re_parsed

        logger.info(f"Successfully applied {len(change_entries)} configuration updates to {norm_path.name}")
        return ChangePreviewResult(
            vmx_path=str(norm_path),
            applied=True,
            dry_run=False,
            valid=is_valid,
            changes=change_entries,
            warnings=warnings,
            errors=errors,
            backup_path=str(backup_file),
            verification=verification_results,
        )
