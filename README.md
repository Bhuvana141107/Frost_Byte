# CLEAR AIR WINDOW — Integrated Application (`Integration` Branch)

This branch combines all four team members' contributions for **CLEAR AIR WINDOW** while keeping `API_CONTRACT.md` intact and preserving every member's individual branch.

## Repository Layout

| Path | Owner | Description |
|---|---|---|
| `API_CONTRACT.md` | Shared (`origin/main`) | Authoritative API & DynamoDB contract (unchanged) |
| `frontend/` |Pandeti Poojitha (`origin/frontend`) | React 19 + Vite 8 + TypeScript 7 UI + reviewed local integration compatibility fixes (`frontend/README.md`, `frontend/.env.example`) |
| `clear_air_window/` | Chamarthi Nishitha (`origin/data-collection`) | OpenAQ v3 & Open-Meteo data collector, validation, DynamoDB writer & EventBridge Lambda (`clear_air_window/README.md`) |
| `backend/` | Bhuvana Rani (`origin/recommendation-engine`) | Station comparison & recommendation engine Lambda + SAM API Gateway template |
| `infrastructure/`, `config/`, `scripts/`, `tests/`, `docs/` | Bhavana Laxmi (`origin/database-integration`) | DynamoDB schemas, least-privilege IAM, CloudWatch logging & 8 alarms, CloudFormation IaC (`ap-southeast-2`), integration adapters, unified local server (`local_app_server.py`), validation scripts & 44 offline tests |

## Run the Complete Application Locally

### 1. Start the Unified Local Backend (`http://127.0.0.1:8000`)

```powershell
python infrastructure/integration/local_app_server.py --host 127.0.0.1 --port 8000 --seed-demo --estimate-aqi
```

- Omit `--seed-demo` (or pass `--empty`) to verify empty-table `404` responses.
- Omit `--estimate-aqi` to verify strict `null` AQI behavior.

### 2. Start the Frontend (`http://127.0.0.1:5173`)

Create `frontend/.env.local`:

```env
VITE_DEMO_MODE=false
VITE_API_BASE_URL=http://127.0.0.1:8000
VITE_AWS_REGION=ap-southeast-2
```

Then run:

```powershell
npm.cmd --prefix frontend ci
npm.cmd --prefix frontend run dev -- --host 127.0.0.1 --port 5173 --strictPort
```

## Run Local Validation & Tests

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate.ps1
```

## Important Status Notes

- **Live AWS deployment:** Not executed yet (target region: `ap-southeast-2`).
- **Real station data:** `config/stations.template.json` and `clear_air_window/config/locations.json` keep all 5 canonical locations at `configured: false` (`lat`/`lon`/`openaq_location_id: null`) until verified real monitoring stations are supplied.
- **Documentation:** See `docs/FULL_APPLICATION_INTEGRATION_REPORT.md`, `docs/MEMBER4_IMPLEMENTATION.md`, `docs/MEMBER4_INTEGRATION_REPORT.md`, `docs/MEMBER4_TEST_REPORT.md`, and `docs/MEMBER4_TEAM_HANDOVER.md`.
