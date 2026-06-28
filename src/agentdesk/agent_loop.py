"""Deterministic MVP loop with planner and executor extension points."""

from __future__ import annotations

import argparse
import time
from abc import ABC, abstractmethod
from pathlib import Path

from rich.console import Console

from .browser_executor import Executor, PlaywrightBrowserExecutor
from .config import AgentDeskSettings, load_task
from .cost_tracker import CostTracker
from .evaluator import Evaluator
from .models import (
    ApprovalOutcome,
    ExecutionResult,
    ExecutionStatus,
    Observation,
    PolicyStatus,
    ProposedAction,
    TaskDefinition,
    Trajectory,
    TrajectoryStep,
)
from .policy_engine import PolicyEngine
from .report_writer import ReportWriter
from .trajectory_recorder import TrajectoryRecorder


class Planner(ABC):
    @abstractmethod
    def next_action(
        self, observation: Observation, task: TaskDefinition, trajectory: Trajectory
    ) -> ProposedAction: ...


class StaticTaskPlanner(Planner):
    """Returns the next declarative task step; no model or hidden reasoning."""

    def next_action(
        self, observation: Observation, task: TaskDefinition, trajectory: Trajectory
    ) -> ProposedAction:
        index = len(trajectory.steps)
        if index >= len(task.steps):
            return ProposedAction(
                action_type="finish",
                value=task.expected_result,
                description="Finish after all static steps.",
                decision_summary="The declared task steps are complete.",
            )
        return task.steps[index].model_copy(deep=True)


class LLMPlanner(Planner):
    """Integration seam for a future provider-specific planner."""

    def next_action(
        self, observation: Observation, task: TaskDefinition, trajectory: Trajectory
    ) -> ProposedAction:
        raise NotImplementedError(
            "LLMPlanner is intentionally not implemented in the deterministic MVP."
        )


class AgentLoopError(RuntimeError):
    """A run-level error that was captured in trajectory metadata and a report."""


