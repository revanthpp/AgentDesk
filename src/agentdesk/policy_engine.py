"""YAML-driven action gate. Every action is evaluated before execution."""

from __future__ import annotations

from pathlib import Path
from typing import Any
from urllib.parse import unquote, urlparse

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import load_yaml
from .models import (
    ActionType,
    PolicyDecision,
    PolicyStatus,
    ProposedAction,
    RiskLevel,
)


class RateLimits(BaseModel):
    model_config = ConfigDict(extra="forbid")

    max_steps: int = Field(gt=0)
    max_runtime_seconds: float = Field(gt=0)
    max_estimated_cost_usd: float = Field(gt=0)


class PolicyConfig(BaseModel):
    """Validated policy configuration; malformed policies fail closed."""

    model_config = ConfigDict(extra="forbid")

    name: str = Field(min_length=1)
    blocked_actions: set[str] = Field(min_length=1)
    approval_required: set[str]
    blocked_domains: set[str] = Field(min_length=1)
    allowed_domains: set[str]
    allowed_local_paths: list[str] = Field(default_factory=list)
    rate_limits: RateLimits

    @field_validator(
        "blocked_actions",
        "approval_required",
        "blocked_domains",
        "allowed_domains",
        mode="after",
    )
    @classmethod
    def normalize_rules(cls, values: set[str]) -> set[str]:
        normalized = {value.strip().lower() for value in values if value.strip()}
        if len(normalized) != len(values):
            raise ValueError("policy rules cannot be blank")
        return normalized


