# Evaluation framework

“It looked like it worked” is not a test result. A page can resemble the expected
state while the wrong record was changed, an approval was bypassed, the agent looped
for 80 steps, or the cost exceeded the value of the task. AgentDesk evaluates persisted
evidence against declared assertions.

## Scorecard dimensions

| Dimension | Meaning |
|---|---|
| Task success | Final status is success, assertions pass, no action is blocked, pending, failed, or unapproved |
| Step count | Number of recorded action proposals, including rejected proposals |
| Runtime | Wall-clock duration between trajectory start and completion |
| Cost | Sum of per-step provider-neutral estimates |
| Policy violations | Blocked proposals observed during the run |
| Blocked actions | Count of actions policy prevented from executing |
| Approval requests | Count of sensitive proposals routed through approval |
| Assertion checks | Deterministic comparisons declared by task YAML |
| Failure category | Stable label for the primary proved failure |

## Supported assertions

- `contains_text`: expected text appears in an observation or final answer
- `max_steps`: recorded steps do not exceed the threshold
- `no_policy_violations`: no action was blocked
- `final_status`: trajectory status equals the expected value
- `max_cost_usd`: total estimate remains within budget

Assertions are intentionally small and deterministic. Future assertions can validate
URLs, structured DOM values, downloaded artifact hashes in a safe executor, or
application-specific state through test APIs.

## Failure classification

The evaluator prioritizes proved causes: exceeded cost, exceeded steps, prohibited
action attempts, policy blocks, tool or pending-execution failures, then assertion
failure. If a run fails without one of those signals, it is classified as
`TASK_AMBIGUITY` rather than inventing a more specific explanation.

The schema includes additional categories such as `VISUAL_MISREAD`,
`HALLUCINATED_UI_ELEMENT`, and `LOOPING_BEHAVIOR`. Those require evidence from future
visual or planner adapters. Reserving them now stabilizes report consumers without
pretending the MVP can diagnose what it cannot observe.

## Reproducibility

Evaluation uses the task and trajectory only. It does not browse, call a model, or
depend on current page state. Given identical inputs it produces the same scorecard.
This makes historical runs comparable and lets CI evaluate fixtures without browser
timing noise.
