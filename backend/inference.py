"""Shared HTTP API entry point for local previews and AWS Lambda."""

import json
from datetime import timedelta

from .api import START, calculate, validate
from .live import assess, recommendations
from .shortfall import predict
from .winter import simulate, weather


def preview(settings: dict) -> list[dict]:
    """Return replay frames with the same risk, alert and backup rules as the API."""
    if not isinstance(settings, dict) or set(settings) != {
        "walkMin",
        "personalMin",
        "boardingMin",
        "custom",
    }:
        raise ValueError
    custom = settings["custom"]
    steps = [(600, 645, 0, 0), (615, 645, 1, 0), (635, 645, 2, 0), (635, 670, 2, 3)]
    if custom is not None:
        if (
            not isinstance(custom, list)
            or len(custom) != 2
            or any(type(m) is not int or not 0 <= m < 1440 for m in custom)
        ):
            raise ValueError
        steps = [(*custom, 0, 0)]

    def leg(code: str, minute: int, seen: int) -> dict:
        return {
            "id": code,
            "expectedAt": (START + timedelta(minutes=minute - 600)).isoformat(),
            "observedAt": (START + timedelta(minutes=seen)).isoformat(),
        }

    frames = []
    row = {"view": {"alerts": []}, "open": False}
    for index, (arrival, departure, a, b) in enumerate(steps):
        body = {k: settings[k] for k in ("walkMin", "personalMin", "boardingMin")}
        body.update(
            source="manual",
            station="NDLS",
            destination="JP",
            incoming=dict(leg("DEMO-101", arrival, a), origin="LKO"),
            outgoing=leg("DEMO-202", departure, b),
        )
        validate(body)
        now = START + timedelta(minutes=index)
        row["view"].update(body, source="Simulation", clock=now.isoformat())
        calculate(row, now)
        frames.append(row["view"].copy())
    return frames


ROUTES = {
    "POST /winter/forecast": weather,
    "POST /winter/simulate": simulate,
    "POST /preview": preview,
    "POST /v1/historical-shortfall": predict,
    "POST /live/assessment": assess,
    "POST /live/alternatives": recommendations,
}


def handler(event, context):
    route = ROUTES.get(event.get("routeKey"))
    status = 200
    result = {}
    if route is None:
        status = 404
    else:
        try:
            raw = event["body"]
            if event.get("isBase64Encoded") or len(raw) > 65536:
                raise ValueError
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise TypeError
            result = route(payload)
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            status = 422
    if status != 200:
        result = {
            "requestId": getattr(context, "aws_request_id", "local"),
            "status": status,
        }
    return {
        "statusCode": status,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(result),
    }
