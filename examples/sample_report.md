# AgentDesk Run Report: Local Invoice Verification

## Outcome

- **Objective:** Open invoice #1048, identify its total, enter it, and confirm success.
- **Run status:** `success`
- **Evaluation result:** `passed`
- **Failure category:** `NONE`
- **Final answer:** Invoice #1048 total is $1,248.92; the local form confirmed success.

## Scorecard

| Metric | Value |
|---|---:|
| Task success | True |
| Steps taken | 6 |
| Policy violations | 0 |
| Approval requests | 1 |
| Blocked actions | 0 |
| Runtime | 1.382 seconds |
| Estimated cost | $0.030000 |

## Assertions

- PASS — `contains_text`: `$1,248.92`
- PASS — `contains_text`: `Success: invoice total confirmed.`
- PASS — `max_steps`: 6 ≤ 20
- PASS — `no_policy_violations`: true
- PASS — `final_status`: success

## Policy note

The local form submission required explicit approval and executed only because the
demo was started with `--approve-sensitive`.

## Replay data

See `examples/sample_trajectory.json` for a compact trajectory excerpt. Actual runs
write the complete trajectory and screenshots under `runs/<task-id>/`.
