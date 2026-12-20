# RailGuard

RailGuard helps you decide whether to change trains or find a later departure.
Check two train runs, select a shared station, adjust the time you need, and
compare backups. The offline replay demonstrates the same transfer calculation.

## Mobile dashboard

Use Node.js 22 with npm and Python 3.11 or newer. Create the Python environment
with `python3 -m venv .venv` if needed. From the repository root run

    npm --prefix web ci
    npm --prefix web run build
    .venv/bin/python -m backend.dashboard

Open [the local dashboard](http://127.0.0.1:8765). The server listens only on
loopback. Stop it with Ctrl+C. After installation the build, simulation and
historical lookup work offline. Live check needs
internet access. No cloud account or API key is required.

- The dashboard opens on **Live check**. No provider request runs on load.
- [Try a sample journey](http://127.0.0.1:8765/#learn) explores a 20-minute
  connection in Pune. Switch from a light bag to suitcases to compare your
  scheduled margin with the historical chance of running short. This works
  offline and leaves your saved timetable unchanged.
- **Journey replay** opens a simulated six-minute shortfall. Play the
  four-step replay, pause or select a step. Expand **Why this result?** for
  the calculation and simulated alerts. The reset arrow restores defaults.
- **Edit transfer** changes allowances. Editing either train time creates a
  single custom snapshot on the same date in IST. Journey settings and the
  selected step persist in browser local storage.
- **Later trains** inside the replay shows fictional, unverified alternatives in departure
  order. Verify actual operating status and tickets separately.
- **Historical risk** looks up an independent, real timetable pair with a
  5–90 minute slider. Choose a city sample or enter a station code, both
  train numbers and scheduled times. This selection stays in browser session storage.

By default the local server serves the built React/TypeScript client, a stateless
`POST /preview` simulation using the shared journey calculations and the
`POST /v1/historical-shortfall` lookup. It does not contact AWS, send alerts
or store passenger records. Keep this development server private.

With Google Chrome installed, run `npm --prefix web test` after the build.
Playwright starts the server if necessary and checks five viewport widths.
The interface bundles Inter and Manrope via Fontsource (SIL Open Font License)
and Lucide icons (ISC). The train illustration is local SVG artwork.

## Winter travel

Open [Winter lab](http://127.0.0.1:8765/#winter). Select On time, Fog & delay,
then Recovery. The scenario uses a fixed clock, illustrative train movements
and real historical schedule statistics. The incoming delay costs 60 minutes
of a 70-minute gap. With 16 minutes required, the passenger is 6 minutes
short. Delaying the outgoing train by 25 minutes restores 19 spare minutes.
The later train examples illustrate available time only. They do not verify
service, a common destination or ticket validity.

Fog mode is opt-in. The lab can fetch a separate current-hour New Delhi
forecast. Live reports sample up to five reported route points, including
the interchange and intermediate stops where available. These can include
train endpoints beyond the passenger's planned journey. The transfer uses
the expected arrival if usable and other points use scheduled times.
A missing destination defaults to the last available train stop.

- Weather data by [Open-Meteo](https://open-meteo.com/) under
  [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). The free API
  is for [non-commercial use](https://open-meteo.com/en/terms). Recheck
  usage rights and quotas before any public launch.
- The backend sends coordinates in a batch, without train numbers or IDs.
  It uses a four-second request timeout, one retry for network or server
  failures, and a bounded per-process cache in 15-minute windows. Retrieval
  time describes the fetch, not when a weather model ran.
- Hourly forecasts must be within 30 minutes of the requested time. Missing
  coordinates, missing visibility and unavailable forecasts stay unknown.
  Below 1,000 m and below 200 m trigger visibility advisories. Weather codes
  45 and 48 indicate forecast fog. These are contextual heuristics, not railway
  operating thresholds. No weather data changes model probabilities.
- Rebuild the 5,724 approximate station points with
  `python -m analysis.coordinates /path/to/railway_stations.parquet` using the
  same attributed source as the station directory. Ambiguous locations with
  a coordinate spread of 0.05 degrees or more are excluded.

## Local journey watch and SAM demo

Start MongoDB as described below. Run the following in separate terminals
after building the client and SAM packages. Stop any previous server on 8765.

    SAM_CLI_TELEMETRY=0 sam local start-api --region ap-south-1 --port 3000
    .venv-integration/bin/python -m backend.local

The winter setting routes the simulation through the local Lambda container
and falls back to the in-process calculation if SAM is offline. The runtime
label distinguishes them. Use RAILGUARD_SAM=1 to proxy every inference route
without fallback. Keep both servers on loopback. No AWS credentials required.

```mermaid
flowchart LR
    UI[Dashboard] --> Server[Loopback server]
    Server --> SAM[SAM local API]
    SAM --> Lambda[Inference Lambda]
    Lambda --> Model[Paired train history]
    Server --> Weather[Opt-in forecast]
    Server --> Watch[Minute timer]
    Watch --> Mongo[(MongoDB)]
    Mongo --> History[In-app alert history]
```

After a live check, select Watch this transfer. A local worker rechecks saved
observation ages every minute while the computer and server are running.
It never polls Loko. Run another live check and Update watch for new train
times. A 30-minute-old report becomes unknown. Watch history keeps the last
24 changes, showing the latest five. Alerts stay in the app with optional
recording. No text or email is sent. Refresh history to check progress.

One watch per browser profile uses a random local access token. MongoDB stores
the digest, train identifiers, dates, station, times, allowances and status
history. Access expires at departure or after 24 hours, whichever comes first.
MongoDB TTL cleanup is asynchronous. Stop watch removes the record immediately.
Use only on a trusted machine. This local endpoint is separate from cloud
journey handlers. Run `RAILGUARD_TEST_WATCH=1 npm --prefix web test` with
the watch-enabled server for the optional browser persistence checks.

## Plan a connection

1. Open [Live check](http://127.0.0.1:8765/#live). Enter the five-digit numbers
   and the dates each train leaves its origin. Or use **Find train** on either
   leg. Search by city, station name or code. Choose the exact stop and
   boarding date. Use the swap button to reverse direction. The second search
   suggests the transfer stop from the first. RailGuard derives
   the origin date using the day of the boarding stop. All times are in IST.
2. Under **Transfer time**, try Light bag, Suitcases or Extra time. Adjust
   each slider or enter exact minutes. **Remember on this device** saves only
   those three times for new plans. A saved journey keeps its own times.
   **Forget times** removes the default. Changing just the times recalculates
   the report from the last observations without requesting new train data.
   Choose **Check live status**. For multiple shared stops, check the selected
   interchange and change it if needed. The planner accepts scheduled gaps
   greater than zero and up to 24 hours, including overnight connections.
   It excludes ambiguous repeated stops, different stations and non-stops.
3. In the transfer report, choose your destination from downstream stops.
   **Find later trains** searches one departure date at a time. Select the
   second date to check the rest of the 24-hour window. Nearby stations,
   cancelled services, original trains, duplicates and passed departures
   are excluded. The window starts at the outgoing estimate when fresh,
   otherwise at its scheduled time.
4. Timetable matches are unverified. Select **Check train** for each option
   of interest. The app rechecks the stop, run date, timetable and destination.
   Live margins below 15 minutes are excluded. The earliest qualifying option
   among checked services is highlighted. **Use this train** replaces the
   outgoing leg in the plan. **Undo** restores the previous selection.
   This does not book or cancel tickets, verify platform access or check seats.
5. **Save journey** stores one plan in this browser, including train numbers,
   dates, selected stops and allowances. Reloading restores the inputs without
   contacting the provider. Use **Remove** to clear the stored plan.

### Data and limitations

Live coverage depends on [Loko](https://loko.devh.in/docs), a third-party
source. Its free interactive API requires no key or payment details. Each
route search sends two station codes and a date. A journey check sends one
train number and origin date per leg. Checking a backup sends that train's
number and origin date. The browser connects directly to the provider, which
sees the client IP. No PNR is collected. Respect the four requests per second
limit. Do not automate provider lookups or scrape the service.

The local server processes stop summaries via `POST /live/assessment` and
`POST /live/alternatives`. Every 30 seconds the browser asks only the local
server to age existing observations. Provider refreshes require user action.
Reports aged 15–29 minutes are provisional. Missing or stale reports have no
live margin. Failed checks suppress the previous verdict. Always verify
current operations with station staff.

For both original and replacement trains, historical probability is available
for exact supported schedules 10–120 minutes apart, including overnight.
Walking, luggage and boarding allowances add up to your required time.
Outside 5–90 minutes the live margin still works wherever
the provider supplies the required fields. No live results feed back into
training. Historical risk is independent of today's delays.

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

## Station directory

The bundled lookup covers 8,617 codes in the pinned [train archive](analysis/MODEL.md).
7,560 have names. Suggestions work offline. Confirm the code before submitting,
especially for cities with multiple terminals. Missing names still allow code
search. The directory does not establish service availability or model coverage.

Names are adapted from [India Public Railway Stations](https://huggingface.co/datasets/therajasekhar/india-public-railway-stations/tree/f2f7391299d85caf985f9494e2b6b3449a6f51b5)
by therajasekhar, sourced from GatiShakti and Indian Railways via india-geodata
under NDSAP. We deduplicate by code, prefer frequent labels, supplement selected
names and rank by stop counts. No endorsement is implied. Rebuild with DuckDB
2.0.1 using the linked data/railway_stations.parquet and the historical files.

    python -m analysis.stations /path/to/railway_stations.parquet /tmp/rg-ntes

## Local MongoDB and service checks

The journey API uses MongoDB transactions. The dashboard, offline model and
browser saves work independently. For local development use a single-node
replica set. The example has no authentication and is intended only for
fictional data on a trusted computer. Keep the published port on loopback.

    docker run -d --name railguard-mongo -p 127.0.0.1:27018:27017 -v railguard-data:/data/db mongo:8.0 --replSet rs0 --bind_ip_all

Once MongoDB is ready, initialize the set once. Wait until the second command
prints true before creating the index or running tests.

    docker exec railguard-mongo mongosh --quiet --eval 'rs.initiate({_id:"rs0",members:[{_id:0,host:"localhost:27017"}]})'
    docker exec railguard-mongo mongosh --quiet --eval 'db.hello().isWritablePrimary'
    docker exec railguard-mongo mongosh --quiet railguard --eval 'db.journeys.createIndex({journey:1,delivery:1,leaseUntil:1},{sparse:true})'

Use `docker stop railguard-mongo` and `docker start railguard-mongo` on
subsequent runs. The named volume persists across restarts.

    python3.13 -m venv .venv-integration
    .venv-integration/bin/python -m pip install -r requirements.txt 'moto[sns]==5.2.7' pytest
    .venv-integration/bin/python -m pytest -q
    SAM_CLI_TELEMETRY=0 sam validate --lint --region ap-south-1
    SAM_CLI_TELEMETRY=0 sam build
    SAM_CLI_TELEMETRY=0 sam local invoke Journey --event events/local-read.json

Tests use disposable collections in railguard_test on localhost and mock SNS.
The Docker Desktop probe uses host.docker.internal and expects 403 for an
unauthorized read. The normal local client defaults to 127.0.0.1 port 27018.
A private MONGODB_URI can override the default. Never commit credentials.

The SAM template has four Python 3.13 functions. Cloud persistence would
require an authenticated TLS replica set reachable by Lambda and a
MongoSecretArn referencing its URI as a plain secret string. No database
or secret is provisioned by SAM. Before updating any previous stack, retain
and back up the old DynamoDB table and migrate and verify all state, receipts
and alert records. Applying the new template directly could delete that table.
No records are migrated automatically. Leave schedules disabled for development.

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
  single demo once per empty collection. Steps 1–3 advance it in order. Run them
  promptly for the reference margins. Elapsed time ages the observations.
  Only the operator can change this journey.

MongoDB stores state, event receipts and alert transitions in one conditional
transaction per change. The optional minute schedule polls for demo alerts.
A worker claims each delivery for 30 seconds and attempts publication up to
three times. A crash after publication can duplicate an email. Match by event ID.
Both notification polling and five-minute monitoring default to disabled and the topic has no default
subscriber. Keep it that way for local development. Before any live use, review
cost controls, restrict operator IAM access, confirm a test inbox, and set a
retention policy for journey data. The prototype keeps full receipt history.

## Historical transfer probability

Use `POST /v1/historical-shortfall` or run this example offline with Python 3.11+
from the repository root. Supply five-digit strings and scheduled IST
times. No AWS account, train API, database or model download is needed.

    echo '{"station":"NDLS","incoming":"12138","outgoing":"12015","arrivalIST":"04:55","departureIST":"06:10","requiredMin":16}' | python3 -m backend.shortfall

The example returns `shortfallProbability: 0.118093`, about a 12% historical
chance of less than 16 minutes between trains given completed, reported runs.
This schedule lookup does not establish that trains operate on a particular date.
Unsupported schedules, stations or allowances return a null probability and a
reason. Malformed API requests return 422. The estimate is separate from live
alerts and the fictional journey replay.

The model covers 385,646 timetable combinations at 4,903 stations. See the
[model card](analysis/MODEL.md) for data attribution, limitations and
reproduction, and the [evaluation report](analysis/national-validation.json) for results.

Supported responses include the training count in `pairedObservations` and
a `sensitivity` array for each whole minute from 5 through 90. Slider changes
stay in the browser and do not alter live plans.

## Local AWS checks and hosting preparation

    sam validate --lint
    sam build
    sam local invoke Inference --event events/pune.json

The Docker example returns 0.506233 for 24 minutes at Pune. Only the
stateless Inference function packages the model. It also serves the replay
and evaluates supplied train observations without contacting a rail provider.

`amplify.yml` builds the frontend in `web/dist`. Before hosting, configure
same-origin HTTPS proxy rewrites (status 200, preserve POST bodies) to the
SAM HTTP API for `/preview`, `/v1/historical-shortfall`, `/live/assessment`
`/live/alternatives`, `/winter/simulate` and `/winter/forecast`, preserving each path. Static hosting alone cannot
serve these requests. Verify access controls, throttling and billing before
enabling any cloud resource or automatic deployment.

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
