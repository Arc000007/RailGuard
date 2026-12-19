"""Consume one pending stream record per invocation. Delivery is at least once."""

import json
import os
from time import time


def handler(event, context):
    import boto3

    record = event["Records"][0]["dynamodb"]
    keys = record["Keys"]
    if keys["pk"]["S"] != "J#demo" or not keys["sk"]["S"].startswith("ALERT#"):
        return
    alert = json.loads(record["NewImage"]["data"]["S"])
    db = boto3.client("dynamodb")
    item = {"TableName": os.environ["TABLE"], "Key": keys}
    now = int(time())
    owner = {"S": context.aws_request_id}
    try:
        claim = db.update_item(
            **item,
            ReturnValues="ALL_NEW",
            UpdateExpression="SET delivery=:busy, leaseUntil=:end, holder=:id ADD attempts :one",
            ConditionExpression="delivery=:pending OR (delivery=:busy AND leaseUntil <= :now)",
            ExpressionAttributeValues={
                ":pending": {"S": "PENDING"},
                ":busy": {"S": "BUSY"},
                ":now": {"N": str(now)},
                ":end": {"N": str(now + 30)},
                ":id": owner,
                ":one": {"N": "1"},
            },
        )
    except db.exceptions.ConditionalCheckFailedException:
        state = db.get_item(**item, ConsistentRead=True)["Item"]["delivery"]["S"]
        if state in ("SENT", "FAILED"):
            return
        raise

    def finish(status):
        db.update_item(
            **item,
            UpdateExpression="SET delivery=:s REMOVE holder, leaseUntil",
            ConditionExpression="holder=:id",
            ExpressionAttributeValues={":id": owner, ":s": {"S": status}},
        )

    attempts = int(claim["Attributes"]["attempts"]["N"])
    if attempts <= 3:
        try:
            boto3.client("sns").publish(
                TopicArn=os.environ["TOPIC"],
                Subject="Simulation | RailGuard " + alert["status"],
                Message="Simulation | " + json.dumps(alert),
            )
        except Exception:
            if attempts < 3:
                finish("PENDING")
                raise
        else:
            finish("SENT")
            return
    finish("FAILED")
    print(alert["eventId"], "FAILED")
