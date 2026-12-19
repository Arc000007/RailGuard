# RailGuard

Can a passenger arriving at 10:35 make a 10:45 departure with a 16-minute transfer?
The connection is six minutes short. Run the fictional New Delhi replay to see
how a second delay changes the answer.

## Mobile dashboard

Use Node.js 22 with npm and Python 3.11 or newer. Create the Python environment
with `python3 -m venv .venv` if needed. From the repository root run

    npm --prefix web ci
    npm --prefix web run build
    .venv/bin/python -m backend.dashboard

Open [the local dashboard](http://127.0.0.1:8765). The server listens only on
loopback. Stop it with Ctrl+C. After installing dependencies, building and
running the simulation and historical lookup work offline. Live check needs
internet access. No cloud account or API key is required.

- The starting snapshot is the simulated six-minute shortfall. Play the
  four-step replay, pause or select a step. Expand **Why this result?** for
  the calculation and simulated alerts. The reset arrow restores defaults.
- **Edit transfer** changes allowances. Editing either train time creates a
  single custom snapshot on the same date in IST. Journey settings and the
  selected step persist in browser local storage.
- **Later trains** shows fictional, unverified alternatives in departure
  order. Verify actual operating status and tickets separately.
- **Historical risk** looks up an independent, real timetable pair with a
  fixed 16-minute requirement. Change both train numbers and times to
  explore other pairs. This selection stays in browser session storage.

The local server serves the built React/TypeScript client, a stateless
`POST /preview` simulation using the shared journey calculations and the
`POST /v1/historical-shortfall` lookup. It does not contact AWS, send alerts
or store passenger records. Keep this development server private.

With Google Chrome installed, run `npm --prefix web test` after the build.
Playwright starts the server if necessary and checks five viewport widths.
The interface bundles Inter and Manrope via Fontsource (SIL Open Font License)
and Lucide icons (ISC). The train illustration is local SVG artwork.

## Live check at New Delhi

Open [Live check](http://127.0.0.1:8765/#live). Enter two five-digit train
numbers and the date each train leaves its origin in India. Choose a pair
scheduled to connect at NDLS on the same local day. The prefilled pair is
an example, with no guarantee of service on any specific date.

**Check live status** makes two direct browser requests to
[Loko](https://loko.devh.in/docs), a third-party Indian Railways data service.
It sends train numbers, origin dates and the provider selection. Like any
external website, Loko sees the client IP. No booking details, API keys or
payment credentials are used. Loko documents free interactive client access
and a four-request-per-second limit. Do not automate lookups, scrape, or
run server-side polling. Availability and response formats can change.

The client checks the run date, direction and unique stopping point. It sends
two stop summaries to the loopback-only `POST /live/assessment` handler.
The server uses provider observation times and the shared transfer engine.
A local check every 30 seconds ages those same observations without querying
Loko. Refresh manually for new data. A failed refresh marks the old report
as previous and hides its verdict. The dashboard never substitutes simulated
estimates for missing live data.

- The margin uses two provider estimates and a fixed 16-minute allowance.
  Missing estimates, reports aged 30 minutes or more and departures in
  the past have no current margin. Confirm times with station staff.
- The calibrated probability uses the **original scheduled times** of the
  selected trains. It estimates historical shortfalls on completed runs.
  It is independent of current delays. Unsupported pairs have no probability.
- Live alternatives, passenger boarding predictions, real alerts and background
  provider monitoring are outside this local check. Later trains remain fictional.

The browser suite intercepts Loko requests with test responses. Python tests
use an injected clock. No API calls are needed for automated regression tests.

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
  discovery works without pytest. The integration suite below uses a separate environment.

## Local service checks

The SAM template defines an HTTP API, three Python 3.13 functions, a DynamoDB
table with a stream, an EventBridge schedule and an SNS topic. Use these
commands from the repository root. Lambda supplies boto3 at runtime.

    python3.13 -m venv .venv-integration
    .venv-integration/bin/python -m pip install 'moto[dynamodb,sns]==5.2.7' pytest
    .venv-integration/bin/python -m pytest -q
    SAM_CLI_TELEMETRY=0 sam validate --lint --region ap-south-1
    SAM_CLI_TELEMETRY=0 sam build

Moto intercepts AWS calls in the integration tests. Tests invoke the handlers
directly with synthetic API Gateway and stream events. This checks transactions,
receipts, scheduled aging and SNS publish behavior locally. Live IAM enforcement,
trigger wiring, delivery to a confirmed inbox and browser behavior remain untested.
No deployment is required.

## Journey API

Send JSON to `POST /v1/journeys`. The fictional timetable supports the following
service IDs and route. Replace the timestamps for a current manual journey.
Observations must be in the past or present. Allowances are whole minutes from
0 to 1440 each.

```json
{
  "source": "manual", "station": "NDLS", "destination": "JP",
  "incoming": {"id": "DEMO-101", "origin": "LKO",
    "expectedAt": "2026-12-20T10:35:00+05:30", "observedAt": "2026-12-20T09:58:00+05:30"},
  "outgoing": {"id": "DEMO-202",
    "expectedAt": "2026-12-20T10:45:00+05:30", "observedAt": "2026-12-20T09:56:00+05:30"},
  "walkMin": 8, "personalMin": 5, "boardingMin": 3
}
```

Creation returns 201 with the journey ID, version, decision and one-time
`accessToken`. Store it in session storage. Send `Authorization: Bearer <token>`
on subsequent requests. Only a token digest is persisted.

- `GET /v1/journeys/{id}` returns both legs, ages, margin, alerts and unverified
  alternatives. Manual reads refresh the decision and can advance the version.
- `POST /v1/journeys/{id}/updates` accepts `eventId`, `expectedVersion`, `leg`
  (incoming or outgoing), `expectedAt` and `observedAt`. Retry with the same
  body to recover the original receipt. On 409 reload before submitting a new
  event. Missing access returns 403 and invalid input returns 422.
- IAM-signed `POST /v1/demo/scenarios` accepts
  `{"journeyId":"demo","scenarioId":"fog","step":0}`. Step 0 initializes the
  single demo once per empty table. Steps 1–3 advance it in order. Run them
  promptly for the reference margins. Elapsed time ages the observations.
  Only the operator can change this journey.

DynamoDB stores state, event receipts and alert transitions in one conditional
transaction per change. Only demo alerts enter the notification stream filter.
A worker claims each delivery for 30 seconds and attempts publication up to
three times. A crash after publication can duplicate an email. Match by event ID.
The five-minute schedule defaults to disabled and the topic has no default
subscriber. Keep it that way for local development. Before any live use, review
cost controls, restrict operator IAM access, confirm a test inbox, and set a
retention policy for journey data. The prototype keeps full receipt history.

## Historical transfer probability

Use `POST /v1/historical-shortfall` or run this example offline with Python 3.11+
from the repository root. Supply five-digit strings and scheduled same-day IST
times. No AWS account, train API, database or model download is needed.

    echo '{"station":"NDLS","incoming":"12138","outgoing":"12015","arrivalIST":"04:55","departureIST":"06:10","requiredMin":16}' | python3 -m backend.shortfall

The example returns `shortfallProbability: 0.138857`, about a 14% historical
chance of less than 16 minutes between trains given completed, reported runs.
This schedule lookup does not establish that trains operate on a particular date.
Unsupported schedules, stations or allowances return a null probability and a
reason. Malformed API requests return 422. The estimate is separate from live
alerts and the fictional journey replay.

The model covers 2,081 timetable combinations at New Delhi. See the
[model card](analysis/MODEL.md) for data attribution, limitations and
reproduction, and the [evaluation report](analysis/validation.json) for results.

## Passenger boarding outcome evaluation

The API returns `missProbability: null` until real outcome data supports an
estimate. The rules and simulated alerts are unsuitable as ground truth.
Use a private CSV outside the repository with one pre-outcome snapshot per
pseudonymous journey. Include only known margins and independently verified
boarding outcomes. Use offset-aware timestamps and 1 for a missed connection
or 0 for a successful transfer.

    journeyId,predictedAt,resolvedAt,usableMin,missed

    python -m analysis.calibrate /path/to/private.csv 2026-12-01T00:00:00Z

The evaluator fits smoothed miss rates in the four existing margin bands using
outcomes resolved before the cutoff. Empty bands use the overall training rate.
Predictions made from the cutoff onward form the holdout. Journeys spanning
the cutoff are excluded. Inspect sample counts and predicted versus observed
rates by band. Lower Brier scores are better. Compare against the constant
training rate and validate on representative independent data before exposing
probabilities. Synthetic tests check arithmetic only.
