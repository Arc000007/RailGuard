# Historical transfer shortfall across India

Model `in-paired-20261201` estimates the probability that actual departure
minus actual arrival is strictly less than the time a traveler needs. Equality
is sufficient. It conditions on completed, reported services. It cannot estimate
boarding outcomes, cancellations, seat availability or today's delays.

## Data and attribution

Derived from [Indian Railways train delays by pjay-in](https://huggingface.co/datasets/pjay-in/indian-railways-delays/tree/a91fd8b303ddb1540d849fc83e29e2170fc224f5),
licensed under [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).
The [dataset card](https://huggingface.co/datasets/pjay-in/indian-railways-delays)
describes a third-party archive collected from NTES. This release filters,
pairs and aggregates observations into model scores and validation statistics.
It implies no endorsement. Raw records stay outside the repository.

The snapshot covers 68 completion dates from October 10 through December 18,
2026. October 26–27 files are absent. The loader verifies the SHA-256 of the
ordered archive. It uses Indian local time, excludes incomplete runs, reversed
stop times, duplicate train/day observations per leg and unreported times.
Only whole-minute delays between −60 and +720 minutes are retained. These
filters can underrepresent extreme disruptions.

## Pairing and calibration

Pair different trains at one station with scheduled gaps of 10–120 minutes,
including connections across midnight. Match station, train numbers and both
scheduled IST times exactly. Keep at least 15 paired observations per schedule.
The runtime archive contains sorted actual intervals by schedule. This preserves
same-day dependence. It omits dates and passenger information.

- Fit distributions on October 10–November 9, completed by November 13.
- Calibrate on November 14–26, completed by November 30.
- Evaluate on December 1–14, completed by December 18.

Both scheduled stops must fall in the same split. Pool raw shortfall rates in
51 bins indexed by floor(50 × rate), then use weighted isotonic regression
across 5, 10, 16, 20, 30, 45, 60 and 90 minutes. Other whole minutes in
5–90 use the same mapping and their own empirical counts. They have no
separate holdout metrics. Outside this range or without a match, abstain.

## Results and limits

Of 5,806,614 eligible test pair-days, 4,273,986 had support (73.6%),
covering 4,797 stations and 362,752 schedules. At 16 minutes, Brier score
was 0.046632 versus 0.0700534 using only the scheduled gap and 0.0467778
using raw paired rates. Lower is better. All eight thresholds beat the gap
baseline. Raw rates performed slightly better at 60 and 90 minutes.
See [reliability bins and scores](national-validation.json).

Shared trains, days and repeated thresholds create correlated observations.
These aggregate results cannot establish accuracy at every station or season.
Schedules can change. Treat small samples cautiously. The original New Delhi
experiment used overlapping dates, so this is not an independent replication.

## Rebuild

Use Python 3.11+ with DuckDB 2.0.1 in a separate analysis environment.
The fetch step needs network access. Training and scoring run locally.

    python -m analysis.fetch_history /tmp/rg-ntes
    python -m analysis.national /tmp/rg-ntes

The active artifacts are `backend/india.zip` and `analysis/national-validation.json`.
The earlier `analysis.train` script reproduces only the New Delhi baseline.
