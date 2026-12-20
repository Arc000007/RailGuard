"""Journey state, immutable receipts and notification outbox."""

import os
from functools import cache
from uuid import uuid4


class Conflict(Exception):
    """Reload the journey before retrying a concurrent write."""


@cache
def client():
    from pymongo import MongoClient

    uri = os.environ.get("MONGODB_URI")
    if not uri and os.getenv("AWS_SAM_LOCAL") == "true":
        uri = "mongodb://host.docker.internal:27018/?directConnection=true"
    if not uri and os.getenv("AWS_LAMBDA_FUNCTION_NAME"):
        import boto3

        uri = boto3.client("secretsmanager").get_secret_value(
            SecretId=os.environ["MONGO_SECRET"]
        )["SecretString"]
    return MongoClient(
        uri or "mongodb://127.0.0.1:27018/?directConnection=true", timeoutMS=5000
    ).railguard.journeys


def key(jid, sk):
    return f"{jid}:{sk}"


def read(db, jid, sk="STATE"):
    doc = db.find_one({"_id": key(jid, sk)}, {"data": 1})
    return doc["data"] if doc else None


def save(db, row, previous=None, event=None):
    from pymongo.errors import DuplicateKeyError

    view = row["view"]
    jid, version = view["id"], view["version"]
    state = {
        "_id": key(jid, "STATE"),
        "revision": version,
        "data": row,
        # Even a stale observation that only adds a receipt must lock this revision.
        "writeId": uuid4().hex,
    }
    records = []
    if event:
        records.append(
            {
                "_id": key(jid, "EVENT#" + event["eventId"]),
                "data": {"event": event, "result": view},
            }
        )
    if len(view["alerts"]) > row["alertCount"]:
        row["alertCount"] = len(view["alerts"])
        status = view["alerts"][-1]
        records.append(
            {
                "_id": key(jid, f"ALERT#{version}#{status}"),
                "journey": jid,
                "delivery": "PENDING" if jid == "demo" else "LOCAL",
                "data": {
                    "eventId": f"{jid}-{version}-{status}",
                    "status": status,
                    "decision": view["decision"],
                },
            }
        )
    try:
        with db.database.client.start_session() as session, session.start_transaction():
            if previous is None:
                db.insert_one(state, session=session)
            elif not db.replace_one(
                {"_id": state["_id"], "revision": previous}, state, session=session
            ).matched_count:
                raise Conflict
            for record in records:
                db.insert_one(record, session=session)
    except DuplicateKeyError as exc:
        raise Conflict from exc
