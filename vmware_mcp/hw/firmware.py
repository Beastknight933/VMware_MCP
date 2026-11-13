"""
Firmware, Secure Boot, Virtual TPM, and Hardware Compatibility Management for VMware Workstation.
"""

from pathlib import Path
from typing import Optional

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.hw.models import CompatibilityConfig, FirmwareConfig, FirmwareType
from vmware_mcp.vmx.config_engine import ChangePreviewResult, VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class FirmwareManager:
    """Manages boot firmware architecture (BIOS/UEFI), Secure Boot, and virtual TPM."""

    @classmethod
    def get_firmware(cls, vmx_path: Path) -> FirmwareConfig:
        """Inspect firmware configuration of the virtual machine."""
        entries = VMXParser.parse_file(vmx_path)

        raw_firmware = entries.get("firmware", "bios").lower()
        firmware_type = FirmwareType.EFI if raw_firmware == "efi" else FirmwareType.BIOS
        secure_boot = entries.get("uefi.secureboot.enabled", "FALSE").upper() == "TRUE"
        vtpm = entries.get("vtpm.present", "FALSE").upper() == "TRUE"

        return FirmwareConfig(
            firmware=firmware_type,
            secure_boot=secure_boot,
            vtpm=vtpm,
        )

    @classmethod
    async def set_firmware(
        cls,
        vmx_path: Path,
        firmware: Optional[str] = None,
        secure_boot: Optional[bool] = None,
        vtpm: Optional[bool] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure boot firmware, Secure Boot, and vTPM.

        Args:
            vmx_path: Path to target .vmx file.
            firmware: Firmware architecture ('bios' or 'efi').
            secure_boot: Enable UEFI Secure Boot (requires firmware='efi').
            vtpm: Enable virtual Trusted Platform Module.
            dry_run: Preview changes without writing to disk.
            force: Bypass non-critical validation rules.
        """
        changes: dict[str, Optional[str]] = {}

        if firmware is not None:
            f_norm = firmware.lower().strip()
            if f_norm not in ("bios", "efi"):
                raise VMwareMCPError(
                    message=f"Invalid firmware type '{firmware}'. Must be 'bios' or 'efi'.",
                    code="ERR_INVALID_FIRMWARE",
                    category="CONFIGURATION",
                )
            changes["firmware"] = f_norm

        if secure_boot is not None:
            if secure_boot:
                current_firmware = changes.get("firmware") or cls.get_firmware(vmx_path).firmware.value
                if current_firmware != "efi":
                    if firmware is None:
                        # Automatically elevate to EFI if requesting secure boot
                        changes["firmware"] = "efi"
                    else:
                        raise VMwareMCPError(
                            message="Secure Boot requires UEFI firmware ('efi'). Cannot enable on BIOS.",
                            code="ERR_INCOMPATIBLE_FIRMWARE",
                            category="CONFIGURATION",
                        )
            changes["uefi.secureboot.enabled"] = "TRUE" if secure_boot else "FALSE"

        if vtpm is not None:
            changes["vtpm.present"] = "TRUE" if vtpm else "FALSE"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )


class CompatibilityManager:
    """Manages virtual hardware compatibility level and metadata attributes."""

    @classmethod
    def get_compatibility(cls, vmx_path: Path) -> CompatibilityConfig:
        """Retrieve virtual hardware version and guest OS metadata."""
        entries = VMXParser.parse_file(vmx_path)

        hw_version = int(entries.get("virtualhw.version", "21"))
        guest_os = entries.get("guestos")
        display_name = entries.get("displayname")
        annotation = entries.get("annotation")

        return CompatibilityConfig(
            virtual_hw_version=hw_version,
            guest_os=guest_os,
            display_name=display_name,
            annotation=annotation,
        )

    @classmethod
    async def set_compatibility(
        cls,
        vmx_path: Path,
        hw_version: Optional[int] = None,
        guest_os: Optional[str] = None,
        display_name: Optional[str] = None,
        annotation: Optional[str] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure virtual hardware version, guest OS identifier, and VM display name.

        Args:
            vmx_path: Path to target .vmx file.
            hw_version: Target virtual hardware compatibility version (e.g. 21, 22).
            guest_os: Target guest operating system identifier (e.g. 'cachyos-64', 'ubuntu-64', 'windows11-64').
            display_name: Friendly name shown in VMware Workstation UI.
            annotation: User notes or documentation string.
            dry_run: Preview changes without modifying configuration.
            force: Bypass non-critical validation rules.
        """
        changes: dict[str, Optional[str]] = {}

        if hw_version is not None:
            if hw_version < 4 or hw_version > 25:
                raise VMwareMCPError(
                    message=f"Unsupported virtual hardware version {hw_version}. Supported range is 4-25.",
                    code="ERR_INVALID_HW_VERSION",
                    category="CONFIGURATION",
                )
            changes["virtualhw.version"] = str(hw_version)

        if guest_os is not None:
            changes["guestos"] = guest_os

        if display_name is not None:
            changes["displayname"] = display_name

        if annotation is not None:
            changes["annotation"] = annotation

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )
