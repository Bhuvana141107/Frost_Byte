# CLEAR AIR WINDOW — Member 4 Compatibility & Integration Report

**Repository:** `Bhuvana141107/Frost_Byte`  
**Audit Date:** 2026-12-19  
**Local Branch Audited:** `database-integration` (base commit `225f31e`)

---

## 1. Phase 1 Repository & Branch Investigation

| Branch | Latest Commit | Files Present | Findings |
|---|---|---|---|
| `origin/main` | `7c81047` | `API_CONTRACT.md` | Authoritative API & DynamoDB contract |
| `origin/recommendation-engine` (Member 3) | `bb6c6be` | `backend/` (Python 3.12, SAM `template.yaml`, `src/*`, `tests/*`, `fixtures/sample_data.json`, `INTEGRATION_CHECKLIST.md`) | Complete backend API implementation for `GET /stations` and `GET /recommendations` |
| `origin/data-collection` (Member 2) | `225f31e` | *(empty — placeholder deleted)* | **Not yet pushed.** Collector Lambda code does not exist in git yet |
| `origin/frontend` (Member 1) | `225f31e` | *(empty — placeholder deleted)* | Not yet pushed |
| `database-integration` (Member 4) | `225f31e` | *(empty before this commit)* | Member 4 implementation added cleanly without touching other branches |

**No existing Member 2 or Member 3 files were modified or overwritten.**

---

## 2. Compatibility Report & Findings

### A. Member 2 (Data Collector) — Status: **Pending Code Push**

Because `origin/data-collection` currently contains no collector code, Member 2 write compatibility cannot yet be inspected directly. To prevent integration bugs when Member 2 pushes, Member 4 created `infrastructure/dynamodb/validators.py` enforcing every contract rule:

- **Observation writes (`AirQualityReadings`):**
  - Composite key: `station_id` (`S`), `timestamp` (`S`, strict UTC ISO 8601 ending in `Z`).
  - Required for Member 3 compatibility: `station_name`, `lat`, `lon` (in addition to `API_CONTRACT.md` Section 7 attributes `location`, `aqi`, `pm25`, `pm10`).
  - Missing numeric values MUST be written as explicit DynamoDB `NULL` (`{"NULL": true}`), never `0`.
  - Duplicate `(station_id, timestamp)` writes perform idempotent overwrite with `PutItem`; `BatchWriteItem` rejects duplicate keys within a single batch (use `detect_duplicate_keys()` first).
- **Forecast writes (`AirQualityForecasts`):**
  - Composite key: `location_id` (`S`), `forecast_time` (`S`, strict UTC ISO 8601).
  - `updated_at` must reflect actual retrieval time in UTC ISO 8601 (cannot be in the future beyond 5-minute clock-skew tolerance).
  - Missing `predicted_aqi`, `pm25`, `pm10` preserved as explicit `NULL`.
  - `location_id` casing must match frontend/API queries exactly (e.g., `"Ground A"`, `"Chennai"`).
- **Recommended IAM Role:** Attach `CollectorLambdaRole` (`dynamodb:PutItem`, `dynamodb:BatchWriteItem`, scoped CloudWatch Logs only).

### B. Member 3 (Backend API — `origin/recommendation-engine`) — Status: **Compatible (Tested)**

Inspected Member 3's actual `config.py`, `repository.py`, `lambda_handler.py`, `analyzer.py`, `recommender.py`, `responses.py`, and `template.yaml`:

1. **`GET /stations` read pattern:**
   - Calls `DynamoDBRepository.get_stations_with_latest_readings(location=...)`.
   - Executes paginated `table.scan()` on `AirQualityReadings`, filters `location` case-insensitively in Python, and selects the latest `timestamp` per `station_id`.
   - Converts DynamoDB `Decimal` values via `normalize_numeric()` and preserves `None` (`aqi: null`, never `0`).
   - Empty table returns `404 DATA_NOT_AVAILABLE` (no fabricated readings).
   - Storage / IAM failures wrap into `RepositoryError`, log `"Repository failure: ..."`, and return `500 INTERNAL_ERROR`.
