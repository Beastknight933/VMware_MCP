"""
Virtual Machine State Inspection, Lock Analysis, and IP Discovery Engine.
"""

from dataclasses import dataclass
import os
from pathlib import Path
import re
from typing import Any, Dict, List, Optional

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vmx.parser import VMXParser


@dataclass
class VMLockInfo:
    """Details regarding active or stale .lck files in a VM directory."""

    is_locked: bool
    lock_paths: List[str]
    locking_pids: List[int]
    active_processes: List[int]
    is_stale: bool


@dataclass
class VMState:
    """Consolidated runtime state of a virtual machine."""

    vmx_path: str
    display_name: str
    power_state: str  # "on", "off", "paused", "suspended", "unknown"
    is_running: bool
    is_encrypted: bool
    lock_info: VMLockInfo
    tools_status: str  # "running", "installed", "not_running", "unmanaged", "unknown"
    ip_address: Optional[str]
    guest_os: str
    hardware_version: str

    def to_dict(self) -> Dict[str, Any]:
        return {
            "vmx_path": self.vmx_path,
            "display_name": self.display_name,
            "power_state": self.power_state,
            "is_running": self.is_running,
            "is_encrypted": self.is_encrypted,
            "is_locked": self.lock_info.is_locked,
            "lock_details": {
                "lock_paths": self.lock_info.lock_paths,
                "is_stale": self.lock_info.is_stale,
            },
            "tools_status": self.tools_status,
            "ip_address": self.ip_address,
            "guest_os": self.guest_os,
            "hardware_version": self.hardware_version,
        }


