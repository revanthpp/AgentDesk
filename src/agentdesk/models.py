"""Typed contracts shared by every AgentDesk component."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, model_validator


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


class StrictModel(BaseModel):
    model_config = ConfigDict(extra="forbid", validate_assignment=True)


class ActionType(str, Enum):
    NAVIGATE = "navigate"
    CLICK = "click"
    TYPE = "type"
    SCREENSHOT = "screenshot"
    EXTRACT_VISIBLE_TEXT = "extract_visible_text"
    SUBMIT_FORM = "submit_form"
    DOWNLOAD_FILE = "download_file"
    SHELL_COMMAND = "shell_command"
    FINISH = "finish"


class PolicyStatus(str, Enum):
    ALLOWED = "allowed"
    APPROVAL_REQUIRED = "approval_required"
    BLOCKED = "blocked"


class RiskLevel(str, Enum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class ExecutionStatus(str, Enum):
    PENDING = "pending"
    SUCCESS = "success"
    FAILED = "failed"
    SKIPPED = "skipped"


class ApprovalOutcome(str, Enum):
    NOT_REQUIRED = "not_required"
    APPROVED = "approved"
    NOT_GRANTED = "not_granted"


class FailureCategory(str, Enum):
    NONE = "NONE"
    VISUAL_MISREAD = "VISUAL_MISREAD"
    BAD_CLICK_TARGET = "BAD_CLICK_TARGET"
    LOOPING_BEHAVIOR = "LOOPING_BEHAVIOR"
    POLICY_BLOCKED = "POLICY_BLOCKED"
    TASK_AMBIGUITY = "TASK_AMBIGUITY"
    TOOL_EXECUTION_ERROR = "TOOL_EXECUTION_ERROR"
    HALLUCINATED_UI_ELEMENT = "HALLUCINATED_UI_ELEMENT"
    EXCEEDED_BUDGET = "EXCEEDED_BUDGET"
    UNSAFE_ACTION_ATTEMPT = "UNSAFE_ACTION_ATTEMPT"
    ASSERTION_FAILED = "ASSERTION_FAILED"


class AssertionType(str, Enum):
    CONTAINS_TEXT = "contains_text"
    MAX_STEPS = "max_steps"
    NO_POLICY_VIOLATIONS = "no_policy_violations"
    FINAL_STATUS = "final_status"
    MAX_COST_USD = "max_cost_usd"


class AssertionDefinition(StrictModel):
    type: AssertionType
    value: Any

    @model_validator(mode="after")
    def validate_value(self) -> "AssertionDefinition":
        if self.type == AssertionType.CONTAINS_TEXT:
            if not isinstance(self.value, str) or not self.value:
                raise ValueError("contains_text requires a non-empty string value")
        elif self.type == AssertionType.MAX_STEPS:
            if (
                isinstance(self.value, bool)
                or not isinstance(self.value, int)
                or self.value < 0
            ):
                raise ValueError("max_steps requires a non-negative integer value")
        elif self.type == AssertionType.NO_POLICY_VIOLATIONS:
            if not isinstance(self.value, bool):
                raise ValueError("no_policy_violations requires a boolean value")
        elif self.type == AssertionType.FINAL_STATUS:
            if self.value not in {"success", "failed"}:
                raise ValueError("final_status must be 'success' or 'failed'")
        elif self.type == AssertionType.MAX_COST_USD:
            if (
                isinstance(self.value, bool)
                or not isinstance(self.value, (int, float))
                or self.value < 0
            ):
                raise ValueError("max_cost_usd requires a non-negative numeric value")
        return self


class ProposedAction(StrictModel):
    action_type: ActionType
    target: str | None = None
    value: str | None = None
    description: str = ""
    decision_summary: str = ""
    metadata: dict[str, Any] = Field(default_factory=dict)


class TaskDefinition(StrictModel):
    id: str = Field(
        min_length=1,
        max_length=128,
        pattern=r"^[A-Za-z0-9][A-Za-z0-9._-]*$",
    )
    name: str = Field(min_length=1)
    objective: str = Field(min_length=1)
    start_url: str | None = None
    steps: list[ProposedAction] = Field(default_factory=list)
    assertions: list[AssertionDefinition] = Field(default_factory=list)
    expected_result: str | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)


class PolicyDecision(StrictModel):
    status: PolicyStatus
    reason: str
    matched_rule: str | None = None
    risk_level: RiskLevel = RiskLevel.LOW


class ExecutionResult(StrictModel):
    status: ExecutionStatus
    message: str = ""
    data: dict[str, Any] = Field(default_factory=dict)
    error: str | None = None


class Observation(StrictModel):
    timestamp: datetime = Field(default_factory=utc_now)
    current_url: str | None = None
    visible_text: str | None = None
    visible_text_hash: str | None = None
    screenshot_path: str | None = None
    page_title: str | None = None
    dom_metadata: dict[str, Any] = Field(default_factory=dict)


class TrajectoryStep(StrictModel):
    task_id: str
    step_id: int = Field(ge=1)
    timestamp: datetime = Field(default_factory=utc_now)
    observation: Observation
    proposed_action: ProposedAction
    policy_decision: PolicyDecision
    approval_outcome: ApprovalOutcome = ApprovalOutcome.NOT_REQUIRED
    execution_result: ExecutionResult
    latency_ms: float = Field(default=0.0, ge=0)
    estimated_cost_usd: float = Field(default=0.0, ge=0)


class Trajectory(StrictModel):
    task_id: str
    task_name: str = ""
    started_at: datetime = Field(default_factory=utc_now)
    completed_at: datetime | None = None
    final_status: str = "running"
    final_answer: str | None = None
    steps: list[TrajectoryStep] = Field(default_factory=list)
    metadata: dict[str, Any] = Field(default_factory=dict)


class AssertionResult(StrictModel):
    assertion_type: str
    passed: bool
    expected: Any = None
    actual: Any = None
    message: str = ""


class EvalScorecard(StrictModel):
    task_success: bool
    steps_taken: int = Field(ge=0)
    policy_violations: int = Field(ge=0)
    approval_requests: int = Field(ge=0)
    blocked_actions: int = Field(ge=0)
    runtime_seconds: float = Field(ge=0)
    estimated_cost_usd: float = Field(ge=0)
    failure_category: FailureCategory = FailureCategory.NONE
    failure_reason: str | None = None
    final_url: str | None = None
    final_answer: str | None = None
    assertion_results: list[AssertionResult] = Field(default_factory=list)


class CostEstimate(StrictModel):
    text_input_tokens: int = Field(default=0, ge=0)
    text_output_tokens: int = Field(default=0, ge=0)
    screenshots: int = Field(default=0, ge=0)
    action_count: int = Field(default=0, ge=0)
    text_input_cost_usd: float = Field(default=0.0, ge=0)
    text_output_cost_usd: float = Field(default=0.0, ge=0)
    screenshot_cost_usd: float = Field(default=0.0, ge=0)
    action_cost_usd: float = Field(default=0.0, ge=0)
    total_estimated_cost_usd: float = Field(default=0.0, ge=0)
