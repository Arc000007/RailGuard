"""Local, opt-in MongoDB watch. Never polls the train provider."""

import hashlib
import re
from datetime import UTC, datetime, timedelta
from threading import Thread
from time import sleep
from uuid import uuid4

from .live import allowances, pair
from .monitor import State, transition
from .risk import Status, evaluate


def advance(doc, now):
    payload = doc["payload"]
    _, _, estimates = pair(payload)
    decision = evaluate(allowances(payload), *estimates, now)
    old = doc.get("status")
    state = State(*estimates, decision, open_risk=doc.get("warning", False))
    if old:
        from dataclasses import replace

        state = replace(state, decision=replace(decision, status=Status(old)))
    state = transition(state, decision, initial=old is None)
    change = (old, doc.get("freshness"), doc.get("margin")) != (
        decision.status,
        decision.freshness,
        decision.usable,
    )
    if change or state.alerts:
        doc["history"] = (
            doc["history"]
            + [
                {
                    "at": int(now.timestamp()),
                    "status": decision.status,
                    "margin": decision.usable,
                    "alert": state.alerts[-1]
                    if state.alerts and doc["alerts"]
                    else None,
                }
            ]
        )[-24:]
    doc.update(
        status=decision.status,
        margin=decision.usable,
        freshness=decision.freshness,
        warning=state.open_risk,
        checked=int(now.timestamp()),
        version=uuid4().hex,
    )
    return doc


def handle(db, request, now):
    token = request["token"]
    if not re.fullmatch("[a-f0-9]{64}", token):
        raise ValueError
    key = hashlib.sha256(token.encode()).hexdigest()
    action = request["action"]
    if action == "cancel":
        db.delete_one({"_id": key})
        return {}
    doc = db.find_one({"_id": key, "expires": {"$gt": now}})
    if action == "save":
        payload = request["payload"]
        legs, times, estimates = pair(payload)
        end = estimates[1].expected if estimates[1] else times[1]
        if end <= now or legs[1].get("departed") or type(request["alerts"]) is not bool:
            raise ValueError
        allowed = ("train", "start", "station", "scheduled", "expected", "observed")
        slim = {
            "legs": [{k: l[k] for k in allowed} for l in legs],
            "allowances": payload["allowances"],
        }
        title = legs[0]["train"] + " → " + legs[1]["train"] + " · " + legs[0]["station"]
        if doc and (
            doc["title"] != title
            or [l["start"] for l in doc["payload"]["legs"]]
            != [l["start"] for l in legs]
        ):
            return {"conflict": True}
        if doc:
            for previous, new in zip(doc["payload"]["legs"], slim["legs"], strict=True):
                if previous["observed"] and (
                    not new["observed"]
                    or datetime.fromisoformat(new["observed"])
                    < datetime.fromisoformat(previous["observed"])
                ):
                    raise ValueError
        query = (
            {"_id": key, "version": doc["version"]}
            if doc
            else {"_id": key, "expires": {"$lte": now}}
        )
        record = doc or {"_id": key, "history": [], "title": title}
        record.update(
            payload=slim,
            alerts=request["alerts"],
            expires=min(end, now + timedelta(hours=24)),
        )
        doc = advance(record, now)
        if (
            not db.replace_one(
                query, doc, upsert=not bool(query.get("version"))
            ).matched_count
            and "version" in query
        ):
            return {"conflict": True}
    elif action != "read":
        raise ValueError
    if not doc:
        return {}
    return {
        **{
            k: doc[k]
            for k in ("title", "checked", "alerts", "history", "status", "freshness")
        },
        "until": int(doc["expires"].timestamp()),
    }


def tick(db, now):
    for doc in db.find({"expires": {"$gt": now}}):
        query = {"_id": doc["_id"], "version": doc["version"]}
        db.replace_one(query, advance(doc, now))


def start():
    from pymongo import MongoClient
    from pymongo.errors import PyMongoError

    db = MongoClient(
        "mongodb://127.0.0.1:27018/?directConnection=true", timeoutMS=2500
    ).railguard.watches

    def run():
        indexed = False
        while True:
            try:
                if not indexed:
                    db.create_index("expires", expireAfterSeconds=0)
                    indexed = True
                tick(db, datetime.now(UTC))
            except PyMongoError:
                pass
            sleep(60)

    Thread(target=run, daemon=True).start()
    return db
