"""
Virtual Disk (VMDK) Creation, Expansion, Conversion, and Discovery Manager.
Interfaces with native vmware-vdiskmanager.exe and applies strict dependency safety gates.
"""

from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.storage.chain_validator import DiskChainValidator
from vmware_mcp.storage.models import DiskFormatType, VMDKInfo
from vmware_mcp.storage.vmdk_parser import VMDKParser


class DiskManager:
    """Manages physical and virtual disk creation, resizing, format conversion, and scanning."""

    @classmethod
    def _get_vdiskmanager_bin(cls) -> Path:
        env = EnvironmentDetector.detect()
        bin_info = env.binaries.get("vmware-vdiskmanager.exe") or env.binaries.get("vmware-vdiskmanager")
        if bin_info and bin_info.exists:
            return bin_info.path

        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_p = get_hypervisor_adapter().get_binary_path("vmware-vdiskmanager")
        if hyp_p and hyp_p.is_file():
            return hyp_p

        raise VMwareMCPError(
            message="vmware-vdiskmanager not found on host. Virtual disk management requires VMware Workstation tools.",
            code="ERR_VDISKMANAGER_NOT_FOUND",
            category="DISCOVERY",
        )

    @classmethod
    async def create_disk(
        cls,
        disk_path: Path,
        size_gb: int,
        adapter_type: str = "lsilogic",
        disk_type: DiskFormatType = DiskFormatType.MONOLITHIC_SPARSE,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Create a new virtual disk file via vmware-vdiskmanager -c.

        Args:
            disk_path: Target .vmdk file path.
            size_gb: Capacity in Gigabytes (e.g. 20, 40, 80).
            adapter_type: 'lsilogic', 'buslogic', 'ide', 'nvme', 'sata'.
            disk_type: DiskFormatType (0=single growable, 1=split growable, 2=preallocated, etc.).
            dry_run: Preview without writing to disk.
        """
        if size_gb < 1 or size_gb > 8192:
            raise VMwareMCPError(
                message=f"Invalid disk size {size_gb}GB. Supported range: 1GB to 8192GB.",
                code="ERR_INVALID_DISK_SIZE",
                category="STORAGE",
            )

        norm_path = disk_path.resolve()
        if norm_path.is_file() and not dry_run:
            raise VMwareMCPError(
                message=f"Target disk file already exists: {norm_path}",
                code="ERR_FILE_ALREADY_EXISTS",
                category="STORAGE",
            )

        # Map adapter type: vdiskmanager accepts ide, buslogic, lsilogic
        vdisk_adapter = adapter_type.lower()
        if vdisk_adapter in ("nvme", "sata"):
            vdisk_adapter = "lsilogic"  # vdiskmanager uses lsilogic geometry for modern controllers

        cmd = [
            str(cls._get_vdiskmanager_bin()),
            "-c",
            "-s",
            f"{size_gb}GB",
            "-a",
            vdisk_adapter,
            "-t",
            disk_type.value,
            str(norm_path),
        ]

        if dry_run:
            return {
                "disk_path": str(norm_path),
                "size_gb": size_gb,
                "adapter_type": adapter_type,
                "disk_type": disk_type.name,
                "dry_run": True,
                "command": cmd,
            }

        norm_path.parent.mkdir(parents=True, exist_ok=True)
        res = await process_runner.run(cmd, timeout=30.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Disk creation failed: {res.stderr or res.stdout}",
                code="ERR_DISK_CREATION_FAILED",
                category="STORAGE",
            )

        return {
            "disk_path": str(norm_path),
            "size_gb": size_gb,
            "adapter_type": adapter_type,
            "disk_type": disk_type.name,
            "success": True,
        }

    @classmethod
    async def expand_disk(
        cls,
        disk_path: Path,
        new_size_gb: int,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Expand an existing virtual disk to a larger capacity using vmware-vdiskmanager -x.
        Gated by snapshot dependency safety validation.
        """
        norm_path = disk_path.resolve()
        if not norm_path.is_file():
            raise FileNotFoundError(f"Virtual disk not found: {norm_path}")

        # Safety Check: Block expansion if child snapshots depend on this disk
        DiskChainValidator.validate_safe_mutation(norm_path, action="expand")

        current_info = VMDKParser.parse_file(norm_path)
        if new_size_gb <= current_info.capacity_gb:
            raise VMwareMCPError(
                message=f"New capacity ({new_size_gb}GB) must be strictly greater than current capacity ({current_info.capacity_gb}GB).",
                code="ERR_INVALID_EXPANSION_SIZE",
                category="STORAGE",
            )

        cmd = [
            str(cls._get_vdiskmanager_bin()),
            "-x",
            f"{new_size_gb}GB",
            str(norm_path),
        ]

        if dry_run:
            return {
                "disk_path": str(norm_path),
                "old_size_gb": current_info.capacity_gb,
                "new_size_gb": new_size_gb,
                "dry_run": True,
                "command": cmd,
            }

        res = await process_runner.run(cmd, timeout=60.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Disk expansion failed: {res.stderr or res.stdout}",
                code="ERR_DISK_EXPANSION_FAILED",
                category="STORAGE",
            )

        return {
            "disk_path": str(norm_path),
            "old_size_gb": current_info.capacity_gb,
            "new_size_gb": new_size_gb,
            "success": True,
        }

    @classmethod
    async def convert_disk(
        cls,
        source_vmdk: Path,
        dest_vmdk: Path,
        dest_type: DiskFormatType = DiskFormatType.MONOLITHIC_SPARSE,
        dry_run: bool = False,
    ) -> Dict[str, Any]:
        """
        Convert virtual disk storage format (e.g. split sparse to monolithic, or thin to preallocated)
        using vmware-vdiskmanager -r.
        """
        norm_src = source_vmdk.resolve()
        norm_dst = dest_vmdk.resolve()

        if not norm_src.is_file():
            raise FileNotFoundError(f"Source virtual disk not found: {norm_src}")

        if norm_dst.is_file() and not dry_run:
            raise VMwareMCPError(
                message=f"Destination disk file already exists: {norm_dst}",
                code="ERR_FILE_ALREADY_EXISTS",
                category="STORAGE",
            )

        cmd = [
            str(cls._get_vdiskmanager_bin()),
            "-r",
            str(norm_src),
            "-t",
            dest_type.value,
            str(norm_dst),
        ]

        if dry_run:
            return {
                "source": str(norm_src),
                "destination": str(norm_dst),
                "dest_type": dest_type.name,
                "dry_run": True,
                "command": cmd,
            }

        norm_dst.parent.mkdir(parents=True, exist_ok=True)
        res = await process_runner.run(cmd, timeout=120.0)
        if res.exit_code != 0:
            raise VMwareMCPError(
                message=f"Disk conversion failed: {res.stderr or res.stdout}",
                code="ERR_DISK_CONVERT_FAILED",
                category="STORAGE",
            )

        return {
            "source": str(norm_src),
            "destination": str(norm_dst),
            "dest_type": dest_type.name,
            "success": True,
        }

    @classmethod
    async def check_disk_consistency(cls, disk_path: Path) -> Dict[str, Any]:
        """
        Perform consistency check on virtual disk and delta chain via vmware-vdiskmanager -R and -e.
        """
        norm_path = disk_path.resolve()
        bin_path = str(cls._get_vdiskmanager_bin())

        # -e: Check disk chain consistency
        res_chain = await process_runner.run([bin_path, "-e", str(norm_path)], timeout=15.0)

        # -R: Check sparse disk consistency
        res_sparse = await process_runner.run([bin_path, "-R", str(norm_path)], timeout=30.0)

        return {
            "disk_path": str(norm_path),
            "chain_check_exit_code": res_chain.exit_code,
            "chain_consistent": res_chain.exit_code == 0,
            "sparse_check_exit_code": res_sparse.exit_code,
            "sparse_consistent": res_sparse.exit_code == 0,
            "output": (res_chain.stdout + "\n" + res_sparse.stdout).strip(),
        }

    @classmethod
    def discover_disks(cls, search_dir: Path, recursive: bool = True) -> List[VMDKInfo]:
        """
        Scan a folder for VMware virtual disks, filtering out pure extent slices
        (e.g. *-s001.vmdk) so only primary descriptors and standalone monoliths are returned.
        """
        found: List[VMDKInfo] = []
        pattern = "**/*.vmdk" if recursive else "*.vmdk"

        for p in search_dir.glob(pattern):
            # Skip extent slice files like 'Ubuntu-s001.vmdk'
            if re.search(r"-s\d{3}\.vmdk$", p.name, re.IGNORECASE):
                continue
            try:
                info = VMDKParser.parse_file(p)
                found.append(info)
            except Exception:
                continue

        return found
