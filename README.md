# ParcelPulse · Delivery delay prediction

**v1.0 · Complete portfolio release**

Python · Pandas · NumPy · scikit-learn · FastAPI · microservices · SQL

A dispatcher can enter a shipment, compare delivery windows and see which route details raise or lower estimated delay risk. A second screen follows saved submissions in real time.

![ParcelPulse running with fictional data](examples/dashboard.png)

## Verified local output

On fictional shipment HYD-2048 the model returned 81.0% risk with 85 minutes left. Increasing only the time left to 180 minutes reduced the estimate to 5.1%. These are simulated examples.

[Actual API output](examples/result.json) · [Same shipment with more time left](examples/comparison.png) · [Mobile layout](examples/mobile.png) · [Model comparison](examples/metrics.json)

## Start on Windows

Install 64-bit Python 3.12 with the Python launcher. Extract the project into a writable folder. Double-click **start.bat**. The first launch installs dependencies from the internet. Once the terminal shows that the server has started, open **[http://127.0.0.1:8102](http://127.0.0.1:8102)**. Leave that window open and press Ctrl+C when finished.

For a manual setup, open PowerShell in this folder and run the following commands. No activation script is required.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe serve.py
```

On macOS or Linux, use a Python 3.12 virtual environment.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
python serve.py
```

The normal local server listens on loopback. The [interactive API explorer](http://127.0.0.1:8102/docs) is available in local mode. FastAPI's interactive docs may need an internet connection for their assets. The main UI uses local files.

## Try the workflow

1. Start with the default 28 km route, traffic 8/10, 12 mm rain, five remaining stops and 85 minutes left. The result is **81.0% · Review**.
2. Click **Add to dispatch log**. Open another window to see the saved observation.
3. Change time left to **180**. The preview drops to **5.1% · Monitor**. The log stays unchanged until you save.
4. Click **Load** on the old row to restore the inputs. Open **Model results** to compare the two trained estimators.

## Run the checks

Run these commands with the virtual environment active. In Windows PowerShell you can replace `python` with `.\.venv\Scripts\python.exe`.

```bash
python -m unittest -v
python smoke.py
python evaluate.py
```

The suite contains 9 automated tests. The smoke script starts a temporary server with production authentication on a free loopback port and removes its temporary database on exit. It checks an unauthenticated request, an authenticated request, disabled documentation and the main workflow. It does not contact external providers.

[Test output](examples/tests.txt) · [Production-mode check](examples/production-check.txt) · [OpenAPI schema](docs/openapi.json)

## Engineering notes

- [Architecture, database, complexity and API examples](docs/DESIGN.md)
- [Deployment, configuration and recovery](docs/DEPLOYMENT.md)
- `app/main.py` defines routes. `app/web.py` handles storage and request boundaries. `app/static/` contains the browser interface.
- `requirements.txt` lists direct dependencies with version ranges. `requirements.lock` records the exact packages used for the Linux Python 3.12 test run.
- Estimated independent build effort at 12 hours per week is **48 hours · 4 weeks**. This is a planning estimate. No historical employment dates or live customer usage are implied.

## Scope

- Leave `SCORER_URL` unset for the integrated mode. The server generates synthetic training data and fits the two estimators on startup.
- To exercise the separate inference service locally, open another terminal in the same folder and run `python -m uvicorn app.scorer:app --host 127.0.0.1 --port 8112` using the same environment. Before starting the main server set `$env:SCORER_URL = "http://127.0.0.1:8112"` in PowerShell.
- In production, start the scoring process with `APP_ENV=production` and its own `APP_PASSWORD`. Set `SCORE_PASSWORD` on the main process to that same scoring password. Keep the scorer private. Use HTTPS outside loopback. The main app health endpoint checks its storage. Check `/api/metrics` under authentication to verify remote scoring availability.
- Only fictional route signals are used. No tracking feed or real-world delivery records are connected.

The production configuration was exercised locally. This repository contains no public deployment, private credentials or customer data.
