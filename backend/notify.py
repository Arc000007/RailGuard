"""Poll the demo outbox with a renewable-on-expiry delivery claim."""

import json
import os
from time import time

from pymongo import ReturnDocument

from .mongo import client


def handler(event, context):
    import boto3

    db = client()
    now = int(time())
    owner = context.aws_request_id
    claim = db.find_one_and_update(
        {
            "journey": "demo",
            "$or": [
                {"delivery": "PENDING"},
                {"delivery": "BUSY", "leaseUntil": {"$lte": now}},
            ],
        },
        {
            "$set": {"delivery": "BUSY", "holder": owner, "leaseUntil": now + 30},
            "$inc": {"attempts": 1},
        },
        return_document=ReturnDocument.AFTER,
    )
    if not claim:
        return

    def finish(status):
        db.update_one(
            {"_id": claim["_id"], "holder": owner},
            {"$set": {"delivery": status}, "$unset": {"holder": "", "leaseUntil": ""}},
        )

    alert = claim["data"]
    if claim["attempts"] <= 3:
        try:
            boto3.client("sns").publish(
                TopicArn=os.environ["TOPIC"],
                Subject="Simulation | RailGuard " + alert["status"],
                Message="Simulation | " + json.dumps(alert),
            )
        except Exception:
            if claim["attempts"] < 3:
                finish("PENDING")
                raise
        else:
            finish("SENT")
            return
    finish("FAILED")
    print(alert["eventId"], "FAILED")
