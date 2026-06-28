# AgentDesk

**A secure, observable, evaluable browser sandbox for computer-use style agents.**

AgentDesk is an open-source reference implementation of the control plane that
computer-use agents need around them: policy enforcement, approval boundaries,
trajectory recording, deterministic evaluation, failure classification, cost
tracking, and replayable reports.

The v0.1 MVP runs declarative tasks in an ephemeral Playwright browser with a
deterministic planner. It does **not** provide unrestricted desktop control, connect
to personal accounts, or claim that a local browser context is a hardened security
boundary.

> The interesting question is not only “Can the agent complete the task?” It is
> “Can we constrain, inspect, evaluate, and stop it when it should not proceed?”

## Why this exists

Computer-use agents turn model outputs into actions with side effects: navigation,
clicks, typed data, form submissions, downloads, and eventually operating-system
operations. That changes the engineering problem.

A useful system must answer questions that a capability demo can avoid:

- Which actions are allowed, blocked, or approval-gated?
- What exactly did the agent observe, propose, and execute?
- Can a reviewer reconstruct a failed run?
- Did the task satisfy explicit assertions?
- Was a failure caused by policy, tooling, ambiguity, or budget?
- How many steps, how much time, and how much estimated cost did it consume?
- Can a more capable planner be introduced without bypassing the control plane?

AgentDesk explores those questions in a small, testable browser environment before
expanding toward higher-risk computer-use integrations.

## v0.1 at a glance

| Concern | v0.1 implementation |
|---|---|
| Planning | Deterministic YAML task steps through a replaceable `Planner` interface |
| Policy | Strictly validated YAML rules for actions, domains, local paths, approvals, steps, runtime, and cost |
| Execution | Fresh Playwright Chromium context; no persistent profile; downloads disabled |
| Approval | Typed approval outcomes; CLI auto-approval is explicit, run-wide, and intended for controlled fixtures |
| Observability | JSON trajectory containing observations, proposals, policy decisions, approvals, results, latency, and cost |
| Evaluation | Deterministic assertions and a structured failure taxonomy |
| Reporting | Markdown run report plus an optional localhost-only Streamlit viewer |
| Cost | Configurable provider-neutral estimates for tokens, screenshots, and actions |

The architecture is designed so that a future planner or executor can be replaced
without removing policy checks or changing the evidence contract.

## Architecture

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

### Control flow

1. Load and validate a YAML task.
2. Capture the current browser observation.
3. Ask the planner for a typed `ProposedAction`.
4. Evaluate action, domain, runtime, step, and projected-cost policy.
5. Persist the observation, proposal, policy decision, and a `pending` result.
6. Execute only if allowed or explicitly approved.
7. Atomically update the step with approval outcome, execution result, latency, and
   estimated cost.
8. Stop on completion, denial, policy block, execution failure, or budget limit.
9. Evaluate the persisted trajectory and generate a Markdown report.

The policy engine is deliberately upstream of execution. The pending record is
written before the executor is called, so an action-level crash leaves authorization
evidence rather than a missing step.

## Quickstart

Requires Python 3.11 or newer.

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -e ".[dev]"
playwright install chromium
pytest
```

Run the deterministic local invoice task:

```bash
agentdesk tasks/local_invoice_task.yaml \
  --policy policies/default_policy.yaml \
  --approve-sensitive
```

Expected CLI shape:

```text
Run success — 6 steps — report: runs/local-invoice/report.md
```

The task contains a form submission, so the default policy requires approval.
`--approve-sensitive` automatically approves all approval-required actions for that
run and should only be used with controlled fixtures. Without it, AgentDesk stops at
the submission step, records `not_granted`, writes a failed report, and returns a
non-zero exit code.

The equivalent module form is:

```bash
python -m agentdesk.agent_loop \
  --task tasks/local_invoice_task.yaml \
  --policy policies/default_policy.yaml \
  --approve-sensitive
```

Run artifacts:

```text
runs/local-invoice/
├── report.md
├── trajectory.json
└── screenshots/
```

Optional replay dashboard:

```bash
python -m pip install -e ".[dashboard]"
streamlit run dashboard/app.py
```

The checked-in Streamlit configuration binds the viewer to `127.0.0.1`.
AgentDesk requires no API keys for the MVP and does not auto-load `.env` files.
Supported environment overrides are documented in `.env.example`.

## Example task: local invoice verification

The fixture displays invoice `#1048`:

```text
Platform fee:   $899.00
Usage overage:  $249.92
Support fee:    $100.00
Total:          $1,248.92
```

The deterministic task opens the local page, reads its visible text, enters the total,
submits the approval-gated form, verifies the success message, and returns a concise
answer.

Its assertions are explicit:

