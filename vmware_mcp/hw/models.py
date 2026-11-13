"""
Pydantic Data Models for VMware Virtual Hardware Configuration.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class FirmwareType(str, Enum):
    BIOS = "bios"
    EFI = "efi"


class ControllerType(str, Enum):
    SCSI = "scsi"
    SATA = "sata"
    NVME = "nvme"
    IDE = "ide"


class SCSIModel(str, Enum):
    LSILOGIC = "lsilogic"
    LSISAS1068 = "lsisas1068"
    PVSCSI = "pvscsi"
    BUSLOGIC = "buslogic"


class DiskMode(str, Enum):
    PERSISTENT = "persistent"
    INDEPENDENT_PERSISTENT = "independent-persistent"
    INDEPENDENT_NONPERSISTENT = "independent-nonpersistent"


class NetworkType(str, Enum):
    NAT = "nat"
    BRIDGED = "bridged"
    HOSTONLY = "hostonly"
    CUSTOM = "custom"


class NetworkAdapterModel(str, Enum):
    E1000 = "e1000"
    E1000E = "e1000e"
    VMXNET3 = "vmxnet3"


class CPUTopologyConfig(BaseModel):
    """CPU topology, core allocation, and virtualization extensions."""

    numvcpus: int = Field(default=1, description="Total number of virtual CPUs (vCPUs)")
    cores_per_socket: int = Field(default=1, description="Number of cores per CPU socket")
    sockets: int = Field(default=1, description="Calculated number of virtual CPU sockets")
    hotadd: bool = Field(default=False, description="Whether CPU hot-add is enabled")
    vhv_enabled: bool = Field(default=False, description="Virtual Intel VT-x/AMD-V nested virtualization")
    vpmc_enabled: bool = Field(default=False, description="Virtual CPU Performance Monitoring Counters")


class MemoryConfig(BaseModel):
    """Virtual machine RAM allocation and hot-add settings."""

    memsize_mb: int = Field(default=1024, description="Virtual RAM allocated in Megabytes (MB)")
    memsize_gb: float = Field(default=1.0, description="Virtual RAM allocated in Gigabytes (GB)")
    hotadd: bool = Field(default=False, description="Whether memory hot-add is enabled")


class FirmwareConfig(BaseModel):
    """Firmware configuration, Secure Boot, and virtual TPM."""

    firmware: FirmwareType = Field(default=FirmwareType.BIOS, description="Boot firmware (bios or efi)")
    secure_boot: bool = Field(default=False, description="UEFI Secure Boot enabled")
    vtpm: bool = Field(default=False, description="Virtual TPM (Trusted Platform Module) present")


class CompatibilityConfig(BaseModel):
    """Virtual hardware compatibility version and guest OS metadata."""

    virtual_hw_version: int = Field(description="VMware virtual hardware compatibility version (e.g. 21, 22)")
    guest_os: Optional[str] = Field(default=None, description="Configured Guest OS identifier in VMX")
    display_name: Optional[str] = Field(default=None, description="VM display name")
    annotation: Optional[str] = Field(default=None, description="User notes or VM annotation")


class StorageControllerConfig(BaseModel):
    """Virtual storage controller configuration."""

    controller_type: ControllerType = Field(description="Storage bus architecture (scsi, sata, nvme, ide)")
    index: int = Field(description="Controller index (e.g. 0 for scsi0 or sata0)")
    virtual_dev: Optional[str] = Field(default=None, description="Virtual controller driver model (e.g. lsilogic, pvscsi)")
    present: bool = Field(default=True, description="Whether controller is enabled in configuration")


class DiskDeviceConfig(BaseModel):
    """Virtual hard disk drive configuration and attachment."""

    node: str = Field(description="Device bus node identifier (e.g. 'scsi0:0', 'nvme0:0', 'sata0:0')")
    filename: str = Field(description="Relative or absolute path to VMDK disk file")
    present: bool = Field(default=True, description="Whether disk device is attached and active")
    mode: str = Field(default="persistent", description="Disk persistence mode")
    device_type: Optional[str] = Field(default="disk", description="Underlying device type")
    size_bytes: Optional[int] = Field(default=None, description="VMDK disk size in bytes if file exists")
    size_gb: Optional[float] = Field(default=None, description="VMDK disk size in gigabytes if file exists")


class OpticalDeviceConfig(BaseModel):
    """CD/DVD optical drive configuration and ISO attachment."""

    node: str = Field(description="Device bus node identifier (e.g. 'sata0:1', 'ide1:0')")
    filename: str = Field(description="Path to attached ISO image or 'auto detect'")
    device_type: str = Field(default="cdrom-image", description="Device type ('cdrom-image', 'cdrom-raw', 'atapi-cdrom')")
    present: bool = Field(default=True, description="Whether optical drive is present in VM")
    start_connected: bool = Field(default=True, description="Whether drive connects automatically at boot")
    autodetect: bool = Field(default=False, description="Whether drive automatically detects host physical media")


class FloppyDeviceConfig(BaseModel):
    """Legacy virtual floppy disk configuration."""

    index: int = Field(default=0, description="Floppy drive index (0 for floppy0)")
    filename: str = Field(description="Path to .flp floppy image or physical drive")
    file_type: str = Field(default="file", description="File backing type ('file' or 'device')")
    present: bool = Field(default=True, description="Whether floppy drive is enabled")
    start_connected: bool = Field(default=True, description="Whether floppy drive connects at power on")


class NetworkAdapterConfig(BaseModel):
    """Virtual network interface card (vNIC) configuration."""

    index: int = Field(description="Adapter index (0 for ethernet0, 1 for ethernet1)")
    connection_type: NetworkType = Field(description="Network connection mode (nat, bridged, hostonly, custom)")
    vnet: Optional[str] = Field(default=None, description="VMnet switch binding (e.g. 'vmnet1', 'vmnet8')")
    virtual_dev: str = Field(default="e1000e", description="Virtual NIC adapter model (e1000, e1000e, vmxnet3)")
    mac_address_type: str = Field(default="generated", description="MAC allocation type ('generated', 'static', 'vpx')")
    mac_address: Optional[str] = Field(default=None, description="Configured or generated MAC address")
    present: bool = Field(default=True, description="Whether network adapter is present")
    start_connected: bool = Field(default=True, description="Whether adapter connects on VM power on")
    wake_on_pck_recv: bool = Field(default=False, description="Wake on LAN / packet receive enabled")


class DisplayConfig(BaseModel):
    """Virtual display adapter and 3D graphics acceleration."""

    accelerate_3d: bool = Field(default=False, description="Hardware-accelerated 3D graphics enabled")
    vram_size_mb: int = Field(default=128, description="Allocated VRAM in Megabytes")
    num_displays: int = Field(default=1, description="Number of virtual monitors configured")
    autodetect: bool = Field(default=True, description="Auto-detect host monitor topology")


class USBConfig(BaseModel):
    """USB controller configuration."""

    present: bool = Field(default=True, description="Whether USB controller is enabled")
    version: str = Field(default="3.1", description="Configured USB standard (1.1, 2.0, 3.0, 3.1)")
    xhci_present: bool = Field(default=True, description="USB 3.0/3.1 xHCI controller active")
    ehci_present: bool = Field(default=True, description="USB 2.0 EHCI controller active")


class SoundConfig(BaseModel):
    """Virtual audio device configuration."""

    present: bool = Field(default=True, description="Virtual sound card enabled")
    virtual_dev: str = Field(default="hdaudio", description="Virtual sound hardware model ('hdaudio' or 'es1371')")
    autodetect: bool = Field(default=True, description="Automatically connect to host default audio device")
    filename: Optional[str] = Field(default="-1", description="Sound device path or system default identifier")


class SerialPortConfig(BaseModel):
    """Virtual serial (COM) port configuration."""

    index: int = Field(description="Serial port index (0 for serial0)")
    present: bool = Field(default=True, description="Whether serial port is enabled")
    file_type: str = Field(default="pipe", description="Port backing type: 'pipe', 'file', or 'device'")
    filename: str = Field(description="Named pipe endpoint (e.g. '\\\\.\\pipe\\com_1') or file path")
    pipe_endpoint: Optional[str] = Field(default="server", description="Named pipe role: 'server' or 'client'")
    yield_on_msr: bool = Field(default=True, description="Yield CPU time on polling MSR reads")


class ParallelPortConfig(BaseModel):
    """Virtual parallel (LPT) port configuration."""

    index: int = Field(description="Parallel port index (0 for parallel0)")
    present: bool = Field(default=True, description="Whether parallel port is enabled")
    file_type: str = Field(default="file", description="Port backing type: 'file' or 'device'")
    filename: str = Field(description="Output file path or physical device name (e.g. 'LPT1')")


class SharedFolderConfig(BaseModel):
    """Host-Guest Filesystem (HGFS) shared folder configuration."""

    share_name: str = Field(description="Unique name of the shared folder in the guest")
    host_path: str = Field(description="Absolute path to the directory on the Windows host")
    guest_name: str = Field(description="Mount identifier name presented to the guest OS")
    read_only: bool = Field(default=False, description="Read-only access permission in guest")
    enabled: bool = Field(default=True, description="Whether shared folder is actively enabled")
