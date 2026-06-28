from pathlib import Path

from agentdesk.config import load_task
from agentdesk.models import Trajectory
from agentdesk.policy_engine import PolicyEngine


def test_task_examples_are_valid() -> None:
    assert load_task("tasks/local_invoice_task.yaml").id == "local-invoice"
    assert load_task("tasks/browser_research_task.yaml").id == "browser-research"


def test_sample_trajectory_is_schema_valid() -> None:
    sample = Path("examples/sample_trajectory.json").read_text(encoding="utf-8")
    trajectory = Trajectory.model_validate_json(sample)
    assert trajectory.final_status == "success"
    assert len(trajectory.steps) == 2


def test_checked_in_policies_are_schema_valid() -> None:
    assert PolicyEngine.from_yaml("policies/default_policy.yaml").policy.name == "default"
    assert (
        PolicyEngine.from_yaml("policies/strict_enterprise_policy.yaml").policy.name
        == "strict-enterprise"
    )
