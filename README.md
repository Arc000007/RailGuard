![RailGuard — Will I make my next train? New Delhi simulation, from six minutes short to nineteen minutes spare](docs/transfer.svg)

# RailGuard

**Plan a train change in India around the time you actually need.** RailGuard combines train reports, historical delays and a personal transfer allowance to show how close a connection is and which later trains are worth checking.

[Run locally](#quick-start) · [Try a journey](#try-a-journey) · [Architecture](#architecture) · [AWS SAM](#run-the-lambda-locally) · [Model results](#model-results) · [Field guide](docs/guide.md)

> **Try it offline.** The dashboard includes a guided Pune transfer, a New Delhi winter simulator and a journey replay. All three work after setup without credentials, a database or a cloud deployment.

## Try a journey

In **Winter lab**, select **Fog & delay**. Your incoming train is an hour late. A 70-minute connection shrinks to 10 minutes. Walking, luggage and boarding take 16 minutes, leaving you **6 minutes short**.

Now select **Recovery**. The outgoing train is also delayed by 25 minutes. The gap grows to 35 minutes, leaving **19 minutes to spare**. RailGuard still labels this connection `WATCH` because the margin is under 30 minutes.

| Explore after starting the dashboard | What to try | What to look for |
| --- | --- | --- |
| [Guided Pune transfer](http://127.0.0.1:8765/#learn) | Switch from **Light bag** to **Suitcases**. | The same 20-minute connection changes from +4 to −4 minutes. |
| [Winter lab](http://127.0.0.1:8765/#winter) | Move only the visibility slider. | The weather warning can change while the transfer margin and historical odds stay fixed. |
| [Journey replay](http://127.0.0.1:8765/#journey) | Play the fictional reports in order. | Follow a warning through a likely miss and a confirmed recovery. |
| [Live check](http://127.0.0.1:8765/#live) | Search by station name or code, select both trains and dates, then choose a downstream stop. | Compare later departures and check each candidate against current reports. Internet required. |

## Quick start

Use **Python 3.11+**, **Node.js 22** and **npm** on macOS or Linux. The first build downloads the frontend dependencies.

```sh
git clone https://github.com/Arc000007/RailGuard.git
cd RailGuard
python3 -m venv .venv
npm --prefix web ci
npm --prefix web run build
.venv/bin/python -m backend.dashboard
```

Open **[http://127.0.0.1:8765](http://127.0.0.1:8765/)**. Keep that terminal running. Press Ctrl+C to stop the server.

<details>
<summary><strong>Already cloned the project or having trouble starting it?</strong></summary>

- From an existing checkout, skip the clone and change into the repository root. Reuse your virtual environment if it already exists.
- **Connection refused** — check that the terminal shows the dashboard listening on port 8765. Restart the last command if the server exited.
- **Missing assets or outdated interface** — rebuild with `npm --prefix web run build` and reload the page.
- **No historical estimate** — try the guided Pune example. A schedule needs an exact match and enough observations for an estimate.
- **No current margin** — request fresh reports for both trains. Missing or stale data suppresses the result.

</details>

## How to read a decision

**Margin = estimated departure − estimated arrival − personal transfer time.** The allowance includes walking, personal needs and boarding. The [risk engine](backend/risk.py) compares offset-aware timestamps in UTC, including journeys across midnight.

| Margin | Status | Meaning |
| ---: | --- | --- |
| Below 0 min | `LIKELY_TO_MISS` | The estimated gap is shorter than the allowance. Check backups. |
| 0–14 min | `TIGHT` | The allowance fits with little room for further delay. |
| 15–29 min | `WATCH` | There is time to spare. Recheck both trains. |
| 30+ min | `COMFORTABLE` | At least half an hour remains after the allowance. |
| Unavailable | `UNKNOWN` | A report is missing or at least 30 minutes old. |

The older report determines freshness. Reports aged 15–29 minutes are provisional. A provisional or unknown update cannot clear an open warning. The [monitor](backend/monitor.py) waits for fresh evidence before issuing a recovery alert.

**Check before switching trains.** Later departures start as unverified timetable matches. RailGuard highlights the earliest qualifying option and, when available, the one with the most transfer time. Confirm the route, running status, platform, seat availability and ticket validity with the railway. RailGuard does not book tickets.

## Architecture

![React dashboard and Python server with direct and SAM inference paths, optional MongoDB watch, Loko and Open-Meteo](docs/architecture.svg)

| Component | Responsibility | Implementation |
| --- | --- | --- |
| React 19 + TypeScript | Station search, transfer controls, risk explanations and replay | [Web client](web/) |
| Python dashboard | Serve the built client and route requests on loopback | [Server](backend/dashboard.py) |
| Shared inference handler | Evaluate supplied observations, historical shortfall, weather and scenarios | [Handler](backend/inference.py) · [SAM template](template.yaml) |
| External data | Request train information from Loko and forecasts from Open-Meteo on demand | [Train checks](backend/live.py) · [Weather](backend/winter.py) |
| Optional MongoDB watch | Check report age every minute and retain status changes | [Watch worker](backend/watch.py) · [Persistence](backend/mongo.py) |

The default server calls the Python handler directly. The SAM path runs the same handler in a local Lambda container. Both paths use the bundled historical model.

**Journey monitoring** checks the age of saved reports while the local server is running. Run a new live check and update the watch to refresh train times. In-app history retains up to 24 changes. Access expires at departure or after 24 hours, whichever comes first. MongoDB removes expired records asynchronously.

For persistence, follow the [MongoDB replica set setup](docs/guide.md#local-mongodb-and-service-checks) and [watch instructions](docs/guide.md#local-journey-watch-and-sam-demo). The separate [journey API](docs/guide.md#journey-api) uses transactions for versioned updates and retry receipts.

## Run the Lambda locally

With Docker running, install AWS SAM CLI and Make. From the repository root, build the inference function and invoke it with the [Pune event](events/pune.json).

```sh
export SAM_CLI_TELEMETRY=0
sam build Inference
sam local invoke Inference --event events/pune.json --region ap-south-1
sam local start-api --region ap-south-1 --port 3000
```

The Pune example returns a shortfall probability of **0.506233** for a 24-minute allowance. Keep the API running. In a second terminal, stop any previous dashboard on port 8765 and start the dashboard in strict SAM mode.

```sh
RAILGUARD_SAM=1 .venv/bin/python -m backend.dashboard
```

Open Winter lab and select **Recovery**. Look for **AWS SAM · Local Lambda** in the dashboard and a successful `POST /winter/simulate` in the SAM terminal. You can also reproduce the calculation directly.

```sh
curl -fsS http://127.0.0.1:3000/winter/simulate \
  -H 'Content-Type: application/json' \
  -d '{"incoming":60,"outgoing":25,"minutes":16,"visibility":400}'
```

The request uses minutes for both delays and the transfer allowance, and metres for visibility. Expect `current.margin` of **19** and `current.status` of **WATCH**.

<details>
<summary><strong>API routes, fallback behaviour and hosting boundaries</strong></summary>

| POST route | Purpose |
| --- | --- |
| `/preview` | Generate the journey replay |
| `/v1/historical-shortfall` | Estimate shortfall for a timetable pair |
| `/live/assessment` | Assess supplied train reports |
| `/live/alternatives` | Evaluate candidate departures |
| `/winter/simulate` | Recalculate the New Delhi example |
| `/winter/forecast` | Request station visibility forecasts |

- `RAILGUARD_SAM=1` sends all inference routes through SAM. An unreachable SAM server returns HTTP 503.
- `RAILGUARD_SAM=winter` sends only the simulation through SAM and falls back to Python on connection failure.
- The [template](template.yaml) also defines a separate journey API, scheduled checks and an SNS worker. Schedules default to disabled. Tests mock SNS delivery. The local watch sends no email.
- This setup runs locally. Static hosting alone cannot serve the API. Review [hosting prerequisites](docs/guide.md#local-aws-checks-and-hosting-preparation) before exposing any endpoint.

</details>

## Model results

**What does 51% mean in Pune?** For this train pair, the [model](backend/shortfall.py) estimates a roughly 51% chance that the actual gap will be shorter than 24 minutes. The data records train movements. It cannot tell whether a passenger boarded.

The model pairs completed services at the same station, preserving delays shared by both trains. It requires matching train numbers and scheduled IST times, a scheduled gap of 10–120 minutes and at least 15 paired observations. Weighted isotonic regression calibrates the observed rates. Unsupported schedules and allowances outside 5–90 minutes receive no estimate.

| Coverage | Count |
| --- | ---: |
| Searchable station codes | 8,617 |
| Approximate station locations for forecasts | 5,724 |
| Stations with historical estimates | 4,903 |
| Supported timetable combinations | 385,646 |
| Eligible test pair-days with estimates | 4,273,986 of 5,806,614 (73.6%) |

### Held-out evaluation

The model used separate fitting, calibration and evaluation periods. For a 16-minute transfer on **1–14 December 2026**, lower Brier scores indicate smaller probability errors.

| Method | Brier score |
| --- | ---: |
| Scheduled gap alone | 0.0700534 |
| Raw paired observations | 0.0467778 |
| **Calibrated paired observations** | **0.0466320** |

The calibrated model reduced Brier score by **33.4% relative to the schedule-only baseline**. Most of the improvement came from pairing actual train movements. Raw rates scored slightly better at 60 and 90 minutes. The two-week test window and shared trains limit seasonal and route-specific conclusions.

[Model card and reproduction steps](analysis/MODEL.md) · [Validation results](analysis/national-validation.json) · [Boarding outcome evaluation](docs/guide.md#passenger-boarding-outcome-evaluation)

## Verification

After the frontend build, run these checks from the repository root. The Python suite and replay run offline. Playwright requires Chrome and uses simulated provider responses at five viewport widths from 320 to 1,366 pixels.

```sh
source .venv/bin/activate
python -m unittest discover -v
python -m backend.demo
npm --prefix web test
```

The CLI replay uses a separate sequence of fictional reports. Expect **WATCH +29 → TIGHT +14 → LIKELY_TO_MISS −6 → WATCH +19** and exactly one `RECOVERED` alert.

For integration tests, see [MongoDB and service checks](docs/guide.md#local-mongodb-and-service-checks). Keep local servers on loopback and use fictional data.

## Privacy and sources

No passenger name or PNR is required. Saved plans and time preferences stay in browser storage. Opting into a watch stores a limited journey snapshot in local MongoDB. Review [data flows and limitations](docs/guide.md#data-and-limitations) before using live services.

- [Indian Railways delays by pjay-in](https://huggingface.co/datasets/pjay-in/indian-railways-delays) · CC BY 4.0. Filtered and paired to train the historical model.
- [India Public Railway Stations](https://huggingface.co/datasets/therajasekhar/india-public-railway-stations) · NDSAP. Used for names and approximate coordinates.
- [Loko](https://loko.devh.in/docs) provides user-requested train information. [Open-Meteo](https://open-meteo.com/) provides weather forecasts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its [free API terms](https://open-meteo.com/en/terms) limit usage to non-commercial purposes.