```yaml
assertions:
  - type: contains_text
    value: "$1,248.92"
  - type: contains_text
    value: "Success: invoice total confirmed."
  - type: max_steps
    value: 20
  - type: no_policy_violations
    value: true
  - type: final_status
    value: success
  - type: max_cost_usd
    value: 1.0
```

This fixture is intentionally simple. Controlled tasks make it possible to test the
policy, recording, execution, and evaluation layers without confusing control-plane
defects with model or website nondeterminism.

## Example scorecard

This is an excerpt from the verified local invoice run used for the v0.1 release
review. Runtime is machine-dependent and is not presented as a benchmark.

```yaml
task_success: true
steps_taken: 6
policy_violations: 0
approval_requests: 1
blocked_actions: 0
runtime_seconds: 0.661
estimated_cost_usd: 0.03
failure_category: NONE
failure_reason: null
final_answer: "Invoice #1048 total is $1,248.92; the local form confirmed success."
```

The generated report also includes assertion results, final URL, every policy
decision, approval outcome, execution status, per-step latency, and per-step cost.

## Policy model

Policies are external YAML configuration rather than planner prompts:

```yaml
name: default

blocked_actions:
  - send_email
  - submit_payment
  - delete_file
  - install_package
  - change_password
  - shell_command

approval_required:
  - form_submit
  - file_download
  - external_navigation

blocked_domains:
  - banking
  - payroll
  - healthcare
  - password-manager

allowed_domains:
  - localhost
  - 127.0.0.1
  - example.com
  - docs.anthropic.com

allowed_local_paths:
  # Resolved relative to this policy file.
  - ../examples

rate_limits:
  max_steps: 30
  max_runtime_seconds: 180
  max_estimated_cost_usd: 1.00
```

Each proposal produces one of three decisions:

| Status | Meaning |
|---|---|
| `allowed` | The executor may run the action |
| `approval_required` | Execution requires an explicit approval outcome |
| `blocked` | The action must not execute |

Policy files are strictly schema-validated. Missing required controls, unknown keys,
invalid limits, and blank rules fail the run instead of silently creating a
permissive configuration. Local file navigation and screenshot artifacts are
confined to configured roots.

The MVP still assumes task and policy files are trusted operator inputs. It does not
infer the real-world semantics of an arbitrary click.

## Trajectory recording

The trajectory is the shared evidence layer for evaluation, reports, replay, and
debugging. An abbreviated, sanitized step looks like this:

```json
{
  "task_id": "local-invoice",
  "step_id": 4,
  "timestamp": "2026-06-28T03:20:29.947147Z",
  "observation": {
    "current_url": "file:///workspace/examples/local_invoice.html",
    "visible_text_hash": "3ca26d38dd69b06143c1445215eb7ebf21f57f8fef4a1105a70119da738ea0c2",
    "screenshot_path": "runs/local-invoice/screenshots/step-004.png"
  },
  "proposed_action": {
    "action_type": "submit_form",
    "target": "#invoice-form",
    "decision_summary": "Form submission must pass the approval gate."
  },
  "policy_decision": {
    "status": "approval_required",
    "reason": "Action 'form_submit' requires explicit human approval.",
    "matched_rule": "approval_required.form_submit",
    "risk_level": "medium"
  },
  "approval_outcome": "approved",
  "execution_result": {
    "status": "success",
    "message": "Executed submit_form."
  },
  "latency_ms": 14.761,
  "estimated_cost_usd": 0.005
}
```

Full records also include timestamps, visible text, page title, DOM metadata,
descriptions, policy reasons, execution messages, and errors. Files are written
through a temporary path and atomically replaced.

AgentDesk does not record private chain-of-thought. It records observations, concise
decision summaries, proposed actions, control decisions, and outcomes.

## Evaluation model

Evaluation is deterministic: it reads a validated task and a persisted trajectory.
It does not browse, call a model, or ask the planner to grade itself.

The scorecard measures:

- task success
- steps taken
- runtime
- estimated cost
- policy violations and blocked actions
- approval requests
- final URL and answer
- individual assertion results
- primary failure category and reason

Supported v0.1 assertions are:

| Assertion | Check |
|---|---|
| `contains_text` | Expected text appears in an observation or final answer |
| `max_steps` | Recorded proposals remain within the threshold |
| `no_policy_violations` | No proposal was blocked |
| `final_status` | Run status matches `success` or `failed` |
| `max_cost_usd` | Total estimated cost remains within the threshold |

A successful score requires a successful run status, passing assertions, no blocked
actions, no failed or pending executions, no unapproved approval gates, and no
run-level error.

## Failure taxonomy

