"""Reproduce the held-out results without starting a server."""

import json

from app.model import RiskModel

if __name__ == "__main__":
    print(json.dumps(RiskModel().metrics, indent=2))
