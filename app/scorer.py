"""Optional independent, stateless inference process."""

from .model import RiskModel, Signals
from .web import application

app = application("ParcelPulse scoring", "1.0.0")
model = RiskModel()


@app.post("/api/score")
def score(data: Signals):
    return model.score(data)


@app.get("/api/metrics")
def metrics():
    return model.metrics
