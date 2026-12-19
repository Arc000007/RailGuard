"""Estimate miss rates by signed margin and evaluate a later time window."""

import csv
import json
import sys
from bisect import bisect_right
from datetime import datetime
from statistics import mean

from backend.risk import WATCH_MIN, utc


def evaluate(rows, cutoff):
    """One prediction per journey. Only outcomes known before cutoff train the model."""
    cutoff = utc(datetime.fromisoformat(cutoff))
    seen = set()
    train = [[] for _ in range(4)]
    test = [[] for _ in train]
    for row in rows:
        jid = row["journeyId"]
        predicted = utc(datetime.fromisoformat(row["predictedAt"]))
        resolved = utc(datetime.fromisoformat(row["resolvedAt"]))
        if not jid or jid in seen or resolved <= predicted or row["missed"] not in ("0", "1"):
            raise ValueError("Expected unique journeys, later outcomes and binary labels")
        seen.add(jid)
        bucket = bisect_right((0, WATCH_MIN, 30), int(row["usableMin"]))
        if resolved < cutoff:
            train[bucket].append(int(row["missed"]))
        elif predicted >= cutoff:
            test[bucket].append(int(row["missed"]))

    labels = [y for group in train for y in group]
    if set(labels) != {0, 1} or not any(test):
        raise ValueError("Need both outcomes before cutoff and a later holdout")
    baseline = mean(labels)
    report, scores, reference = [], [], []
    for name, past, future in zip(("negative", "0-14", "15-29", "30+"), train, test):
        probability = (sum(past) + 1) / (len(past) + 2) if past else baseline
        report.append(
            {
                "margin": name,
                "training": len(past),
                "holdout": len(future),
                "predicted": probability,
                "observed": mean(future) if future else None,
            }
        )
        scores.extend((probability - y) ** 2 for y in future)
        reference.extend((baseline - y) ** 2 for y in future)
    return {"bins": report, "brier": mean(scores), "baselineBrier": mean(reference)}


if __name__ == "__main__":
    with open(sys.argv[1], newline="", encoding="utf-8") as source:
        print(json.dumps(evaluate(csv.DictReader(source), sys.argv[2]), indent=2))
