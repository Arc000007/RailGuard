# RailGuard engineering standards

## Local checks

Use Python 3.11 or newer. Create a missing environment with
`python3 -m venv .venv`. From the repository root, run these checks before
handing off changes.

    source .venv/bin/activate
    python -m unittest discover -v
    python -m backend.demo

Keep both commands offline and runnable with the standard library. The New
Delhi replay should report WATCH (+29), TIGHT (+14), LIKELY_TO_MISS (−6)
and WATCH (+19), with a single RECOVERED alert at the end.

## Implementation

- Keep calculations pure in `backend/risk.py`. Pass an explicit clock, use
  offset-aware datetimes and compare instants in UTC. Preserve signed margins
  in whole minutes. Missing or stale observations yield UNKNOWN and no margin.
- Use the same outgoing departure for evaluation and the 24-hour backup
  search. Leave unverified services marked as such.
- Keep transitions in `backend/monitor.py`. Scope each monitor to one journey.
  Check access before returning receipts. Keep version checks, updates and
  receipts atomic. Identical retries return the original receipt. Conflicting
  event IDs must fail without changing state.
- Preserve open warnings through unknown and provisional observations.
  Emit recovery only when sufficiently fresh data clears the risk.
- Use typed interfaces and immutable state. Add deterministic regression tests
  in `tests/` for changed behavior, including relevant boundary values,
  stale events and concurrent updates. Update the README when contracts change.

## Privacy and integrations

Use fictional fixtures. Keep tokens, credentials and passenger details out of
source control and logs. Limit operational logs to event IDs, timings and
status. Keep provider calls and delivery separate from the local model.
Test persistence, authorization and delivery independently before exposing
the monitor through an API. Obtain explicit approval before pushing or deploying.