2. **`GET /recommendations` read pattern:**
   - Calls `DynamoDBRepository.get_forecasts_for_location(location_id)`.
   - Executes paginated `table.query(KeyConditionExpression=Key("location_id").eq(clean_location))`.
   - **Important IAM discovery:** If exact-case `Query` returns zero items, Member 3 falls back to **`table.scan()`** for a case-insensitive match! Therefore, Member 3's least-privilege IAM role **must** include both `dynamodb:Query` and `dynamodb:Scan` on `AirQualityForecasts`.
   - Empty table returns `404 FORECAST_UNAVAILABLE` (no fabricated forecasts).
   - Missing `predicted_aqi` (`None`) is excluded safely without defaulting to `0`.
3. **Region mismatch (Non-breaking — Coordination Needed):**
   - Member 3's `backend/src/config.py` defaults `AWS_REGION` to `ap-south-1` and `backend/INTEGRATION_CHECKLIST.md` mentions `ap-south-1`.
   - Our shared AWS project is in **`ap-southeast-2`**.
   - **Impact:** In AWS Lambda, the runtime sets `AWS_REGION=ap-southeast-2` automatically and `backend/template.yaml` uses `${AWS::Region}`, so Lambda works cleanly. However, for local testing against AWS, set `AWS_REGION=ap-southeast-2` (documented in `.env.example`). Member 3 should update the default string when convenient.
4. **IAM broadening in Member 3's `backend/template.yaml` (Advisory):**
   - Member 3's SAM template uses `DynamoDBReadPolicy`, which grants broader DynamoDB actions than strictly required (`BatchGetItem`, `DescribeTable`, `GetItem`, `Query`, `Scan`, etc.).
   - Member 4's `ApiLambdaRole` uses strictly `dynamodb:Scan` and `dynamodb:Query` scoped to the two table ARNs (and `LocationIndex` ARN only if enabled). Recommend Member 3 attach `ApiLambdaRoleArn` from Member 4's stack output when deploying.

---

## 3. Secondary Index (`LocationIndex`) Decision

- **Proposed GSI:** `LocationIndex` (PK `location` `S`, SK `timestamp` `S`, Projection `ALL`) on `AirQualityReadings`.
- **Decision:** **Do NOT create by default** (`CreateLocationIndex=false` in CloudFormation).
- **Rationale:**
  1. Member 3 currently uses `table.scan()` for all `/stations` calls.
  2. `/stations?lat=...&lon=...` works without a `location` filter, where `LocationIndex` cannot be used.
  3. DynamoDB GSI partition keys are case-sensitive (`"chennai"` will not match `"Chennai"`).
  4. Keeping it disabled eliminates redundant write capacity and storage overhead during the hackathon.
- **Upgrade Path:** If station reading volume grows substantially and Member 3 switches exact-location lookups to `table.query(IndexName="LocationIndex", ...)`, deploy the stack with `CreateLocationIndex=true`. The CloudFormation template automatically adds the `location` attribute definition, GSI, and conditional IAM `Query` permission on `${AirQualityReadingsTable.Arn}/index/LocationIndex`.

---

## 4. Recommended Coordination Changes (Not Applied to Other Members' Branches)

1. **Member 2:** Push collector implementation to `data-collection`; import/follow `infrastructure/dynamodb/validators.py` before writing to DynamoDB; include `station_name`, `lat`, and `lon` on `AirQualityReadings`; inject external API keys via AWS Secrets Manager or SSM Parameter Store (never commit or log).
2. **Member 3:** Confirm default region documentation (`ap-south-1` → `ap-southeast-2`); attach Member 4's `ApiLambdaRoleArn` instead of broad `DynamoDBReadPolicy`; confirm exact `location_id` casing convention with Member 1.
3. **Member 1:** Coordinate dropdown `location` / `location_id` values (`"Chennai"`, `"Ground A"`, etc.) across frontend, collector, and backend.

---

## 5. Phase 4 Integration Readiness (Local Adapters & Flow Verification)

To keep integration plug-and-play without inventing Member 2 code or modifying Member 3's branch, Member 4 added thin boundary adapters under `infrastructure/integration/`:

| File | Target Consumer | Exported Interface | IAM Scope |
|---|---|---|---|
| `infrastructure/integration/contracts.py` | Shared | Exact `API_CONTRACT.md` table names, PK/SK tuples, response key sets, error codes, and Member 3's 3 extension fields (`station_name`, `lat`, `lon`) | N/A |
| `infrastructure/integration/collector_adapter.py` | Member 2 (Collector) | `CollectorStorageAdapter`: `save_observation()`, `save_observations_batch()`, `save_hourly_forecasts()`, plus `build_collector_adapter_from_env()` | `PutItem`, `BatchWriteItem` only |
| `infrastructure/integration/api_read_adapter.py` | Member 3 (API) | `ApiReadAdapter`: `get_stations_with_latest_readings(location=None)`, `get_forecasts_for_location(location_id)`, plus `build_api_read_adapter_from_env()` | `Scan`, `Query` only |

