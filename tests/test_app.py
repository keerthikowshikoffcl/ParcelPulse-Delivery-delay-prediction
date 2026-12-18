import os
import unittest
from math import exp
from unittest.mock import patch

import httpx
from app.main import RemoteModel, app, model
from app.model import FEATURES, Signals, sample
from app.scorer import app as scorer
from app.web import application
from fastapi.testclient import TestClient


class BoundaryTests(unittest.TestCase):
    def test_health_and_frontend(self):
        with TestClient(app) as c:
            self.assertEqual(c.get("/healthz").json(), {"status": "ok"})
            self.assertEqual(c.get("/").status_code, 200)
            self.assertEqual(c.get("/static/app.js").status_code, 200)
            self.assertEqual(c.post("/api/unknown", content="test").status_code, 415)
            self.assertEqual(
                c.post(
                    "/api/unknown", json={}, headers={"Sec-Fetch-Site": "cross-site"}
                ).status_code,
                403,
            )

    def test_fail_closed(self):
        with (
            patch.dict(os.environ, APP_ENV="production", APP_PASSWORD="short"),
            self.assertRaises(RuntimeError),
        ):
            application("Test", "1")

    def test_production_auth(self):
        pw = "random-for-this-test-only"
        with (
            patch.dict(os.environ, APP_ENV="production", APP_PASSWORD=pw),
            TestClient(application("Test", "1")) as c,
        ):
            self.assertEqual(c.get("/healthz").status_code, 200)
            self.assertEqual(c.get("/docs").status_code, 401)
            self.assertEqual(c.get("/docs", auth=("demo", pw)).status_code, 404)


order = {"distance_km": 28, "traffic": 8, "rain_mm": 12, "stops": 5, "minutes_left": 85}


class InferenceTests(unittest.TestCase):
    def test_holdout(self):
        self.assertTrue(sample().equals(sample()))
        self.assertNotIn("late", FEATURES)
        m = model.metrics
        for kind in ["logistic", "neural_net"]:
            self.assertEqual(
                sum(m[kind][i] for i in ("tp", "tn", "fp", "fn")), m["test_rows"]
            )
            self.assertGreater(m[kind]["roc_auc"], 0.75)

    def test_terms_reconstruct_probability(self):
        score = model.score(Signals(**order))
        logit = score["intercept"] + sum(x["log_odds"] for x in score["effects"])
        self.assertAlmostEqual(score["probability"], 1 / (1 + exp(-logit)), delta=0.001)
        self.assertEqual(score["priority"], "Review")
        self.assertEqual(
            model.score(Signals(**{**order, "minutes_left": 180}))["priority"],
            "Monitor",
        )

    def test_invalid_input(self):
        with TestClient(app) as c:
            for bad in [
                {"traffic": 11},
                {"rain_mm": -2},
                {"stops": True},
                {"late": True},
            ]:
                self.assertEqual(
                    c.post("/api/preview", json={**order, **bad}).status_code, 422
                )

    def test_history(self):
        with TestClient(app) as c:
            count = len(c.get("/api/history").json())
            a = c.post("/api/preview", json=order).json()
            self.assertEqual(len(c.get("/api/history").json()), count)
            b = c.post(
                "/api/dispatches", json={"reference": "HYD-203", "signals": order}
            ).json()
            self.assertEqual(b["probability"], a["probability"])
            self.assertEqual(c.get("/api/history").json()[0], b)

    def test_scorer_api(self):
        with TestClient(scorer) as c:
            self.assertEqual(
                c.post("/api/score", json=order).json(), model.score(Signals(**order))
            )

    def test_remote_failure(self):
        remote = RemoteModel("http://127.0.0.1:8112")
        with (
            patch("app.main.model", remote),
            patch("app.main.httpx.request", side_effect=httpx.ConnectError("offline")),
            TestClient(app) as c,
        ):
            before = c.get("/api/history").json()
            r = c.post("/api/dispatches", json={"reference": "BAD-4", "signals": order})
            self.assertEqual(r.status_code, 503)
            self.assertEqual(before, c.get("/api/history").json())
