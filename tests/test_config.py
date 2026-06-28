from pathlib import Path

import pytest
from pydantic import ValidationError

from agentdesk.config import AgentDeskSettings, load_task
from agentdesk.models import TaskDefinition
from agentdesk.policy_engine import PolicyEngine


REPO_ROOT = Path(__file__).resolve().parents[1]


def test_local_fixture_paths_work_outside_repository_cwd(
    tmp_path, monkeypatch
) -> None:
    monkeypatch.chdir(tmp_path)
    task = load_task(REPO_ROOT / "tasks" / "local_invoice_task.yaml")
    target = Path(task.steps[0].target or "")
    assert target == (REPO_ROOT / "examples" / "local_invoice.html").resolve()

    policy = PolicyEngine.from_yaml(REPO_ROOT / "policies" / "default_policy.yaml")
    decision = policy.evaluate(task.steps[0])
    assert decision.status.value == "allowed"


def test_task_id_cannot_escape_runs_directory() -> None:
    with pytest.raises(ValidationError):
        TaskDefinition(
            id="../../outside",
            name="Unsafe task",
            objective="Attempt path traversal.",
        )


def test_settings_read_supported_environment_variables(monkeypatch) -> None:
    monkeypatch.setenv("AGENTDESK_HEADLESS", "false")
    monkeypatch.setenv("AGENTDESK_BROWSER_TIMEOUT_MS", "2500")
    monkeypatch.setenv("AGENTDESK_RUNS_DIR", "custom-runs")
    settings = AgentDeskSettings.from_env()
    assert settings.headless is False
    assert settings.browser_timeout_ms == 2500
    assert settings.runs_dir == Path("custom-runs")


def test_invalid_headless_environment_value_is_clear(monkeypatch) -> None:
    monkeypatch.setenv("AGENTDESK_HEADLESS", "sometimes")
    with pytest.raises(ValueError, match="AGENTDESK_HEADLESS"):
        AgentDeskSettings.from_env()