class AgentLoop:
    def __init__(
        self,
        *,
        task: TaskDefinition,
        policy_engine: PolicyEngine,
        executor: Executor,
        planner: Planner | None = None,
        settings: AgentDeskSettings | None = None,
        approve_sensitive: bool = False,
    ) -> None:
        self.task = task
        self.policy = policy_engine
        self.executor = executor
        self.planner = planner or StaticTaskPlanner()
        self.settings = settings or AgentDeskSettings()
        self.approve_sensitive = approve_sensitive
        self.recorder = TrajectoryRecorder(
            task.id, task.name, self.settings.runs_dir
        )
        self.cost = CostTracker(self.settings.cost_rates)

    def run(self) -> tuple[Trajectory, Path]:
        started = time.monotonic()
        final_status = "failed"
        final_answer: str | None = None
        run_error: Exception | None = None
        try:
            self.executor.start()
            while True:
                step_id = len(self.recorder.trajectory.steps) + 1
                screenshot = (
                    self.recorder.run_dir / "screenshots" / f"step-{step_id:03d}.png"
                )
                observation = self.executor.observe(screenshot)
                action = self.planner.next_action(
                    observation, self.task, self.recorder.trajectory
                )
                runtime = time.monotonic() - started
                projected_cost = (
                    self.cost.total_usd
                    + (
                        self.settings.cost_rates.screenshot_usd_each
                        if observation.screenshot_path
                        else 0.0
                    )
                    + self.settings.cost_rates.action_usd_each
                )
                decision = self.policy.evaluate(
                    action,
                    step_count=len(self.recorder.trajectory.steps),
                    runtime_seconds=runtime,
                    estimated_cost_usd=projected_cost,
                    current_url=observation.current_url,
                )

                action_started = time.monotonic()
                step = TrajectoryStep(
                    task_id=self.task.id,
                    step_id=step_id,
                    observation=observation,
                    proposed_action=action,
                    policy_decision=decision,
                    execution_result=ExecutionResult(
                        status=ExecutionStatus.PENDING,
                        message="Policy decision recorded; execution has not completed.",
                    ),
                )
                self.recorder.record(step)

                should_execute = decision.status == PolicyStatus.ALLOWED or (
                    decision.status == PolicyStatus.APPROVAL_REQUIRED
                    and self.approve_sensitive
                )
                if should_execute:
                    result = self.executor.execute(action)
                    if decision.status == PolicyStatus.APPROVAL_REQUIRED:
                        step.approval_outcome = ApprovalOutcome.APPROVED
                else:
                    result = ExecutionResult(
                        status=ExecutionStatus.SKIPPED,
                        message=decision.reason,
                    )
                    if decision.status == PolicyStatus.APPROVAL_REQUIRED:
                        step.approval_outcome = ApprovalOutcome.NOT_GRANTED

                cost_before = self.cost.total_usd
                self.cost.add(
                    screenshots=1 if observation.screenshot_path else 0,
                    actions=1 if should_execute else 0,
                )
                step_cost = round(self.cost.total_usd - cost_before, 8)
                step.execution_result = result
                step.latency_ms = round(
                    (time.monotonic() - action_started) * 1000, 3
                )
                step.estimated_cost_usd = step_cost
                self.recorder.update(step)

                if decision.status == PolicyStatus.BLOCKED:
                    break
                if (
                    decision.status == PolicyStatus.APPROVAL_REQUIRED
                    and not self.approve_sensitive
                ):
                    break
                if result.status == ExecutionStatus.FAILED:
                    break
                if action.action_type.value == "finish":
                    final_status = "success"
                    final_answer = result.data.get("final_answer") or action.value
                    break
        except Exception as exc:
            run_error = exc
            self.recorder.trajectory.metadata["run_error"] = (
                f"{type(exc).__name__}: {exc}"
            )
        finally:
            try:
                self.executor.close()
            except Exception as exc:
                if run_error is None:
                    run_error = exc
                    self.recorder.trajectory.metadata["run_error"] = (
                        f"{type(exc).__name__}: {exc}"
                    )

        if run_error is not None:
            final_status = "failed"
        trajectory = self.recorder.complete(final_status, final_answer)
        scorecard = Evaluator().evaluate(self.task, trajectory)
        report = ReportWriter(self.settings.runs_dir).write(
            self.task, trajectory, scorecard
        )
        if run_error is not None:
            raise AgentLoopError(
                f"Run failed before normal completion. Diagnostic report: {report}"
            ) from run_error
        return trajectory, report


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Run a deterministic AgentDesk task.")
    parser.add_argument(
        "task",
        type=Path,
        nargs="?",
        help="Path to task YAML",
    )
    parser.add_argument(
        "--task",
        dest="task_option",
        type=Path,
        help="Path to task YAML (named form)",
    )
    parser.add_argument(
        "--policy",
        type=Path,
        default=Path("policies/default_policy.yaml"),
        help="Path to policy YAML",
    )
    parser.add_argument(
        "--headed", action="store_true", help="Show the Chromium window"
    )
    parser.add_argument(
        "--approve-sensitive",
        action="store_true",
        help="Approve policy-gated actions for this local run",
    )
    parser.add_argument(
        "--runs-dir",
        type=Path,
        default=None,
        help="Run artifact directory (default: AGENTDESK_RUNS_DIR or runs)",
    )
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    task_path = args.task_option or args.task
    if task_path is None:
        parser.error("a task path is required (positional or --task)")
    console = Console()
    try:
        settings = AgentDeskSettings.from_env()
        if args.headed:
            settings.headless = False
        if args.runs_dir is not None:
            settings.runs_dir = args.runs_dir
        task = load_task(task_path)
        policy = PolicyEngine.from_yaml(args.policy)
        loop = AgentLoop(
            task=task,
            policy_engine=policy,
            executor=PlaywrightBrowserExecutor(
                headless=settings.headless,
                timeout_ms=settings.browser_timeout_ms,
                artifact_dir=settings.runs_dir / task.id / "screenshots",
            ),
            settings=settings,
            approve_sensitive=args.approve_sensitive,
        )
        trajectory, report = loop.run()
    except (OSError, ValueError, RuntimeError) as exc:
        console.print(f"[bold red]AgentDesk error:[/bold red] {exc}")
        return 2
    console.print(
        f"[bold]Run {trajectory.final_status}[/bold] — "
        f"{len(trajectory.steps)} steps — report: {report}"
    )
    return 0 if trajectory.final_status == "success" else 1


if __name__ == "__main__":
    raise SystemExit(main())
