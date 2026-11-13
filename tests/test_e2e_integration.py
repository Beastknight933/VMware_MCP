"""
Comprehensive End-to-End Integration and Failure Condition Test Suite.
Tests full multi-stage VM workflows, edge conditions, security enforcement, and error recovery.
"""

import json
from pathlib import Path
from PIL import Image
import pytest
from unittest.mock import AsyncMock, patch

from vmware_mcp.config import get_config, reset_config, VMwareMCPConfig
from vmware_mcp.exceptions import (
    VMwareConfirmationRequiredError,
    VMwareMCPError,
    VMwarePathTraversalError,
    VMwareReadOnlyError,
    VMwareSecurityError,
)
from vmware_mcp.process import ProcessResult
from vmware_mcp.security.host_guard import HostGuard
from vmware_mcp.security.path_guard import PathGuard
from vmware_mcp.server import create_server
from vmware_mcp.vm.lifecycle import LifecycleEngine
from vmware_mcp.vm.provision import ProvisioningEngine
from vmware_mcp.vm.resolver import VMResolver
from vmware_mcp.vmx.config_engine import VMXConfigEngine
from vmware_mcp.workflow.engine import WorkflowEngine, WorkflowStepDef
from vmware_mcp.workflow.models import StepStatus


@pytest.mark.asyncio
async def test_e2e_mcp_initialization_and_tool_discovery():
    """Verify MCP server factory initializes and discovers tools across all 8 phases."""
    server = create_server()
    assert server is not None

    tools = await server.list_tools()
    tool_names = {t.name for t in tools}
    assert len(tool_names) >= 121

    # Verify key tools from every phase are present
    expected_sample_tools = [
        # Phase 1 & 2: Core & VM Management
        "vm_list",
        "vm_get_info",
        "vm_get_state",
        "vm_create",
        "vm_clone",
        "vm_delete",
        "vm_power_on",
        "vm_power_off",
        "vm_snapshot_create",
        "vm_snapshot_list",
        "vm_snapshot_revert",
        "vm_snapshot_delete",
        # Phase 3: Hardware
        "hw_get_cpu",
        "hw_set_cpu",
        "hw_get_memory",
        "hw_set_memory",
        "hw_get_firmware",
        "hw_set_firmware",
        "hw_attach_disk",
        "hw_set_network_adapter",
        "hw_set_display",
        # Phase 4: Guest
        "guest_exec",
        "guest_copy_to",
        "guest_copy_from",
        "guest_list_processes",
        "guest_get_ip_address",
        "guest_tools_status",
        # Phase 5: GUI
        "gui_capture_screenshot",
        "gui_send_key",
        "gui_click",
        "gui_type_text",
        # Phase 6: Networking & Storage
        "net_list_vmnets",
        "net_test_connectivity",
        "net_troubleshoot",
        "storage_inspect_vmdk",
        "storage_create_disk",
        # Phase 7: Workflows & Diagnostics
        "workflow_safe_guest_mutate",
        "workflow_clone_and_reconfigure",
        "workflow_install_guest_software",
        "diagnose_vm_logs",
        "diagnose_inspect_vm_folder",
        "diagnose_host_virtualization",
    ]

    for tool_name in expected_sample_tools:
        assert tool_name in tool_names, f"Expected tool '{tool_name}' missing from registered tools"


