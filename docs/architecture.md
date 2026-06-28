# Architecture

AgentDesk separates planning, authorization, execution, evidence collection, and
evaluation. The boundaries matter more than the particular browser library: each
component has one reason to change and exchanges validated data with the next.

```mermaid
flowchart TD
    User[User Task] --> AgentLoop[Agent Loop]
    AgentLoop --> ProposedAction[Proposed Action]
    ProposedAction --> PolicyEngine[Policy Engine]

    PolicyEngine -->|Allowed| Executor[Browser Executor]
    PolicyEngine -->|Approval Required| HumanApproval[Human Approval Gate]
    PolicyEngine -->|Blocked| BlockedLog[Blocked Action Log]

    HumanApproval -->|Approved| Executor
    HumanApproval -->|Rejected| BlockedLog

    Executor --> Browser[Sandboxed Browser]
    Browser --> Observation[Observation Capture]
    Observation --> Screenshot[Screenshot]
    Observation --> VisibleText[Visible Text]
    Observation --> URLState[URL and Page State]

    Screenshot --> TrajectoryRecorder[Trajectory Recorder]
    VisibleText --> TrajectoryRecorder
    URLState --> TrajectoryRecorder
    PolicyEngine --> TrajectoryRecorder
    Executor --> TrajectoryRecorder

    TrajectoryRecorder --> Evaluator[Evaluation Harness]
    Evaluator --> ReportWriter[Run Report]
    ReportWriter --> Dashboard[Replay Dashboard]
```

## Components

**Task definition.** YAML contains the objective, static MVP actions, expected result,
and observable assertions. Task data is validated before a run.

**Planner.** `Planner` converts the current observation and trajectory into a
`ProposedAction`. `StaticTaskPlanner` is deterministic. `LLMPlanner` marks the future
adapter seam and intentionally has no provider dependency.

**Agent loop.** The loop owns orchestration and termination. It never executes a
proposal directly: it asks the policy engine first, records the result, and stops on
rejection, error, budget exhaustion, or completion.

**Policy engine.** YAML rules gate action types, domain boundaries, and rate limits.
Policy files are strictly schema-validated and unknown keys fail the run. Its output
is a structured decision with status, rationale, matched rule, and risk.

**Executor.** `Executor` is an abstract interface. The MVP implementation creates an
ephemeral Chromium context, translates allowed actions to Playwright calls, and
returns typed outcomes rather than throwing action errors into orchestration.

**Trajectory recorder.** Before execution, the recorder persists the observation,
proposal, policy decision, approval state, and a `pending` result. It atomically
updates that step with the terminal execution outcome, latency, and cost afterward.
This preserves the authorization record if execution crashes. Writes use a temporary
file and replace operation so an interrupted write does not leave half a JSON
document.

**Evaluator and report writer.** The evaluator deterministically compares task
assertions with trajectory evidence. The report writer turns the scorecard into a
reviewable Markdown artifact; the dashboard is only an alternate view.

## Data flow

For each step, AgentDesk captures the current browser state, asks the planner for a
concise action, evaluates policy and budgets, optionally executes, charges estimated
cost, and records the complete envelope. Policy evidence is durable before the action
begins. The next step sees the resulting browser state. On termination, evaluation
consumes the completed trajectory and generates a report.

## Why policy precedes execution

Post-hoc audit can explain a bad action but cannot prevent it. Placing policy between
proposal and execution makes authorization an invariant. The executor is not exposed
to blocked proposals. Approval-required proposals execute only when the caller has
explicitly enabled approval for that run; a future approval service can occupy the
same boundary.

## Why the trajectory is central

The trajectory is the shared fact base for debugging, evaluation, reporting, replay,
and future observability export. Keeping it provider-neutral prevents an LLM vendor or
browser implementation from owning the evidence format. It stores concise decision
summaries, not private chain-of-thought.

## Future LLM planner integration

An LLM adapter should receive a deliberately scoped observation and return a validated
`ProposedAction`. Provider responses must never call Playwright directly. Prompt
injection defenses, model usage accounting, schema retries, and action provenance
belong in the adapter, while the existing policy gate remains authoritative. This
keeps a more capable planner from silently becoming a more privileged executor.
