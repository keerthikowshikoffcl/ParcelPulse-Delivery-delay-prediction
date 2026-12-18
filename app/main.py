import json
import os
from datetime import UTC, datetime
from urllib.parse import urlparse

import httpx
from fastapi import HTTPException
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, ConfigDict, Field

from .model import RiskModel, Signals
from .web import Database, application, database_path, snapshots


class Dispatch(BaseModel):
    model_config = ConfigDict(extra="forbid")
    reference: str = Field(pattern=r"^[A-Z0-9-]{3,22}$")
    signals: Signals


class Contribution(BaseModel):
    feature: str
    log_odds: float


class Prediction(BaseModel):
    version: str
    probability: float = Field(ge=0, le=1)
    priority: str
    effects: list[Contribution]
    intercept: float


class SavedDispatch(Dispatch, Prediction):
    id: int
    recorded_at: str


class RemoteModel:
    """Adapter for a separate private scoring process."""

    def __init__(self, base):
        self.base = base.rstrip("/")
        parsed = urlparse(base)
        if parsed.scheme != "https" and not (
            parsed.scheme == "http" and parsed.hostname in {"127.0.0.1", "localhost"}
        ):
            raise RuntimeError("Remote scoring requires HTTPS except on loopback.")
        self.password = os.getenv("SCORE_PASSWORD")
        if os.getenv("APP_ENV") == "production" and not self.password:
            raise RuntimeError("Set SCORE_PASSWORD for the production scorer.")

    def call(self, path, body=None):
        try:
            response = httpx.request(
                "GET" if body is None else "POST",
                self.base + "/api/" + path,
                json=body,
                auth=("demo", self.password) if self.password else None,
                timeout=5,
                trust_env=False,
            )
            response.raise_for_status()
            return response.json()
        except (httpx.HTTPError, ValueError) as exc:
            raise HTTPException(503, "Scoring service unavailable.") from exc

    def score(self, signals):
        try:
            return Prediction.model_validate(
                self.call("score", signals.model_dump())
            ).model_dump()
        except ValueError as exc:
            raise HTTPException(503, "Invalid response from scorer.") from exc

    @property
    def metrics(self):
        return self.call("metrics")


url = os.getenv("SCORER_URL")
model = RemoteModel(url) if url else RiskModel()
db = Database(
    database_path("dispatch"),
    """
CREATE TABLE IF NOT EXISTS events(
 id INTEGER PRIMARY KEY, ref TEXT NOT NULL, recorded_at TEXT NOT NULL, payload TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS lookup ON events(ref,id DESC);
""",
)
app = application("ParcelPulse", "1.0.0", db)


def history():
    with db.connect() as c:
        return [
            dict(id=r["id"], recorded_at=r["recorded_at"], **json.loads(r["payload"]))
            for r in c.execute("SELECT * FROM events ORDER BY id DESC LIMIT 30")
        ]


@app.get("/api/history", response_model=list[SavedDispatch])
def recent():
    return history()


@app.get(
    "/api/stream",
    response_class=StreamingResponse,
    responses={200: {"content": {"text/event-stream": {"schema": {"type": "string"}}}}},
)
async def changes():
    return snapshots(history)


@app.get("/api/metrics")
def report():
    return model.metrics


@app.post("/api/preview", response_model=Prediction)
def preview(signals: Signals):
    return model.score(signals)


@app.post("/api/dispatches", response_model=SavedDispatch)
def record(order: Dispatch):
    result = {**order.model_dump(), **model.score(order.signals)}
    stamp = datetime.now(UTC).isoformat(timespec="seconds")
    with db.connect(True) as c:
        cursor = c.execute(
            "INSERT INTO events(ref,recorded_at,payload) VALUES(?,?,?)",
            (order.reference, stamp, json.dumps(result)),
        )
        return dict(id=cursor.lastrowid, recorded_at=stamp, **result)
