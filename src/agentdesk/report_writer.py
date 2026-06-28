"""Human-readable Markdown run reports."""

from __future__ import annotations

from pathlib import Path

from .models import EvalScorecard, TaskDefinition, Trajectory


class ReportWriter:
    def __init__(self, runs_dir: str | Path = "runs") -> None:
        self.runs_dir = Path(runs_dir)

    def write(
        self,
        task: TaskDefinition,
        trajectory: Trajectory,
        scorecard: EvalScorecard,
    ) -> Path:
        run_dir = self.runs_dir / task.id
        run_dir.mkdir(parents=True, exist_ok=True)
        trajectory_path = run_dir / "trajectory.json"
        report_path = run_dir / "report.md"

        decisions = "\n".join(
            f"| {step.step_id} | `{step.proposed_action.action_type.value}` | "
            f"`{step.policy_decision.status.value}` | "
            f"`{step.approval_outcome.value}` | "
            f"`{step.execution_result.status.value}` | "
            f"{step.latency_ms:.1f} | "
            f"${step.estimated_cost_usd:.6f} | "
            f"{step.policy_decision.reason.replace('|', '/')} |"
            for step in trajectory.steps
        ) or "| — | — | — | — | — | — | — | No actions recorded |"
        assertion_lines = "\n".join(
            f"- {'PASS' if result.passed else 'FAIL'} — "
            f"`{result.assertion_type}`: {result.message}"
            for result in scorecard.assertion_results
        ) or "- No assertions configured."
        lessons = self._lessons(scorecard)

        content = f"""# AgentDesk Run Report: {task.name}

## Outcome

- **Objective:** {task.objective}
- **Run status:** `{trajectory.final_status}`
- **Evaluation result:** `{"passed" if scorecard.task_success else "failed"}`
- **Failure category:** `{scorecard.failure_category.value}`
- **Failure reason:** {scorecard.failure_reason or "None"}
- **Final answer:** {scorecard.final_answer or "None"}

## Scorecard

| Metric | Value |
|---|---:|
| Task success | {scorecard.task_success} |
| Steps taken | {scorecard.steps_taken} |
| Policy violations | {scorecard.policy_violations} |
| Approval requests | {scorecard.approval_requests} |
| Blocked actions | {scorecard.blocked_actions} |
| Runtime | {scorecard.runtime_seconds:.3f} seconds |
| Estimated cost | ${scorecard.estimated_cost_usd:.6f} |
| Final URL | {scorecard.final_url or "None"} |

## Assertions

{assertion_lines}

## Policy decisions

| Step | Action | Decision | Approval | Execution | Latency ms | Cost | Reason |
|---:|---|---|---|---|---:|---:|---|
{decisions}

## Lessons learned

{lessons}

## Replay data

Structured trajectory: `{trajectory_path}`
"""
        report_path.write_text(content, encoding="utf-8")
        return report_path

    @staticmethod
    def _lessons(scorecard: EvalScorecard) -> str:
        if scorecard.task_success:
            if scorecard.approval_requests:
                return (
                    "The task completed, and sensitive actions remained visible to the "
                    "approval workflow. Review approval ergonomics before unattended use."
                )
            return (
                "The deterministic workflow completed within its assertions and policy "
                "limits. This validates the fixture, not arbitrary web reliability."
            )
        return (
            f"The run failed as `{scorecard.failure_category.value}`. Use the structured "
            "trajectory to inspect the first divergence before changing planner behavior."
        )
