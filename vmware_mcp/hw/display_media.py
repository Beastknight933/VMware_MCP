"""
Display, 3D Acceleration, Audio, Serial/Parallel Ports, USB, and Shared Folders (HGFS) Management.
"""

from pathlib import Path
import re
from typing import List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.hw.models import (
    DisplayConfig,
    ParallelPortConfig,
    SerialPortConfig,
    SharedFolderConfig,
    SoundConfig,
    USBConfig,
)
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.config_engine import ChangePreviewResult, VMXConfigEngine
from vmware_mcp.vmx.parser import VMXParser


class DisplayManager:
    """Manages virtual display, 3D graphics acceleration, and VRAM limits."""

    @classmethod
    def get_display(cls, vmx_path: Path) -> DisplayConfig:
        """Inspect display and 3D configuration of the virtual machine."""
        entries = VMXParser.parse_file(vmx_path)

        accel_3d = entries.get("mks.enable3d", "FALSE").upper() == "TRUE"
        num_displays = int(entries.get("svga.numdisplays", "1"))
        autodetect = entries.get("svga.autodetect", "TRUE").upper() == "TRUE"

        # VRAM in MB: svga.graphicsMemoryKB or svga.vramSize
        vram_mb = 128
        if "svga.graphicsmemorykb" in entries:
            try:
                vram_mb = int(entries["svga.graphicsmemorykb"]) // 1024
            except ValueError:
                pass
        elif "svga.vramsize" in entries:
            try:
                vram_mb = int(entries["svga.vramsize"]) // (1024 * 1024)
            except ValueError:
                pass

        return DisplayConfig(
            accelerate_3d=accel_3d,
            vram_size_mb=vram_mb,
            num_displays=num_displays,
            autodetect=autodetect,
        )

    @classmethod
    async def set_display(
        cls,
        vmx_path: Path,
        enable_3d: Optional[bool] = None,
        vram_mb: Optional[int] = None,
        num_displays: Optional[int] = None,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure display parameters and 3D graphics acceleration.

        Args:
            vmx_path: Path to target .vmx file.
            enable_3d: Enable or disable hardware 3D acceleration.
            vram_mb: Allocated video RAM in Megabytes (recommended 128MB to 8192MB).
            num_displays: Number of virtual displays (1-4).
            dry_run: Preview changes without modifying configuration.
            force: Bypass validation.
        """
        changes: dict[str, Optional[str]] = {}

        if enable_3d is not None:
            changes["mks.enable3d"] = "TRUE" if enable_3d else "FALSE"

        if vram_mb is not None:
            if vram_mb < 32 or vram_mb > 8192:
                raise VMwareMCPError(
                    message=f"Invalid VRAM size {vram_mb}MB. Supported range is 32MB - 8192MB.",
                    code="ERR_INVALID_VRAM_SIZE",
                    category="CONFIGURATION",
                )
            changes["svga.graphicsMemoryKB"] = str(vram_mb * 1024)
            changes["svga.vramSize"] = str(vram_mb * 1024 * 1024)

        if num_displays is not None:
            if num_displays < 1 or num_displays > 4:
                raise VMwareMCPError(
                    message=f"Invalid number of displays {num_displays}. Supported range is 1-4.",
                    code="ERR_INVALID_NUM_DISPLAYS",
                    category="CONFIGURATION",
                )
            changes["svga.numDisplays"] = str(num_displays)

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )


class DeviceManager:
    """Manages peripheral devices: USB controllers, Audio, Serial, Parallel, and HGFS shared folders."""

    @classmethod
    async def configure_usb(
        cls,
        vmx_path: Path,
        usb_version: str = "3.1",
        present: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure virtual USB controller architecture.

        Args:
            vmx_path: Target .vmx file.
            usb_version: USB standard: '1.1', '2.0', '3.0', '3.1'.
            present: Enable or disable USB controller.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        changes: dict[str, Optional[str]] = {
            "usb.present": "TRUE" if present else "FALSE",
        }

        ver = usb_version.strip()
        if not present:
            changes["ehci.present"] = "FALSE"
            changes["usb_xhci.present"] = "FALSE"
        elif ver in ("3.0", "3.1"):
            changes["ehci.present"] = "TRUE"
            changes["usb_xhci.present"] = "TRUE"
        elif ver == "2.0":
            changes["ehci.present"] = "TRUE"
            changes["usb_xhci.present"] = "FALSE"
        elif ver == "1.1":
            changes["ehci.present"] = "FALSE"
            changes["usb_xhci.present"] = "FALSE"
        else:
            raise VMwareMCPError(
                message=f"Unsupported USB version '{usb_version}'. Supported: '1.1', '2.0', '3.0', '3.1'.",
                code="ERR_INVALID_USB_VERSION",
                category="CONFIGURATION",
            )

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def configure_sound(
        cls,
        vmx_path: Path,
        virtual_dev: str = "hdaudio",
        present: bool = True,
        autodetect: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure virtual audio adapter.

        Args:
            vmx_path: Target .vmx file.
            virtual_dev: Audio device driver ('hdaudio' or 'es1371').
            present: Enable sound card.
            autodetect: Automatically connect to host default audio output.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        v_dev = virtual_dev.lower().strip()
        if v_dev not in ("hdaudio", "es1371"):
            raise VMwareMCPError(
                message=f"Invalid audio device '{virtual_dev}'. Supported: 'hdaudio', 'es1371'.",
                code="ERR_INVALID_SOUND_DEV",
                category="CONFIGURATION",
            )

        changes: dict[str, Optional[str]] = {
            "sound.present": "TRUE" if present else "FALSE",
            "sound.virtualdev": v_dev,
            "sound.autodetect": "TRUE" if autodetect else "FALSE",
            "sound.filename": "-1" if present else None,
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def configure_serial(
        cls,
        vmx_path: Path,
        index: int,
        file_type: str,
        file_name: str,
        pipe_endpoint: Optional[str] = "server",
        yield_on_msr: bool = True,
        present: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure a virtual serial (COM) port connected to a named pipe, file, or physical port.

        Args:
            vmx_path: Target .vmx file.
            index: Serial port index (0 for serial0, 1 for serial1).
            file_type: Port backing ('pipe', 'file', or 'device').
            file_name: Named pipe path (e.g. '\\\\.\\pipe\\com_1') or log file path.
            pipe_endpoint: When file_type='pipe', role: 'server' or 'client'.
            yield_on_msr: Yield CPU time during polled I/O.
            present: Enable serial port.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        if index < 0 or index > 3:
            raise VMwareMCPError(
                message=f"Invalid serial port index {index}. Supported range: 0-3.",
                code="ERR_INVALID_PORT_INDEX",
                category="CONFIGURATION",
            )

        f_type = file_type.lower().strip()
        if f_type not in ("pipe", "file", "device"):
            raise VMwareMCPError(
                message=f"Invalid serial port file_type '{file_type}'. Supported: 'pipe', 'file', 'device'.",
                code="ERR_INVALID_PORT_TYPE",
                category="CONFIGURATION",
            )

        pfx = f"serial{index}"
        changes: dict[str, Optional[str]] = {
            f"{pfx}.present": "TRUE" if present else "FALSE",
            f"{pfx}.filetype": f_type if present else None,
            f"{pfx}.filename": file_name if present else None,
            f"{pfx}.yieldonmsrread": "TRUE" if (present and yield_on_msr) else "FALSE",
        }

        if f_type == "pipe" and present:
            endpoint = (pipe_endpoint or "server").lower().strip()
            changes[f"{pfx}.pipe.endpoint"] = endpoint

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    async def configure_parallel(
        cls,
        vmx_path: Path,
        index: int,
        file_type: str = "file",
        file_name: Optional[str] = None,
        present: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure a virtual parallel (LPT) port.

        Args:
            vmx_path: Target .vmx file.
            index: Parallel port index (0 for parallel0).
            file_type: Backing type ('file' or 'device').
            file_name: Output file path or physical device name (e.g. 'LPT1').
            present: Enable parallel port.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        pfx = f"parallel{index}"
        changes: dict[str, Optional[str]] = {
            f"{pfx}.present": "TRUE" if present else "FALSE",
            f"{pfx}.filetype": file_type if present else None,
            f"{pfx}.filename": file_name if present else None,
        }

        return await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

    @classmethod
    def list_shared_folders(cls, vmx_path: Path) -> List[SharedFolderConfig]:
        """Inspect and return all Host-Guest Shared Folders (HGFS)."""
        entries = VMXParser.parse_file(vmx_path)
        folders: List[SharedFolderConfig] = []

        # Shared folders pattern: sharedFolder{i}.present = "TRUE"
        folder_pattern = re.compile(r"^sharedfolder(\d+)\.present$", re.IGNORECASE)

        for key, val in entries.items():
            match = folder_pattern.match(key)
            if match and val.upper() == "TRUE":
                idx = match.group(1)
                pfx = f"sharedfolder{idx}"
                share_name = entries.get(f"{pfx}.guestname") or f"share{idx}"
                host_path = entries.get(f"{pfx}.hostpath", "")
                enabled = entries.get(f"{pfx}.enabled", "TRUE").upper() == "TRUE"
                writable = entries.get(f"{pfx}.writeaccess", "TRUE").upper() == "TRUE"

                folders.append(
                    SharedFolderConfig(
                        share_name=share_name,
                        host_path=host_path,
                        guest_name=share_name,
                        read_only=not writable,
                        enabled=enabled,
                    )
                )

        return folders

    @classmethod
    async def configure_shared_folder(
        cls,
        vmx_path: Path,
        share_name: str,
        host_path: str,
        guest_name: Optional[str] = None,
        read_only: bool = False,
        enabled: bool = True,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Configure or add a Host-Guest Shared Folder (HGFS).
        If the VM is running, this also instructs vmrun to add the share at runtime.

        Args:
            vmx_path: Target .vmx file.
            share_name: Unique share name.
            host_path: Path on Windows host.
            guest_name: Display name in guest OS mount.
            read_only: Read-only access flag.
            enabled: Active status flag.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        norm_path = Path(host_path).resolve()
        if not norm_path.exists():
            raise FileNotFoundError(f"Host directory does not exist: {norm_path}")

        entries = VMXParser.parse_file(vmx_path)
        state = await StateInspector.inspect(vmx_path)

        # Find existing slot for this share name, or next available slot
        target_slot = None
        for i in range(32):
            pfx = f"sharedfolder{i}"
            g_name = entries.get(f"{pfx}.guestname")
            if g_name and g_name.lower() == share_name.lower():
                target_slot = i
                break

        if target_slot is None:
            # Find next free slot
            for i in range(32):
                pfx = f"sharedfolder{i}"
                if entries.get(f"{pfx}.present", "FALSE").upper() != "TRUE":
                    target_slot = i
                    break

        if target_slot is None:
            target_slot = 0

        pfx = f"sharedfolder{target_slot}"
        g_name = guest_name or share_name

        changes: dict[str, Optional[str]] = {
            "isolation.tools.hgfs.disable": "FALSE",
            f"{pfx}.present": "TRUE",
            f"{pfx}.enabled": "TRUE" if enabled else "FALSE",
            f"{pfx}.readaccess": "TRUE",
            f"{pfx}.writeaccess": "FALSE" if read_only else "TRUE",
            f"{pfx}.hostpath": str(norm_path),
            f"{pfx}.guestname": g_name,
            f"{pfx}.expiration": "never",
            "sharedfolder.maxnum": str(max(target_slot + 1, int(entries.get("sharedfolder.maxnum", "0")))),
        }

        result = await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

        # If VM is running and not dry run, sync via vmrun
        if state.power_state == "on" and not dry_run:
            env = EnvironmentDetector.detect()
            vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
            if vmrun_bin and vmrun_bin.exists:
                from vmware_mcp.hypervisor import get_hypervisor_adapter
                hyp = get_hypervisor_adapter()
                target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
                mode_str = "readonly" if read_only else "writable"
                cmd = [
                    str(vmrun_bin.path),
                    "-T",
                    target_flag,
                    "addSharedFolder",
                    str(vmx_path),
                    g_name,
                    str(norm_path),
                ]
                await process_runner.run(cmd, timeout_seconds=30)
                cmd_mode = [
                    str(vmrun_bin.path),
                    "-T",
                    target_flag,
                    "setSharedFolderState",
                    str(vmx_path),
                    g_name,
                    str(norm_path),
                    mode_str,
                ]
                await process_runner.run(cmd_mode, timeout_seconds=30)

        return result

    @classmethod
    async def remove_shared_folder(
        cls,
        vmx_path: Path,
        share_name: str,
        dry_run: bool = False,
        force: bool = False,
    ) -> ChangePreviewResult:
        """
        Remove a Host-Guest Shared Folder (HGFS).

        Args:
            vmx_path: Target .vmx file.
            share_name: Name of the shared folder to remove.
            dry_run: Preview changes without writing to disk.
            force: Bypass validation.
        """
        entries = VMXParser.parse_file(vmx_path)
        state = await StateInspector.inspect(vmx_path)

        target_slot = None
        for i in range(32):
            pfx = f"sharedfolder{i}"
            g_name = entries.get(f"{pfx}.guestname")
            if g_name and g_name.lower() == share_name.lower():
                target_slot = i
                break

        if target_slot is None:
            raise VMwareMCPError(
                message=f"Shared folder '{share_name}' not found on VM {vmx_path.name}.",
                code="ERR_SHARED_FOLDER_NOT_FOUND",
                category="CONFIGURATION",
            )

        pfx = f"sharedfolder{target_slot}"
        changes: dict[str, Optional[str]] = {
            f"{pfx}.present": "FALSE",
            f"{pfx}.enabled": "FALSE",
            f"{pfx}.hostpath": None,
            f"{pfx}.guestname": None,
        }

        result = await VMXConfigEngine.apply_changes(
            vmx_path=vmx_path,
            changes=changes,
            dry_run=dry_run,
            force=force,
        )

        # If VM is running, sync via vmrun
        if state.power_state == "on" and not dry_run:
            env = EnvironmentDetector.detect()
            vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
            if vmrun_bin and vmrun_bin.exists:
                from vmware_mcp.hypervisor import get_hypervisor_adapter
                hyp = get_hypervisor_adapter()
                target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
                cmd = [
                    str(vmrun_bin.path),
                    "-T",
                    target_flag,
                    "removeSharedFolder",
                    str(vmx_path),
                    share_name,
                ]
                await process_runner.run(cmd, timeout_seconds=30)

        return result
