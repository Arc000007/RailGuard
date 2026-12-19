"""HTTP API and scheduled replay. Only the IAM route can write the demo."""

import json
import os
import secrets
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from hashlib import sha256
from uuid import uuid4

from .monitor import State, transition
from .risk import Estimate, Journey, Service, alternatives, evaluate
from .shortfall import predict

START = datetime.fromisoformat("2026-12-20T10:00:00+05:30")
DEMO = "demo"
FIELDS = {
    "source",
    "station",
    "destination",
    "incoming",
    "outgoing",
    "walkMin",
    "personalMin",
    "boardingMin",
}
UPDATE = {"eventId", "expectedVersion", "leg", "expectedAt", "observedAt"}


def client():
    import boto3

    return boto3.client("dynamodb")


def digest(value):
    return sha256(value.encode()).hexdigest()


def key(jid, sk):
    return {"pk": {"S": "J#" + jid}, "sk": {"S": sk}}


def read(db, jid, sk="STATE"):
    item = db.get_item(TableName=os.environ["TABLE"], Key=key(jid, sk), ConsistentRead=True).get(
        "Item"
    )
    return json.loads(item["data"]["S"]) if item else None


def put(jid, sk, data, previous=None, **attrs):
    item = dict(key(jid, sk), data={"S": json.dumps(data)}, **attrs)
    args = {
        "TableName": os.environ["TABLE"],
        "Item": item,
        "ConditionExpression": "attribute_not_exists(pk)",
    }
    if previous is not None:
        args.update(
            ConditionExpression="revision = :v",
            ExpressionAttributeValues={":v": {"N": str(previous)}},
        )
    return {"Put": args}


def require(ok):
    if not ok:
        raise ValueError("invalid request")


def estimate(leg):
    return Estimate(
        datetime.fromisoformat(leg["expectedAt"]), datetime.fromisoformat(leg["observedAt"])
    )


def validate(body):
    require(set(body) == FIELDS and body["source"] == "manual")
    require(body["station"] == "NDLS" and body["destination"] == "JP")
    for leg, code in [("incoming", "DEMO-101"), ("outgoing", "DEMO-202")]:
        fields = {"id", "expectedAt", "observedAt"}
        if leg == "incoming":
            fields.add("origin")
            require(body[leg]["origin"] == "LKO")
        require(set(body[leg]) == fields and body[leg]["id"] == code)
    for field in ("walkMin", "personalMin", "boardingMin"):
        require(type(body[field]) is int and 0 <= body[field] <= 1440)


def calculate(row, now):
    view = row["view"]
    trip = Journey(view["walkMin"], view["personalMin"], view["boardingMin"])
    a, b = estimate(view["incoming"]), estimate(view["outgoing"])
    decision = evaluate(trip, a, b, now)
    initial = "decision" not in view
    prior = decision if initial else replace(decision, status=view["decision"]["status"])
    state = transition(
        State(a, b, prior, alerts=tuple(view["alerts"]), open_risk=row["open"]),
        decision,
        initial=initial,
    )
    row["open"] = state.open_risk
    view["alerts"] = list(state.alerts)
    view["decision"] = {
        "status": decision.status,
        "availableMin": decision.available,
        "requiredMin": decision.required,
        "usableMin": decision.usable,
        "ages": decision.ages,
        "oldestAgeMin": max(decision.ages),
        "freshness": decision.freshness,
        "missProbability": None,
    }
    original = Service("DEMO-202", "NDLS", "JP", b.expected)
    day = b.expected.astimezone(START.tzinfo).replace(hour=0, minute=0)
    trains = [
        replace(original, code=code, departure=day + timedelta(minutes=m))
        for code, m in [("DEMO-302", 665), ("DEMO-303", 690), ("DEMO-404", 750), ("DEMO-505", 1800)]
    ]
    view["alternatives"] = [
        {"id": t.code, "expectedAt": t.departure.isoformat(), "usableMin": m, "verified": False}
        for t, m in alternatives(trains, original, decision, now)
    ]


def save(db, row, previous=None, event=None):
    view = row["view"]
    jid, version = view["id"], view["version"]
    writes = []
    if event:
        writes.append(put(jid, "EVENT#" + event["eventId"], {"event": event, "result": view}))
    if len(view["alerts"]) > row["alertCount"]:
        row["alertCount"] = len(view["alerts"])

        status = view["alerts"][-1]
        delivery = "PENDING" if jid == DEMO else "LOCAL"
        writes.append(
            put(
                jid,
                f"ALERT#{version}#{status}",
                {
                    "eventId": f"{jid}-{version}-{status}",
                    "status": status,
                    "decision": view["decision"],
                },
                delivery={"S": delivery},
            )
        )
    writes.append(put(jid, "STATE", row, previous, revision={"N": str(version)}))
    db.transact_write_items(TransactItems=writes)


def create(db, body, now, demo=False):
    token = secrets.token_urlsafe(32)
    view = dict(body, id=DEMO if demo else uuid4().hex, version=1, alerts=[])
    row = {"view": view, "token": digest(token), "open": False, "alertCount": 0}
    if demo:
        row.update(started=now.isoformat(), step=0)
        now = START
    calculate(row, now)
    save(db, row)
    return 201, dict(view, accessToken=token)


