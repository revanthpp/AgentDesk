from pathlib import Path

import pytest

from agentdesk.browser_executor import PlaywrightBrowserExecutor


def test_screenshot_artifacts_are_confined_to_run_directory(tmp_path) -> None:
    executor = PlaywrightBrowserExecutor(artifact_dir=tmp_path)
    assert executor._artifact_path("nested/shot.png") == (
        tmp_path / "nested" / "shot.png"
    ).resolve()
    with pytest.raises(ValueError, match="outside artifact_dir"):
        executor._artifact_path("../escape.png")


def test_screenshot_action_requires_artifact_directory() -> None:
    executor = PlaywrightBrowserExecutor()
    with pytest.raises(ValueError, match="artifact directory"):
        executor._artifact_path("shot.png")
