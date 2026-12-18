"""Synthetic dispatch simulator and interpretable classifier. No network or pickle."""

import numpy as np
import pandas as pd
from pydantic import BaseModel, ConfigDict, Field
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import (
    average_precision_score,
    brier_score_loss,
    confusion_matrix,
    roc_auc_score,
)
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from threadpoolctl import threadpool_limits


class Signals(BaseModel):
    model_config = ConfigDict(extra="forbid", strict=True, allow_inf_nan=False)
    distance_km: float = Field(ge=1, le=60)
    traffic: int = Field(ge=1, le=10)
    rain_mm: float = Field(ge=0, le=40)
    stops: int = Field(ge=0, le=8)
    minutes_left: int = Field(ge=10, le=240)


FEATURES = list(Signals.model_fields)
LABELS = ["Distance", "Traffic", "Rainfall", "Stops", "Time left"]
VERSION = "dispatch-sim-v1"
THRESHOLD = 0.65


def sample(seed=41, n=6000):
    rng = np.random.default_rng(seed)
    frame = pd.DataFrame(
        {
            "distance_km": rng.uniform(1, 60, n).round(1),
            "traffic": rng.integers(1, 11, n),
            "rain_mm": np.clip(rng.exponential(5, n), 0, 40).round(1),
            "stops": rng.integers(0, 9, n),
            "minutes_left": rng.integers(25, 241, n),
        }
    )
    # Late is a sampled outcome, never provided to fit as a feature.
    eta = (
        8
        + 1.5 * frame.distance_km
        + 3 * frame.traffic
        + 0.9 * frame.rain_mm
        + 6 * frame.stops
    )
    odds = (eta - frame.minutes_left) / 21
    frame["late"] = (rng.uniform(size=n) < 1 / (1 + np.exp(-odds))).astype(int)
    return frame


def evaluate(actual, probs):
    tn, fp, fn, tp = confusion_matrix(actual, probs >= THRESHOLD, labels=[0, 1]).ravel()
    return {
        "roc_auc": round(float(roc_auc_score(actual, probs)), 4),
        "average_precision": round(float(average_precision_score(actual, probs)), 4),
        "brier": round(float(brier_score_loss(actual, probs)), 4),
        "tn": int(tn),
        "fp": int(fp),
        "fn": int(fn),
        "tp": int(tp),
    }


class RiskModel:
    def __init__(self):
        data = sample()
        train, test = data.iloc[:4800], data.iloc[4800:]
        baseline = make_pipeline(StandardScaler(), LogisticRegression(max_iter=400))
        challenger = make_pipeline(
            StandardScaler(),
            MLPClassifier(
                hidden_layer_sizes=(24, 12),
                early_stopping=True,
                random_state=41,
                max_iter=180,
            ),
        )
        self.baseline = baseline
        self.metrics = {
            "version": VERSION,
            "training_rows": len(train),
            "test_rows": len(test),
            "positive_test_cases": int(test.late.sum()),
            "threshold": THRESHOLD,
        }
        with threadpool_limits(limits=1):
            for name, pipeline in [("logistic", baseline), ("neural_net", challenger)]:
                pipeline.fit(train[FEATURES], train.late)
                self.metrics[name] = evaluate(
                    test.late, pipeline.predict_proba(test[FEATURES])[:, 1]
                )

    def score(self, signals):
        row = pd.DataFrame([signals.model_dump()], columns=FEATURES)
        probability = float(self.baseline.predict_proba(row)[0, 1])
        terms = self.baseline[0].transform(row)[0] * self.baseline[1].coef_[0]
        effects = [
            {"feature": label, "log_odds": round(float(val), 3)}
            for label, val in zip(LABELS, terms)
        ]
        effects.sort(key=lambda e: abs(e["log_odds"]), reverse=True)
        return {
            "version": VERSION,
            "probability": round(probability, 6),
            "priority": "Review" if probability >= THRESHOLD else "Monitor",
            "effects": effects,
            "intercept": round(float(self.baseline[1].intercept_[0]), 3),
        }
