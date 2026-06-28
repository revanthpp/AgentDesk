"""Sandboxed browser execution behind a replaceable interface."""

from __future__ import annotations

from abc import ABC, abstractmethod
from pathlib import Path
from typing import Any

from .models import (
    ActionType,
    ExecutionResult,
    ExecutionStatus,
    Observation,
    ProposedAction,
)
from .trajectory_recorder import hash_visible_text


class Executor(ABC):
    @abstractmethod
    def start(self) -> None: ...

    @abstractmethod
    def execute(self, action: ProposedAction) -> ExecutionResult: ...

    @abstractmethod
    def observe(self, screenshot_path: str | Path | None = None) -> Observation: ...

    @abstractmethod
    def close(self) -> None: ...


class PlaywrightBrowserExecutor(Executor):
    """A Chromium-only MVP executor with no persistent browser profile."""

    def __init__(
        self,
        *,
        headless: bool = True,
        timeout_ms: int = 10_000,
        artifact_dir: str | Path | None = None,
    ) -> None:
        self.headless = headless
        self.timeout_ms = timeout_ms
        self.artifact_dir = (
            Path(artifact_dir).expanduser().resolve() if artifact_dir else None
        )
        self._playwright: Any = None
        self._browser: Any = None
        self._context: Any = None
        self._page: Any = None

    def start(self) -> None:
        try:
            from playwright.sync_api import sync_playwright
        except ImportError as exc:
            raise RuntimeError(
                "Playwright is not installed. Run: pip install -e '.[dev]'"
            ) from exc
        try:
            self._playwright = sync_playwright().start()
            self._browser = self._playwright.chromium.launch(headless=self.headless)
            self._context = self._browser.new_context(
                accept_downloads=False,
                java_script_enabled=True,
            )
            self._page = self._context.new_page()
            self._page.set_default_timeout(self.timeout_ms)
        except Exception as exc:
            self.close()
            raise RuntimeError(
                "Could not start Chromium. Run 'playwright install chromium' "
                "and retry."
            ) from exc

    def execute(self, action: ProposedAction) -> ExecutionResult:
        if self._page is None:
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                error="Executor has not been started.",
            )
        try:
            data: dict[str, Any] = {}
            match action.action_type:
                case ActionType.NAVIGATE:
                    target = self._navigation_target(action.target)
                    self._page.goto(target, wait_until="domcontentloaded")
                    data["url"] = self._page.url
                case ActionType.CLICK:
                    self._require_target(action)
                    self._page.locator(action.target).click()
                case ActionType.TYPE:
                    self._require_target(action)
                    self._page.locator(action.target).fill(action.value or "")
                case ActionType.SCREENSHOT:
                    path = self._artifact_path(action.target or "screenshot.png")
                    Path(path).parent.mkdir(parents=True, exist_ok=True)
                    self._page.screenshot(path=str(path), full_page=True)
                    data["screenshot_path"] = str(path)
                case ActionType.EXTRACT_VISIBLE_TEXT:
                    selector = action.target or "body"
                    data["visible_text"] = self._page.locator(selector).inner_text()
                case ActionType.SUBMIT_FORM:
                    selector = action.target or "form"
                    self._page.locator(selector).evaluate(
                        "(form) => form.requestSubmit()"
                    )
                    self._page.wait_for_load_state("domcontentloaded")
                case ActionType.DOWNLOAD_FILE:
                    return ExecutionResult(
                        status=ExecutionStatus.FAILED,
                        error="Downloads are disabled in the MVP browser context.",
                    )
                case ActionType.SHELL_COMMAND:
                    return ExecutionResult(
                        status=ExecutionStatus.FAILED,
                        error="Shell commands are not implemented by the browser executor.",
                    )
                case ActionType.FINISH:
                    data["final_answer"] = action.value
                case _:
                    raise ValueError(f"Unsupported action: {action.action_type}")
            return ExecutionResult(
                status=ExecutionStatus.SUCCESS,
                message=f"Executed {action.action_type.value}.",
                data=data,
            )
        except Exception as exc:  # Playwright exposes several action-specific errors.
            return ExecutionResult(
                status=ExecutionStatus.FAILED,
                message=f"Failed to execute {action.action_type.value}.",
                error=f"{type(exc).__name__}: {exc}",
            )

    def observe(self, screenshot_path: str | Path | None = None) -> Observation:
        if self._page is None:
            return Observation()
        text = self._page.locator("body").inner_text() if self._page.url != "about:blank" else ""
        saved_path: str | None = None
        if screenshot_path:
            path = Path(screenshot_path).expanduser().resolve()
            if self.artifact_dir and not path.is_relative_to(self.artifact_dir):
                raise ValueError("Observation screenshot path is outside artifact_dir")
            path.parent.mkdir(parents=True, exist_ok=True)
            self._page.screenshot(path=str(path), full_page=True)
            saved_path = str(path)
        return Observation(
            current_url=self._page.url,
            visible_text=text,
            visible_text_hash=hash_visible_text(text),
            screenshot_path=saved_path,
            page_title=self._page.title(),
            dom_metadata={"viewport": self._page.viewport_size or {}},
        )

    def get_current_url(self) -> str | None:
        return self._page.url if self._page else None

    def close(self) -> None:
        for resource, method in (
            (self._context, "close"),
            (self._browser, "close"),
            (self._playwright, "stop"),
        ):
            if resource:
                try:
                    getattr(resource, method)()
                except Exception:
                    pass
        self._page = self._context = self._browser = self._playwright = None

    @staticmethod
    def _require_target(action: ProposedAction) -> None:
        if not action.target:
            raise ValueError(f"{action.action_type.value} requires a CSS target")

    @staticmethod
    def _navigation_target(target: str | None) -> str:
        if not target:
            raise ValueError("navigate requires a target")
        path = Path(target).expanduser()
        if "://" not in target and path.exists():
            return path.resolve().as_uri()
        return target

    def _artifact_path(self, target: str) -> Path:
        if self.artifact_dir is None:
            raise ValueError(
                "Screenshot actions require a configured artifact directory"
            )
        path = (self.artifact_dir / target).resolve()
        if not path.is_relative_to(self.artifact_dir):
            raise ValueError("Screenshot path is outside artifact_dir")
        return path


BrowserExecutor = PlaywrightBrowserExecutor
