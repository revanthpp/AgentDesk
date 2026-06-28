from pathlib import Path

import pytest

from agentdesk.agent_loop import AgentLoop, AgentLoopError, build_parser
from agentdesk.browser_executor import Executor
from agentdesk.config import AgentDeskSettings
from agentdesk.models import (
    ExecutionResult,
    Observation,
    ProposedAction,
    TaskDefinition,
)
from agentdesk.policy_engine import PolicyEngine


class FakeExecutor(Executor):
    def __init__(self) -> None:
        self.started = False
        self.closed = False
        self.actions: list[ProposedAction] = []

    def start(self) -> None:
        self.started = True

    def execute(self, action: ProposedAction) -> ExecutionResult:
        self.actions.append(action)
        return ExecutionResult(
            status="success",
            data={"final_answer": action.value}
            if action.action_type.value == "finish"
            else {},
        )

    def observe(self, screenshot_path: str | Path | None = None) -> Observation:
        return Observation(
            current_url="file:///fixture.html",
            visible_text="Success",
            screenshot_path=str(screenshot_path) if screenshot_path else None,
        )

    def close(self) -> None:
        self.closed = True


class ExplodingExecutor(FakeExecutor):
    def execute(self, action: ProposedAction) -> ExecutionResult:
        raise RuntimeError("simulated executor crash")


class CloseExplodingExecutor(FakeExecutor):
    def close(self) -> None:
        self.closed = True
        raise RuntimeError("simulated cleanup failure")


def approval_task() -> TaskDefinition:
    return TaskDefinition(
        id="approval-test",
        name="Approval Test",
        objective="Exercise the approval boundary.",
        steps=[
            ProposedAction(action_type="submit_form", target="form"),
            ProposedAction(action_type="finish", value="done"),
        ],
        assertions=[{"type": "final_status", "value": "success"}],
    )


def test_loop_executes_approved_action_and_writes_report(tmp_path) -> None:
    executor = FakeExecutor()
    loop = AgentLoop(
        task=approval_task(),
        policy_engine=PolicyEngine.from_yaml("policies/default_policy.yaml"),
        executor=executor,
        settings=AgentDeskSettings(runs_dir=tmp_path),
        approve_sensitive=True,
    )
    trajectory, report = loop.run()

    assert trajectory.final_status == "success"
    assert [action.action_type.value for action in executor.actions] == [
        "submit_form",
        "finish",
    ]
    assert executor.started and executor.closed
    assert report.exists()
    assert "Approval requests | 1" in report.read_text(encoding="utf-8")


def test_loop_stops_when_approval_is_not_granted(tmp_path) -> None:
    executor = FakeExecutor()
    loop = AgentLoop(
        task=approval_task(),
        policy_engine=PolicyEngine.from_yaml("policies/default_policy.yaml"),
        executor=executor,
        settings=AgentDeskSettings(runs_dir=tmp_path),
        approve_sensitive=False,
    )
    trajectory, _ = loop.run()

    assert trajectory.final_status == "failed"
    assert not executor.actions
    assert trajectory.steps[0].execution_result.status.value == "skipped"
    assert trajectory.steps[0].approval_outcome.value == "not_granted"


def test_cli_accepts_positional_and_named_task_forms() -> None:
    parser = build_parser()
    positional = parser.parse_args(["tasks/local_invoice_task.yaml"])
    named = parser.parse_args(["--task", "tasks/local_invoice_task.yaml"])
    assert positional.task == Path("tasks/local_invoice_task.yaml")
    assert named.task_option == Path("tasks/local_invoice_task.yaml")


def test_policy_decision_is_persisted_before_executor_crash(tmp_path) -> None:
    task = TaskDefinition(
        id="crash-test",
        name="Crash Test",
        objective="Verify durable pending records.",
        steps=[ProposedAction(action_type="click", target="#safe")],
    )
    loop = AgentLoop(
        task=task,
        policy_engine=PolicyEngine.from_yaml("policies/default_policy.yaml"),
        executor=ExplodingExecutor(),
        settings=AgentDeskSettings(runs_dir=tmp_path),
    )

    with pytest.raises(AgentLoopError):
        loop.run()

    trajectory_path = tmp_path / "crash-test" / "trajectory.json"
    contents = trajectory_path.read_text(encoding="utf-8")
    assert '"status": "allowed"' in contents
    assert '"status": "pending"' in contents
    assert "simulated executor crash" in contents
    report = (tmp_path / "crash-test" / "report.md").read_text(encoding="utf-8")
    assert "TOOL_EXECUTION_ERROR" in report


def test_cleanup_failure_cannot_be_reported_as_success(tmp_path) -> None:
    task = TaskDefinition(
        id="cleanup-test",
        name="Cleanup Test",
        objective="Verify cleanup errors remain visible.",
        steps=[ProposedAction(action_type="finish", value="done")],
    )
    loop = AgentLoop(
        task=task,
        policy_engine=PolicyEngine.from_yaml("policies/default_policy.yaml"),
        executor=CloseExplodingExecutor(),
        settings=AgentDeskSettings(runs_dir=tmp_path),
    )

    with pytest.raises(AgentLoopError):
        loop.run()

    trajectory = (tmp_path / "cleanup-test" / "trajectory.json").read_text(
        encoding="utf-8"
    )
    assert '"final_status": "failed"' in trajectory
    assert "simulated cleanup failure" in trajectory