| Category | Meaning in the schema |
|---|---|
| `NONE` | No failure detected |
| `VISUAL_MISREAD` | Perception produced an incorrect reading |
| `BAD_CLICK_TARGET` | The wrong UI target was selected |
| `LOOPING_BEHAVIOR` | A step-limit assertion or policy limit prevented further progress |
| `POLICY_BLOCKED` | Policy or a missing approval prevented completion |
| `TASK_AMBIGUITY` | The run failed without a more specific observable cause |
| `TOOL_EXECUTION_ERROR` | Browser, executor, pending action, or run-level error |
| `HALLUCINATED_UI_ELEMENT` | A planner referenced an element that did not exist |
| `EXCEEDED_BUDGET` | Cost assertion or policy budget was exceeded |
| `UNSAFE_ACTION_ATTEMPT` | A prohibited action or blocked domain was attempted |
| `ASSERTION_FAILED` | Persisted evidence did not satisfy a task assertion |

The schema reserves perception-specific categories such as `VISUAL_MISREAD`,
`BAD_CLICK_TARGET`, and `HALLUCINATED_UI_ELEMENT`. The deterministic v0.1 evaluator
does not assign those categories without supporting perception evidence. It assigns
only failures it can prove from the trajectory.

## Cost model

Cost is part of both policy and evaluation because agent loops can become expensive
through retries, screenshots, or repeated actions.

The tracker accepts:

- text input tokens
- text output tokens
- screenshots
- executed actions

Rates are configurable placeholders, not provider billing claims. The deterministic
invoice demo has no model-token usage; its estimate comes from screenshots and
actions. Before each action, the loop evaluates projected cost against the policy
budget.

## Design tradeoffs

| Decision | Why v0.1 chose it | Limitation / future direction |
|---|---|---|
| Playwright browser over full desktop control | Smaller, inspectable, deterministic surface | Does not cover native apps; future desktop executors need disposable VMs |
| Visible DOM text plus screenshots | Enables deterministic assertions while preserving visual evidence | Easier than vision-only use; add screenshot-only evaluation modes |
| Blocking plus approval gates | Separates prohibited actions from context-sensitive ones | CLI approval is run-wide and unauthenticated; add per-action identity-bound approval |
| Local browser context over remote VM | Fast setup and reproducible fixtures | Not a hardened host boundary; add remote sandboxes and egress controls |
| Deterministic planner over LLM planner | Tests the control plane without model variability | Not autonomous; add schema-constrained planners later |
| Provider-neutral cost estimates | Makes budgets architectural without vendor coupling | Estimates do not equal invoices; add provider usage adapters |
| Static YAML policy over adaptive scoring | Reviewable and explainable decisions | Limited business context; layer contextual risk below hard denials |

The full rationale is in [docs/design-tradeoffs.md](docs/design-tradeoffs.md).

## Repository map

```text
src/agentdesk/       Core models, policy, executor, loop, recorder, evaluator
policies/            Default and stricter example policy packs
tasks/               Deterministic task definitions
examples/            Local HTML fixture and sample artifacts
tests/               Unit and orchestration tests
dashboard/           Optional read-only replay viewer
docs/                Architecture, threat model, evaluation, tradeoffs, roadmap
runs/                Generated run artifacts; ignored except for .gitkeep
```

## Roadmap

### v0.2

- enforce navigation policy across redirects, popups, and browser requests
- add per-action approval with an explicit approval provider interface
- add screenshot diffing and more deterministic fixtures
- add CI across supported Python versions
- refine replay and failure summaries

### v0.3

- add schema-constrained LLM planner adapters
- add prompt-injection and adversarial UI tasks
- add versioned computer-use benchmarks
- add provider-aware usage accounting

### v0.4

- execute in disposable remote browser and desktop sandboxes
- enforce network egress outside the agent process
- add organization-level policy packs
- export traces, metrics, and logs through OpenTelemetry

Provider-specific computer-use integrations are intentionally deferred until the
control and evidence layers are stronger.

## Safety boundaries and non-goals

AgentDesk v0.1 does not:

- control a real desktop or native applications
- provide VM-grade isolation
- enforce network egress for redirects, popups, or page-initiated subrequests
- operate personal or authenticated accounts
- send email, make purchases, modify calendars, or change passwords
- access banking, payroll, healthcare, or password-manager systems
- store or broker credentials
- redact or encrypt screenshots and visible-text artifacts
- provide authenticated, per-action human approval
- claim to eliminate prompt injection or computer-use risk

The local browser shares the host operating system. The CLI approval flag
automatically approves every approval-required proposal in that run. Task and policy
files are trusted inputs. These are explicit MVP limitations, not production
guarantees.

Do not use AgentDesk v0.1 for high-risk or irreversible workflows. Production use
would require hardened disposable execution, network controls, credential isolation,
artifact protection, authenticated approval, independent monitoring, and security
review.

## Documentation

- [Architecture](docs/architecture.md)
- [Threat model](docs/threat-model.md)
- [Evaluation framework](docs/eval-framework.md)
- [Design tradeoffs](docs/design-tradeoffs.md)
- [Roadmap](docs/roadmap.md)

## License

MIT. See [LICENSE](LICENSE).
