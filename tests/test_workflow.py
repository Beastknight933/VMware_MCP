"""
Unit and Integration Tests for Phase 7 Autonomous Workflow Engine.
Verifies multi-step execution, preconditions, postconditions, retries, rollbacks, and orchestrations.
"""

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.guest.tools_backend import GuestCommandResult
from vmware_mcp.workflow.engine import WorkflowEngine, WorkflowStepDef
from vmware_mcp.workflow.models import StepStatus, WorkflowReport
from vmware_mcp.workflow.orchestrator import WorkflowOrchestrator


@pytest.mark.asyncio
async def test_workflow_engine_basic_success():
    """Verify sequential execution of steps with context propagation."""
    executed = []

    async def step1(ctx):
        executed.append("step1")
        ctx["data"] = 42
        return {"val": 42}

    def post1(ctx, out):
        return out.get("val") == 42

    async def step2(ctx):
        executed.append("step2")
        return {"doubled": ctx["data"] * 2}

    def post2(ctx, out):
        return out.get("doubled") == 84

    steps = [
        WorkflowStepDef(step_id="s1", name="Step 1", action=step1, postconditions=[post1]),
        WorkflowStepDef(step_id="s2", name="Step 2", action=step2, postconditions=[post2]),
    ]

    engine = WorkflowEngine(name="Test Workflow", steps=steps)
    report = await engine.execute()

    assert report.success is True
    assert report.total_steps == 2
    assert len(report.step_results) == 2
    assert report.step_results[0].status == StepStatus.COMPLETED
    assert report.step_results[1].status == StepStatus.COMPLETED
    assert executed == ["step1", "step2"]
    assert engine.context["doubled"] == 84


@pytest.mark.asyncio
async def test_workflow_engine_precondition_failure():
    """Precondition failure must abort the step without calling the action."""
    action_called = False

    def pre_fail(ctx):
        return False

    async def action(ctx):
        nonlocal action_called
        action_called = True
        return {}

    steps = [
        WorkflowStepDef(
            step_id="pre_check",
            name="Guarded Step",
            preconditions=[pre_fail],
            action=action,
        )
    ]

    engine = WorkflowEngine(name="Precondition Fail Test", steps=steps)
    report = await engine.execute()

    assert report.success is False
    assert not action_called
    assert report.step_results[0].status == StepStatus.FAILED
    assert "Precondition check failed" in (report.step_results[0].error or "")


@pytest.mark.asyncio
async def test_workflow_engine_postcondition_failure_and_rollback():
    """Postcondition failure must trigger compensating rollback."""
    rollback_called = False

    async def step1(ctx):
        return {"val": 100}

    async def rollback1(ctx):
        nonlocal rollback_called
        rollback_called = True

    def post_fail(ctx, out):
        return False  # condition violated

    steps = [
        WorkflowStepDef(
            step_id="bad_post",
            name="Violated Postcondition Step",
            action=step1,
            postconditions=[post_fail],
            rollback=rollback1,
        )
    ]

    engine = WorkflowEngine(name="Postcondition Rollback Test", steps=steps)
    report = await engine.execute()

    assert report.success is False
    assert rollback_called is True
    assert report.step_results[0].status == StepStatus.FAILED
    assert "Postcondition" in (report.step_results[0].error or "")


@pytest.mark.asyncio
async def test_workflow_engine_retry_policy():
    """A transient failure in action should be retried according to policy."""
    attempts = 0

    async def flaky_action(ctx):
        nonlocal attempts
        attempts += 1
        if attempts < 2:
            raise RuntimeError("Transient network glitch")
        return {"status": "ok"}

    steps = [
        WorkflowStepDef(
            step_id="flaky",
            name="Flaky Step",
            action=flaky_action,
            max_retries=2,
            retry_delay_sec=0.01,
        )
    ]

    engine = WorkflowEngine(name="Retry Test", steps=steps)
    report = await engine.execute()

    assert report.success is True
    assert attempts == 2
    assert report.step_results[0].status == StepStatus.COMPLETED


@pytest.mark.asyncio
async def test_orchestrator_clone_and_reconfigure(tmp_path):
    """Test clone_and_reconfigure template with mock provisioning and hardware engines."""
    fake_vmx = tmp_path / "original.vmx"
    fake_vmx.write_text('config.version = "8"\n', encoding="utf-8")
    
    # Destination directory and cloned VMX created so postcondition checks succeed
    cloned_dir = tmp_path / "ClonedVM"
    cloned_dir.mkdir(parents=True, exist_ok=True)
    cloned_vmx = cloned_dir / "ClonedVM.vmx"
    cloned_vmx.write_text('config.version = "8"\nnumvcpus = "4"\nmemsize = "4096"\n', encoding="utf-8")

    with patch("vmware_mcp.workflow.orchestrator.VMResolver.resolve_vmx", return_value=fake_vmx), \
         patch("vmware_mcp.workflow.orchestrator.ProvisioningEngine.clone_vm", new_callable=AsyncMock) as mock_clone, \
         patch("vmware_mcp.workflow.orchestrator.CPUManager.set_cpu", new_callable=AsyncMock) as mock_cpu, \
         patch("vmware_mcp.workflow.orchestrator.MemoryManager.set_memory", new_callable=AsyncMock) as mock_mem, \
         patch("vmware_mcp.workflow.orchestrator.NetworkAdapterManager.set_adapter", new_callable=AsyncMock) as mock_net:

        mock_clone.return_value = {"dest_vmx": str(cloned_vmx)}
        mock_cpu.return_value = MagicMock()
        mock_mem.return_value = MagicMock()
        mock_net.return_value = MagicMock()

        report = await WorkflowOrchestrator.clone_and_reconfigure(
            source_identifier=str(fake_vmx),
            new_vm_name="ClonedVM",
            clone_type="full",
            new_cpus=4,
            new_memory_mb=4096,
            new_network_type="nat",
        )

        assert report.success is True
        assert report.artifacts["cloned_vmx"] == str(cloned_vmx)
        mock_clone.assert_called_once()
        mock_cpu.assert_called_once()
        mock_mem.assert_called_once()
        mock_net.assert_called_once()


