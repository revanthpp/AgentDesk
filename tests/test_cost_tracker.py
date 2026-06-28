import pytest

from agentdesk.config import CostRates
from agentdesk.cost_tracker import CostTracker


def test_tracks_itemized_and_total_cost() -> None:
    tracker = CostTracker(
        CostRates(
            input_token_usd_per_1k=1.0,
            output_token_usd_per_1k=2.0,
            screenshot_usd_each=0.5,
            action_usd_each=0.25,
        )
    )
    estimate = tracker.add(
        text_input_tokens=1000,
        text_output_tokens=500,
        screenshots=2,
        actions=4,
    )
    assert estimate.text_input_cost_usd == 1.0
    assert estimate.text_output_cost_usd == 1.0
    assert estimate.screenshot_cost_usd == 1.0
    assert estimate.action_cost_usd == 1.0
    assert estimate.total_estimated_cost_usd == 4.0


def test_accumulates_usage() -> None:
    tracker = CostTracker()
    tracker.add(actions=1)
    tracker.add(actions=2)
    assert tracker.estimate.action_count == 3


def test_rejects_negative_usage() -> None:
    with pytest.raises(ValueError):
        CostTracker().add(actions=-1)
