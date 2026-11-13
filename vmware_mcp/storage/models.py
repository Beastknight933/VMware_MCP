"""
Pydantic Data Models for VMware Storage, Virtual Disks (VMDK), Chains, and ISO Media.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DiskFormatType(str, Enum):
    MONOLITHIC_SPARSE = "0"  # Single growable virtual disk
    SPLIT_SPARSE = "1"       # 2GB split growable virtual disk
    MONOLITHIC_FLAT = "2"     # Single preallocated virtual disk
    SPLIT_FLAT = "3"         # 2GB split preallocated virtual disk
    ESX_PREALLOCATED = "4"   # Preallocated ESX-type virtual disk
    STREAM_OPTIMIZED = "5"   # Compressed disk for streaming
    ESX_THIN = "6"           # Thin provisioned virtual disk (ESX)


class ExtentInfo(BaseModel):
    """Description of a single extent in a VMDK descriptor."""

    access: str = Field(description="Access mode, e.g. 'RW', 'RDONLY'")
    size_sectors: int = Field(description="Size in 512-byte disk sectors")
    extent_type: str = Field(description="Extent storage format, e.g. 'SPARSE', 'FLAT', 'ZERO'")
    file_name: str = Field(description="Name or path of the extent data file")


class VMDKInfo(BaseModel):
    """Complete metadata parsed from a VMware Virtual Disk (.vmdk) descriptor."""

    path: str = Field(description="Absolute path to the descriptor or monolithic .vmdk file")
    file_name: str = Field(description="Base filename")
    create_type: str = Field(description="Disk storage format: monolithicSparse, twoGbMaxExtentSparse, etc.")
    capacity_sectors: int = Field(description="Total disk capacity in 512-byte sectors")
    capacity_bytes: int = Field(description="Total disk capacity in bytes")
    capacity_gb: float = Field(description="Total disk capacity in Gigabytes (GB)")
    adapter_type: str = Field(default="lsilogic", description="Storage controller adapter type: lsilogic, buslogic, ide, nvme, sata")
    cid: str = Field(description="Content ID (8-character hex)")
    parent_cid: str = Field(description="Parent Content ID ('ffffffff' if base disk)")
    has_parent: bool = Field(description="Whether this disk is a child / snapshot delta")
    parent_filename_hint: Optional[str] = Field(default=None, description="Relative or absolute path hint to parent disk")
    extents: List[ExtentInfo] = Field(default_factory=list, description="List of physical extents composing the disk")
    geometry: Dict[str, int] = Field(default_factory=dict, description="Disk geometry: cylinders, heads, sectors")
    uuid: Optional[str] = Field(default=None, description="Unique disk UUID (ddb.uuid)")
    is_delta: bool = Field(default=False, description="True if this is a snapshot delta or redo log")
    hardware_version: Optional[str] = Field(default=None, description="Virtual hardware compatibility version")


class DiskChainLink(BaseModel):
    """A link in a snapshot delta disk chain."""

    depth: int = Field(description="Depth in chain (0 = base disk, 1 = first snapshot, etc.)")
    vmdk_path: str = Field(description="Path to VMDK descriptor")
    cid: str = Field(description="Content ID")
    parent_cid: str = Field(description="Parent Content ID")
    file_exists: bool = Field(description="Whether the file exists on disk")
    is_valid_link: bool = Field(description="Whether parent_cid matches the preceding disk's cid")


class DiskChainInfo(BaseModel):
    """Complete snapshot and delta disk dependency hierarchy."""

    root_vmdk: str = Field(description="Base parent disk at the root of the chain")
    leaf_vmdk: str = Field(description="Active leaf disk currently attached or inspected")
    chain_length: int = Field(description="Number of disks in chain")
    links: List[DiskChainLink] = Field(description="Ordered list of chain links from root to leaf")
    is_valid: bool = Field(description="True if all CIDs match and all files exist")
    issues: List[str] = Field(default_factory=list, description="List of detected broken links or missing extents")


class ISOInfo(BaseModel):
    """Information regarding a discovered or attached ISO image."""

    path: str = Field(description="Absolute path to ISO image file")
    file_name: str = Field(description="Base filename")
    size_bytes: int = Field(description="File size in bytes")
    size_mb: float = Field(description="File size in Megabytes (MB)")
    is_valid_iso: bool = Field(default=True, description="Whether file has valid ISO 9660 / UDF header")
    mounted_by_vms: List[str] = Field(default_factory=list, description="VM display names or paths mounting this ISO")
