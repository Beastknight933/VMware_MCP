"""
Live Integration Tests against Actual VMware Workstation 25H2 Windows.
Verifies window discovery, display surface resolution, focus management,
and state transitions on real hypervisor desktop windows.
"""

from pathlib import Path
import pytest
import shutil
import subprocess
import time

from vmware_mcp.bridge.server import WindowsHostBridgeServer
from vmware_mcp.bridge.auth import generate_bridge_token
from vmware_mcp.gui.window import VMWindowController
from vmware_mcp.vmx.inventory import inventory_manager


def _get_target_vmx() -> Path:
    """Find a registered, on-disk VM to test against."""
    items = inventory_manager.list_inventory()
    for item in items:
        p = Path(item["vmx_path"])
        if p.is_file():
            return p
    pytest.skip("No registered VM found on disk for live GUI test.")


@pytest.mark.asyncio
async def test_actual_vmware_window_discovery_and_surface_resolution():
    vmx_path = _get_target_vmx()
    vmware_bin = r"C:\Program Files (x86)\VMware\VMware Workstation\vmware.exe"
    if not Path(vmware_bin).is_file():
        pytest.skip("VMware Workstation executable not found at standard path.")

    token = generate_bridge_token()
    server = WindowsHostBridgeServer(token=token)

    # Launch actual VMware Workstation GUI window
    proc = subprocess.Popen([vmware_bin, str(vmx_path)])
    try:
        # Give window a few seconds to initialize
        time.sleep(3.5)

        # 1. Discover all VMware windows
        windows = VMWindowController.find_all_vmware_windows()
        assert len(windows) >= 1, "Expected at least one VMware Workstation window."
        main_win = windows[0]
        assert main_win.hwnd > 0
        assert main_win.class_name in VMWindowController.VMWARE_WINDOW_CLASSES

        # 2. Resolve display surface via Bridge RPC
        surface_res = await server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "gui.resolve_vm_surface",
            "params": {"identifier": str(vmx_path)},
            "id": 1,
        })
        assert surface_res["result"] is not None
        surface = surface_res["result"]
        assert surface["main_window_hwnd"] == main_win.hwnd
        assert surface["viewport_hwnd"] > 0
        assert surface["viewport_rect"]["width"] > 0
        assert surface["viewport_rect"]["height"] > 0

        # 3. Focus VM via Bridge RPC
        focus_res = await server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "gui.focus_vm",
            "params": {"identifier": str(vmx_path)},
            "id": 2,
        })
        assert focus_res["result"] is not None
        assert focus_res["result"]["success"] is True

        # 4. Set window state (minimize then restore) via Bridge RPC
        min_res = await server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "gui.set_window_state",
            "params": {"hwnd": main_win.hwnd, "state": "minimize"},
            "id": 3,
        })
        assert min_res["result"]["success"] is True

        time.sleep(0.5)

        rest_res = await server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "gui.set_window_state",
            "params": {"hwnd": main_win.hwnd, "state": "restore"},
            "id": 4,
        })
        assert rest_res["result"]["success"] is True

        # 5. Process inspection finds vmware.exe
        procs_res = await server.dispatch_rpc({
            "jsonrpc": "2.0",
            "method": "process.list_hypervisor",
            "params": {},
            "id": 5,
        })
        vmware_procs = [p for p in procs_res["result"] if p["image_name"].lower() == "vmware.exe"]
        assert len(vmware_procs) >= 1

    finally:
        # Cleanly terminate vmware.exe
        proc.terminate()
        try:
            proc.wait(timeout=2.0)
        except Exception:
            subprocess.run(["taskkill", "/F", "/IM", "vmware.exe"], capture_output=True)