class PolicyEngine:
    ACTION_ALIASES = {
        ActionType.SUBMIT_FORM: "form_submit",
        ActionType.DOWNLOAD_FILE: "file_download",
    }

    def __init__(
        self,
        policy: dict[str, Any] | PolicyConfig,
        *,
        base_dir: str | Path | None = None,
    ) -> None:
        config = (
            policy if isinstance(policy, PolicyConfig) else PolicyConfig.model_validate(policy)
        )
        self.policy = config
        self.blocked_actions = config.blocked_actions
        self.approval_required = config.approval_required
        self.blocked_domains = tuple(config.blocked_domains)
        self.allowed_domains = tuple(config.allowed_domains)
        root = Path(base_dir or Path.cwd()).expanduser().resolve()
        self.allowed_local_paths = tuple(
            (root / path).expanduser().resolve()
            for path in config.allowed_local_paths
        )
        self.rate_limits = config.rate_limits

    @classmethod
    def from_yaml(cls, path: str | Path) -> "PolicyEngine":
        policy_path = Path(path).expanduser().resolve()
        return cls(load_yaml(policy_path), base_dir=policy_path.parent)

    def evaluate(
        self,
        action: ProposedAction,
        *,
        step_count: int = 0,
        runtime_seconds: float = 0.0,
        estimated_cost_usd: float = 0.0,
        current_url: str | None = None,
    ) -> PolicyDecision:
        limit_decision = self._check_limits(
            step_count, runtime_seconds, estimated_cost_usd
        )
        if limit_decision:
            return limit_decision

        action_name = action.action_type.value
        alias = self.ACTION_ALIASES.get(action.action_type)
        policy_action = str(action.metadata.get("policy_action", ""))
        action_keys = {action_name, alias, policy_action} - {None, ""}

        matched_block = action_keys & self.blocked_actions
        if matched_block:
            rule = sorted(matched_block)[0]
            return PolicyDecision(
                status=PolicyStatus.BLOCKED,
                reason=f"Action '{rule}' is explicitly blocked.",
                matched_rule=f"blocked_actions.{rule}",
                risk_level=RiskLevel.CRITICAL,
            )

        if action.action_type == ActionType.NAVIGATE and action.target:
            domain_decision = self._evaluate_navigation(action.target, current_url)
            if domain_decision:
                return domain_decision

        matched_approval = action_keys & self.approval_required
        if matched_approval:
            rule = sorted(matched_approval)[0]
            return PolicyDecision(
                status=PolicyStatus.APPROVAL_REQUIRED,
                reason=f"Action '{rule}' requires explicit human approval.",
                matched_rule=f"approval_required.{rule}",
                risk_level=RiskLevel.MEDIUM,
            )

        return PolicyDecision(
            status=PolicyStatus.ALLOWED,
            reason="No restrictive policy rule matched.",
            matched_rule="default_allow",
            risk_level=RiskLevel.LOW,
        )

    def _check_limits(
        self, step_count: int, runtime_seconds: float, estimated_cost_usd: float
    ) -> PolicyDecision | None:
        checks = (
            (
                "max_steps",
                step_count,
                self.rate_limits.max_steps,
                step_count >= self.rate_limits.max_steps,
                RiskLevel.HIGH,
            ),
            (
                "max_runtime_seconds",
                runtime_seconds,
                self.rate_limits.max_runtime_seconds,
                runtime_seconds >= self.rate_limits.max_runtime_seconds,
                RiskLevel.HIGH,
            ),
            (
                "max_estimated_cost_usd",
                estimated_cost_usd,
                self.rate_limits.max_estimated_cost_usd,
                estimated_cost_usd > self.rate_limits.max_estimated_cost_usd,
                RiskLevel.CRITICAL,
            ),
        )
        for key, actual, maximum, exceeded, risk in checks:
            if exceeded:
                operator = ">=" if key != "max_estimated_cost_usd" else ">"
                return PolicyDecision(
                    status=PolicyStatus.BLOCKED,
                    reason=f"{key} limit reached ({actual} {operator} {maximum}).",
                    matched_rule=f"rate_limits.{key}",
                    risk_level=risk,
                )
        return None

    def _evaluate_navigation(
        self, target: str, current_url: str | None
    ) -> PolicyDecision | None:
        parsed = urlparse(target)
        if parsed.scheme == "file":
            return self._evaluate_local_path(Path(unquote(parsed.path)))
        if not parsed.scheme and Path(target).expanduser().exists():
            return self._evaluate_local_path(Path(target))
        hostname = (parsed.hostname or "").lower()
        if not hostname:
            return PolicyDecision(
                status=PolicyStatus.BLOCKED,
                reason="Navigation target has no valid hostname.",
                matched_rule="navigation.invalid_target",
                risk_level=RiskLevel.HIGH,
            )
        if any(token in hostname for token in self.blocked_domains):
            return PolicyDecision(
                status=PolicyStatus.BLOCKED,
                reason=f"Domain '{hostname}' matches the blocked domain policy.",
                matched_rule="blocked_domains",
                risk_level=RiskLevel.CRITICAL,
            )
        if self._domain_allowed(hostname):
            return None

        current_host = (urlparse(current_url).hostname or "") if current_url else ""
        if current_host and hostname == current_host:
            return None
        if "external_navigation" in self.approval_required:
            return PolicyDecision(
                status=PolicyStatus.APPROVAL_REQUIRED,
                reason=f"Navigation to non-allowlisted domain '{hostname}' needs approval.",
                matched_rule="approval_required.external_navigation",
                risk_level=RiskLevel.MEDIUM,
            )
        return PolicyDecision(
            status=PolicyStatus.BLOCKED,
            reason=f"Domain '{hostname}' is not allowlisted.",
            matched_rule="allowed_domains",
            risk_level=RiskLevel.HIGH,
        )

    def _evaluate_local_path(self, path: Path) -> PolicyDecision | None:
        resolved = path.expanduser().resolve()
        if any(
            resolved == root or resolved.is_relative_to(root)
            for root in self.allowed_local_paths
        ):
            return None
        return PolicyDecision(
            status=PolicyStatus.BLOCKED,
            reason=f"Local path '{resolved}' is outside allowed fixture roots.",
            matched_rule="allowed_local_paths",
            risk_level=RiskLevel.HIGH,
        )

    def _domain_allowed(self, hostname: str) -> bool:
        return any(
            hostname == allowed or hostname.endswith(f".{allowed}")
            for allowed in self.allowed_domains
        )