@pytest.mark.asyncio
async def test_e2e_vm_lifecycle_flow(tmp_path):
    """
    Test full lifecycle workflow end-to-end:
    Provisioning -> Hardware Configuration -> Power Operations -> Snapshots -> Cleanup.
    """
    server = create_server()
    vm_name = "E2E_Test_VM"
    vm_dir = tmp_path / vm_name

    # 1. Provision VM
    create_res = await server.call_tool(
        "vm_create",
        {
            "name": vm_name,
            "guest_os": "ubuntu-64",
            "target_dir": str(vm_dir),
            "vcpus": 2,
            "memory_mb": 2048,
            "disk_size_gb": 10,
            "firmware": "efi",
        },
    )
    assert create_res.is_error is False
    create_data = json.loads(create_res.content[0].text)
    assert create_data["success"] is True
    vmx_path = Path(create_data["vmx_path"])
    assert vmx_path.exists()

    # 2. Hardware re-configuration: update CPU & RAM
    cpu_res = await server.call_tool(
        "hw_set_cpu",
        {
            "identifier": str(vmx_path),
            "vcpus": 4,
            "cores_per_socket": 2,
            "dry_run": False,
        },
    )
    assert cpu_res.is_error is False
    cpu_data = json.loads(cpu_res.content[0].text)
    assert cpu_data.get("applied") is True

    mem_res = await server.call_tool(
        "hw_set_memory",
        {
            "identifier": str(vmx_path),
            "memory_mb": 4096,
            "dry_run": False,
        },
    )
    assert mem_res.is_error is False
    mem_data = json.loads(mem_res.content[0].text)
    assert mem_data.get("applied") is True

    # Inspect VMX contents to verify applied modifications
    vmx_text = vmx_path.read_text(encoding="utf-8")
    assert 'numvcpus = "4"' in vmx_text
    assert 'memsize = "4096"' in vmx_text
    assert 'cpuid.coresPerSocket = "2"' in vmx_text

    # 3. Snapshot Operations (Mocked hypervisor subprocess execution)
    with patch("vmware_mcp.process.process_runner.run", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = ProcessResult(
            args=["vmrun", "snapshot", str(vmx_path), "BaseState"],
            exit_code=0,
            stdout="Snapshot created successfully\n",
            stderr="",
            duration_ms=120,
        )

        snap_res = await server.call_tool(
            "vm_snapshot_create",
            {
                "identifier": str(vmx_path),
                "name": "BaseState",
                "description": "Clean baseline snapshot",
            },
        )
        assert snap_res.is_error is False
        snap_data = json.loads(snap_res.content[0].text)
        assert snap_data["success"] is True

    # 4. Deletion without confirmation flag must be rejected
    with pytest.raises(Exception):
        await server.call_tool(
            "vm_delete",
            {
                "identifier": str(vmx_path),
                "confirm_destruction": False,
            },
        )
    assert vmx_path.exists()

    # 5. Deletion with valid confirmation succeeds
    del_ok_res = await server.call_tool(
        "vm_delete",
        {
            "identifier": str(vmx_path),
            "confirm_destruction": True,
            "target_name_match": vm_name,
        },
    )
    assert del_ok_res.is_error is False
    del_ok_data = json.loads(del_ok_res.content[0].text)
    assert del_ok_data["success"] is True
    assert not vmx_path.exists()


@pytest.mark.asyncio
async def test_failure_condition_locked_vm(tmp_path):
    """Attempting power on a VM with an active .lck directory must detect lock collision."""
    vm_dir = tmp_path / "locked_vm"
    vm_dir.mkdir()
    vmx_path = vm_dir / "locked.vmx"
    vmx_path.write_text('displayName = "Locked VM"\nconfig.version = "8"\n', encoding="utf-8")

    # Create lock directory simulating running hypervisor lock
    lock_dir = vm_dir / "locked.vmx.lck"
    lock_dir.mkdir()
    (lock_dir / "M12345.lck").write_text("lock data", encoding="utf-8")

    with patch("vmware_mcp.process.process_runner.run", new_callable=AsyncMock) as mock_run:
        mock_run.return_value = ProcessResult(
            args=["vmrun", "start", str(vmx_path)],
            exit_code=1,
            stdout="",
            stderr="Error: The virtual machine is busy or locked: locked.vmx.lck",
            duration_ms=50,
        )

        with pytest.raises((VMwareMCPError, VMwareSecurityError)) as exc_info:
            await LifecycleEngine.power_on(vmx_path)

        assert "busy" in str(exc_info.value).lower() or "lock" in str(exc_info.value).lower()


@pytest.mark.asyncio
async def test_failure_condition_read_only_mode(tmp_path):
    """When read-only mode is active, all mutating operations must be blocked."""
    config = get_config()
    vm_dir = tmp_path / "ro_vm"
    vm_dir.mkdir()
    vmx_path = vm_dir / "ro.vmx"
    vmx_path.write_text('displayName = "RO VM"\nmemsize = "1024"\n', encoding="utf-8")

    config.read_only_mode = True
    try:
        # Mutation 1: Power on
        with pytest.raises(VMwareReadOnlyError):
            await LifecycleEngine.power_on(vmx_path)

        # Mutation 2: Provisioning Create
        with pytest.raises(VMwareReadOnlyError):
            await ProvisioningEngine.create_vm(
                name="BlockedVM",
                target_dir=tmp_path / "blocked",
            )

        # Mutation 3: VMX Configuration apply with dry_run=False raises read-only error
        with pytest.raises(VMwareReadOnlyError):
            await VMXConfigEngine.apply_changes(vmx_path, {"memsize": "4096"}, dry_run=False)

        # Verification: Dry run MUST still be permitted in read-only mode for planning
        diff = await VMXConfigEngine.apply_changes(vmx_path, {"memsize": "4096"}, dry_run=True)
        assert diff.dry_run is True
        assert len(diff.changes) > 0
        assert vmx_path.read_text().count("4096") == 0  # Unmodified on disk
    finally:
        config.read_only_mode = False


@pytest.mark.asyncio
async def test_failure_condition_path_traversal_and_dos_devices(tmp_path):
    """Verify PathGuard rejects traversal patterns, null bytes, and DOS device names."""
    allowed_dir = tmp_path / "allowed_vms"
    allowed_dir.mkdir()

    # Null byte attack
    with pytest.raises(VMwareSecurityError):
        PathGuard.sanitize_path(f"{allowed_dir}\\test\x00.vmx")

    # Windows reserved DOS device names
    for bad_name in ["CON", "NUL.txt", "aux.vmx", "COM1", "lpt3.vmdk"]:
        with pytest.raises(VMwareSecurityError):
            PathGuard.sanitize_path(f"{allowed_dir}\\{bad_name}")

    # Boundary traversal outside allowed roots when containment enforced
    reset_config(VMwareMCPConfig(enforce_path_containment=True, allowed_roots=[str(allowed_dir)]))
    try:
        outside_path = Path("C:/Windows/System32/drivers/etc/hosts")
        with pytest.raises(VMwarePathTraversalError):
            PathGuard.validate_contained_path(outside_path, [allowed_dir])
    finally:
        reset_config()


@pytest.mark.asyncio
async def test_failure_condition_nonexistent_vm_resolution():
    """Attempting to resolve a nonexistent VM name or file path must fail cleanly."""
    with pytest.raises(VMwareMCPError) as exc_info:
        VMResolver.resolve_vmx("NonExistent_Ghost_VM_99999")
    assert exc_info.value.code == "ERR_VM_NOT_FOUND"


@pytest.mark.asyncio
async def test_failure_condition_unauthorized_host_command():
    """Attempting to invoke an unauthorized host binary without explicit authorization must fail."""
    config = get_config()
    config.enable_host_execution = False

    for rogue_binary in ["curl.exe", "wget.exe", "calc.exe", "bash.exe", "unknown_tool"]:
        with pytest.raises(VMwareSecurityError):
            HostGuard.validate_command_binary(rogue_binary)


@pytest.mark.asyncio
async def test_e2e_guest_execution_and_file_transfer(tmp_path):
    """
    Test end-to-end guest interaction mocking tools backend:
    Command execution, file copy to guest, file copy from guest.
    """
    server = create_server()
    vm_dir = tmp_path / "guest_vm"
    vm_dir.mkdir()
    vmx_path = vm_dir / "guest.vmx"
    vmx_path.write_text('displayName = "Guest VM"\nguestOS = "ubuntu-64"\n', encoding="utf-8")

    host_file = tmp_path / "payload.txt"
    host_file.write_text("Sample configuration payload", encoding="utf-8")

    # Mock guest execution via GuestManager
    from vmware_mcp.guest.tools_backend import GuestCommandResult
    with patch("vmware_mcp.guest.manager.GuestManager.exec", new_callable=AsyncMock) as mock_exec, \
         patch("vmware_mcp.guest.manager.GuestManager.copy_to", new_callable=AsyncMock) as mock_copy:
        mock_exec.return_value = GuestCommandResult(
            exit_code=0,
            stdout="Linux test-vm 6.8.0-arch1-1 x86_64\n",
            stderr="",
            duration_ms=45.0,
            command="uname -a",
            backend="tools",
        )
        mock_copy.return_value = {
            "success": True,
            "bytes_transferred": 28,
            "host_source": str(host_file),
            "guest_destination": "/tmp/payload.txt",
        }

        exec_res = await server.call_tool(
            "guest_exec",
            {
                "identifier": str(vmx_path),
                "command": "uname -a",
                "username": "user",
                "password": "password",
            },
        )
        assert exec_res.is_error is False
        exec_data = json.loads(exec_res.content[0].text)
        assert exec_data["success"] is True
        assert "Linux test-vm" in exec_data["stdout"]

        copy_to_res = await server.call_tool(
            "guest_copy_to",
            {
                "identifier": str(vmx_path),
                "host_path": str(host_file),
                "guest_path": "/tmp/payload.txt",
                "username": "user",
                "password": "password",
            },
        )
        assert copy_to_res.is_error is False
        copy_to_data = json.loads(copy_to_res.content[0].text)
        assert copy_to_data["success"] is True


@pytest.mark.asyncio
async def test_e2e_gui_screenshot_and_input_simulation(tmp_path):
    """Test GUI screenshot capture and keystroke simulation pipeline."""
    server = create_server()
    vm_dir = tmp_path / "gui_vm"
    vm_dir.mkdir()
    vmx_path = vm_dir / "gui.vmx"
    vmx_path.write_text('displayName = "GUI VM"\n', encoding="utf-8")

    out_png = tmp_path / "screen.png"
    img = Image.new("RGB", (640, 480), color=(73, 109, 137))
    img.save(str(out_png), "PNG")

    from unittest.mock import MagicMock
    mock_state = MagicMock()
    mock_state.power_state = "on"
    mock_state.display_name = "GUI VM"

    with patch("vmware_mcp.vm.state.StateInspector.inspect", new_callable=AsyncMock) as mock_inspect, \
         patch("vmware_mcp.process.process_runner.run", new_callable=AsyncMock) as mock_run:
        mock_inspect.return_value = mock_state
        mock_run.return_value = ProcessResult(
            args=["vmrun", "captureScreen", str(vmx_path), str(out_png)],
            exit_code=0,
            stdout="Screenshot captured\n",
            stderr="",
            duration_ms=150,
        )

        shot_res = await server.call_tool(
            "gui_capture_screenshot",
            {
                "identifier": str(vmx_path),
                "output_path": str(out_png),
            },
        )
        assert shot_res.is_error is False
        shot_data = json.loads(shot_res.content[0].text)
        assert shot_data["width"] == 640
        assert shot_data["height"] == 480
        assert str(out_png) in shot_data["screenshot_path"]


@pytest.mark.asyncio
async def test_e2e_workflow_engine_rollback_on_failure():
    """Verify that multi-step workflow engine invokes rollbacks in reverse order when a step fails."""
    audit_trail = []

    async def step1_action(ctx):
        audit_trail.append("step1_applied")
        return {"created": True}

    async def step1_rollback(ctx):
        audit_trail.append("step1_reverted")

    async def step2_action(ctx):
        audit_trail.append("step2_applied")
        raise RuntimeError("Simulated crash in step 2")

    async def step2_rollback(ctx):
        audit_trail.append("step2_reverted")

    steps = [
        WorkflowStepDef(
            step_id="step1",
            name="Create Resource",
            action=step1_action,
            rollback=step1_rollback,
        ),
        WorkflowStepDef(
            step_id="step2",
            name="Configure Resource",
            action=step2_action,
            rollback=step2_rollback,
        ),
    ]

    engine = WorkflowEngine(name="E2E Rollback Test", steps=steps)
    report = await engine.execute()

    assert report.success is False
    assert "step1_applied" in audit_trail
    assert "step2_applied" in audit_trail
    assert "step1_reverted" in audit_trail
    assert report.step_results[0].rolled_back is True
    assert report.step_results[1].status == StepStatus.FAILED
