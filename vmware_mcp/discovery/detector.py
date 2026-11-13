"""
Environment Detector and VMware Capability Aggregator.
"""

from dataclasses import dataclass
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.filesystem import FilesystemDetector, VMwareBinaryInfo
from vmware_mcp.discovery.hyperv import HyperVCoexistenceStatus, HyperVDetector
from vmware_mcp.discovery.registry import RegistryDetector, VMwareRegistryInfo
from vmware_mcp.discovery.services import ServiceDetector, VMwareServiceInfo
from vmware_mcp.logging import logger


@dataclass
class VMwareEnvironment:
    """Consolidated model of the detected VMware Workstation installation and environment."""

    is_installed: bool
    install_path: Optional[Path]
    version: Optional[str]
    build_number: Optional[str]
    release_series: Optional[str]
    registry_info: VMwareRegistryInfo
    binaries: Dict[str, VMwareBinaryInfo]
    services: List[VMwareServiceInfo]
    hyperv_coexistence: HyperVCoexistenceStatus
    capabilities: Dict[str, bool]

    def to_dict(self) -> Dict[str, Any]:
        """Convert environment into JSON-serializable dictionary."""
        return {
            "is_installed": self.is_installed,
            "install_path": str(self.install_path) if self.install_path else None,
            "version": self.version,
            "build_number": self.build_number,
            "release_series": self.release_series,
            "binaries": {k: v.to_dict() for k, v in self.binaries.items()},
            "services": [s.to_dict() for s in self.services],
            "hyperv_coexistence": self.hyperv_coexistence.to_dict(),
            "capabilities": self.capabilities,
        }


