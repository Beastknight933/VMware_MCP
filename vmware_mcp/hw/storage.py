"""
Virtual Storage Controller, Disk Attachment, Disk Creation/Expansion, and Optical Media Management.
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.filesystem import FilesystemDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.hw.models import (
    ControllerType,
    DiskDeviceConfig,
    FloppyDeviceConfig,
    OpticalDeviceConfig,
    StorageControllerConfig,
)
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vmx.config_engine import ChangePreviewResult, VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class StorageManager:
    """Manages virtual storage controllers (SCSI/SATA/NVMe/IDE), disks, ISO images, and floppy media."""

    CONTROLLER_PREFIXES = ["scsi", "sata", "nvme", "ide"]

    @classmethod
    def _get_vdiskmanager_path(cls) -> Path:
        """Locate vmware-vdiskmanager.exe executable on host."""
        install_dir = FilesystemDetector.resolve_install_directory()
        if not install_dir:
            raise VMwareMCPError(
                message="VMware installation directory could not be located.",
                code="ERR_VMWARE_NOT_FOUND",
                category="DISCOVERY",
            )
        vdisk_exe = install_dir / "vmware-vdiskmanager.exe"
        if not vdisk_exe.is_file():
            raise VMwareMCPError(
                message=f"vmware-vdiskmanager.exe not found at {vdisk_exe}",
                code="ERR_VDISKMANAGER_NOT_FOUND",
                category="DISCOVERY",
            )
        return vdisk_exe

    @classmethod
    def list_controllers(cls, vmx_path: Path) -> List[StorageControllerConfig]:
        """Enumerate all configured virtual storage controllers in the VM."""
        entries = VMXParser.parse_file(vmx_path)
        controllers: List[StorageControllerConfig] = []

        # Check standard controller ranges (up to 4 controllers per bus)
        for prefix in cls.CONTROLLER_PREFIXES:
            for i in range(4):
                ctrl_name = f"{prefix}{i}"
                is_present = entries.get(f"{ctrl_name}.present", "FALSE").upper() == "TRUE"
                vdev = entries.get(f"{ctrl_name}.virtualdev")

                # Certain controllers might be implicitly present if devices are attached
                has_devices = any(k.startswith(f"{ctrl_name}:") for k in entries.keys())

                if is_present or has_devices or vdev is not None:
                    controllers.append(
                        StorageControllerConfig(
                            controller_type=ControllerType(prefix),
                            index=i,
                            virtual_dev=vdev,
                            present=is_present or has_devices,
                        )
                    )

        return controllers

    @classmethod
    async def set_controller(
        cls,
        vmx_path: Path,
        controller_type: str,
        index: int,
        virtual_dev: Optional[str] = None,
        present: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure or add a virtual storage controller.

        Args:
            vmx_path: Target .vmx file.
            controller_type: Bus architecture ('scsi', 'sata', 'nvme', 'ide').
            index: Controller index (e.g. 0 for scsi0).
            virtual_dev: Virtual device model (e.g. 'lsilogic', 'lsisas1068', 'pvscsi' for SCSI).
            present: Whether controller is enabled.
            dry_run: Preview changes without writing to disk.
            force: Bypass non-critical validation rules.
        """
        c_type = controller_type.lower().strip()
        if c_type not in cls.CONTROLLER_PREFIXES:
            raise VMwareMCPError(
                message=f"Invalid controller type '{controller_type}'. Must be one of: {cls.CONTROLLER_PREFIXES}",
                code="ERR_INVALID_CONTROLLER_TYPE",
                category="CONFIGURATION",
            )

        ctrl_name = f"{c_type}{index}"
        changes: dict[str, Optional[str]] = {
            f"{ctrl_name}.present": "TRUE" if present else "FALSE",
        }

        if virtual_dev:
            changes[f"{ctrl_name}.virtualdev"] = virtual_dev

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    def list_disks(cls, vmx_path: Path) -> List[DiskDeviceConfig]:
        """Inspect and return all attached virtual hard disks."""
        entries = VMXParser.parse_file(vmx_path)
        disks: List[DiskDeviceConfig] = []

        # Node pattern matches: scsi0:0, sata0:1, nvme0:0, ide1:0, etc.
        node_pattern = re.compile(r"^((?:scsi|sata|nvme|ide)\d+:\d+)\.filename$", re.IGNORECASE)

        for key, filename in entries.items():
            match = node_pattern.match(key)
            if match:
                node = match.group(1).lower()
                dev_type = entries.get(f"{node}.devicetype", "").lower()
                is_present = entries.get(f"{node}.present", "TRUE").upper() == "TRUE"
                mode = entries.get(f"{node}.mode", "persistent")

                # If deviceType is cdrom-image/cdrom-raw, it's an optical drive, not a hard disk
                if "cdrom" in dev_type or filename.lower().endswith(".iso"):
                    continue

                # Disk size inspection if file exists
                size_bytes: Optional[int] = None
                size_gb: Optional[float] = None
                disk_path = Path(filename)
                if not disk_path.is_absolute():
                    disk_path = vmx_path.parent / disk_path

                if disk_path.is_file():
                    try:
                        size_bytes = disk_path.stat().st_size
                        size_gb = round(size_bytes / (1024**3), 2)
                    except OSError:
                        pass

                disks.append(
                    DiskDeviceConfig(
                        node=node,
                        filename=filename,
                        present=is_present,
                        mode=mode,
                        device_type=dev_type or "disk",
                        size_bytes=size_bytes,
                        size_gb=size_gb,
                    )
                )

        return disks

    @classmethod
    async def attach_disk(
        cls,
        vmx_path: Path,
        node: str,
        vmdk_path: str,
        mode: str = "persistent",
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Attach an existing VMDK virtual disk to a specified bus node.

        Args:
            vmx_path: Target .vmx file.
            node: Target bus node (e.g. 'scsi0:0', 'nvme0:0', 'sata0:1').
            vmdk_path: Path to existing .vmdk file.
            mode: Disk mode ('persistent', 'independent-persistent', 'independent-nonpersistent').
            dry_run: Preview changes without writing to disk.
            force: Bypass non-critical validation rules.
        """
        node_clean = node.lower().strip()
        ctrl_match = re.match(r"^([a-z]+)(\d+):(\d+)$", node_clean)
        if not ctrl_match:
            raise VMwareMCPError(
                message=f"Invalid storage node format '{node}'. Expected format like 'scsi0:0', 'sata0:0', 'nvme0:0'.",
                code="ERR_INVALID_STORAGE_NODE",
                category="CONFIGURATION",
            )

        bus_type, ctrl_idx, unit_idx = ctrl_match.groups()
        ctrl_name = f"{bus_type}{ctrl_idx}"

        changes: dict[str, Optional[str]] = {
            f"{ctrl_name}.present": "TRUE",
            f"{node_clean}.present": "TRUE",
            f"{node_clean}.filename": vmdk_path,
            f"{node_clean}.mode": mode,
        }

        if bus_type == "scsi":
            changes[f"{node_clean}.devicetype"] = "scsi-hardDisk"
        else:
            changes[f"{node_clean}.devicetype"] = "disk"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def detach_disk(
        cls,
        vmx_path: Path,
        node: str,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Detach a virtual disk from a specified storage node.

        Args:
            vmx_path: Target .vmx file.
            node: Target bus node to detach (e.g. 'scsi0:0').
            dry_run: Preview changes without writing to disk.
            force: Bypass non-critical validation rules.
        """
        node_clean = node.lower().strip()
        changes: dict[str, Optional[str]] = {
            f"{node_clean}.present": "FALSE",
            f"{node_clean}.filename": None,
            f"{node_clean}.mode": None,
            f"{node_clean}.devicetype": None,
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def create_and_attach_disk(
        cls,
        vmx_path: Path,
        node: str,
        size_gb: float,
        adapter_type: str = "lsilogic",
        disk_type: int = 0,
        filename: Optional[str] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> Dict[str, Any]:
        """
        Create a new virtual disk file via vmware-vdiskmanager and attach it to the VM.

        Args:
            vmx_path: Target .vmx file.
            node: Storage node (e.g. 'scsi0:1').
            size_gb: Capacity in Gigabytes.
            adapter_type: Disk adapter type ('lsilogic', 'ide', 'buslogic').
            disk_type: VMDK type (0: single growable, 1: split growable, 2: preallocated).
            filename: VMDK filename. If omitted, named after VM and node.
            dry_run: Preview operation without creating or attaching disk.
            force: Bypass validation.
        """
        norm_vmx = vmx_path.resolve()
        vdisk_exe = cls._get_vdiskmanager_path()

        if not filename:
            safe_node = node.replace(":", "_")
            disk_name = f"{norm_vmx.stem}_{safe_node}.vmdk"
            target_vmdk = norm_vmx.parent / disk_name
        else:
            target_vmdk = Path(filename)
            if not target_vmdk.is_absolute():
                target_vmdk = norm_vmx.parent / target_vmdk

        if dry_run:
            preview = await cls.attach_disk(
                vmx_path=norm_vmx,
                node=node,
                vmdk_path=str(target_vmdk),
                dry_run=True,
                force=force,
            )
            return {
                "created": False,
                "dry_run": True,
                "vmdk_path": str(target_vmdk),
                "size_gb": size_gb,
                "adapter_type": adapter_type,
                "disk_type": disk_type,
                "node": node,
                "attach_preview": preview.to_dict(),
            }

        # Step 1: Create the virtual disk via vmware-vdiskmanager
        logger.info(f"Creating virtual disk {target_vmdk.name} ({size_gb}GB)...")
        args = [
            str(vdisk_exe),
            "-c",
            "-s",
            f"{int(size_gb)}GB",
            "-a",
            adapter_type,
            "-t",
            str(disk_type),
            str(target_vmdk),
        ]

        result = await process_runner.run(args, timeout_seconds=120)
        if result.exit_code != 0:
            raise VMwareMCPError(
                message=f"vmware-vdiskmanager disk creation failed: {result.stderr or result.stdout}",
                code="ERR_VDISK_CREATION_FAILED",
                category="EXECUTION",
                details={"exit_code": result.exit_code, "command": args},
            )

        # Step 2: Attach to VMX
        preview = await cls.attach_disk(
            vmx_path=norm_vmx,
            node=node,
            vmdk_path=str(target_vmdk),
            dry_run=False,
            force=force,
        )

        return {
            "created": True,
            "dry_run": False,
            "vmdk_path": str(target_vmdk),
            "size_gb": size_gb,
            "node": node,
            "attach_result": preview.to_dict(),
        }

    @classmethod
    async def expand_disk(cls, vmdk_path: Path, new_capacity_gb: float) -> Dict[str, Any]:
        """
        Expand an existing virtual disk to a larger capacity using vmware-vdiskmanager.

        Args:
            vmdk_path: Path to the .vmdk file.
            new_capacity_gb: Target expanded size in Gigabytes (must be larger than current size).
        """
        norm_vmdk = vmdk_path.resolve()
        if not norm_vmdk.is_file():
            raise FileNotFoundError(f"Virtual disk file not found: {norm_vmdk}")

        vdisk_exe = cls._get_vdiskmanager_path()
        logger.info(f"Expanding virtual disk {norm_vmdk.name} to {new_capacity_gb}GB...")

        args = [
            str(vdisk_exe),
            "-x",
            f"{int(new_capacity_gb)}GB",
            str(norm_vmdk),
        ]

        result = await process_runner.run(args, timeout_seconds=300)
        if result.exit_code != 0:
            raise VMwareMCPError(
                message=f"vmware-vdiskmanager expansion failed: {result.stderr or result.stdout}",
                code="ERR_VDISK_EXPANSION_FAILED",
                category="EXECUTION",
                details={"exit_code": result.exit_code, "output": result.stdout},
            )

        return {
            "vmdk_path": str(norm_vmdk),
            "new_capacity_gb": new_capacity_gb,
            "success": True,
            "output": result.stdout.strip(),
        }

    @classmethod
    def list_optical_drives(cls, vmx_path: Path) -> List[OpticalDeviceConfig]:
        """Inspect and return all optical (CD/DVD) drives in the VM."""
        entries = VMXParser.parse_file(vmx_path)
        drives: List[OpticalDeviceConfig] = []

        node_pattern = re.compile(r"^((?:scsi|sata|nvme|ide)\d+:\d+)\.filename$", re.IGNORECASE)

        for key, filename in entries.items():
            match = node_pattern.match(key)
            if match:
                node = match.group(1).lower()
                dev_type = entries.get(f"{node}.devicetype", "").lower()
                is_present = entries.get(f"{node}.present", "TRUE").upper() == "TRUE"
                start_conn = entries.get(f"{node}.startconnected", "FALSE").upper() == "TRUE"
                autodetect = entries.get(f"{node}.autodetect", "FALSE").upper() == "TRUE"

                if "cdrom" in dev_type or filename.lower().endswith(".iso") or "cdrom" in key.lower():
                    drives.append(
                        OpticalDeviceConfig(
                            node=node,
                            filename=filename,
                            device_type=dev_type or "cdrom-image",
                            present=is_present,
                            start_connected=start_conn,
                            autodetect=autodetect,
                        )
                    )

        return drives

    @classmethod
    async def attach_iso(
        cls,
        vmx_path: Path,
        node: str,
        iso_path: str,
        start_connected: bool = True,
        autodetect: bool = False,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Mount an ISO disc image to a CD/DVD drive.

        Args:
            vmx_path: Target .vmx file.
            node: Target optical drive node (e.g. 'sata0:1', 'ide1:0').
            iso_path: Absolute or relative path to .iso file.
            start_connected: Whether to connect drive at power on.
            autodetect: Auto-detect media changes.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        node_clean = node.lower().strip()
        ctrl_match = re.match(r"^([a-z]+)(\d+):(\d+)$", node_clean)
        if not ctrl_match:
            raise VMwareMCPError(
                message=f"Invalid storage node format '{node}'. Expected format like 'sata0:1' or 'ide1:0'.",
                code="ERR_INVALID_STORAGE_NODE",
                category="CONFIGURATION",
            )

        bus_type, ctrl_idx, _ = ctrl_match.groups()
        ctrl_name = f"{bus_type}{ctrl_idx}"

        changes: dict[str, Optional[str]] = {
            f"{ctrl_name}.present": "TRUE",
            f"{node_clean}.present": "TRUE",
            f"{node_clean}.devicetype": "cdrom-image",
            f"{node_clean}.filename": iso_path,
            f"{node_clean}.startconnected": "TRUE" if start_connected else "FALSE",
            f"{node_clean}.autodetect": "TRUE" if autodetect else "FALSE",
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def eject_iso(
        cls,
        vmx_path: Path,
        node: str,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Eject ISO image from CD/DVD drive, setting drive to disconnected physical media.

        Args:
            vmx_path: Target .vmx file.
            node: Target optical drive node (e.g. 'sata0:1').
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        node_clean = node.lower().strip()
        changes: dict[str, Optional[str]] = {
            f"{node_clean}.devicetype": "cdrom-raw",
            f"{node_clean}.filename": "auto detect",
            f"{node_clean}.startconnected": "FALSE",
            f"{node_clean}.autodetect": "TRUE",
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def configure_floppy(
        cls,
        vmx_path: Path,
        index: int = 0,
        image_path: Optional[str] = None,
        present: bool = True,
        start_connected: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure or attach a virtual floppy drive and .flp disk image.

        Args:
            vmx_path: Target .vmx file.
            index: Floppy index (0 for floppy0).
            image_path: Path to floppy image file (.flp) or 'auto detect'.
            present: Whether floppy drive is enabled.
            start_connected: Whether to connect drive at power on.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        flp_name = f"floppy{index}"
        changes: dict[str, Optional[str]] = {
            f"{flp_name}.present": "TRUE" if present else "FALSE",
            f"{flp_name}.startconnected": "TRUE" if start_connected else "FALSE",
        }

        if image_path:
            changes[f"{flp_name}.filename"] = image_path
            changes[f"{flp_name}.filetype"] = "file"
        elif present:
            changes[f"{flp_name}.filename"] = "auto detect"
            changes[f"{flp_name}.filetype"] = "device"

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )
