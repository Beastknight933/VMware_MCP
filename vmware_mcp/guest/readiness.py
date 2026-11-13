"""
Guest Operating System Readiness and Capability Discovery.
Probes VMware Tools, Network Accessibility, SSH, and WinRM Prerequisites.
"""

import asyncio
from pathlib import Path
import socket
from typing import Any, Dict, List, Optional
from pydantic import BaseModel, Field

from vmware_mcp.discovery.detector import EnvironmentDetector
from vmware_mcp.logging import logger
from vmware_mcp.process import process_runner
from vmware_mcp.vm.state import StateInspector
from vmware_mcp.vmx.parser import VMXParser


class GuestReadinessReport(BaseModel):
    """Detailed capability and readiness evaluation of a target virtual machine."""

    vmx_path: str
    display_name: str
    power_state: str
    tools_installed: bool
    tools_running: bool
    tools_status: str
    ip_address: Optional[str] = None
    ssh_available: bool = False
    winrm_available: bool = False
    available_backends: List[str] = Field(default_factory=list)
    recommended_backend: str = "none"
    is_ready_for_interaction: bool = False
    missing_prerequisites: List[str] = Field(default_factory=list)
    remediation_steps: List[str] = Field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return self.model_dump()


class GuestReadinessChecker:
    """Discovers whether in-guest automation is available and diagnoses missing prerequisites."""

    @classmethod
    async def _check_port(cls, ip: str, port: int, timeout: float = 0.8) -> bool:
        """Probe TCP port connectivity asynchronously."""
        try:
            _, writer = await asyncio.wait_for(
                asyncio.open_connection(ip, port),
                timeout=timeout,
            )
            writer.close()
            await writer.wait_closed()
            return True
        except (OSError, asyncio.TimeoutError):
            return False

    @classmethod
    async def check_readiness(cls, vmx_path: Path) -> GuestReadinessReport:
        """
        Evaluate full in-guest interaction readiness for a VM.

        Checks:
        1. VM Power State (must be 'on').
        2. VMware Tools state via vmrun checkToolsState.
        3. Guest IP Address resolution.
        4. Port 22 (SSH) and Port 5985 (WinRM) accessibility.
        """
        norm_vmx = vmx_path.resolve()
        state = await StateInspector.inspect(norm_vmx)
        entries = VMXParser.parse_file(norm_vmx)
        display_name = entries.get("displayName", norm_vmx.stem)

        missing: List[str] = []
        remediation: List[str] = []
        backends: List[str] = []

        # 1. Power State Check
        if state.power_state != "on":
            missing.append(f"Virtual machine is currently powered {state.power_state.upper()}.")
            remediation.append(f"Power on the VM using 'vm_power_on(identifier=\"{display_name}\")'.")

        # 2. VMware Tools Inspection
        tools_status = "unknown"
        tools_installed = False
        tools_running = False

        if state.power_state == "on":
            env = EnvironmentDetector.detect()
            vmrun_bin = env.binaries.get("vmrun.exe") or env.binaries.get("vmrun")
            if vmrun_bin and vmrun_bin.exists:
                from vmware_mcp.hypervisor import get_hypervisor_adapter
                hyp = get_hypervisor_adapter()
                target_flag = "fusion" if hyp.hypervisor_family == "fusion" else "ws"
                cmd = [str(vmrun_bin.path), "-T", target_flag, "checkToolsState", str(norm_vmx)]
                res = await process_runner.run(cmd, timeout_seconds=10)
                out = (res.stdout or "").strip().lower()
                tools_status = out
                if "running" in out:
                    tools_installed = True
                    tools_running = True
                    backends.append("tools")
                elif "installed" in out:
                    tools_installed = True
                    missing.append("VMware Tools is installed but the service (vmtoolsd) is not currently running.")
                    remediation.append("Start VMware Tools service inside guest ('systemctl start vmtoolsd' or 'net start vmtools').")
                else:
                    missing.append("VMware Tools is not installed or unresponsive.")
                    remediation.append("Install open-vm-tools (on Linux: 'sudo pacman -S open-vm-tools' or 'sudo apt install open-vm-tools') or use 'guest_tools_install'.")

        # 3. IP and Remote Port Probing
        ip_addr = state.ip_address
        ssh_avail = False
        winrm_avail = False

        if ip_addr and state.power_state == "on":
            ssh_avail = await cls._check_port(ip_addr, 22)
            if ssh_avail:
                backends.append("ssh")

            winrm_avail = await cls._check_port(ip_addr, 5985)
            if winrm_avail:
                backends.append("winrm")

        # 4. Determine Recommended Backend
        recommended = "none"
        if "tools" in backends:
            recommended = "tools"
        elif "ssh" in backends:
            recommended = "ssh"
        elif "winrm" in backends:
            recommended = "winrm"

        is_ready = len(backends) > 0

        return GuestReadinessReport(
            vmx_path=str(norm_vmx),
            display_name=display_name,
            power_state=state.power_state,
            tools_installed=tools_installed,
            tools_running=tools_running,
            tools_status=tools_status,
            ip_address=ip_addr,
            ssh_available=ssh_avail,
            winrm_available=winrm_avail,
            available_backends=backends,
            recommended_backend=recommended,
            is_ready_for_interaction=is_ready,
            missing_prerequisites=missing,
            remediation_steps=remediation,
        )
