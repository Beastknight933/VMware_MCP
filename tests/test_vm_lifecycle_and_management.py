"""
Integration Tests for Virtual Machine Management and Provisioning Tools.
"""

import json
from pathlib import Path
import tempfile
import pytest

from vmware_mcp.server import create_server


@pytest.mark.asyncio
async def test_vm_list_tool():
    """Verify vm_list returns valid structured list of virtual machines."""
    server = create_server()
    res = await server.call_tool("vm_list", {"include_offline": True})
    assert res.is_error is False

    data = json.loads(res.content[0].text)
    assert data["success"] is True
    assert "total_vms" in data
    assert isinstance(data["vms"], list)


@pytest.mark.asyncio
async def test_vm_get_info_and_state():
    """Verify vm_get_info and vm_get_state on an existing VM (Ubuntu 64-bit)."""
    server = create_server()
    res_list = await server.call_tool("vm_list", {})
    data_list = json.loads(res_list.content[0].text)

    candidates = [v for v in data_list["vms"] if v.get("exists_on_disk") and Path(v["vmx_path"]).is_file()]
    if not candidates:
        pytest.skip("No valid VMs present on host disk to test vm_get_info.")

    target_vm = candidates[0]
    target_name = target_vm["display_name"]

    # 1. Test vm_get_info
    res_info = await server.call_tool("vm_get_info", {"identifier": target_name})
    assert res_info.is_error is False
    data_info = json.loads(res_info.content[0].text)
    assert data_info["success"] is True
    assert data_info["display_name"] == target_name
    assert "num_vcpus" in data_info
    assert "memory_mb" in data_info

    # 2. Test vm_get_state
    res_state = await server.call_tool("vm_get_state", {"identifier": target_name})
    assert res_state.is_error is False
    data_state = json.loads(res_state.content[0].text)
    assert data_state["success"] is True
    assert data_state["power_state"] in ("on", "off", "paused", "suspended")


@pytest.mark.asyncio
async def test_vm_create_snapshot_and_safe_delete():
    """
    End-to-end integration test:
    1. Create a lightweight test VM
    2. Inspect its state
    3. Take a snapshot
    4. List snapshots
    5. Delete the snapshot
    6. Permanently delete the test VM with verification
    """
    server = create_server()
    with tempfile.TemporaryDirectory() as tmp_dir:
        vm_name = "Phase2_AutoTest_VM"
        target_path = Path(tmp_dir) / vm_name

        # 1. Create VM
        res_create = await server.call_tool(
            "vm_create",
            {
                "name": vm_name,
                "guest_os": "ubuntu-64",
                "target_dir": str(target_path),
                "vcpus": 2,
                "memory_mb": 1024,
                "disk_size_gb": 1,
            },
        )
        assert res_create.is_error is False
        data_create = json.loads(res_create.content[0].text)
        assert data_create["success"] is True
        vmx_file = Path(data_create["vmx_path"])
        assert vmx_file.is_file()

        # 2. Inspect state
        res_state = await server.call_tool("vm_get_state", {"identifier": str(vmx_file)})
        data_state = json.loads(res_state.content[0].text)
        assert data_state["power_state"] == "off"
        assert data_state["is_running"] is False

        # 3. Create snapshot
        res_snap = await server.call_tool(
            "vm_snapshot_create",
            {
                "identifier": str(vmx_file),
                "name": "BaseCleanSnap",
                "description": "Initial creation snapshot",
            },
        )
        assert res_snap.is_error is False
        data_snap = json.loads(res_snap.content[0].text)
        assert data_snap["success"] is True

        # 4. List snapshots
        res_snaps = await server.call_tool("vm_snapshot_list", {"identifier": str(vmx_file)})
        data_snaps = json.loads(res_snaps.content[0].text)
        assert data_snaps["success"] is True
        assert "BaseCleanSnap" in data_snaps["snapshot_names"]

        # 5. Delete snapshot
        res_del_snap = await server.call_tool(
            "vm_snapshot_delete",
            {
                "identifier": str(vmx_file),
                "name": "BaseCleanSnap",
            },
        )
        assert res_del_snap.is_error is False
        data_del_snap = json.loads(res_del_snap.content[0].text)
        assert data_del_snap["success"] is True

        # 6. Delete VM (Test safety token check first: confirm_destruction=False should fail)
        with pytest.raises(Exception):
            await server.call_tool(
                "vm_delete",
                {
                    "identifier": str(vmx_file),
                    "confirm_destruction": False,
                },
            )

        # Authorized deletion
        res_del = await server.call_tool(
            "vm_delete",
            {
                "identifier": str(vmx_file),
                "confirm_destruction": True,
                "target_name_match": vm_name,
            },
        )
        assert res_del.is_error is False
        data_del = json.loads(res_del.content[0].text)
        assert data_del["success"] is True
        assert not vmx_file.is_file()
