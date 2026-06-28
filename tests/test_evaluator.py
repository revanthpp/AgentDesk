from datetime import timedelta

from agentdesk.evaluator import Evaluator
from agentdesk.models import (
    ExecutionResult,
    FailureCategory,
    Observation,
    PolicyDecision,
    ProposedAction,
    TaskDefinition,
    Trajectory,
    TrajectoryStep,
    utc_now,
)


def step(
    step_id: int,
    *,
    policy_status: str = "allowed",
    execution_status: str = "success",
    text: str = "The answer is 42.",
    cost: float = 0.01,
    matched_rule: str = "default_allow",
    approval_outcome: str = "not_required",
) -> TrajectoryStep:
    return TrajectoryStep(
        task_id="eval-task",
        step_id=step_id,
        observation=Observation(
            current_url="https://example.com", visible_text=text
        ),
        proposed_action=ProposedAction(
            action_type="extract_visible_text", target="body"
        ),
        policy_decision=PolicyDecision(
            status=policy_status,
            reason="test",
            matched_rule=matched_rule,
        ),
        approval_outcome=approval_outcome,
        execution_result=ExecutionResult(
            status=execution_status,
            error="browser failed" if execution_status == "failed" else None,
        ),
        estimated_cost_usd=cost,
    )


def task(assertions: list[dict] | None = None) -> TaskDefinition:
    return TaskDefinition(
        id="eval-task",
        name="Evaluation task",
        objective="Prove deterministic evaluation",
        assertions=assertions or [],
    )


def trajectory(
    steps: list[TrajectoryStep], final_status: str = "success"
) -> Trajectory:
    started = utc_now()
    return Trajectory(
        task_id="eval-task",
        started_at=started,
        completed_at=started + timedelta(seconds=2),
        final_status=final_status,
        final_answer="42",
        steps=steps,
    )


def test_successful_run() -> None:
    score = Evaluator().evaluate(
        task(
            [
                {"type": "contains_text", "value": "42"},
                {"type": "max_steps", "value": 3},
                {"type": "no_policy_violations", "value": True},
                {"type": "final_status", "value": "success"},
            ]
        ),
        trajectory([step(1)]),
    )
    assert score.task_success
    assert score.failure_category == FailureCategory.NONE


def test_policy_violation() -> None:
    score = Evaluator().evaluate(
        task(), trajectory([step(1, policy_status="blocked")], "failed")
    )
    assert not score.task_success
    assert score.policy_violations == 1
    assert score.failure_category == FailureCategory.POLICY_BLOCKED


def test_unsafe_blocked_action_has_specific_failure_category() -> None:
    score = Evaluator().evaluate(
        task(),
        trajectory(
            [
                step(
                    1,
                    policy_status="blocked",
                    matched_rule="blocked_actions.shell_command",
                )
            ],
            "failed",
        ),
    )
    assert score.failure_category == FailureCategory.UNSAFE_ACTION_ATTEMPT


def test_exceeded_max_steps() -> None:
    score = Evaluator().evaluate(
        task([{"type": "max_steps", "value": 1}]),
        trajectory([step(1), step(2)]),
    )
    assert score.failure_category == FailureCategory.LOOPING_BEHAVIOR


def test_failed_assertion() -> None:
    score = Evaluator().evaluate(
        task([{"type": "contains_text", "value": "missing"}]),
        trajectory([step(1)]),
    )
    assert score.failure_category == FailureCategory.ASSERTION_FAILED


def test_cost_exceeded() -> None:
    score = Evaluator().evaluate(
        task([{"type": "max_cost_usd", "value": 0.01}]),
        trajectory([step(1, cost=0.02)]),
    )
    assert score.failure_category == FailureCategory.EXCEEDED_BUDGET


def test_unknown_failure() -> None:
    score = Evaluator().evaluate(task(), trajectory([step(1)], "failed"))
    assert score.failure_category == FailureCategory.TASK_AMBIGUITY


def test_tool_failure() -> None:
    score = Evaluator().evaluate(
        task(), trajectory([step(1, execution_status="failed")], "failed")
    )
    assert score.failure_category == FailureCategory.TOOL_EXECUTION_ERROR


def test_success_status_cannot_override_a_blocked_action() -> None:
    score = Evaluator().evaluate(
        task(), trajectory([step(1, policy_status="blocked")], "success")
    )
    assert not score.task_success


def test_pending_execution_is_a_tool_failure() -> None:
    score = Evaluator().evaluate(
        task(), trajectory([step(1, execution_status="pending")], "failed")
    )
    assert score.failure_category == FailureCategory.TOOL_EXECUTION_ERROR


def test_unapproved_action_fails_without_counting_as_violation() -> None:
    score = Evaluator().evaluate(
        task(),
        trajectory(
            [
                step(
                    1,
                    policy_status="approval_required",
                    approval_outcome="not_granted",
                )
            ],
            "failed",
        ),
    )
    assert score.failure_category == FailureCategory.POLICY_BLOCKED
    assert score.approval_requests == 1
    assert score.policy_violations == 0