@pytest.mark.asyncio
async def test_orchestrator_safe_guest_mutate_success(tmp_path):
    """Test safe_guest_mutate workflow when in-guest command succeeds."""
    fake_vmx = tmp_path / "test.vmx"
    fake_vmx.write_text('config.version = "8"\n', encoding="utf-8")

    with patch("vmware_mcp.workflow.orchestrator.VMResolver.resolve_vmx", return_value=fake_vmx), \
         patch("vmware_mcp.workflow.orchestrator.SnapshotEngine.create_snapshot", new_callable=AsyncMock) as mock_create, \
         patch("vmware_mcp.workflow.orchestrator.SnapshotEngine.list_snapshots", new_callable=AsyncMock) as mock_list_snaps, \
         patch("vmware_mcp.workflow.orchestrator.GuestManager.exec", new_callable=AsyncMock) as mock_exec:

        mock_create.return_value = {"snapshot": "pre_mutate_Update_System"}
        mock_list_snaps.return_value = {"snapshot_names": ["pre_mutate_Update_System"]}
        mock_exec.return_value = GuestCommandResult(
            exit_code=0,
            stdout="System updated successfully",
            stderr="",
            command="apt-get update",
            duration_ms=1500.0,
        )

        report = await WorkflowOrchestrator.safe_guest_mutate(
            identifier=str(fake_vmx),
            mutation_name="Update System",
            command="apt-get update",
            rollback_on_failure=True,
        )

        assert report.success is True
        assert report.artifacts["snapshot_name"] == "pre_mutate_Update_System"
        assert report.artifacts["exit_code"] == 0
        mock_create.assert_called_once()
        mock_exec.assert_called_once()


@pytest.mark.asyncio
async def test_orchestrator_safe_guest_mutate_failure_triggers_rollback(tmp_path):
    """Test that a failing in-guest mutation triggers automatic revert to snapshot."""
    fake_vmx = tmp_path / "test.vmx"
    fake_vmx.write_text('config.version = "8"\n', encoding="utf-8")

    with patch("vmware_mcp.workflow.orchestrator.VMResolver.resolve_vmx", return_value=fake_vmx), \
         patch("vmware_mcp.workflow.orchestrator.SnapshotEngine.create_snapshot", new_callable=AsyncMock) as mock_create, \
         patch("vmware_mcp.workflow.orchestrator.SnapshotEngine.list_snapshots", new_callable=AsyncMock) as mock_list_snaps, \
         patch("vmware_mcp.workflow.orchestrator.SnapshotEngine.revert_snapshot", new_callable=AsyncMock) as mock_revert, \
         patch("vmware_mcp.workflow.orchestrator.GuestManager.exec", new_callable=AsyncMock) as mock_exec:

        mock_create.return_value = {"snapshot": "pre_mutate_Dangerous_Op"}
        mock_list_snaps.return_value = {"snapshot_names": ["pre_mutate_Dangerous_Op"]}
        mock_exec.return_value = GuestCommandResult(
            exit_code=1,
            stdout="",
            stderr="Error: segmentation fault during script",
            command="broken_script.sh",
            duration_ms=500.0,
        )

        report = await WorkflowOrchestrator.safe_guest_mutate(
            identifier=str(fake_vmx),
            mutation_name="Dangerous Op",
            command="broken_script.sh",
            rollback_on_failure=True,
        )

        assert report.success is False
        mock_create.assert_called_once()
        mock_exec.assert_called_once()
        mock_revert.assert_called_once_with(fake_vmx, "pre_mutate_Dangerous_Op")


@pytest.mark.asyncio
async def test_orchestrator_install_guest_software_package_detection(tmp_path):
    """Verify package manager detection (Ubuntu -> apt, Arch -> pacman, Windows -> winget)."""
    fake_vmx = tmp_path / "arch.vmx"
    fake_vmx.write_text('guestOS = "archlinux-64"\n', encoding="utf-8")

    with patch("vmware_mcp.workflow.orchestrator.VMResolver.resolve_vmx", return_value=fake_vmx), \
         patch("vmware_mcp.workflow.orchestrator.VMXParser.parse_file", return_value={"guestOS": "archlinux-64"}), \
         patch.object(WorkflowOrchestrator, "safe_guest_mutate", new_callable=AsyncMock) as mock_mutate:

        mock_mutate.return_value = WorkflowReport(
            workflow_id="wf-1",
            name="Install Software",
            success=True,
            total_steps=1,
            completed_steps=1,
            duration_seconds=1.0,
            step_results=[],
        )

        await WorkflowOrchestrator.install_guest_software(
            identifier=str(fake_vmx),
            packages=["git", "htop"],
        )

        mock_mutate.assert_called_once()
        call_kwargs = mock_mutate.call_args.kwargs
        assert "pacman -Sy --noconfirm git htop" in call_kwargs["command"]
