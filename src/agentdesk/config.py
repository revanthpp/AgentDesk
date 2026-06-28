"""Configuration loading with explicit, conservative defaults."""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any
from urllib.parse import urlparse

import yaml
from pydantic import BaseModel, ConfigDict, Field

from .models import ActionType, TaskDefinition


class CostRates(BaseModel):
    model_config = ConfigDict(extra="forbid")

    input_token_usd_per_1k: float = Field(default=0.003, ge=0)
    output_token_usd_per_1k: float = Field(default=0.015, ge=0)
    screenshot_usd_each: float = Field(default=0.004, ge=0)
    action_usd_each: float = Field(default=0.001, ge=0)


class AgentDeskSettings(BaseModel):
    model_config = ConfigDict(extra="forbid")

    headless: bool = True
    browser_timeout_ms: int = Field(default=10_000, gt=0)
    runs_dir: Path = Path("runs")
    cost_rates: CostRates = Field(default_factory=CostRates)

    @classmethod
    def from_env(cls) -> "AgentDeskSettings":
        values: dict[str, Any] = {}
        if value := os.getenv("AGENTDESK_HEADLESS"):
            normalized = value.strip().lower()
            if normalized not in {"1", "true", "yes", "0", "false", "no"}:
                raise ValueError(
                    "AGENTDESK_HEADLESS must be true/false, yes/no, or 1/0"
                )
            values["headless"] = normalized in {"1", "true", "yes"}
        if value := os.getenv("AGENTDESK_BROWSER_TIMEOUT_MS"):
            values["browser_timeout_ms"] = int(value)
        if value := os.getenv("AGENTDESK_RUNS_DIR"):
            values["runs_dir"] = Path(value)
        return cls.model_validate(values)


def load_yaml(path: str | Path) -> dict[str, Any]:
    try:
        with Path(path).open(encoding="utf-8") as handle:
            data = yaml.safe_load(handle) or {}
    except yaml.YAMLError as exc:
        raise ValueError(f"Invalid YAML in {path}: {exc}") from exc
    if not isinstance(data, dict):
        raise ValueError(f"Expected a YAML mapping in {path}")
    return data


def load_task(path: str | Path) -> TaskDefinition:
    task_path = Path(path).expanduser().resolve()
    task = TaskDefinition.model_validate(load_yaml(task_path))
    for action in task.steps:
        if (
            action.action_type == ActionType.NAVIGATE
            and action.target
            and not urlparse(action.target).scheme
            and not urlparse(action.target).netloc
        ):
            action.target = str((task_path.parent / action.target).resolve())
    return task
