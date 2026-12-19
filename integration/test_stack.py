"""Run separately with Moto installed. No account or network required."""

import json
import os
import unittest
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch

import boto3
from moto import mock_aws

from backend import api, notify

CTX = SimpleNamespace(aws_request_id="local")
DEMO = "POST /v1/demo/scenarios"
CREATE = "POST /v1/journeys"
GET = "GET /v1/journeys/{id}"
POST = "POST /v1/journeys/{id}/updates"


@mock_aws
class Stack(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, TABLE="Journeys", AWS_DEFAULT_REGION="ap-south-1")
        env.start()
        self.addCleanup(env.stop)
        self.db = api.client()
        self.db.create_table(
            TableName="Journeys",
            BillingMode="PAY_PER_REQUEST",
            KeySchema=[
                {"AttributeName": "pk", "KeyType": "HASH"},
                {"AttributeName": "sk", "KeyType": "RANGE"},
            ],
            AttributeDefinitions=[{"AttributeName": k, "AttributeType": "S"} for k in ("pk", "sk")],
        )
        self.sns = boto3.client("sns")
        os.environ["TOPIC"] = self.sns.create_topic(Name="alerts")["TopicArn"]
        clock = patch.object(api, "datetime", wraps=datetime)
        self.clock = clock.start()
        self.addCleanup(clock.stop)
        self.clock.now.return_value = api.START
        self.token = ""
        self.jid = "demo"

    def call(self, route, body=None, code=200, operator=False):
        auth = {"iam": {"userArn": "local"}} if operator else {}
        response = api.handler(
            {
                "routeKey": route,
                "body": json.dumps(body or {}),
                "headers": {"authorization": "Bearer " + self.token},
                "pathParameters": {"id": self.jid},
                "requestContext": {"authorizer": auth},
            },
            CTX,
        )
        self.assertEqual(response["statusCode"], code, response)
        data = json.loads(response["body"])
        if code >= 400:
            self.assertEqual(data["requestId"], "local")
        return data

    def step(self, step, code=200, operator=True):
        return self.call(
            DEMO, {"journeyId": "demo", "scenarioId": "fog", "step": step}, code, operator
        )

    def test_manual(self):
        fixture = self.step(0, 201)
        body = {k: fixture[k] for k in api.FIELDS}
        body["source"] = "manual"
        self.call(CREATE, dict(body, personalMin=True), 422)
        self.call(CREATE, dict(body, station="XYZ"), 422)
        created = self.call(CREATE, body, 201)
        self.jid = created["id"]
        self.call(GET, code=403)
        self.token = created["accessToken"]
        self.assertNotIn(self.token, str(api.read(self.db, self.jid)))
        self.assertEqual(self.call(GET)["version"], 1)
        self.clock.now.return_value += timedelta(minutes=1)
        update = {
            "expectedVersion": 1,
            "eventId": "fog",
            "leg": "incoming",
            "expectedAt": (api.START + timedelta(minutes=35)).isoformat(),
            "observedAt": self.clock.now().isoformat(),
        }
        result = self.call(POST, update)
        self.assertEqual(result["decision"]["usableMin"], -6)
        self.call(POST, dict(update, leg="outgoing"), 409)
        self.call(POST, dict(update, eventId="new"), 409)
        self.clock.now.return_value += timedelta(minutes=31)
        self.assertEqual(self.call(GET)["decision"]["status"], "UNKNOWN")
        self.assertEqual(self.call(POST, update), result)
        self.assertEqual(self.call(GET)["alerts"], ["LIKELY_TO_MISS", "UNKNOWN"])

    def test_replay_and_check(self):
        self.step(0, 403, False)
        self.token = self.step(0, 201)["accessToken"]
        self.call(POST, {}, 403)
        self.step(2, 409)
        for step, margin in enumerate([14, -6, 19], 1):
            view = self.step(step)
            self.assertEqual(view["decision"]["usableMin"], margin)
            self.assertEqual(self.step(step), view)
        self.assertEqual(view["alerts"], ["TIGHT", "LIKELY_TO_MISS", "RECOVERED"])
        api.check({}, CTX)
        self.assertEqual(self.call(GET)["version"], 4)
        self.clock.now.return_value += timedelta(minutes=31)
        api.check({}, CTX)
        self.assertEqual(self.call(GET)["alerts"][-1], "UNKNOWN")

    def test_delivery(self):
        self.step(0, 201)
        self.step(1)
        keys = api.key("demo", "ALERT#2#TIGHT")

        def item():
            return self.db.get_item(TableName="Journeys", Key=keys)["Item"]

        event = {"Records": [{"dynamodb": {"Keys": keys, "NewImage": item()}}]}
        with (
            patch("boto3.client", side_effect={"sns": self.sns, "dynamodb": self.db}.get),
            patch.object(self.sns, "publish", wraps=self.sns.publish) as publish,
        ):
            publish.side_effect = RuntimeError
            with self.assertRaises(RuntimeError):
                notify.handler(event, CTX)
            publish.side_effect = None
            notify.handler(event, CTX)
            notify.handler(event, CTX)
            self.assertEqual(publish.call_count, 2)
            self.assertIn("demo-2-TIGHT", publish.call_args.kwargs["Message"])
            self.assertEqual(item()["delivery"]["S"], "SENT")

    def test_stale_transaction_rolls_back(self):
        self.step(0, 201)
        stale = api.read(self.db, "demo")
        self.step(1)
        stale["view"]["version"] = 2
        stale["view"]["alerts"] = ["LIKELY_TO_MISS"]
        with self.assertRaises(self.db.exceptions.TransactionCanceledException):
            api.save(self.db, stale, 1, {"eventId": "loser"})
        self.assertIsNone(api.read(self.db, "demo", "EVENT#loser"))
        self.assertIsNone(api.read(self.db, "demo", "ALERT#2#LIKELY_TO_MISS"))
        self.assertEqual(api.read(self.db, "demo")["view"]["alerts"], ["TIGHT"])

    def test_expired_claim_and_exhaustion(self):
        self.step(0, 201)
        self.step(1)
        keys = api.key("demo", "ALERT#2#TIGHT")
        args = {"TableName": "Journeys", "Key": keys}
        item = self.db.get_item(**args)["Item"]
        event = {"Records": [{"dynamodb": {"Keys": keys, "NewImage": item}}]}
        self.db.update_item(
            **args,
            UpdateExpression="SET delivery=:busy, leaseUntil=:end, attempts=:count",
            ExpressionAttributeValues={
                ":busy": {"S": "BUSY"},
                ":end": {"N": "1"},
                ":count": {"N": "2"},
            },
        )
        with (
            patch("boto3.client", side_effect={"sns": self.sns, "dynamodb": self.db}.get),
            patch.object(self.sns, "publish", side_effect=RuntimeError) as publish,
        ):
            notify.handler(event, CTX)
            notify.handler(event, CTX)
            publish.assert_called_once()
        self.assertEqual(self.db.get_item(**args)["Item"]["delivery"]["S"], "FAILED")
