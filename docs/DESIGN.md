# ParcelPulse design and API

## Request flow

```mermaid
flowchart TD
    D["Dispatch form"] --> A["FastAPI validation"]
    A --> M{"Scoring mode"}
    M -->|Integrated| L["RiskModel"]
    M -->|Remote| R["Private scoring API"]
    L --> V{"Save observation?"}
    R --> V
    V -->|No| P["Preview"]
    V -->|Yes| DB["SQLite events"]
    DB --> S["SSE dispatch log"]
```

## Training experiment

`app/model.py` uses NumPy seed 41 to create 6,000 independent simulated dispatches. The simulator creates a base travel time from distance, traffic, rainfall and stops. A logistic function of base time minus available time gives a sampling probability. A random draw supplies a binary late label. The first 4,800 rows train the pipelines. The remaining 1,200 form a fixed holdout with 399 late examples.

Only the five dispatch inputs are features. Labels, simulated travel time and references stay out of the feature matrix. Standardization fits only on training data. The classifiers are logistic regression and a neural network with two hidden layers of 24 and 12 units and early stopping. The network uses an internal validation split. The held-out data comes from the same simulator, which favors a linear logit model.

| Held-out measurement | Logistic regression | Neural network |
|---|---:|---:|
| ROC AUC | 0.9490 | 0.9464 |
| Average precision | 0.9045 | 0.8983 |
| Brier score | 0.0861 | 0.0878 |
| Correct review flags | 282 | 288 |
| False review flags | 43 | 43 |
| Missed late deliveries | 117 | 111 |
| Correct monitor decisions | 758 | 758 |

The live route uses logistic regression so the UI can show signed contributions. It has a slightly lower Brier score on this run. The neural network catches six additional late examples at the same threshold. The 0.65 cutoff is a demonstration choice. A real dispatcher would validate the cost of missing a delay versus raising an unnecessary alert. These scores describe this synthetic holdout only. Models retrain at startup and floating-point and library differences can change results slightly.

### Interpreting the preview

The model computes a weighted sum of standardized inputs plus an intercept. A sigmoid converts that sum to a probability. Each contribution is a coefficient multiplied by a standardized feature. Contributions are log-odds relative to the training mean. They are neither percentage points nor causal estimates. The bars show sizes relative to the largest absolute contribution on that route.

## Low-level design

- `Signals` validates numeric input and rejects unexpected fields. `Dispatch` adds a 3–22 character uppercase reference containing letters, numbers or hyphens.
- `RiskModel` and `RemoteModel` expose the same `score` and `metrics` interface. The adapter chooses an in-process call or an authenticated HTTP request at startup.
- Every saved submission appends a new `events(id, ref, recorded_at, payload)` row, including the inputs and model version. Repeated references describe observations over time. A rejected scoring call writes nothing. Network failure returns 503. The log lists the last 30 observations in reverse insertion order.
- Preview requests use a short debounce. A generation number prevents an earlier response from overwriting a later edit.
- With d features a linear prediction and its contributions take O(d) time. Ordering the contributions costs O(d log d). Storage grows with the number of submissions. Each connected stream reads the latest 30 rows once per second. Retention and event fan-out need a different design at high volume.

## API contract

| Method and route | Behavior |
|---|---|
| POST /api/preview | Return a prediction without saving |
| POST /api/dispatches | Score a reference and signals, then append it |
| GET /api/history | Latest 30 observations |
| GET /api/stream | SSE snapshots for connected screens |
| GET /api/metrics | Model version, holdout results and threshold |
| POST /api/score | Separate scorer only. Same input as preview |

```python
import httpx

signals = {
    "distance_km": 28,
    "traffic": 8,
    "rain_mm": 12,
    "stops": 5,
    "minutes_left": 85,
}
with httpx.Client(base_url="http://127.0.0.1:8102/api/") as c:
    print(
        c.post("dispatches", json={"reference": "HYD-2048", "signals": signals}).json()
    )
    signals["minutes_left"] = 180
    print(c.post("preview", json=signals).json())
```

The accepted ranges are 1–60 km, traffic 1–10, rain 0–40 mm, 0–8 stops and 10–240 minutes. For deployment with real route data, first obtain permission, split by dispatch time, evaluate by geography and season, recalibrate probabilities and version the resulting model artifact.
