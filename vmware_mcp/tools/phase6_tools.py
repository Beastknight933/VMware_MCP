"""
MCP Tools for VMware Networking, Storage Management, and Automated Unattended OS Installation (Phase 6).
"""

from pathlib import Path
import time
from typing import Any, Dict, List, Optional
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.installation.installer_engine import AutomatedInstallerEngine
from vmware_mcp.installation.models import DistroProfile, InstallationPlan, UnattendedOptions
from vmware_mcp.installation.profiles import get_profile
from vmware_mcp.network.connectivity import ConnectivityTester
from vmware_mcp.network.dhcp import DHCPManager
from vmware_mcp.network.discovery import VMnetDiscovery
from vmware_mcp.network.nat import NATManager
from vmware_mcp.network.troubleshooter import NetworkTroubleshooter
from vmware_mcp.storage.chain_validator import DiskChainValidator
from vmware_mcp.storage.disk_manager import DiskManager
from vmware_mcp.storage.iso_manager import ISOManager
from vmware_mcp.storage.models import DiskFormatType
from vmware_mcp.storage.vmdk_parser import VMDKParser
from vmware_mcp.vm.resolver import VMResolver


def register_phase6_tools(server: Any) -> None:
    """Register Networking, Storage, and Automated Installation tools."""

    # ==========================================
    # PART A: NETWORKING TOOLS
    # ==========================================

    @server.tool(
        name="net_list_vmnets",
        description="Discover all VMware virtual networks (VMnet0 to VMnet19), topologies (bridged, host_only, nat), subnets, DHCP settings, and host adapters.",
    )
    async def net_list_vmnets() -> Dict[str, Any]:
        """List all virtual networks."""
        start = time.perf_counter()
        try:
            vmnets = await VMnetDiscovery.discover_all_vmnets()
            res = {"vmnets": [v.model_dump() for v in vmnets], "total_count": len(vmnets)}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_vmnets", {}, duration, True, {"count": len(vmnets)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_vmnets", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_list_dhcp_leases",
        description="Query active and recorded DHCP leases from the VMware DHCP server (VMnetDHCP), correlating IPs, MACs, and client hostnames.",
    )
    async def net_list_dhcp_leases(
        active_only: bool = Field(default=True, description="Only return currently unexpired leases"),
    ) -> Dict[str, Any]:
        """List DHCP leases."""
        start = time.perf_counter()
        try:
            leases = DHCPManager.get_active_leases() if active_only else DHCPManager.parse_leases()
            res = {"leases": [l.model_dump() for l in leases], "count": len(leases), "active_only": active_only}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_dhcp_leases", {"active_only": active_only}, duration, True, {"count": len(leases)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_dhcp_leases", {"active_only": active_only}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_list_port_forwarding",
        description="Inspect inbound NAT port forwarding rules configured in vmnetnat.conf (mapping host ports to guest VM IP:port).",
    )
    async def net_list_port_forwarding() -> Dict[str, Any]:
        """List NAT port forwarding rules."""
        start = time.perf_counter()
        try:
            rules = NATManager.list_port_forward_rules()
            res = {"rules": [r.model_dump() for r in rules], "count": len(rules)}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_port_forwarding", {}, duration, True, {"count": len(rules)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_list_port_forwarding", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_add_port_forwarding",
        description="Add a TCP or UDP inbound port forwarding rule to VMware NAT (vmnetnat.conf).",
    )
    async def net_add_port_forwarding(
        protocol: str = Field(description="Network protocol: 'tcp' or 'udp'"),
        host_port: int = Field(description="Inbound port on the Windows host (1-65535)"),
        guest_ip: str = Field(description="Destination guest VM IP address"),
        guest_port: int = Field(description="Destination port inside guest VM (1-65535)"),
        description: Optional[str] = Field(default=None, description="Optional rule description or service label"),
        dry_run: bool = Field(default=False, description="Preview configuration change without modifying disk"),
    ) -> Dict[str, Any]:
        """Add port forwarding rule."""
        start = time.perf_counter()
        params = {"protocol": protocol, "host_port": host_port, "guest_ip": guest_ip, "guest_port": guest_port, "dry_run": dry_run}
        try:
            res = NATManager.add_port_forward_rule(protocol, host_port, guest_ip, guest_port, description, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_add_port_forwarding", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_add_port_forwarding", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_remove_port_forwarding",
        description="Remove an inbound NAT port forwarding rule from vmnetnat.conf by protocol and host port.",
    )
    async def net_remove_port_forwarding(
        protocol: str = Field(description="Network protocol: 'tcp' or 'udp'"),
        host_port: int = Field(description="Inbound host port to remove"),
        dry_run: bool = Field(default=False, description="Preview removal without modifying disk"),
    ) -> Dict[str, Any]:
        """Remove port forwarding rule."""
        start = time.perf_counter()
        params = {"protocol": protocol, "host_port": host_port, "dry_run": dry_run}
        try:
            res = NATManager.remove_port_forward_rule(protocol, host_port, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_remove_port_forwarding", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_remove_port_forwarding", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_test_connectivity",
        description="Test network reachability from host to target IP via ICMP echo ping and TCP service port probing.",
    )
    async def net_test_connectivity(
        target_ip: str = Field(description="Target IPv4 address to test"),
        ports: Optional[List[int]] = Field(default=None, description="Optional TCP ports to probe (default: [22, 80, 443, 5985])"),
        timeout_sec: float = Field(default=3.0, description="Probe timeout in seconds"),
    ) -> Dict[str, Any]:
        """Test target connectivity."""
        start = time.perf_counter()
        try:
            res = await ConnectivityTester.test_connectivity(target_ip, ports_to_probe=ports, timeout_sec=timeout_sec)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_test_connectivity", {"target_ip": target_ip}, duration, True, res.model_dump())
            return res.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_test_connectivity", {"target_ip": target_ip}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_test_vm_connectivity",
        description="Resolve a virtual machine's MAC address from its VMX, look up its assigned IP, and run reachability tests.",
    )
    async def net_test_vm_connectivity(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        ports: Optional[List[int]] = Field(default=None, description="Optional TCP ports to probe (e.g. [22, 5985])"),
    ) -> Dict[str, Any]:
        """Test VM connectivity."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await ConnectivityTester.test_vm_connectivity(vmx_path, ports_to_probe=ports)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_test_vm_connectivity", {"identifier": identifier}, duration, True, res.model_dump())
            return res.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_test_vm_connectivity", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="net_troubleshoot",
        description="Run deep diagnostic analysis across VMware networking services, host adapters, DHCP status, and NAT configuration.",
    )
    async def net_troubleshoot() -> Dict[str, Any]:
        """Troubleshoot virtual networking."""
        start = time.perf_counter()
        try:
            res = await NetworkTroubleshooter.troubleshoot()
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_troubleshoot", {}, duration, True, res.model_dump())
            return res.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("net_troubleshoot", {}, duration, False, error={"message": str(e)})
            raise

    # ==========================================
    # PART B: STORAGE TOOLS
    # ==========================================

    @server.tool(
        name="storage_discover_disks",
        description="Scan a folder for VMware Virtual Disks (.vmdk), parsing capacities, formats, and filtering extent slices.",
    )
    async def storage_discover_disks(
        directory_path: str = Field(description="Directory path to scan for virtual disks"),
        recursive: bool = Field(default=True, description="Scan subdirectories recursively"),
    ) -> Dict[str, Any]:
        """Discover virtual disks."""
        start = time.perf_counter()
        try:
            folder = Path(directory_path).resolve()
            disks = DiskManager.discover_disks(folder, recursive=recursive)
            res = {"disks": [d.model_dump() for d in disks], "count": len(disks), "scanned_path": str(folder)}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_discover_disks", {"path": directory_path}, duration, True, {"count": len(disks)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_discover_disks", {"path": directory_path}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_inspect_vmdk",
        description="Inspect complete VMDK descriptor details (CID, parentCID, extents, storage format, capacity, geometry, and adapter type).",
    )
    async def storage_inspect_vmdk(
        vmdk_path: str = Field(description="Path to .vmdk file or descriptor"),
    ) -> Dict[str, Any]:
        """Inspect VMDK descriptor."""
        start = time.perf_counter()
        try:
            path = Path(vmdk_path).resolve()
            info = VMDKParser.parse_file(path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_inspect_vmdk", {"path": vmdk_path}, duration, True, info.model_dump())
            return info.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_inspect_vmdk", {"path": vmdk_path}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_create_disk",
        description="Create a new virtual disk (.vmdk) using vmware-vdiskmanager (supports growable, split, and preallocated formats).",
    )
    async def storage_create_disk(
        disk_path: str = Field(description="Destination .vmdk file path"),
        size_gb: int = Field(description="Disk capacity in Gigabytes (1-8192)"),
        adapter_type: str = Field(default="lsilogic", description="Adapter type: 'lsilogic', 'buslogic', 'ide', 'nvme', 'sata'"),
        disk_type: str = Field(default="0", description="Disk type: '0' (single growable), '1' (split growable), '2' (preallocated), etc."),
        dry_run: bool = Field(default=False, description="Preview disk creation command without writing to disk"),
    ) -> Dict[str, Any]:
        """Create virtual disk."""
        start = time.perf_counter()
        params = {"disk_path": disk_path, "size_gb": size_gb, "adapter_type": adapter_type, "disk_type": disk_type, "dry_run": dry_run}
        try:
            dtype = DiskFormatType(disk_type)
            res = await DiskManager.create_disk(Path(disk_path), size_gb, adapter_type, dtype, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_create_disk", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_create_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_expand_disk",
        description="Expand an existing virtual disk (.vmdk) to a larger capacity with snapshot dependency safety validation.",
    )
    async def storage_expand_disk(
        disk_path: str = Field(description="Target .vmdk file path to expand"),
        new_size_gb: int = Field(description="New target capacity in Gigabytes (must exceed current capacity)"),
        dry_run: bool = Field(default=False, description="Preview expansion without modifying disk"),
    ) -> Dict[str, Any]:
        """Expand virtual disk."""
        start = time.perf_counter()
        params = {"disk_path": disk_path, "new_size_gb": new_size_gb, "dry_run": dry_run}
        try:
            res = await DiskManager.expand_disk(Path(disk_path), new_size_gb, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_expand_disk", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_expand_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_convert_disk",
        description="Convert virtual disk storage format (e.g. split sparse to monolithic, or thin to preallocated) via vmware-vdiskmanager.",
    )
    async def storage_convert_disk(
        source_vmdk: str = Field(description="Source .vmdk file path"),
        dest_vmdk: str = Field(description="Destination converted .vmdk file path"),
        dest_type: str = Field(default="0", description="Target disk type: '0' (monolithic growable), '1' (split growable), '2' (preallocated)"),
        dry_run: bool = Field(default=False, description="Preview conversion command without modifying disk"),
    ) -> Dict[str, Any]:
        """Convert virtual disk format."""
        start = time.perf_counter()
        params = {"source": source_vmdk, "destination": dest_vmdk, "dest_type": dest_type, "dry_run": dry_run}
        try:
            dtype = DiskFormatType(dest_type)
            res = await DiskManager.convert_disk(Path(source_vmdk), Path(dest_vmdk), dtype, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_convert_disk", params, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_convert_disk", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_check_disk",
        description="Execute consistency and chain validation checks on a virtual disk using vmware-vdiskmanager -R and -e.",
    )
    async def storage_check_disk(
        disk_path: str = Field(description="Path to .vmdk file"),
    ) -> Dict[str, Any]:
        """Check disk consistency."""
        start = time.perf_counter()
        try:
            res = await DiskManager.check_disk_consistency(Path(disk_path))
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_check_disk", {"disk_path": disk_path}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_check_disk", {"disk_path": disk_path}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_validate_chain",
        description="Inspect and validate a snapshot delta disk dependency chain (verifying CID -> parentCID linkages and detecting broken links).",
    )
    async def storage_validate_chain(
        leaf_vmdk: str = Field(description="Active or snapshot delta .vmdk file path"),
    ) -> Dict[str, Any]:
        """Validate disk chain."""
        start = time.perf_counter()
        try:
            chain_info = DiskChainValidator.build_chain(Path(leaf_vmdk))
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_validate_chain", {"leaf_vmdk": leaf_vmdk}, duration, True, chain_info.model_dump())
            return chain_info.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_validate_chain", {"leaf_vmdk": leaf_vmdk}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_discover_isos",
        description="Search common host folders for ISO images and correlate which virtual machines currently mount each image.",
    )
    async def storage_discover_isos(
        search_paths: Optional[List[str]] = Field(default=None, description="Optional custom directories to search for ISOs"),
        recursive: bool = Field(default=True, description="Scan directories recursively"),
    ) -> Dict[str, Any]:
        """Discover ISO images."""
        start = time.perf_counter()
        try:
            paths = [Path(p) for p in search_paths] if search_paths else None
            isos = ISOManager.discover_isos(search_paths=paths, recursive=recursive)
            res = {"isos": [i.model_dump() for i in isos], "count": len(isos)}
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_discover_isos", {}, duration, True, {"count": len(isos)})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_discover_isos", {}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="storage_inspect_iso",
        description="Inspect an ISO image file's validity, size in MB/GB, and check ISO 9660 volume descriptors.",
    )
    async def storage_inspect_iso(
        iso_path: str = Field(description="Path to ISO image file"),
    ) -> Dict[str, Any]:
        """Inspect ISO image."""
        start = time.perf_counter()
        try:
            info = ISOManager.inspect_iso(Path(iso_path))
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_inspect_iso", {"iso_path": iso_path}, duration, True, info.model_dump())
            return info.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("storage_inspect_iso", {"iso_path": iso_path}, duration, False, error={"message": str(e)})
            raise

    # ==========================================
    # PART C: AUTOMATED INSTALLATION TOOLS
    # ==========================================

    @server.tool(
        name="install_automated_os",
        description="Execute end-to-end unattended virtual machine installation pipeline (provisions VM, synthesizes unattended floppy, attaches ISO, and boots).",
    )
    async def install_automated_os(
        vm_name: str = Field(description="Virtual machine display and folder name"),
        distro: str = Field(description="Target distribution: 'ubuntu', 'debian', 'fedora', 'cachyos', 'arch', 'windows11', 'windows_server'"),
        iso_path: str = Field(description="Path to installer ISO image"),
        cpus: int = Field(default=2, description="Virtual CPU count"),
        cores_per_socket: int = Field(default=2, description="Cores per virtual socket"),
        memory_mb: int = Field(default=4096, description="Virtual RAM in Megabytes"),
        disk_size_gb: int = Field(default=40, description="Virtual disk capacity in Gigabytes"),
        network_type: str = Field(default="nat", description="Virtual network mode: 'nat', 'bridged', 'hostonly'"),
        firmware: str = Field(default="uefi", description="Boot firmware: 'uefi' or 'bios'"),
        secure_boot: bool = Field(default=True, description="Enable UEFI Secure Boot"),
        username: str = Field(default="vmadmin", description="Primary administrator username"),
        password: str = Field(default="VMwareMCP2026!", description="Primary administrator password"),
        hostname: Optional[str] = Field(default=None, description="System hostname (default: vm_name)"),
        dry_run: bool = Field(default=False, description="Preview entire installation execution plan without executing"),
    ) -> Dict[str, Any]:
        """Execute automated OS installation."""
        start = time.perf_counter()
        params = {"vm_name": vm_name, "distro": distro, "iso_path": iso_path, "dry_run": dry_run}
        try:
            d_enum = DistroProfile(distro.lower().strip())
            unattended = UnattendedOptions(
                hostname=hostname or vm_name.lower().replace(" ", "-"),
                username=username,
                password=password,
            )
            plan = InstallationPlan(
                vm_name=vm_name,
                distro=d_enum,
                iso_path=iso_path,
                cpus=cpus,
                cores_per_socket=cores_per_socket,
                memory_mb=memory_mb,
                disk_size_gb=disk_size_gb,
                network_type=network_type,
                firmware=firmware,
                secure_boot=secure_boot,
                unattended=unattended,
            )
            report = await AutomatedInstallerEngine.run_installation(plan, dry_run=dry_run)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("install_automated_os", params, duration, True, report.model_dump())
            return report.model_dump()
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("install_automated_os", params, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="install_generate_unattended_config",
        description="Generate distribution-specific unattended installation files (autounattend.xml, preseed.cfg, ks.cfg, or cloud-init user-data).",
    )
    async def install_generate_unattended_config(
        distro: str = Field(description="Target distribution: 'ubuntu', 'debian', 'fedora', 'cachyos', 'arch', 'windows11', 'windows_server'"),
        username: str = Field(default="vmadmin", description="Administrator username"),
        password: str = Field(default="VMwareMCP2026!", description="Administrator password"),
        hostname: str = Field(default="vm-guest", description="System hostname"),
        timezone: str = Field(default="UTC", description="System timezone"),
        output_file: Optional[str] = Field(default=None, description="Optional path to write virtual floppy (.flp) image"),
    ) -> Dict[str, Any]:
        """Generate unattended configuration."""
        start = time.perf_counter()
        params = {"distro": distro, "username": username, "hostname": hostname}
        try:
            d_enum = DistroProfile(distro.lower().strip())
            options = UnattendedOptions(hostname=hostname, username=username, password=password, timezone=timezone)
            profile_cls = get_profile(d_enum)
            config_bytes_dict = profile_cls.generate_configs(options)

            # Convert bytes to string preview
            files_preview = {k: v.decode("utf-8", errors="replace") for k, v in config_bytes_dict.items()}

            floppy_generated: Optional[str] = None
            if output_file:
                out_path = Path(output_file).resolve()
                UnattendedMediaBuilder.create_fat12_floppy(config_bytes_dict, out_path)
                floppy_generated = str(out_path)

            res = {
                "distro": distro,
                "files": files_preview,
                "floppy_image_path": floppy_generated,
                "success": True,
            }
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("install_generate_unattended_config", params, duration, True, {"files": list(files_preview.keys())})
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("install_generate_unattended_config", params, duration, False, error={"message": str(e)})
            raise
