"""Use isolated local MongoDB collections and mock SNS."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import boto3
from moto import mock_aws
from pymongo import MongoClient

from backend import api, mongo, notify

CTX = SimpleNamespace(aws_request_id="local")
DEMO = "POST /v1/demo/scenarios"
CREATE = "POST /v1/journeys"
GET = "GET /v1/journeys/{id}"
POST = "POST /v1/journeys/{id}/updates"


@mock_aws
class Stack(unittest.TestCase):
    def setUp(self):
        env = patch.dict(os.environ, AWS_DEFAULT_REGION="ap-south-1")
        env.start()
        self.addCleanup(env.stop)
        conn = MongoClient(
            "mongodb://127.0.0.1:27018/?directConnection=true", timeoutMS=5000
        )
        self.addCleanup(conn.close)
        self.db = conn.railguard_test["test_" + uuid4().hex]
        self.db.create_index([("journey", 1), ("delivery", 1)])
        self.addCleanup(self.db.drop)
        for module in (api, notify):
            stub = patch.object(module, "client", return_value=self.db)
            stub.start()
            self.addCleanup(stub.stop)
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
            DEMO,
            {"journeyId": "demo", "scenarioId": "fog", "step": step},
            code,
            operator,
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
        keys = mongo.key("demo", "ALERT#2#TIGHT")

        def item():
            return self.db.find_one({"_id": keys})

        event = {}
        with (
            patch("boto3.client", return_value=self.sns),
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
            self.assertEqual(item()["delivery"], "SENT")

    def test_stale_transaction_rolls_back(self):
        self.step(0, 201)
        stale = api.read(self.db, "demo")
        self.step(1)
        stale["view"]["version"] = 2
        stale["view"]["alerts"] = ["LIKELY_TO_MISS"]
        with self.assertRaises(mongo.Conflict):
            api.save(self.db, stale, 1, {"eventId": "loser"})
        self.assertIsNone(api.read(self.db, "demo", "EVENT#loser"))
        self.assertIsNone(api.read(self.db, "demo", "ALERT#2#LIKELY_TO_MISS"))
        self.assertEqual(api.read(self.db, "demo")["view"]["alerts"], ["TIGHT"])

    def test_expired_claim_and_exhaustion(self):
        self.step(0, 201)
        self.step(1)
        keys = mongo.key("demo", "ALERT#2#TIGHT")
        event = {}
        self.db.update_one(
            {"_id": keys},
            {"$set": {"delivery": "BUSY", "leaseUntil": 1, "attempts": 2}},
        )
        with (
            patch("boto3.client", return_value=self.sns),
            patch.object(self.sns, "publish", side_effect=RuntimeError) as publish,
        ):
            notify.handler(event, CTX)
            notify.handler(event, CTX)
            publish.assert_called_once()
        self.assertEqual(self.db.find_one({"_id": keys})["delivery"], "FAILED")

    def test_concurrent_identical_updates(self):
        self.step(0, 201)
        with ThreadPoolExecutor(2) as pool:
            replies = list(pool.map(self.step, [1, 1]))
        self.assertEqual(replies[0], replies[1])
        self.assertEqual(self.db.count_documents({"delivery": "PENDING"}), 1)
        self.assertEqual(api.read(self.db, "demo")["view"]["version"], 2)

    def test_duplicate_receipt_rolls_back_replacement(self):
        self.step(0, 201)
        self.step(1)
        current = api.read(self.db, "demo")
        current["view"]["version"] = 3
        with self.assertRaises(mongo.Conflict):
            api.save(self.db, current, 2, {"eventId": "fog-1"})
        self.assertEqual(api.read(self.db, "demo")["view"]["version"], 2)
        self.assertEqual(self.step(1)["version"], 2)

    def test_unavailable_database(self):
        from pymongo.errors import ServerSelectionTimeoutError

        with patch.object(
            api, "client", side_effect=ServerSelectionTimeoutError("unavailable")
        ):
            self.call(GET, code=503)

    def test_local_watch(self):
        from datetime import UTC

        from backend.watch import handle, tick

        t = 1797683700
        now = datetime.fromtimestamp(t - 120, UTC)

        def leg(train, at):
            return {
                "station": "NDLS",
                "start": "2026-12-19",
                "train": train,
                "scheduled": at,
                "expected": at,
                "observed": now.isoformat(),
            }

        req = {
            "action": "save",
            "token": "a" * 64,
            "alerts": True,
            "payload": {
                "legs": [leg("11842", t), leg("12045", t + 3600)],
                "allowances": [50, 5, 3],
            },
        }
        read = {"token": req["token"], "action": "read"}
        original = handle(self.db, req, now)
        self.assertEqual(original["history"][0]["alert"], "TIGHT")
        self.assertEqual(handle(self.db, req, now), original)
        self.assertEqual(handle(self.db, read | {"token": "b" * 64}, now), {})
        tick(self.db, now + timedelta(minutes=30))
        self.assertEqual(
            handle(self.db, read, now + timedelta(minutes=31))["history"][-1]["alert"],
            "UNKNOWN",
        )
        self.assertFalse(handle(self.db, read, now + timedelta(minutes=62)))
        handle(self.db, read | {"action": "cancel"}, now)
        self.assertFalse(handle(self.db, read, now))
