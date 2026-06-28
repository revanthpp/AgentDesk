"""Provider-neutral approximate cost accounting."""

from __future__ import annotations

from .config import CostRates
from .models import CostEstimate


class CostTracker:
    def __init__(self, rates: CostRates | None = None) -> None:
        self.rates = rates or CostRates()
        self._estimate = CostEstimate()

    @property
    def estimate(self) -> CostEstimate:
        return self._estimate.model_copy(deep=True)

    @property
    def total_usd(self) -> float:
        return self._estimate.total_estimated_cost_usd

    def add(
        self,
        *,
        text_input_tokens: int = 0,
        text_output_tokens: int = 0,
        screenshots: int = 0,
        actions: int = 0,
    ) -> CostEstimate:
        if min(text_input_tokens, text_output_tokens, screenshots, actions) < 0:
            raise ValueError("Cost usage values cannot be negative")
        e = self._estimate
        e.text_input_tokens += text_input_tokens
        e.text_output_tokens += text_output_tokens
        e.screenshots += screenshots
        e.action_count += actions
        e.text_input_cost_usd = (
            e.text_input_tokens / 1000 * self.rates.input_token_usd_per_1k
        )
        e.text_output_cost_usd = (
            e.text_output_tokens / 1000 * self.rates.output_token_usd_per_1k
        )
        e.screenshot_cost_usd = e.screenshots * self.rates.screenshot_usd_each
        e.action_cost_usd = e.action_count * self.rates.action_usd_each
        e.total_estimated_cost_usd = round(
            e.text_input_cost_usd
            + e.text_output_cost_usd
            + e.screenshot_cost_usd
            + e.action_cost_usd,
            8,
        )
        return self.estimate
