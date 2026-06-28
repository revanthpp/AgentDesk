from pathlib import Path

import pytest

from agentdesk.models import PolicyStatus, ProposedAction
from agentdesk.policy_engine import PolicyEngine


@pytest.fixture
def engine() -> PolicyEngine:
    return PolicyEngine.from_yaml(Path("policies/default_policy.yaml"))


def test_allowed_action(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="extract_visible_text", target="body")
    )
    assert decision.status == PolicyStatus.ALLOWED


def test_blocked_action(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="shell_command", value="whoami")
    )
    assert decision.status == PolicyStatus.BLOCKED
    assert decision.matched_rule == "blocked_actions.shell_command"


def test_approval_required_action(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="submit_form", target="form")
    )
    assert decision.status == PolicyStatus.APPROVAL_REQUIRED


def test_max_step_limit(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="click", target="#next"), step_count=30
    )
    assert decision.status == PolicyStatus.BLOCKED
    assert decision.matched_rule == "rate_limits.max_steps"


def test_max_cost_limit(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="click", target="#next"),
        estimated_cost_usd=1.01,
    )
    assert decision.status == PolicyStatus.BLOCKED
    assert decision.matched_rule == "rate_limits.max_estimated_cost_usd"


def test_cost_equal_to_limit_is_allowed(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="click", target="#next"),
        estimated_cost_usd=1.0,
    )
    assert decision.status == PolicyStatus.ALLOWED


def test_blocked_domain(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="navigate", target="https://secure.banking.test")
    )
    assert decision.status == PolicyStatus.BLOCKED


def test_allowed_domain_and_subdomain(engine: PolicyEngine) -> None:
    for target in ("https://example.com", "https://www.example.com/docs"):
        decision = engine.evaluate(
            ProposedAction(action_type="navigate", target=target)
        )
        assert decision.status == PolicyStatus.ALLOWED


def test_external_domain_requires_approval(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="navigate", target="https://outside.test")
    )
    assert decision.status == PolicyStatus.APPROVAL_REQUIRED


def test_arbitrary_local_file_is_blocked(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="navigate", target="file:///etc/passwd")
    )
    assert decision.status == PolicyStatus.BLOCKED
    assert decision.matched_rule == "allowed_local_paths"


def test_declared_local_fixture_is_allowed(engine: PolicyEngine) -> None:
    decision = engine.evaluate(
        ProposedAction(action_type="navigate", target="examples/local_invoice.html")
    )
    assert decision.status == PolicyStatus.ALLOWED


def test_policy_schema_fails_closed_when_required_rules_are_missing() -> None:
    with pytest.raises(ValueError):
        PolicyEngine(
            {
                "name": "unsafe-incomplete-policy",
                "approval_required": [],
                "blocked_domains": ["banking"],
                "allowed_domains": [],
                "rate_limits": {
                    "max_steps": 10,
                    "max_runtime_seconds": 10,
                    "max_estimated_cost_usd": 1,
                },
            }
        )


def test_policy_schema_rejects_unknown_keys() -> None:
    with pytest.raises(ValueError):
        PolicyEngine(
            {
                "name": "typo-policy",
                "blocked_action": ["shell_command"],
                "blocked_actions": ["shell_command"],
                "approval_required": [],
                "blocked_domains": ["banking"],
                "allowed_domains": [],
                "rate_limits": {
                    "max_steps": 10,
                    "max_runtime_seconds": 10,
                    "max_estimated_cost_usd": 1,
                },
            }
        )
