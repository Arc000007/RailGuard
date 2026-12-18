# RailGuard

Can a passenger arriving at 10:35 make a 10:45 departure with a 16-minute transfer?
The connection is six minutes short. Run the fictional New Delhi replay to see
how a second delay changes the answer.

## Local development

Use Python 3.11 or newer. No dependencies, cloud account or credentials required.
From the repository root run:

    python3 -m backend.demo
    python3 -m unittest discover -v

The replay should show WATCH (+29), TIGHT (+14), LIKELY_TO_MISS (−6)
and WATCH (+19). A fresh recovery closes the previous warning.

## Code map

- backend/risk.py calculates signed margins, freshness and later services.
  Use offset-aware times. Supply the same outgoing departure to the decision
  and backup search. The search window ends 24 hours after that departure.
  Timetable entries default to unverified. A missing margin means the schedule
  has no feasibility ranking.
- backend/monitor.py holds one journey in memory. Create a separate monitor per
  journey. Send an Update with a unique event ID and the last read version.
  On 409 reload current state before resubmitting. A duplicate request returns
  its original receipt. Call check with an explicit clock to age observations.
- tests/test_connections.py maps T01–T12 to named tests. Standard unittest
  discovery works without pytest. Pytest can also collect these tests.

## Scope

Risk cutoffs are prototype assumptions. No train data is fetched and no email
is sent. A local lock only protects threads in this process. T08–T09 exercise
local receipts and version checks. T11 models a provider failure flag and T12
tests local access decisions. The web client, operator access, HTTP validation,
durable storage, scheduled checks and SNS delivery need separate integration
tests before deployment. Never expose the monitor directly as a web service.
