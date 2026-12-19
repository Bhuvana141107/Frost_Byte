# CLEAR AIR WINDOW — Complete Local Application Integration Report

**Date:** 2026-12-19  
**Repository:** `Bhuvana141107/Frost_Byte`  
**Active Local Branch:** `database-integration` (no commits/pushes/merges/PRs)  
**Target AWS Region:** `ap-southeast-2` (no live AWS resources deployed)

---

## 1. GitHub Branches Integrated (All Teammate Branches Preserved Unmodified)

| Member | Branch | Commit | Component |
|---|---|---|---|
| Contract | `origin/main` / `origin/Integration` | `7c81047` | `API_CONTRACT.md` (unchanged) |
| Member 1 | `origin/frontend` | `91f3b06` | React 19 + Vite 8 + TypeScript 7 (checked out to sibling `local_frontend/` with `.env.local`) |
| Member 2 | `origin/data-collection` | `f86a8ec` | Python OpenAQ v3 + Open-Meteo collector + DynamoDB writer |
| Member 3 | `origin/recommendation-engine` | `bb6c6be` | Python 3.12 Lambda + SAM API Gateway (`/stations`, `/recommendations`) |
| Member 4 | `database-integration` | local | DynamoDB IaC, IAM, CloudWatch, validators, adapters, EPA AQI estimator, station registry, local server & tests |

---

## 2. Blocker Resolutions Implemented

1. **AQI Missingness (`infrastructure/integration/aqi_calculator.py`):**
   - Implements official **US EPA (2024) PM2.5 and PM10 piecewise-linear breakpoints** (40 CFR Part 58 Appendix G), returning `max(PM2.5 sub-index, PM10 sub-index)`.
   - **Never overwrites** upstream `aqi` / `predicted_aqi`; returns `None` when both PM2.5 and PM10 are missing or invalid.
   - Tracks explicit provenance (`"upstream_observed"`, `"upstream_forecast"`, `"estimated_from_pm_us_epa"`, `"unavailable"`).
   - **Limitation:** Applying 24-hour EPA breakpoints to single-hour OpenAQ/Open-Meteo PM concentrations produces an **estimate**, not an official NowCast or regulatory AQI. Enabled strictly via opt-in `--estimate-aqi` flag (default off).
2. **Station Configuration (`config/stations.template.json` + `infrastructure/integration/station_registry.py`):**
   - Defines all 5 canonical IDs shared by Members 1 & 2 (`loc-northridge`, `loc-harborfront`, `loc-cedarwood`, `loc-civic`, `loc-pinecrest`).
   - Keeps unverified `lat`, `lon`, and `openaq_location_id` as `null` (`configured: false`); validator rejects `configured: true` if coordinates or OpenAQ ID are missing, or if duplicate IDs exist.
   - Exposed read-only via `GET /config/stations`.
3. **API Format & Route Mismatch (`infrastructure/integration/unified_gateway.py` + `local_app_server.py`):**
   - Preserves `API_CONTRACT.md` snake_case (`?location=...`) AND serves Member 1 camelCase (`?locationId=...` / `?format=frontend`) across `/air-quality`, `/stations`, `/recommendations`, `/config/stations`, and `/health`.
   - Fixed hardcoded `"freshness": "Fresh"` on no-params `/stations` to compute real UTC freshness (`aging` for 75-min-old reading verified).
4. **AWS Config Prep (Not Deployed):**
   - `infrastructure/templates/clear-air-window-infra.template.json` (DynamoDB + optional `LocationIndex` + least-privilege IAM + 14-day CloudWatch log groups + 8 alarms).
   - `infrastructure/templates/member2-collector-env.example` (Secrets Manager ARN placeholder for `OPENAQ_API_KEY`, `CollectorLambdaRoleArn`, `ap-southeast-2`).
   - `infrastructure/templates/member3-api-overrides.json` (`AWS_REGION=ap-southeast-2`, `ApiLambdaRoleArn`, `clear-air-window-api`).

