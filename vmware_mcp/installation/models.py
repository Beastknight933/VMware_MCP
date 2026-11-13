"""
Pydantic Data Models for Automated and Unattended Operating System Installation.
"""

from enum import Enum
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field


class DistroProfile(str, Enum):
    UBUNTU = "ubuntu"
    DEBIAN = "debian"
    CACHYOS = "cachyos"
    ARCH = "arch"
    FEDORA = "fedora"
    WINDOWS_11 = "windows11"
    WINDOWS_SERVER = "windows_server"


class InstallationStage(str, Enum):
    PROVISIONING = "provisioning"
    MEDIA_ATTACH = "media_attach"
    BOOT_INITIALIZATION = "boot_initialization"
    INSTALLER_RUNNING = "installer_running"
    REBOOTING = "rebooting"
    POST_INSTALL = "post_install"
    VERIFICATION = "verification"
    COMPLETED = "completed"
    FAILED = "failed"


class UnattendedOptions(BaseModel):
    """User configuration for unattended installer automation."""

    hostname: str = Field(default="vm-guest", description="System hostname")
    username: str = Field(default="vmadmin", description="Primary administrator username")
    password: str = Field(default="VMwareMCP2026!", description="Primary administrator password")
    timezone: str = Field(default="UTC", description="System timezone (e.g. 'UTC', 'America/New_York')")
    locale: str = Field(default="en_US.UTF-8", description="System locale")
    ssh_public_key: Optional[str] = Field(default=None, description="Optional SSH public key to inject")
    custom_packages: List[str] = Field(default_factory=list, description="Additional distribution packages to install")


class InstallationPlan(BaseModel):
    """Complete specification for provisioning and installing a virtual machine."""

    vm_name: str = Field(description="Virtual machine display and folder name")
    distro: DistroProfile = Field(description="Target operating system distribution profile")
    iso_path: str = Field(description="Path to primary OS installer ISO image")
    vm_dir: Optional[str] = Field(default=None, description="Optional parent directory for VM folder")
    cpus: int = Field(default=2, description="Virtual CPU count")
    cores_per_socket: int = Field(default=2, description="Cores per virtual socket")
    memory_mb: int = Field(default=4096, description="Virtual RAM in Megabytes")
    disk_size_gb: int = Field(default=40, description="Virtual hard disk capacity in Gigabytes")
    network_type: str = Field(default="nat", description="Virtual network mode: 'nat', 'bridged', 'hostonly'")
    firmware: str = Field(default="uefi", description="Boot firmware: 'uefi' or 'bios'")
    secure_boot: bool = Field(default=True, description="Enable UEFI Secure Boot")
    unattended: UnattendedOptions = Field(default_factory=UnattendedOptions, description="Unattended installation options")


class InstallationStatus(BaseModel):
    """Live execution status of an in-progress automated installation."""

    vm_name: str = Field(description="Target VM name")
    stage: InstallationStage = Field(description="Current workflow stage")
    message: str = Field(description="Descriptive message for current stage")
    progress_percent: int = Field(description="Estimated progress percentage (0-100)")
    start_time: str = Field(description="ISO timestamp when installation began")
    duration_sec: float = Field(default=0.0, description="Elapsed seconds")
    reboot_count: int = Field(default=0, description="Number of reboots detected")
    latest_screenshot_path: Optional[str] = Field(default=None, description="Host path to latest capture")
    ip_address: Optional[str] = Field(default=None, description="Assigned guest IP address")
    tools_status: Optional[str] = Field(default=None, description="VMware Tools running status")
    is_verified: bool = Field(default=False, description="Whether guest OS was functionally verified")
    error: Optional[str] = Field(default=None, description="Error message if installation failed")


class InstallationReport(BaseModel):
    """Final comprehensive report summarizing the automated OS installation."""

    vm_name: str = Field(description="Virtual machine name")
    vmx_path: str = Field(description="Path to .vmx file")
    distro: str = Field(description="Target distribution profile")
    success: bool = Field(description="Overall success indicator")
    duration_seconds: float = Field(description="Total installation duration")
    hardware: Dict[str, Any] = Field(description="Summary of allocated virtual hardware")
    networking: Dict[str, Any] = Field(description="Assigned IP address, MAC, and network mode")
    credentials: Dict[str, str] = Field(description="Created administrator username and vault profile reference")
    verification_details: Dict[str, Any] = Field(description="Functional verification results (kernel, tools, disk)")
    screenshots_captured: List[str] = Field(default_factory=list, description="List of screenshot files taken during process")
    recommendations: List[str] = Field(default_factory=list, description="Follow-up configuration recommendations")
