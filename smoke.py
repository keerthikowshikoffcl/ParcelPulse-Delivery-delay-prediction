"""Probe a temporary production process on loopback with disposable data and credentials."""

import json
import os
import secrets
import socket
import subprocess
import sys
import tempfile
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parent


def check(value, reason):
    if not value:
        raise RuntimeError(reason)


def exercise(client):
    signals = {
        "distance_km": 28,
        "traffic": 8,
        "rain_mm": 12,
        "stops": 5,
        "minutes_left": 85,
    }
    result = client.post(
        "/api/dispatches", json={"reference": "HYD-2048", "signals": signals}
    ).json()
    check(result["priority"] == "Review", "High-risk example failed")
    with client.stream("GET", "/api/stream") as response:
        line = next(response.iter_lines())
        check(
            json.loads(line.removeprefix("data: "))[0] == result,
            "Saved dispatch missing",
        )
    print(f"PASS  stored and streamed risk {result['probability']:.1%} for HYD-2048")
    signals["minutes_left"] = 180
    low = client.post("/api/preview", json=signals).json()
    check(low["priority"] == "Monitor", "Low-risk example failed")
    print(f"PASS  risk with 180 minutes left {low['probability']:.1%}")


def run():
    with tempfile.TemporaryDirectory() as scratch:
        with socket.socket() as s:
            s.bind(("127.0.0.1", 0))
            port = s.getsockname()[1]
        pw = secrets.token_urlsafe(32)
        env = dict(
            os.environ,
            APP_ENV="local",
            BIND_HOST="127.0.0.1",
            PORT=str(port),
            APP_PASSWORD=pw,
            DATA_DIR=scratch,
        )
        for name in ["SCORER_URL", "CHAT_ENDPOINT"]:
            env.pop(name, None)
        worker = subprocess.Popen(
            [sys.executable, "serve.py", "--production"], cwd=ROOT, env=env
        )
        try:
            with httpx.Client(
                base_url=f"http://127.0.0.1:{port}", trust_env=False, timeout=10
            ) as client:
                for _ in range(240):
                    if worker.poll() is not None:
                        raise RuntimeError("Server exited early")
                    try:
                        if client.get("/healthz").status_code == 200:
                            break
                    except httpx.ConnectError:
                        pass
                    time.sleep(0.25)
                else:
                    raise RuntimeError("Server did not start within 60 seconds")
                check(
                    client.get("/").status_code == 401,
                    "Unauthenticated request was accepted",
                )
                client.auth = ("demo", pw)
                check(
                    client.get("/").status_code == 200, "Authenticated request failed"
                )
                check(client.get("/docs").status_code == 404, "Docs should be disabled")
                print("PASS  health, authentication and production route settings")
                exercise(client)
        finally:
            worker.terminate()
            try:
                worker.wait(timeout=20)
            except subprocess.TimeoutExpired:
                worker.kill()
                worker.wait()


if __name__ == "__main__":
    run()