def update(db, row, body, now):
    view = row["view"]
    require(set(body) == UPDATE and body["leg"] in ("incoming", "outgoing"))
    eid = body["eventId"]
    require(isinstance(eid, str) and 0 < len(eid) <= 100 and eid.isascii())
    require(type(body["expectedVersion"]) is int)
    new = estimate(body)
    receipt = read(db, view["id"], "EVENT#" + eid)
    if receipt:
        return (200, receipt["result"]) if receipt["event"] == body else (409, {})
    version = view["version"]
    leg = view[body["leg"]]
    current = estimate(leg)
    if version != body["expectedVersion"] or (new.observed == current.observed and new != current):
        return 409, {}
    if new.observed > current.observed:
        leg.update(expectedAt=body["expectedAt"], observedAt=body["observedAt"])
        calculate(row, now)
        view["version"] += 1
    save(db, row, version, body)
    return 200, view


def replay(db, body, now):
    require(set(body) == {"journeyId", "scenarioId", "step"})
    require(body["journeyId"] == DEMO and body["scenarioId"] == "fog")
    step = body["step"]
    require(type(step) is int and 0 <= step <= 3)
    if step == 0:
        return create(
            db,
            {
                "source": "Simulation",
                "station": "NDLS",
                "destination": "JP",
                "walkMin": 8,
                "personalMin": 5,
                "boardingMin": 3,
                "incoming": {
                    "id": "DEMO-101",
                    "origin": "LKO",
                    "expectedAt": START.isoformat(),
                    "observedAt": START.isoformat(),
                },
                "outgoing": {
                    "id": "DEMO-202",
                    "expectedAt": (START + timedelta(minutes=45)).isoformat(),
                    "observedAt": START.isoformat(),
                },
            },
            now,
            True,
        )
    row = read(db, DEMO)
    receipt = read(db, DEMO, f"EVENT#fog-{step}")
    if receipt:
        return 200, receipt["result"]
    if not row or row["step"] != step - 1:
        return 409, {}
    # Each step advances at least one minute, even after scheduled aging.
    elapsed = now - datetime.fromisoformat(row["started"])
    offset = row.get("offset", 0) + max(1, int(elapsed.total_seconds() // 60))
    row.update(step=step, started=now.isoformat(), offset=offset)
    clock = START + timedelta(minutes=offset)
    event = {
        "eventId": f"fog-{step}",
        "expectedVersion": row["view"]["version"],
        "leg": "outgoing" if step == 3 else "incoming",
        "expectedAt": (START + timedelta(minutes=[0, 15, 35, 70][step])).isoformat(),
        "observedAt": clock.isoformat(),
    }
    return update(db, row, event, clock)


def dispatch(db, event, now):
    route = event["routeKey"]
    raw = event.get("body") or "{}"
    require(len(raw) <= 8192 and not event.get("isBase64Encoded"))
    body = json.loads(raw)
    require(isinstance(body, dict))
    if route == "POST /v1/historical-shortfall":
        return 200, predict(body)
    if route == "POST /v1/demo/scenarios":
        if not event["requestContext"].get("authorizer", {}).get("iam", {}).get("userArn"):
            return 403, {}
        return replay(db, body, now)
    if route == "POST /v1/journeys":
        validate(body)
        return create(db, body, now)
    jid = event["pathParameters"]["id"]
    auth = event.get("headers", {}).get("authorization", "")
    require(0 < len(jid) <= 64 and jid.isalnum())
    row = read(db, jid)
    if (
        not row
        or not auth.startswith("Bearer ")
        or not secrets.compare_digest(digest(auth[7:]), row["token"])
    ):
        return 403, {}
    if route == "GET /v1/journeys/{id}":
        if jid != DEMO:
            refresh(db, row, now)
        return 200, row["view"]
    if jid == DEMO:
        return 403, {}
    require(route == "POST /v1/journeys/{id}/updates")
    return update(db, row, body, now)


def handler(event, context):
    db = client()
    for attempt in range(3):
        try:
            code, data = dispatch(db, event, datetime.now(UTC))
            break
        except (ValueError, TypeError, KeyError, OverflowError, RecursionError):
            code, data = 422, {}
            break
        except db.exceptions.TransactionCanceledException as exc:
            reasons = exc.response.get("CancellationReasons", [])
            if not any(
                r["Code"] in ("ConditionalCheckFailed", "TransactionConflict") for r in reasons
            ):
                code, data = 503, {}
                break
            code, data = 409, {}
        except db.exceptions.ClientError:
            code, data = 503, {}
            break
    if code >= 400:
        data = {"requestId": context.aws_request_id, "status": code}
    return {
        "statusCode": code,
        "headers": {"content-type": "application/json", "cache-control": "no-store"},
        "body": json.dumps(data),
    }


def refresh(db, row, now):
    view = row["view"]
    before = json.dumps(view, sort_keys=True)
    calculate(row, now)
    if before != json.dumps(view, sort_keys=True):
        view["version"] += 1
        save(db, row, view["version"] - 1)


def check(event, context):
    db = client()
    for _ in range(3):
        row = read(db, DEMO)
        if not row:
            return
        elapsed = datetime.now(UTC) - datetime.fromisoformat(row["started"])
        try:
            refresh(db, row, START + timedelta(minutes=row.get("offset", 0)) + elapsed)
        except db.exceptions.TransactionCanceledException:
            continue
        decision = row["view"]["decision"]
        print("Simulation", decision["ages"], decision["status"])
        return
    raise RuntimeError("scheduled write failed")
