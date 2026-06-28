"""Structured, replayable run logging without private chain-of-thought."""

from __future__ import annotations

import hashlib
from pathlib import Path

from .models import Observation, Trajectory, TrajectoryStep, utc_now


def hash_visible_text(text: str | None) -> str | None:
    if text is None:
        return None
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


class TrajectoryRecorder:
    def __init__(
        self, task_id: str, task_name: str = "", runs_dir: str | Path = "runs"
    ) -> None:
        self.run_dir = Path(runs_dir) / task_id
        self.path = self.run_dir / "trajectory.json"
        self.trajectory = Trajectory(task_id=task_id, task_name=task_name)

    def record(self, step: TrajectoryStep) -> None:
        if step.task_id != self.trajectory.task_id:
            raise ValueError("Step task_id does not match recorder task_id")
        if step.step_id != len(self.trajectory.steps) + 1:
            raise ValueError("step_id must be sequential and one-based")
        if (
            step.observation.visible_text is not None
            and not step.observation.visible_text_hash
        ):
            step.observation.visible_text_hash = hash_visible_text(
                step.observation.visible_text
            )
        self.trajectory.steps.append(step)
        self.save()

    def update(self, step: TrajectoryStep) -> None:
        """Replace an existing step after its pending action finishes."""
        if step.task_id != self.trajectory.task_id:
            raise ValueError("Step task_id does not match recorder task_id")
        index = step.step_id - 1
        if index < 0 or index >= len(self.trajectory.steps):
            raise ValueError(f"Cannot update unknown step_id {step.step_id}")
        if self.trajectory.steps[index].step_id != step.step_id:
            raise ValueError("Recorded step sequence is inconsistent")
        self.trajectory.steps[index] = step
        self.save()

    def complete(
        self, status: str, final_answer: str | None = None
    ) -> Trajectory:
        self.trajectory.completed_at = utc_now()
        self.trajectory.final_status = status
        self.trajectory.final_answer = final_answer
        self.save()
        return self.trajectory

    def save(self) -> Path:
        self.run_dir.mkdir(parents=True, exist_ok=True)
        temporary = self.path.with_suffix(".json.tmp")
        temporary.write_text(
            self.trajectory.model_dump_json(indent=2), encoding="utf-8"
        )
        temporary.replace(self.path)
        return self.path

    @staticmethod
    def load(path: str | Path) -> Trajectory:
        return Trajectory.model_validate_json(Path(path).read_text(encoding="utf-8"))

    @staticmethod
    def observation(
        *,
        current_url: str | None = None,
        visible_text: str | None = None,
        screenshot_path: str | None = None,
        page_title: str | None = None,
        dom_metadata: dict | None = None,
    ) -> Observation:
        return Observation(
            current_url=current_url,
            visible_text=visible_text,
            visible_text_hash=hash_visible_text(visible_text),
            screenshot_path=screenshot_path,
            page_title=page_title,
            dom_metadata=dom_metadata or {},
        )