---

## 3. Actual Verification Results (All Local Offline)

| Suite / Check | Passed | Failed | Skipped | Duration | Notes |
|---|---:|---:|---:|---:|---|
| Member 2 (`origin/data-collection`) | **39** | 0 | 0 | `0.061s` | Unmodified branch tests |
| Member 3 (`origin/recommendation-engine`) | **50** | 0 | 0 | `0.065s` | Unmodified branch tests |
| Member 4 + 4-way + EPA AQI + Registry + HTTP (`scripts/validate.ps1`) | **44** | 0 | 0 | `3.776s` | 11/11 JSON, 3/3 PowerShell, 49/49 secret scan (0 hits), 0 warnings |
| **Total Python Tests** | **133** | **0** | **0** | **`3.902s`** | All passed |
| Member 1 `npm.cmd ci` (`local_frontend/`) | **PASS** | 0 | 0 | `43s` | 91 packages, 0 vulnerabilities |
| Member 1 `npm.cmd run build` (`tsc -b && vite build`) | **PASS** | 0 | 0 | `2.74s` | `dist/` built cleanly; bundle contains `http://127.0.0.1:8000` (1 Vite chunk-size warning) |
| Member 1 `npm.cmd run lint` (`oxlint`) | **PASS** | 0 | 0 | `83ms` | 0 errors, 5 non-blocking React warnings |
| Dual-server live HTTP smoke test | **7 / 7 HTTP 200** | 0 | 0 | — | Backend `:8000` (6 routes, `CORS=*`) + Frontend preview `:4173` (`HAS_ROOT=True`, `DIST_CONTAINS_LOCAL_BACKEND=True`) |

*(Note: interactive browser UI clicking has not been automated; run the commands below to open in your browser.)*

---

## 4. Exact Commands to Run the Complete App Locally

**Terminal 1 — Unified Local Backend (`http://127.0.0.1:8000`):**
```powershell
python Frost_Byte/infrastructure/integration/local_app_server.py --seed-demo --estimate-aqi
```
- Remove `--seed-demo` (or pass `--empty`) to verify empty-table `404` behavior.
- Remove `--estimate-aqi` to verify strict `null` AQI behavior (`loc-pinecrest` returns `404 FORECAST_UNAVAILABLE` in contract mode and omits `recommendation` in frontend mode).

**Terminal 2 — Member 1 Frontend (`local_frontend/.env.local` targets `http://127.0.0.1:8000`):**
```powershell
npm.cmd --prefix local_frontend run dev
```

*(Note: on Windows, `npm.cmd` avoids the PowerShell `npm.ps1` execution-policy restriction.)*

---

## 5. Remaining External Dependencies (Cannot Be Completed Without Team / AWS)

1. **Real station verification (Team — Members 1 & 2):** Provide real verified coordinates and OpenAQ v3 `openaq_location_id` values for the 5 canonical locations and set `configured: true`.
2. **AQI policy sign-off (Team — Members 2 & 3):** Approve whether production enables opt-in US EPA (2024) PM-based AQI estimation (with `"estimated_from_pm_us_epa"` provenance) or adds PM2.5-based relative ranking in Member 3.
3. **Member 1 minor UI polish (Optional):** In `NearbyLocationsPage.tsx` (and card displays), guard `distanceKm: null` so UI renders `"—"` instead of `"null km"` when user coordinates are not provided.
4. **Member 3 production alignment:** Update default `AWS_REGION` (`ap-south-1` → `ap-southeast-2`), attach `ApiLambdaRoleArn`, and align function name to `clear-air-window-api`.
5. **AWS authentication & deployment:** Restore `clearair-window` access for Pooji1107's `New Project` (`ap-southeast-2`), store `OPENAQ_API_KEY` in Secrets Manager / SSM, verify via `aws sts get-caller-identity`, dry-run `scripts/deploy.ps1 -DryRun`, deploy only after explicit approval, and run live E2E verification.
