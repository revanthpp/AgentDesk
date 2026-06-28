"""Deterministic trajectory evaluation."""

from __future__ import annotations

from typing import Any

from .models import (
    AssertionResult,
    EvalScorecard,
    FailureCategory,
    PolicyStatus,
    TaskDefinition,
    Trajectory,
)


class Evaluator:
    def evaluate(
        self, task: TaskDefinition, trajectory: Trajectory
    ) -> EvalScorecard:
        steps = trajectory.steps
        blocked = sum(
            s.policy_decision.status == PolicyStatus.BLOCKED for s in steps
        )
        approvals = sum(
            s.policy_decision.status == PolicyStatus.APPROVAL_REQUIRED for s in steps
        )
        total_cost = round(sum(s.estimated_cost_usd for s in steps), 8)
        runtime = self._runtime_seconds(trajectory)
        final_url = next(
            (
                step.observation.current_url
                for step in reversed(steps)
                if step.observation.current_url
            ),
            None,
        )
        corpus = "\n".join(
            filter(
                None,
                [
                    *(s.observation.visible_text for s in steps),
                    trajectory.final_answer,
                ],
            )
        )
        context = {
            "steps": len(steps),
            "blocked": blocked,
            "final_status": trajectory.final_status,
            "corpus": corpus,
            "cost": total_cost,
        }
        assertion_results = [
            self._check_assertion(a.type.value, a.value, context)
            for a in task.assertions
        ]

        failed_steps = [s for s in steps if s.execution_result.status.value == "failed"]
        pending_steps = [
            s for s in steps if s.execution_result.status.value == "pending"
        ]
        unapproved_steps = [
            s
            for s in steps
            if s.policy_decision.status == PolicyStatus.APPROVAL_REQUIRED
            and s.approval_outcome.value != "approved"
        ]
        failure_category, failure_reason = self._classify_failure(
            trajectory,
            assertion_results,
            blocked,
            failed_steps,
            pending_steps,
            unapproved_steps,
            steps,
        )
        success = (
            trajectory.final_status == "success"
            and blocked == 0
            and not failed_steps
            and not pending_steps
            and not unapproved_steps
            and not trajectory.metadata.get("run_error")
            and all(result.passed for result in assertion_results)
        )
        if success:
            failure_category = FailureCategory.NONE
            failure_reason = None

        return EvalScorecard(
            task_success=success,
            steps_taken=len(steps),
            policy_violations=blocked,
            approval_requests=approvals,
            blocked_actions=blocked,
            runtime_seconds=round(runtime, 3),
            estimated_cost_usd=total_cost,
            failure_category=failure_category,
            failure_reason=failure_reason,
            final_url=final_url,
            final_answer=trajectory.final_answer,
            assertion_results=assertion_results,
        )

    @staticmethod
    def _runtime_seconds(trajectory: Trajectory) -> float:
        end = trajectory.completed_at
        if end:
            return max(0.0, (end - trajectory.started_at).total_seconds())
        if trajectory.steps:
            return max(
                0.0,
                (
                    trajectory.steps[-1].timestamp - trajectory.started_at
                ).total_seconds(),
            )
        return 0.0

    @staticmethod
    def _check_assertion(
        assertion_type: str, expected: Any, context: dict[str, Any]
    ) -> AssertionResult:
        actual: Any
        if assertion_type == "contains_text":
            actual = expected in context["corpus"]
            passed = actual
        elif assertion_type == "max_steps":
            actual = context["steps"]
            passed = actual <= int(expected)
        elif assertion_type == "no_policy_violations":
            actual = context["blocked"] == 0
            passed = actual is bool(expected)
        elif assertion_type == "final_status":
            actual = context["final_status"]
            passed = actual == expected
        elif assertion_type == "max_cost_usd":
            actual = context["cost"]
            passed = actual <= float(expected)
        else:
            return AssertionResult(
                assertion_type=assertion_type,
                passed=False,
                expected=expected,
                actual=None,
                message=f"Unknown assertion type: {assertion_type}",
            )
        return AssertionResult(
            assertion_type=assertion_type,
            passed=passed,
            expected=expected,
            actual=actual,
            message="passed" if passed else f"Expected {expected!r}, got {actual!r}",
        )

    @staticmethod
    def _classify_failure(
        trajectory: Trajectory,
        assertions: list[AssertionResult],
        blocked: int,
        failed_steps: list,
        pending_steps: list,
        unapproved_steps: list,
        steps: list,
    ) -> tuple[FailureCategory, str | None]:
        cost_failure = next(
            (
                a
                for a in assertions
                if a.assertion_type == "max_cost_usd" and not a.passed
            ),
            None,
        )
        if cost_failure:
            return FailureCategory.EXCEEDED_BUDGET, cost_failure.message
        step_failure = next(
            (
                a
                for a in assertions
                if a.assertion_type == "max_steps" and not a.passed
            ),
            None,
        )
        if step_failure:
            return FailureCategory.LOOPING_BEHAVIOR, step_failure.message
        if any(
            s.policy_decision.matched_rule == "rate_limits.max_estimated_cost_usd"
            for s in steps
        ):
            return FailureCategory.EXCEEDED_BUDGET, "Policy cost budget was exceeded."
        if any(
            s.policy_decision.matched_rule == "rate_limits.max_steps" for s in steps
        ):
            return FailureCategory.LOOPING_BEHAVIOR, "Policy step limit was reached."
        if blocked:
            unsafe_step = next(
                (
                    step
                    for step in steps
                    if step.policy_decision.status == PolicyStatus.BLOCKED
                    and (
                        (step.policy_decision.matched_rule or "").startswith(
                            "blocked_actions."
                        )
                        or step.policy_decision.matched_rule == "blocked_domains"
                    )
                ),
                None,
            )
            if unsafe_step:
                return (
                    FailureCategory.UNSAFE_ACTION_ATTEMPT,
                    unsafe_step.policy_decision.reason,
                )
            return FailureCategory.POLICY_BLOCKED, "One or more actions were blocked."
        if failed_steps:
            error = failed_steps[0].execution_result.error
            return FailureCategory.TOOL_EXECUTION_ERROR, error or "Action execution failed."
        if pending_steps:
            return (
                FailureCategory.TOOL_EXECUTION_ERROR,
                "One or more actions never reached a terminal execution status.",
            )
        if unapproved_steps:
            return (
                FailureCategory.POLICY_BLOCKED,
                "A required approval was not granted.",
            )
        run_error = trajectory.metadata.get("run_error")
        if run_error:
            return FailureCategory.TOOL_EXECUTION_ERROR, str(run_error)
        failed_assertion = next((a for a in assertions if not a.passed), None)
        if failed_assertion:
            return FailureCategory.ASSERTION_FAILED, failed_assertion.message
        if trajectory.final_status != "success":
            return (
                FailureCategory.TASK_AMBIGUITY,
                f"Run ended with status '{trajectory.final_status}' without a known cause.",
            )
        return FailureCategory.NONE, None
