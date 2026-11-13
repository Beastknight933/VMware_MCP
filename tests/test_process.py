"""
Unit Tests for Subprocess Management (vmware_mcp.process).
"""

import asyncio
import sys
import pytest

from vmware_mcp.exceptions import VMwareExecutionError, VMwareTimeoutError
from vmware_mcp.process import ProcessRunner


@pytest.mark.asyncio
async def test_process_runner_success():
    """Verify standard command execution returning output."""
    runner = ProcessRunner()
    res = await runner.run([sys.executable, "-c", "print('hello_from_subprocess')"])
    assert res.success is True
    assert res.exit_code == 0
    assert "hello_from_subprocess" in res.stdout
    assert res.duration_ms > 0


@pytest.mark.asyncio
async def test_process_runner_check_failure():
    """Verify that check=True raises VMwareExecutionError on non-zero exit code."""
    runner = ProcessRunner()
    with pytest.raises(VMwareExecutionError) as exc_info:
        await runner.run(
            [sys.executable, "-c", "import sys; sys.stderr.write('fatal_error'); sys.exit(42)"],
            check=True,
        )
    assert exc_info.value.details["exit_code"] == 42
    assert "fatal_error" in exc_info.value.details["stderr"]


@pytest.mark.asyncio
async def test_process_runner_timeout():
    """Verify that long-running commands time out and terminate forcefully."""
    runner = ProcessRunner()
    with pytest.raises(VMwareTimeoutError) as exc_info:
        await runner.run(
            [sys.executable, "-c", "import time; time.sleep(10)"],
            timeout=0.5,
        )
    assert exc_info.value.code == "ERR_OPERATION_TIMEOUT"
    assert exc_info.value.details["timeout_sec"] == 0.5


@pytest.mark.asyncio
async def test_process_runner_concurrency_lock():
    """Verify that commands on the same VMX target are serialized via lock."""
    runner = ProcessRunner()
    target_vmx = "C:\\Virtual Machines\\LockTest\\LockTest.vmx"

    execution_order = []

    async def task_a():
        execution_order.append("A_start")
        await runner.run([sys.executable, "-c", "import time; time.sleep(0.2)"], vmx_lock_target=target_vmx)
        execution_order.append("A_end")

    async def task_b():
        # Small delay to ensure task_a takes lock first
        await asyncio.sleep(0.05)
        execution_order.append("B_start")
        await runner.run([sys.executable, "-c", "print('B')"], vmx_lock_target=target_vmx)
        execution_order.append("B_end")

    await asyncio.gather(task_a(), task_b())

    # Task B cannot finish before Task A finishes
    assert execution_order.index("A_end") < execution_order.index("B_end")
