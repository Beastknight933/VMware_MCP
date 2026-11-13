"""
Autonomous Multi-Step Workflow Engine with Pre/Postcondition Gating, Retries, and Rollback.
"""

import asyncio
from dataclasses import dataclass, field
from datetime import datetime, timezone
import time
from typing import Any, Callable, Dict, List, Optional
import uuid

from vmware_mcp.exceptions import VMwareMCPError
from vmware_mcp.logging import logger
from vmware_mcp.workflow.models import StepResult, StepStatus, WorkflowReport


@dataclass
class WorkflowStepDef:
    """Definition of an executable workflow step."""

    step_id: str
    name: str
    action: Callable[[Dict[str, Any]], Any]
    preconditions: List[Callable[[Dict[str, Any]], Any]] = field(default_factory=list)
    postconditions: List[Callable[[Dict[str, Any], Dict[str, Any]], Any]] = field(default_factory=list)
    rollback: Optional[Callable[[Dict[str, Any]], Any]] = None
    max_retries: int = 0
    retry_delay_sec: float = 1.0
    timeout_sec: float = 60.0


class WorkflowEngine:
    """
    Executes multi-step hypervisor and guest workflows with strict safety gates,
    independent verification, and failure recovery.
    """

    def __init__(self, name: str, steps: List[WorkflowStepDef]):
        self.workflow_id = f"wf_{uuid.uuid4().hex[:8]}"
        self.name = name
        self.steps = steps
        self.context: Dict[str, Any] = {}
        self.artifacts: Dict[str, Any] = {}
        self.recommendations: List[str] = []

    async def execute(self) -> WorkflowReport:
        """Run all steps sequentially, enforcing preconditions, retries, and postconditions."""
        start_time = time.perf_counter()
        step_results: List[StepResult] = []
        executed_rollbacks: List[Callable[[Dict[str, Any]], Any]] = []

        overall_success = True
        failed_step_id: Optional[str] = None

        logger.info(f"Starting Workflow [{self.workflow_id}]: '{self.name}' ({len(self.steps)} steps)")

        for step in self.steps:
            step_start = time.perf_counter()
            step_obs: Dict[str, Any] = {}

            logger.info(f"Workflow [{self.workflow_id}] Step '{step.name}' ({step.step_id}) starting...")

            # 1. Precondition checks
            precond_failed = False
            for pre in step.preconditions:
                try:
                    res_pre = pre(self.context)
                    if asyncio.iscoroutine(res_pre):
                        res_pre = await res_pre
                    if res_pre is False:
                        raise VMwareMCPError(
                            message=f"Precondition check failed for step '{step.name}'.",
                            code="ERR_PRECONDITION_FAILED",
                            category="WORKFLOW",
                        )
                except Exception as e_pre:
                    duration = (time.perf_counter() - step_start) * 1000
                    step_results.append(
                        StepResult(
                            step_id=step.step_id,
                            name=step.name,
                            status=StepStatus.FAILED,
                            duration_ms=round(duration, 2),
                            observations={"precondition_error": str(e_pre)},
                            postconditions_verified=False,
                            error=f"Precondition error: {e_pre}",
                        )
                    )
                    precond_failed = True
                    overall_success = False
                    failed_step_id = step.step_id
                    break

            if precond_failed:
                break

            # 2. Execution with retries
            step_output: Dict[str, Any] = {}
            step_error: Optional[str] = None
            action_success = False

            for attempt in range(step.max_retries + 1):
                try:
                    call_task = step.action(self.context)
                    if asyncio.iscoroutine(call_task):
                        raw_out = await asyncio.wait_for(call_task, timeout=step.timeout_sec)
                    else:
                        raw_out = call_task

                    step_output = raw_out if isinstance(raw_out, dict) else {"output": raw_out}
                    action_success = True
                    if step.rollback:
                        executed_rollbacks.append(step.rollback)
                    break
                except Exception as e_act:
                    step_error = str(e_act)
                    if attempt < step.max_retries:
                        logger.warning(
                            f"Step '{step.name}' failed on attempt {attempt + 1}/{step.max_retries + 1} ({e_act}). Retrying in {step.retry_delay_sec}s..."
                        )
                        await asyncio.sleep(step.retry_delay_sec)

            if not action_success:
                duration = (time.perf_counter() - step_start) * 1000
                step_results.append(
                    StepResult(
                        step_id=step.step_id,
                        name=step.name,
                        status=StepStatus.FAILED,
                        duration_ms=round(duration, 2),
                        observations={"attempts": step.max_retries + 1},
                        postconditions_verified=False,
                        error=step_error,
                    )
                )
                overall_success = False
                failed_step_id = step.step_id
                break

            # 3. Postcondition verification
            postcond_ok = True
            for post in step.postconditions:
                try:
                    res_post = post(self.context, step_output)
                    if asyncio.iscoroutine(res_post):
                        res_post = await res_post
                    if res_post is False:
                        raise VMwareMCPError(
                            message=f"Postcondition verification failed for step '{step.name}'. Expected state was not observed.",
                            code="ERR_POSTCONDITION_FAILED",
                            category="WORKFLOW",
                        )
                except Exception as e_post:
                    postcond_ok = False
                    step_error = f"Postcondition error: {e_post}"
                    break

            duration = (time.perf_counter() - step_start) * 1000
            if not postcond_ok:
                step_results.append(
                    StepResult(
                        step_id=step.step_id,
                        name=step.name,
                        status=StepStatus.FAILED,
                        duration_ms=round(duration, 2),
                        observations=step_output,
                        postconditions_verified=False,
                        error=step_error,
                    )
                )
                overall_success = False
                failed_step_id = step.step_id
                break

            # Step Succeeded
            step_results.append(
                StepResult(
                    step_id=step.step_id,
                    name=step.name,
                    status=StepStatus.COMPLETED,
                    duration_ms=round(duration, 2),
                    observations=step_output,
                    postconditions_verified=True,
                    error=None,
                )
            )

            # Merge step output into shared workflow context
            self.context.update(step_output)

        # 4. Compensating rollbacks on failure
        if not overall_success and executed_rollbacks:
            logger.info(f"Workflow [{self.workflow_id}] failed at '{failed_step_id}'. Executing {len(executed_rollbacks)} compensating rollbacks in reverse order...")
            for rb in reversed(executed_rollbacks):
                try:
                    rb_res = rb(self.context)
                    if asyncio.iscoroutine(rb_res):
                        await rb_res
                except Exception as e_rb:
                    logger.warning(f"Rollback handler failed: {e_rb}")

            for sr in step_results:
                if sr.status == StepStatus.COMPLETED or sr.step_id == failed_step_id:
                    sr.rolled_back = True

        total_duration = time.perf_counter() - start_time
        completed_count = sum(1 for s in step_results if s.status == StepStatus.COMPLETED)

        return WorkflowReport(
            workflow_id=self.workflow_id,
            name=self.name,
            success=overall_success,
            total_steps=len(self.steps),
            completed_steps=completed_count,
            failed_step=failed_step_id,
            duration_seconds=round(total_duration, 2),
            step_results=step_results,
            artifacts=self.artifacts,
            recommendations=self.recommendations,
        )
