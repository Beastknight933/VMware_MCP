"""
Virtual Machine Lifecycle and Power State Execution Tools.
"""

import time
from typing import Any, Dict
from pydantic import Field

from vmware_mcp.audit import audit_logger
from vmware_mcp.vm.lifecycle import LifecycleEngine
from vmware_mcp.vm.resolver import VMResolver


def register_lifecycle_tools(server: Any) -> None:
    """Register VM power lifecycle and window management tools."""

    @server.tool(
        name="vm_power_on",
        description="Power on a virtual machine headlessly (background) or in the visible VMware Workstation GUI.",
    )
    async def vm_power_on(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        headless: bool = Field(default=True, description="Whether to run headlessly without a GUI window (default: True)"),
    ) -> Dict[str, Any]:
        """Start a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.power_on(vmx_path, headless=headless)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_power_on", {"identifier": identifier, "headless": headless}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_power_on", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_power_off",
        description="Power off a virtual machine (graceful guest shutdown with 'soft' mode, or immediate power cut with 'hard' mode).",
    )
    async def vm_power_off(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        mode: str = Field(default="soft", description="'soft' (graceful OS shutdown via Tools) or 'hard' (forced immediate cut)"),
        timeout_sec: float = Field(default=60.0, description="Timeout in seconds for soft shutdown before failing"),
    ) -> Dict[str, Any]:
        """Stop a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.power_off(vmx_path, mode=mode, timeout_sec=timeout_sec)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_power_off", {"identifier": identifier, "mode": mode}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_power_off", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_restart",
        description="Reboot a running virtual machine ('soft' graceful restart or 'hard' power reset).",
    )
    async def vm_restart(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        mode: str = Field(default="soft", description="'soft' (graceful OS reboot) or 'hard' (immediate reset switch)"),
    ) -> Dict[str, Any]:
        """Reset or reboot a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.restart(vmx_path, mode=mode)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_restart", {"identifier": identifier, "mode": mode}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_restart", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_suspend",
        description="Suspend a running virtual machine, saving execution and memory state to a .vmss checkpoint file.",
    )
    async def vm_suspend(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
        mode: str = Field(default="soft", description="'soft' or 'hard' suspend"),
    ) -> Dict[str, Any]:
        """Suspend a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.suspend(vmx_path, mode=mode)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_suspend", {"identifier": identifier, "mode": mode}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_suspend", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_resume",
        description="Resume execution of a suspended virtual machine.",
    )
    async def vm_resume(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Resume a suspended virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.power_on(vmx_path, headless=True)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_resume", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_resume", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_pause",
        description="Temporarily freeze virtual CPU clocks without writing memory to disk.",
    )
    async def vm_pause(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Pause a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.pause(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_pause", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_pause", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_unpause",
        description="Unfreeze virtual CPU clocks and resume execution of a paused virtual machine.",
    )
    async def vm_unpause(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Unpause a virtual machine."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.unpause(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_unpause", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_unpause", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_open_gui",
        description="Open the VMware Workstation graphical desktop application window showing this virtual machine.",
    )
    async def vm_open_gui(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Open VM in the Workstation GUI window."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.open_gui(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_open_gui", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_open_gui", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise

    @server.tool(
        name="vm_close_gui",
        description="Close this virtual machine tab inside the VMware Workstation GUI interface.",
    )
    async def vm_close_gui(
        identifier: str = Field(description="VM display name, UUID, or .vmx path"),
    ) -> Dict[str, Any]:
        """Close VM tab in the Workstation GUI."""
        start = time.perf_counter()
        try:
            vmx_path = VMResolver.resolve_vmx(identifier)
            res = await LifecycleEngine.close_gui(vmx_path)
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_close_gui", {"identifier": identifier}, duration, True, res)
            return res
        except Exception as e:
            duration = (time.perf_counter() - start) * 1000
            audit_logger.record_event("vm_close_gui", {"identifier": identifier}, duration, False, error={"message": str(e)})
            raise