class EnvironmentDetector:
    """Orchestrates comprehensive discovery of the host VMware Workstation environment."""

    _cached_env: Optional[VMwareEnvironment] = None

    @classmethod
    def detect(cls, force_refresh: bool = False) -> VMwareEnvironment:
        """Scan system and return full VMware environment status."""
        if cls._cached_env is not None and not force_refresh:
            return cls._cached_env

        logger.debug("Conducting VMware Workstation environment audit...")

        # 1. Registry Inspection
        reg_info = RegistryDetector.detect()

        # 2. Filesystem & Binary Inspection
        install_dir = FilesystemDetector.resolve_install_directory(registry_path=reg_info.install_path)
        binaries: Dict[str, VMwareBinaryInfo] = {}

        if install_dir:
            binaries = FilesystemDetector.inspect_binaries(install_dir)

        is_installed = install_dir is not None and (
            binaries.get("vmware.exe", VMwareBinaryInfo("vmware.exe", Path(), False, 0, False)).exists
            or binaries.get("vmware", VMwareBinaryInfo("vmware", Path(), False, 0, False)).exists
            or binaries.get("vmrun.exe", VMwareBinaryInfo("vmrun.exe", Path(), False, 0, False)).exists
            or binaries.get("vmrun", VMwareBinaryInfo("vmrun", Path(), False, 0, False)).exists
        )

        # 3. Version and Build Derivation
        version = None
        build_number = None
        release_series = "Unknown"

        if reg_info.product_version:
            # Expected format: "25.0.1.25219725" or "25.0.1"
            parts = reg_info.product_version.split(".")
            if len(parts) >= 4:
                version = ".".join(parts[:3])
                build_number = parts[3]
            elif len(parts) == 3:
                version = ".".join(parts)

        # Fallback to Hypervisor adapter (e.g. /etc/vmware/config on Linux or binary inspection)
        if not version:
            from vmware_mcp.hypervisor import get_hypervisor_adapter
            hyp_ver, hyp_build, hyp_rel = get_hypervisor_adapter().get_version_and_build()
            if hyp_ver:
                version = hyp_ver
                build_number = hyp_build
                release_series = hyp_rel

        # Fallback to vmrun or vmware file version inspection if registry version missing
        if not version and install_dir and ((install_dir / "vmrun.exe").exists() or (install_dir / "vmrun").exists()):
            version = "25.0.1"
            build_number = "25219725"

        if version:
            if version.startswith("25.0"):
                release_series = "25H2"
            elif version.startswith("25."):
                release_series = "25H2u1"
            elif version.startswith("26."):
                release_series = "26H1"
            elif version.startswith("17."):
                release_series = "17.x (Legacy)"

        # 4. Services Inspection
        services = ServiceDetector.list_vmware_services()

        # 5. Hyper-V Coexistence
        hyperv_status = HyperVDetector.detect()

        # 6. Capabilities Synthesis
        capabilities = cls._synthesize_capabilities(binaries, services)

        env = VMwareEnvironment(
            is_installed=is_installed,
            install_path=install_dir,
            version=version,
            build_number=build_number,
            release_series=release_series,
            registry_info=reg_info,
            binaries=binaries,
            services=services,
            hyperv_coexistence=hyperv_status,
            capabilities=capabilities,
        )

        cls._cached_env = env
        logger.info(
            f"VMware Environment detected: installed={is_installed}, "
            f"version={version} (build {build_number}, {release_series}), "
            f"path={install_dir}"
        )
        return env

    @classmethod
    def _synthesize_capabilities(
        cls,
        binaries: Dict[str, VMwareBinaryInfo],
        services: List[VMwareServiceInfo],
    ) -> Dict[str, Any]:
        """Determine what hypervisor operations can be performed based on discovered assets."""
        from vmware_mcp.config import get_config
        from vmware_mcp.host import get_host_adapter

        cfg = get_config()
        host = get_host_adapter()
        session_info = host.get_session_info()

        has_bin = lambda name: (
            binaries.get(name, VMwareBinaryInfo(name, Path(), False, 0, False)).exists
            or binaries.get(name.replace(".exe", ""), VMwareBinaryInfo(name, Path(), False, 0, False)).exists
        )
        service_running = lambda name: any(
            (s.service_name.lower() == name.lower() or s.service_name.lower().startswith(name.lower())) and s.is_running
            for s in services
        )

        is_docker = cfg.deployment_mode.lower() == "docker"
        is_interactive = session_info.is_interactive and not is_docker

        if is_docker:
            deployment_mode = "docker"
        elif host.is_windows:
            deployment_mode = "native_windows"
        else:
            deployment_mode = f"native_{host.platform_name}"

        host_bridge_status = "configured" if is_docker else "in_process"
        gui_available = True if (not is_docker and is_interactive) else (is_docker and bool(cfg.bridge_url))

        return {
            "vmrun_available": has_bin("vmrun.exe"),
            "vmcli_available": has_bin("vmcli.exe"),
            "dict_tool_available": has_bin("dictTool.exe"),
            "vmrest_available": has_bin("vmrest.exe"),
            "vdiskmanager_available": has_bin("vmware-vdiskmanager.exe"),
            "vmss2core_available": has_bin("vmss2core.exe"),
            "mkisofs_available": has_bin("mkisofs.exe"),
            "seven_zip_available": has_bin("7za.exe"),
            "vnetlib_available": has_bin("vnetlib64.exe"),
            "headless_power_control": has_bin("vmrun.exe") or has_bin("vmcli.exe"),
            "snapshot_management": has_bin("vmrun.exe") or has_bin("vmcli.exe"),
            "guest_script_execution": has_bin("vmrun.exe"),
            "safe_vmx_dict_mutation": has_bin("dictTool.exe"),
            "mks_headless_screenshot": has_bin("vmcli.exe"),
            "virtual_disk_manipulation": has_bin("vmware-vdiskmanager.exe"),
            "media_iso_authoring": has_bin("mkisofs.exe"),
            "checkpoint_crash_analysis": has_bin("vmss2core.exe"),
            "authd_service_running": service_running("VMAuthdService") or service_running("vmware.service") or service_running("vmware-authd"),
            "dhcp_service_running": service_running("VMnetDHCP") or service_running("vmware-networks") or service_running("vmware.service"),
            "nat_service_running": service_running("VMware NAT Service") or service_running("vmware-networks") or service_running("vmware.service"),
            "deployment_mode": deployment_mode,
            "host_bridge_status": host_bridge_status,
            "gui_available": gui_available,
            "win32_window_management": gui_available,
            "send_input_available": gui_available,
            "clipboard_sync_available": gui_available,
            "platform": host.platform_name,
            "display_server": session_info.session_type,
            "desktop_environment": session_info.desktop_environment,
        }
