# RailGuard

**Will I have enough time to change trains?** RailGuard helps passengers in India compare the time between two trains with the time they need for walking, luggage and boarding. It flags winter visibility concerns and helps them check later departures.

A train arrives in New Delhi an hour late. A 70-minute connection shrinks to 10 minutes. If you need 16 minutes to change platforms, **you’re six minutes short**. If the outgoing train also runs 25 minutes late, you have **19 minutes to spare**. Try both outcomes in the winter simulator.

[Quick start](#quick-start) · [Architecture](#architecture) · [Model card](analysis/MODEL.md) · [Setup and API guide](docs/guide.md)

## Quick start

Use Python 3.11 or newer, Node.js 22 and npm. From the repository root on macOS or Linux, run the following commands.

```sh
python3 -m venv .venv
npm --prefix web ci
npm --prefix web run build
.venv/bin/python -m backend.dashboard
```

Open [RailGuard](http://127.0.0.1:8765/). The basic dashboard needs no AWS account, database or API key. After setup, the simulations and historical model work offline. Stop the server with Ctrl+C.

| Try | What to do |
| --- | --- |
| [Winter lab](http://127.0.0.1:8765/#winter) | Select **On time**, **Fog & delay**, then **Recovery**. Move only the visibility slider and watch which parts of the assessment change. |
| [Guided Pune transfer](http://127.0.0.1:8765/#learn) | Switch from **Light bag** to **Suitcases**. A 20-minute gap gives you four minutes to spare or leaves you four minutes short. |
| [Journey replay](http://127.0.0.1:8765/#journey) | Play a fictional journey through a warning, a likely missed transfer and recovery. |
| [Live check](http://127.0.0.1:8765/#live) | Find each train by station and boarding date, set your transfer time and request a live check. Choose a downstream stop to compare later departures. |

## Reading a transfer report

| Signal | What it answers | How to use it |
| --- | --- | --- |
| Live margin | How much time would I have left? | Subtract your transfer time from the estimated gap. Reports aged 15–29 minutes are provisional. Missing or 30-minute-old observations give no margin. |
| Historical shortfall | How often might this pair leave too little time? | Compare supported schedules for a personal allowance of 5–90 minutes. Actual passenger boarding outcomes are unknown. |
| Visibility forecast | Where might visibility be poor? | Check the forecast time and station. Low visibility prompts a warning. It never changes the train estimates or calibrated probability. |

Later departures start as **unverified timetable matches**. Check each train to compare its live margin. RailGuard highlights the earliest qualifying departure and, when available, the one with the most transfer time. Confirm service, ticket validity, seats and platforms with the railway before changing plans. RailGuard does not book tickets.

## Architecture

![RailGuard local architecture showing the browser, train and weather providers, Python calculations, AWS SAM local Lambda and optional MongoDB journey watch](docs/architecture.svg)

The dashboard serves three workflows from the same codebase.

- **Local calculations.** The [Python server](backend/dashboard.py) serves the React dashboard and calls the [inference handler](backend/inference.py) directly. Only explicit user actions request train data from Loko or forecasts from Open-Meteo.
- **AWS SAM.** With the [extended setup](docs/guide.md#local-journey-watch-and-sam-demo), Winter lab sends its simulation to a Lambda function running locally in Docker. Check the runtime label beneath the sliders. If SAM is offline, the default winter configuration falls back to local Python.
- **Journey watch.** The optional [watch worker](backend/watch.py) checks saved report ages every minute while the local server runs. MongoDB stores changes until departure or 24 hours, whichever comes first. Refresh train data manually. Alerts stay in the app.

The [SAM template](template.yaml) also defines a separate journey API, scheduled checks and an SNS notification worker. Schedules are disabled by default. SNS delivery is mocked in tests. The dashboard watch does not send email. No cloud deployment is required for local use.

## How the probability was evaluated

The [model](backend/shortfall.py) compares actual arrival and departure times for pairs of completed services. A gap equal to the required transfer time counts as sufficient. Each supported timetable pair has at least 15 paired observations.

| Measure | Result |
| --- | ---: |
| Searchable station codes | 8,617 |
| Approximate station locations for weather | 5,724 |
| Stations with supported historical estimates | 4,903 |
| Supported timetable combinations | 385,646 |
| Eligible test pair-days with model coverage | 4,273,986 of 5,806,614 (73.6%) |

On the December 1–14, 2026 holdout, the 16-minute model scored **0.0466** on the Brier score, compared with **0.0701** for a model using the scheduled gap alone. Lower scores indicate smaller probability errors. Raw paired rates slightly outperformed calibration at 60 and 90 minutes. The short evaluation period and shared trains limit conclusions about individual routes and seasons.

See the [model card](analysis/MODEL.md) and [validation results](analysis/national-validation.json) for data sources, time splits, reliability and reproduction steps.

## Verification

```sh
source .venv/bin/activate
python -m unittest discover -v
python -m backend.demo
npm --prefix web test
```

The Python checks run offline. The replay should produce **WATCH +29 → TIGHT +14 → LIKELY_TO_MISS −6 → WATCH +19** and one recovery alert. Browser tests require Chrome and the built dashboard. They use simulated external responses across five viewport widths.

For persistence and Lambda checks, follow the [MongoDB and SAM instructions](docs/guide.md#local-mongodb-and-service-checks). Keep the development server and database on loopback.

## Privacy and sources

No passenger name or PNR is required. Saved plans and time preferences stay in browser storage. Opting into a watch stores a limited journey snapshot in local MongoDB. Review [data flows and limitations](docs/guide.md#data-and-limitations) before using live services.

- [Indian Railways delays by pjay-in](https://huggingface.co/datasets/pjay-in/indian-railways-delays) · CC BY 4.0. Filtered and paired to train the historical model.
- [India Public Railway Stations](https://huggingface.co/datasets/therajasekhar/india-public-railway-stations) · NDSAP. Used for names and approximate coordinates.
- [Loko](https://loko.devh.in/docs) provides user-requested train information. [Open-Meteo](https://open-meteo.com/) provides weather forecasts under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Its [free API terms](https://open-meteo.com/en/terms) limit usage to non-commercial purposes.
