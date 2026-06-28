"""Small read-only Streamlit viewer for AgentDesk run artifacts."""

from __future__ import annotations

import json
from pathlib import Path

import streamlit as st

from agentdesk.config import AgentDeskSettings
from agentdesk.models import Trajectory


st.set_page_config(page_title="AgentDesk Replay", layout="wide")
st.title("AgentDesk Replay")
st.caption("Read-only inspection of locally recorded trajectories and reports.")

try:
    runs_dir = AgentDeskSettings.from_env().runs_dir
except ValueError as exc:
    st.error(f"Invalid AgentDesk environment configuration: {exc}")
    st.stop()
run_dirs = sorted(
    path
    for path in runs_dir.glob("*")
    if path.is_dir() and (path / "trajectory.json").exists()
)

if not run_dirs:
    st.info("No completed runs found. Run an AgentDesk task first.")
    st.stop()

selected = st.selectbox("Run", run_dirs, format_func=lambda path: path.name)
try:
    raw_trajectory = json.loads(
        (selected / "trajectory.json").read_text(encoding="utf-8")
    )
    validated = Trajectory.model_validate(raw_trajectory)
except (OSError, ValueError) as exc:
    st.error(f"Could not load this trajectory: {exc}")
    st.stop()
trajectory = validated.model_dump(mode="json")
steps = trajectory["steps"]

success = trajectory.get("final_status") == "success"
col1, col2, col3 = st.columns(3)
col1.metric("Status", trajectory.get("final_status", "unknown"))
col2.metric("Steps", len(steps))
col3.metric(
    "Estimated cost",
    f"${sum(step.get('estimated_cost_usd', 0) for step in steps):.6f}",
)
if success:
    st.success(trajectory.get("final_answer") or "Task completed.")
else:
    st.error("Run did not complete successfully.")

st.subheader("Steps")
for step in steps:
    action = step.get("proposed_action", {})
    decision = step.get("policy_decision", {})
    label = (
        f"Step {step.get('step_id')} · {action.get('action_type')} · "
        f"{decision.get('status')}"
    )
    with st.expander(label):
        st.write(decision.get("reason"))
        st.json(step)
        screenshot = step.get("observation", {}).get("screenshot_path")
        if screenshot:
            screenshot_path = Path(screenshot).expanduser().resolve()
            if (
                screenshot_path.is_relative_to(selected.resolve())
                and screenshot_path.is_file()
            ):
                st.image(
                    screenshot_path,
                    caption=f"Observation before step {step.get('step_id')}",
                )
            else:
                st.warning("Screenshot path is missing or outside this run directory.")

report = selected / "report.md"
if report.exists():
    st.subheader("Final report")
    st.markdown(report.read_text(encoding="utf-8"))