class StateInspector:
    """Inspects live hypervisor states, lock files, and network bindings."""

    DHCP_LEASES_PATH = Path(r"C:\ProgramData\VMware\vmnetdhcp.leases")

    @classmethod
    def _get_vmrun_path(cls, env) -> Path:
        """Resolve vmrun executable across Windows and Linux."""
        bin_info = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
        if bin_info and bin_info.exists:
            return bin_info.path
        if env.install_path:
            p = env.install_path / "vmrun.exe"
            if p.is_file():
                return p
            p_linux = env.install_path / "vmrun"
            if p_linux.is_file():
                return p_linux
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp_p = get_hypervisor_adapter().get_binary_path("vmrun")
        if hyp_p:
            return hyp_p
        return Path("vmrun.exe")

    @classmethod
    async def get_running_vm_paths(cls) -> List[str]:
        """Query vmrun list to obtain all currently running VMX paths."""
        env = EnvironmentDetector.detect()
        if not env.capabilities.get("vmrun_available"):
            return []

        vmrun_bin = cls._get_vmrun_path(env)
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        try:
            res = await process_runner.run([str(vmrun_bin), "-T", target_flag, "list"], timeout=10.0)
            if res.exit_code != 0:
                return []
            running = []
            for line in res.stdout.splitlines():
                line = line.strip()
                if line.lower().endswith(".vmx"):
                    running.append(str(Path(line).resolve()))
            return running
        except Exception as e:
            logger.warning(f"Failed to query running VMs: {e}")
            return []

    @classmethod
    async def inspect(cls, vmx_path: Path) -> VMState:
        """Inspect the comprehensive state of a target virtual machine."""
        if not vmx_path.is_file():
            raise FileNotFoundError(f"VMX file does not exist: {vmx_path}")

        norm_path_str = str(vmx_path.resolve())
        entries = VMXParser.parse_file(vmx_path)
        topology = VMXParser.extract_topology(entries)

        # 1. Lock check
        lock_info = cls.inspect_locks(vmx_path)

        # 2. Running & Power State
        running_vms = await cls.get_running_vm_paths()
        is_running = any(os.path.normcase(norm_path_str) == os.path.normcase(rvm) for rvm in running_vms)

        power_state = "off"
        if is_running:
            power_state = "on"
            # Deep query via vmcli Power query if available
            env = EnvironmentDetector.detect()
            if env.capabilities.get("vmcli_available"):
                vmcli_bin = env.install_path / "vmcli.exe"
                try:
                    res = await process_runner.run([str(vmcli_bin), norm_path_str, "Power", "query"], timeout=5.0)
                    if res.success:
                        for line in res.stdout.splitlines():
                            if line.lower().startswith("powerstate:"):
                                state_val = line.split(":", 1)[1].strip().lower()
                                if state_val in ("on", "off", "paused", "suspended"):
                                    power_state = state_val
                                    break
                except Exception as e:
                    logger.debug(f"vmcli Power query fallback: {e}")

        # 3. Tools Status
        tools_status = "unknown"
        if is_running:
            env = EnvironmentDetector.detect()
            if env.capabilities.get("vmrun_available"):
                vmrun_bin = cls._get_vmrun_path(env)
                try:
                    from vmware_mcp.hypervisor import get_hypervisor_adapter
                    hyp = get_hypervisor_adapter()
                    target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
                    res = await process_runner.run([str(vmrun_bin), "-T", target_flag, "checkToolsState", norm_path_str], timeout=5.0)
                    if res.success:
                        tools_status = res.stdout.strip().lower()
                except Exception:
                    pass

        # 4. IP Discovery (Active + Passive Fallback)
        ip_address = None
        if is_running:
            ip_address = await cls._discover_ip_active(vmx_path)
            if not ip_address:
                # Passive DHCP lease fallback
                macs = [nic["mac_address"] for nic in topology.get("network_adapters", []) if nic.get("mac_address")]
                ip_address = cls._discover_ip_passive(macs)

        return VMState(
            vmx_path=norm_path_str,
            display_name=topology["display_name"],
            power_state=power_state,
            is_running=is_running,
            is_encrypted=topology["is_encrypted"],
            lock_info=lock_info,
            tools_status=tools_status,
            ip_address=ip_address,
            guest_os=topology["guest_os"],
            hardware_version=topology["hardware_version"],
        )

    @classmethod
    def inspect_locks(cls, vmx_path: Path) -> VMLockInfo:
        """Scan VM directory for .lck files and determine whether locking processes are alive."""
        vm_dir = vmx_path.parent
        lock_dirs = list(vm_dir.glob("*.lck"))
        is_locked = len(lock_dirs) > 0

        locking_pids: List[int] = []
        active_pids: List[int] = []

        if is_locked:
            for lck in lock_dirs:
                # In VMware, .lck folder contains small files or PID in directory name/file
                for f in lck.glob("*"):
                    try:
                        content = f.read_text(errors="ignore").strip()
                        pids = re.findall(r"\b\d{2,6}\b", content)
                        for pid_str in pids:
                            pid = int(pid_str)
                            locking_pids.append(pid)
                            if cls._is_pid_running(pid):
                                active_pids.append(pid)
                    except OSError:
                        pass

        is_stale = is_locked and len(active_pids) == 0

        return VMLockInfo(
            is_locked=is_locked,
            lock_paths=[str(p) for p in lock_dirs],
            locking_pids=list(set(locking_pids)),
            active_processes=list(set(active_pids)),
            is_stale=is_stale,
        )

    @classmethod
    def _is_pid_running(cls, pid: int) -> bool:
        """Check if a process ID is currently active on Windows."""
        if os.name != "nt":
            return False
        try:
            import ctypes
            kernel32 = ctypes.windll.kernel32
            SYNCHRONIZE = 0x00100000
            PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
            h_proc = kernel32.OpenProcess(SYNCHRONIZE | PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
            if h_proc != 0:
                kernel32.CloseHandle(h_proc)
                return True
            return False
        except Exception:
            return False

    @classmethod
    async def _discover_ip_active(cls, vmx_path: Path) -> Optional[str]:
        """Query guest IP via vmrun getGuestIPAddress."""
        env = EnvironmentDetector.detect()
        if not env.capabilities.get("vmrun_available"):
            return None
        vmrun_bin = cls._get_vmrun_path(env)
        from vmware_mcp.hypervisor import get_hypervisor_adapter
        hyp = get_hypervisor_adapter()
        target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
        try:
            res = await process_runner.run([str(vmrun_bin), "-T", target_flag, "getGuestIPAddress", str(vmx_path)], timeout=5.0)
            if res.success:
                ip = res.stdout.strip()
                if re.match(r"^\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}$", ip):
                    return ip
        except Exception:
            pass
        return None

    @classmethod
    def _discover_ip_passive(cls, mac_addresses: List[str]) -> Optional[str]:
        """Correlate virtual MAC addresses against vmnetdhcp.leases to find assigned IP."""
        from vmware_mcp.network.dhcp import DHCPManager
        lease_path = DHCPManager.get_default_lease_file()
        if not lease_path.is_file() and cls.DHCP_LEASES_PATH.is_file():
            lease_path = cls.DHCP_LEASES_PATH

        if not lease_path.is_file() or not mac_addresses:
            return None

        clean_macs = {mac.lower().replace("-", ":") for mac in mac_addresses}
        try:
            content = lease_path.read_text(encoding="utf-8", errors="replace")
            # Parse lease blocks: lease <IP> { ... hardware ethernet <MAC>; ... }
            pattern = re.compile(r"lease\s+(\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3})\s*\{([^}]+)\}", re.DOTALL)
            matches = pattern.findall(content)

            # Search in reverse (most recent lease at end)
            for ip, body in reversed(matches):
                hw_match = re.search(r"hardware\s+ethernet\s+([0-9a-fA-F:]{17})", body)
                if hw_match:
                    lease_mac = hw_match.group(1).lower()
                    if lease_mac in clean_macs:
                        return ip
        except Exception as e:
            logger.debug(f"Failed to parse DHCP leases: {e}")

        return None