### Verified Local End-to-End Flows (`tests/integration/test_phase4_flows.py`)
1. **Collector → DynamoDB → `/stations`:** Writes historical duplicate + Fresh + `NULL` AQI (`ST003`) + valid `0` AQI (`ST005`) via `CollectorStorageAdapter` into a shared typed `AttributeValue` store; Member 3's unmodified `handle_request` reads via `ApiReadAdapter`, selects latest timestamps, preserves both `null` and `0`, computes Haversine `distance_km`, and returns exact `API_CONTRACT.md` keys.
2. **Collector → DynamoDB → `/recommendations`:** Writes 6 hourly slots (including `predicted_aqi: null`); exact-case `Ground A` uses `Query` (`0` scans), skips `null`, returns exact `API_CONTRACT.md` keys; lowercase `ground a` exercises `Scan` fallback cleanly.
3. **Invalid writes & empty tables:** Rejected before DynamoDB write; empty tables return `404 DATA_NOT_AVAILABLE` / `404 FORECAST_UNAVAILABLE` (never fabricated data).
4. **CloudWatch structured logging & metric filters:** Confirmed JSON logs include all 6 required fields, redact secrets, and emit exact filter terms (`ERROR` / `ValidationError` on collector errors; `"Repository failure"` on API storage errors).
5. **Cross-role IAM isolation:** Verified Collector cannot `Scan`/`Query` and API cannot `PutItem`/`BatchWriteItem`.
6. **Note for Member 3 exception handling:** Member 3's `handle_request()` explicitly catches `RepositoryError` and generically catches `Exception`; `ApiReadAdapter` raises typed `DatabaseError` subclasses (`PermissionDeniedError`, `ThrottlingError`, `ServiceUnavailableError`), which Member 3 handles cleanly as `500 INTERNAL_ERROR` (or Member 3 may optionally wrap them in `RepositoryError` during wiring).

### Latest Validation Results (Local Offline Only)
- `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate.ps1` (final verification run):
  - **JSON syntax validation:** **11 / 11 passed**
  - **PowerShell syntax validation:** **3 / 3 passed** (`validate.ps1`, `deploy.ps1`, `verify.ps1`)
  - **Secret / private key scan:** **37 / 37 files passed (0 matches)**
  - **Python `unittest` suite:** **33 passed, 0 failed, 0 skipped (`1.256s`)** — 9 in `TestDynamoDBWriterAndLogger`, 13 in `TestDatabaseAndValidation`, 6 in `TestMember3Integration`, 5 in `TestPhase4IntegrationFlows`
  - **Regressions:** None (expected simulated `Repository failure` error logs emitted in tests `13c` and `14c` matching `ApiRepositoryErrorMetricFilter`)
- **Git cleanliness check:** Branch `database-integration` (`225f31e`) has **37 untracked Member 4 files** and **0 modified tracked files**. `API_CONTRACT.md` (`origin/main` `7c81047`), `origin/recommendation-engine` (`bb6c6be`), `origin/data-collection` (`225f31e`), and `origin/frontend` (`225f31e`) are untouched.
- **Unresolved / Live AWS validation:** Still pending (`clearair-window` authentication blocked; zero live AWS resources deployed; server-side CloudFormation validation not yet run).

### Missing Teammate Contributions (Tracked Separately)
- **Member 1 (`origin/frontend`):** No code pushed yet; final UI `location` / `location_id` dropdown values not yet available.
- **Member 2 (`origin/data-collection`):** No collector code pushed yet; external API parsing, EventBridge schedule, and secret-retrieval wiring remain Member 2's deliverable.
- **Member 3 (`origin/recommendation-engine`):** Working backend exists; coordinate updating default `AWS_REGION` (`ap-south-1` → `ap-southeast-2`), switching from broad `DynamoDBReadPolicy` to Member 4's `ApiLambdaRoleArn`, and optionally wrapping `DatabaseError` subclasses in `RepositoryError`.
