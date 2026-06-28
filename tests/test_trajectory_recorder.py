from agentdesk.models import (
    ExecutionResult,
    Observation,
    PolicyDecision,
    ProposedAction,
    TrajectoryStep,
)
from agentdesk.trajectory_recorder import TrajectoryRecorder, hash_visible_text


def make_step(task_id: str, step_id: int) -> TrajectoryStep:
    return TrajectoryStep(
        task_id=task_id,
        step_id=step_id,
        observation=Observation(
            current_url="https://example.com", visible_text="Example text"
        ),
        proposed_action=ProposedAction(
            action_type="extract_visible_text", target="body"
        ),
        policy_decision=PolicyDecision(
            status="allowed", reason="safe", matched_rule="default_allow"
        ),
        execution_result=ExecutionResult(status="success", message="done"),
        latency_ms=12.5,
        estimated_cost_usd=0.001,
    )


def test_records_saves_and_loads_trajectory(tmp_path) -> None:
    recorder = TrajectoryRecorder("task-1", "Test Task", tmp_path)
    recorder.record(make_step("task-1", 1))
    recorder.complete("success", "done")

    loaded = TrajectoryRecorder.load(tmp_path / "task-1" / "trajectory.json")
    assert loaded.task_id == "task-1"
    assert loaded.final_status == "success"
    assert loaded.steps[0].observation.visible_text_hash == hash_visible_text(
        "Example text"
    )


def test_rejects_nonsequential_step(tmp_path) -> None:
    recorder = TrajectoryRecorder("task-1", runs_dir=tmp_path)
    try:
        recorder.record(make_step("task-1", 2))
    except ValueError as exc:
        assert "sequential" in str(exc)
    else:
        raise AssertionError("Expected a ValueError")


def test_visible_text_hash_is_stable() -> None:
    assert hash_visible_text("same") == hash_visible_text("same")
    assert hash_visible_text("same") != hash_visible_text("different")


def test_pending_step_is_persisted_then_updated(tmp_path) -> None:
    recorder = TrajectoryRecorder("task-1", runs_dir=tmp_path)
    pending = make_step("task-1", 1)
    pending.execution_result.status = "pending"
    recorder.record(pending)
    assert TrajectoryRecorder.load(recorder.path).steps[0].execution_result.status.value == (
        "pending"
    )

    pending.execution_result.status = "success"
    recorder.update(pending)
    assert TrajectoryRecorder.load(recorder.path).steps[0].execution_result.status.value == (
        "success"
    )


def test_empty_visible_text_is_hashed(tmp_path) -> None:
    recorder = TrajectoryRecorder("task-1", runs_dir=tmp_path)
    recorded = make_step("task-1", 1)
    recorded.observation.visible_text = ""
    recorded.observation.visible_text_hash = None
    recorder.record(recorded)
    assert recorder.trajectory.steps[0].observation.visible_text_hash == hash_visible_text(
        ""
    )
