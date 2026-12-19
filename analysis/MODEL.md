# NDLS historical transfer shortfall

Model `ndls-16-20261201` estimates how often the actual interval between two
trains at New Delhi falls below 16 minutes, conditional on both trains completing
their runs and reporting usable times. Exactly 16 minutes counts as sufficient.
The unit is a candidate train pair on one scheduled day. Multiple pairs can
share a train. Passenger itineraries, walking times, cancellations, actual
boarding, current delays and seat availability are outside this estimate.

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

## Method

Use distinct train numbers, same scheduled date and a scheduled gap of 10–120
minutes. Each exact train and clock time must have at least 15 training
observations. A pair must occur together at least once during training.

1. Cross the training arrival and departure delay samples. Count the fraction
   where arrival delay minus departure delay exceeds scheduled gap minus 16.
   This approximates independent leg delays. The cross product is a calculation,
   not a count of independent journeys.
2. On later same-day pairs, group raw scores in ten equal-width bins. Fit a
   monotone mapping to observed shortfall rates using weighted isotonic
   regression. Empty bins use the next supported block or the last block.
3. Freeze the lookup table before evaluating the December holdout. Serve only
   exact matches. A null result denotes insufficient support. It never means
   zero risk.

## Out-of-time evaluation

All dates below are inclusive in 2026. The completion cutoffs limit information
from long runs crossing split boundaries. The archive does not establish
when each record first became available or whether it was later corrected.

| Stage | Scheduled date | Completed through | Supported pairs |
|---|---|---|---:|
| Fit | Oct 10 – Nov 9 | Nov 13 | 44,163 |
| Calibrate | Nov 14 – Nov 26 | Nov 30 | 19,738 |
| Test | Dec 1 – Dec 14 | Dec 18 | 18,416 |

The model covered 18,416 of 26,143 eligible test pairs (70.4%). The observed
shortfall rate on covered pairs was 21.47%. All four scores use the same rows.
Brier score is mean squared probability error. Lower is better.

| Predictor | Brier score |
|---|---:|
| Training prevalence | 0.17151 |
| Training rate by exact scheduled gap | 0.14244 |
| Raw train delay distributions | 0.10680 |
| Calibrated model | 0.10366 |

The calibrated score improved 27.2% over gap alone. The 95% percentile interval
for the paired score difference was −0.0445 to −0.0324 across 2,000 resamples
of entire days with seed 42. With only 14 days, shared trains and potentially
correlated weather across days, this is a short-window diagnostic. Weekly
scores were 0.1013 and 0.1059. Ten-bin expected calibration error was 1.58
percentage points. In the 20–30% bin the model averaged 24.0% versus 19.2%
observed. See [full reliability counts](validation.json).

Use only as a historical planning aid. Timetable changes, seasonal variation
and missing reports can shift risk. Validate on fresh weeks before extending
coverage. Keep future evaluation dates separate from any tuning data.
Passenger-level calibration requires independently verified boarding outcomes.

## Reproduction

From the repository root with Python 3.13 and curl, run the following. Only
installation and the public data download require a network connection.
Training rewrites the checked-in scores and report after regression checks.

    python3.13 -m venv .venv-integration
    .venv-integration/bin/python -m pip install duckdb==2.0.1
    .venv-integration/bin/python -m analysis.fetch_history /tmp/rg-ntes
    .venv-integration/bin/python -m analysis.train /tmp/rg-ntes
    git diff --exit-code -- analysis/validation.json backend/shortfall.json
    python3 -m unittest discover -v
