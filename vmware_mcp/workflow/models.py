"""
Pydantic Data Models for Autonomous Multi-Step VMware Workflows.
"""

from enum import Enum
from typing import Any, Callable, Dict, List, Optional
from pydantic import BaseModel, Field


class StepStatus(str, Enum):
    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    SKIPPED = "skipped"
    ROLLED_BACK = "rolled_back"


class StepResult(BaseModel):
    """Result of an individual workflow step execution."""

    step_id: str = Field(description="Unique step identifier")
    name: str = Field(description="Human-readable step name")
    status: StepStatus = Field(description="Execution status")
    duration_ms: float = Field(default=0.0, description="Step duration in milliseconds")
    observations: Dict[str, Any] = Field(default_factory=dict, description="Observations captured during step execution")
    postconditions_verified: bool = Field(default=False, description="Whether postcondition verification passed")
    error: Optional[str] = Field(default=None, description="Error message if step failed")
    rolled_back: bool = Field(default=False, description="True if compensating rollback executed")


class WorkflowReport(BaseModel):
    """Structured execution report returned to the external AI agent."""

    workflow_id: str = Field(description="Unique workflow execution ID")
    name: str = Field(description="Workflow title")
    success: bool = Field(description="Overall workflow success indicator")
    total_steps: int = Field(description="Total number of planned steps")
    completed_steps: int = Field(description="Number of successfully completed steps")
    failed_step: Optional[str] = Field(default=None, description="Step ID that triggered failure, if any")
    duration_seconds: float = Field(description="Total elapsed execution time in seconds")
    step_results: List[StepResult] = Field(default_factory=list, description="Ordered step execution outcomes")
    artifacts: Dict[str, Any] = Field(default_factory=dict, description="Created resources, paths, or intermediate data")
    recommendations: List[str] = Field(default_factory=list, description="Actionable follow-up guidance for the agent")
