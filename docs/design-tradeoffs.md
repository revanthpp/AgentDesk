# Design tradeoffs

## Browser automation vs full desktop control

- **Decision:** Use an ephemeral Playwright browser.
- **Why:** Browser actions are inspectable, repeatable, and substantially easier to
  sandbox and evaluate.
- **Limitation:** Native applications, OS dialogs, and screenshot-only interfaces are
  outside the MVP.
- **Future direction:** Put desktop drivers behind the same executor interface and run
  them in disposable remote VMs.

## DOM extraction vs screenshot-only perception

- **Decision:** Record visible DOM text and screenshots.
- **Why:** Text offers deterministic assertions while screenshots preserve visual
  evidence.
- **Limitation:** DOM access gives the MVP information a vision-only agent may not
  have, and either representation can miss hidden state.
- **Future direction:** Add perception modes, screenshot diffs, accessibility-tree
  capture, and cross-modal consistency checks.

## Blocking vs human approval

- **Decision:** Block clearly dangerous actions; gate context-sensitive actions.
- **Why:** Some operations should never occur in the MVP, while form submission can be
  legitimate in a controlled fixture.
- **Limitation:** The CLI approval flag is run-wide and not authenticated.
- **Future direction:** Add per-action approval with identity, expiry, evidence, and a
  tamper-evident audit record.

## Local sandbox vs remote VM

- **Decision:** Use an isolated local browser context.
- **Why:** It keeps setup approachable and task fixtures fast.
- **Limitation:** A browser context is not a security boundary equivalent to a VM.
- **Future direction:** Execute in disposable remote sandboxes with egress filtering,
  resource quotas, and snapshot rollback.

## Deterministic planner vs LLM planner

- **Decision:** Ship static task steps first.
- **Why:** It tests policy, recording, execution, and evaluation without model
  nondeterminism obscuring control-plane defects.
- **Limitation:** It does not adapt to novel interfaces.
- **Future direction:** Add schema-constrained provider adapters while retaining the
  policy and trajectory contracts.

## Simple estimates vs provider-specific billing

- **Decision:** Use configurable unit rates for text, images, and actions.
- **Why:** Cost becomes a first-class budget without coupling the core to a provider.
- **Limitation:** Estimates will differ from invoices and omit some infrastructure
  costs.
- **Future direction:** Add provider usage adapters and sandbox compute/network cost.

## Static policies vs adaptive risk scoring

- **Decision:** Use readable, versionable YAML rules.
- **Why:** Reviewers can explain exactly why an action was allowed or blocked.
- **Limitation:** Static strings do not understand business context or chained risk.
- **Future direction:** Combine signed baseline rules with contextual risk scoring,
  while keeping deterministic hard denials authoritative.
