# CLEAR AIR WINDOW — Member 4 Team Integration Handover

**Prepared by:** Member 4 (DynamoDB, IAM, CloudWatch, Integration & Testing)  
**Branch:** `database-integration`  
**Contract Reference:** `origin/main:API_CONTRACT.md` (commit `7c81047`)  
**Target AWS Region:** `ap-southeast-2`  
**Deployment Status:** Local implementation & tests complete (`33/33` offline tests passing). **Live AWS deployment is still pending** `clearair-window` authentication.

---

## 1. What Member 4 Has Already Completed

| Area | Location | Ready-to-Use Summary |
|---|---|---|
| DynamoDB Table Schemas | `infrastructure/dynamodb/air_quality_readings.schema.json`, `air_quality_forecasts.schema.json` | `AirQualityReadings` (`PK: station_id` `S`, `SK: timestamp` `S`) and `AirQualityForecasts` (`PK: location_id` `S`, `SK: forecast_time` `S`); `PAY_PER_REQUEST`, encryption at rest, PITR, `DeletionPolicy: Retain` |
| Optional GSI | `infrastructure/dynamodb/location_index.optional.json` | `LocationIndex` (`PK: location`, `SK: timestamp`), disabled by default (`CreateLocationIndex=false`) until justified by query volume |
| Validators & Writer | `infrastructure/dynamodb/validators.py`, `client.py` | Strict UTC ISO 8601, explicit `NULL` preservation (`{"NULL": true}`), valid `0` preservation, duplicate detection, 25-item `BatchWriteItem` chunking, `UnprocessedItems` backoff retry, typed errors |
| Least-Privilege IAM | `infrastructure/iam/*.json`, `deployment-operator-permissions.md` | Separate `CollectorLambdaRole` (`PutItem`/`BatchWriteItem`) and `ApiLambdaRole` (`Scan`/`Query`), scoped CloudWatch Logs, no IAM users/keys or DynamoDB wildcards |
| CloudWatch Monitoring | `infrastructure/cloudwatch/logger.py`, `logging-config.json`, `monitoring-alarms.template.json`, `README.md` | Structured single-line JSON logger, recursive secret redaction (`dict`/`list`/`tuple`), `sanitize_message()`, 14-day retention, metric filters (`ApiRepositoryErrors-${Environment}`, `CollectorWriteErrors-${Environment}`), 8 free-tier alarms in master template |
| Integration Adapters | `infrastructure/integration/contracts.py`, `collector_adapter.py`, `api_read_adapter.py` | Thin plug-in boundaries for Member 2 (`CollectorStorageAdapter`) and Member 3 (`ApiReadAdapter`) |
| CloudFormation IaC | `infrastructure/templates/clear-air-window-infra.template.json`, `parameters.ap-southeast-2.json` | Unified parameterized stack targeting `ap-southeast-2` |
| Scripts & Docs | `scripts/validate.ps1`, `deploy.ps1`, `verify.ps1`; `docs/MEMBER4_*.md` | Offline validation, dry-run-default deployment with `sts get-caller-identity` + `DEPLOY` gate, read-only verification |
| Offline Test Suite | `tests/database/`, `tests/integration/` | **33 / 33 passed (`1.256s`)**, **11/11 JSON valid**, **3/3 PowerShell valid**, **37/37 secret scan (0 matches)** |

---

## 2. Handover Requirements — Member 1 (Frontend & Amplify)

**Current Branch Status:** `origin/frontend` is currently empty (`225f31e`).

### Required Files / Information
- Final canonical list of **exact-case** `location` values (for `GET /stations?location=...`, e.g., `"Chennai"`) and `location_id` / ground IDs (for `GET /recommendations?location=...`, e.g., `"Ground A"`).
- Confirmation of whether the UI sends coordinates (`lat`, `lon`, optional `max_radius_km`), city/location names, or both.
- Confirmation of the API Gateway base URL placeholder wiring (`API_GATEWAY_BASE_URL` in `API_CONTRACT.md`).

### Expected Interface & JSON Fields
- **`GET /stations` response consumed by UI:**
  - `success` (`bool`), `location` (`str`), `stations` (array of `{ station_id, station_name, aqi, distance_km, freshness, timestamp }`).
  - Handle `aqi: null`, `distance_km: null`, and `freshness: "Stale" | "Unknown"` visibly (never render `null` as `0`).
- **`GET /recommendations` response consumed by UI:**
  - `success` (`bool`), `location` (`str`), `recommended_window: { start, end }`, `forecast_aqi` (`number | null`), `assessment`, `reason`, `forecast_updated_at`.
  - Present recommendations as *relatively better*, not guaranteed safe conditions.
- **Standard error envelope (`400`/`404`/`500`):**
  - `{ "success": false, "error": { "code": "...", "message": "..." } }` (`DATA_NOT_AVAILABLE`, `INVALID_LOCATION`, `FORECAST_UNAVAILABLE`, `INTERNAL_ERROR`, `API_FAILURE`).

### Integration Steps
1. Share the exact list of `location` / `location_id` strings with Members 2, 3, and 4 (DynamoDB partition keys are case-sensitive).
2. Configure the frontend dropdowns/inputs to send exact-case values matching Member 2's writes.
3. Replace `http://localhost:8000` with deployed API Gateway URL after backend deployment.

### Validation Tests Required
- Verify UI handles empty-table responses (`404 DATA_NOT_AVAILABLE`, `404 FORECAST_UNAVAILABLE`) without showing mock or fabricated values.
- Verify UI renders `aqi: null` as unavailable (never `0`) and distinguishes `Fresh`, `Delayed`, `Stale`, and `Unknown`.
- Verify every dropdown location/ground ID matches rows in `AirQualityForecasts` (exact `location_id` match hits `Query` without `Scan` fallback).

---

## 3. Handover Requirements — Member 2 (Data Collection, Lambda & EventBridge)

**Current Branch Status:** `origin/data-collection` is currently empty (`225f31e`).

### Required Files / Information
- Collector Lambda handler code pushed to `data-collection`.
- External air-quality API mapping logic (station observations + hourly forecasts).
- EventBridge schedule definition (rate/cron expression, target Lambda, DLQ recommendation).
- Secret-retrieval approach for external API keys (**AWS Secrets Manager or SSM Parameter Store** — never committed to git or logged).
- Confirmation of exact `station_id`, `location`, and `location_id` values matching Member 1's list.

### Expected Interface & JSON Fields

Plug directly into Member 4's `infrastructure/integration/collector_adapter.py`:

```python
from infrastructure.integration import build_collector_adapter_from_env

adapter = build_collector_adapter_from_env(allowed_locations=("Chennai", "Ground A"))
adapter.save_observation(obs_dict, request_id=aws_request_id)
adapter.save_observations_batch(obs_list, deduplicate=True, request_id=aws_request_id)
adapter.save_hourly_forecasts(fc_list, deduplicate=True, request_id=aws_request_id)
```

- **Observation payload (`AirQualityReadings`):**
  - Required: `station_id` (`str`), `timestamp` (UTC ISO 8601 `YYYY-MM-DDTHH:MM:SSZ`), `location` (`str`).
  - Required for Member 3 compatibility: `station_name` (`str | null`), `lat` (`number | null`, `-90..90`), `lon` (`number | null`, `-180..180`).
  - Measurements: `aqi`, `pm25`, `pm10` (non-negative finite `number | null` — **never replace missing with `0`**; valid `0` is preserved).
- **Forecast payload (`AirQualityForecasts`):**
  - Required: `location_id` (`str`), `forecast_time` (UTC ISO 8601 `Z`), `updated_at` (actual retrieval time in UTC ISO 8601 `Z`, not in future >5m).
  - Measurements: `predicted_aqi`, `pm25`, `pm10` (non-negative finite `number | null`).
  - Coverage: 6–12 consecutive upcoming hourly slots per `location_id`, refreshed within `FORECAST_STALE_HOURS` (default `6` hours).
- **Environment variables:** `AWS_REGION=ap-southeast-2`, `DYNAMODB_READINGS_TABLE=AirQualityReadings`, `DYNAMODB_FORECASTS_TABLE=AirQualityForecasts`, `LOG_LEVEL=INFO`.
- **IAM role to attach:** Stack output `CollectorLambdaRoleArn` (`dynamodb:PutItem`, `dynamodb:BatchWriteItem`, scoped CloudWatch Logs for `/aws/lambda/clear-air-window-collector` only).
- **Logging rule:** Use `StructuredJsonLogger` (or redact via `validators.redact_log_record()`); never log API keys, `Authorization` headers, `os.environ`, or raw external API response bodies.

### Integration Steps
1. Push collector code to `origin/data-collection` using `CollectorStorageAdapter`.
2. Ensure Lambda function name matches CloudFormation parameter `CollectorFunctionName` (`clear-air-window-collector`) so logs flow into the pre-created 14-day retention log group and `CollectorWriteErrorsAlarm` triggers properly.
3. Attach `CollectorLambdaRoleArn` from Member 4's stack outputs.
4. Configure EventBridge scheduled rule targeting the collector Lambda (add SQS DLQ when feasible).
5. Confirm `GET /air-quality` response format (if exposed separately by Member 2) matches `API_CONTRACT.md` Section 4 API 1.

### Validation Tests Required
- Valid observation & forecast write round-trip (verify `NULL` written as `{"NULL": true}`, timestamps end in `Z`).
- Duplicate composite key batch handling (`deduplicate=True` vs `deduplicate=False`).
- External API partial failure / missing sensor field test (never writes `0` or random fallback).
- Secret-redaction test confirming CloudWatch logs contain no API key/token strings.
- Negative IAM test confirming collector role **cannot** run `dynamodb:Scan` or `dynamodb:Query`.
- Live EventBridge trigger → DynamoDB item verification (post-deployment).

---

## 4. Handover Requirements — Member 3 (Backend API — `origin/recommendation-engine`)

**Current Branch Status:** Working Python 3.12 backend exists at `bb6c6be` and passed **6/6 offline integration tests** and **5/5 shared-store Phase 4 flow tests** unmodified.

### Required Files / Information
- Confirmation on switching region default in `backend/src/config.py` and `backend/INTEGRATION_CHECKLIST.md` from `ap-south-1` → **`ap-southeast-2`** (non-breaking in AWS Lambda since runtime sets `AWS_REGION`, but important for local dev parity).
- Confirmation on replacing SAM's broad `DynamoDBReadPolicy` in `backend/template.yaml` with Member 4's least-privilege stack output **`ApiLambdaRoleArn`**.
- Decision on keeping `DynamoDBRepository` as-is (already verified compatible!) or adopting Member 4's `ApiReadAdapter` (adds structured JSON logging and `"Repository failure"` error logging aligned with `ApiRepositoryErrorMetricFilter`).
- Confirmation on exact `location_id` casing convention with Members 1 and 2 (currently `get_forecasts_for_location()` performs `Query` first and falls back to `Scan` if empty — which requires keeping `dynamodb:Scan` on `AirQualityForecasts`).

### Expected Interface & JSON Fields
- **Repository contract (`ApiReadAdapter` matches Member 3 verbatim):**
  - `get_stations_with_latest_readings(location: Optional[str] = None) -> List[Dict[str, Any]]`
  - `get_forecasts_for_location(location_id: str) -> List[Dict[str, Any]]`
- **Lambda environment variables:** `DATA_BACKEND=dynamodb`, `AWS_REGION=ap-southeast-2`, `DYNAMODB_READINGS_TABLE=AirQualityReadings`, `DYNAMODB_FORECASTS_TABLE=AirQualityForecasts`, `FRESH_MAX_MINUTES=30`, `DELAYED_MAX_MINUTES=120`, `RECOMMENDATION_MIN_HOURS=6`, `RECOMMENDATION_MAX_HOURS=12`, `FORECAST_STALE_HOURS=6`.
- **Error-handling compatibility note:**
  - Member 3's `handle_request()` catches `RepositoryError` explicitly and general `Exception` otherwise (both return `500 INTERNAL_ERROR`).
  - If adopting `ApiReadAdapter`, optionally catch Member 4's `DatabaseError` subclasses (`PermissionDeniedError`, `ThrottlingError`, `ServiceUnavailableError`) and re-raise as `RepositoryError` so error logging stays uniform (or rely on `ApiReadAdapter`'s built-in `"Repository failure: ..."` JSON error log).
- **IAM role to attach:** Stack output `ApiLambdaRoleArn` (`dynamodb:Scan`, `dynamodb:Query`, scoped CloudWatch Logs for `/aws/lambda/clear-air-window-api` only; `LocationIndex` index ARN is added automatically if `CreateLocationIndex=true`).

### Integration Steps
1. Align `ApiFunctionName` (`clear-air-window-api`) with Member 4's pre-created CloudWatch log group so `ApiErrorsAlarm`, `ApiThrottlesAlarm`, and `ApiRepositoryErrorsAlarm` monitor the deployed function.
2. Attach `ApiLambdaRoleArn` instead of broad `DynamoDBReadPolicy` in `backend/template.yaml`.
3. Update default `AWS_REGION` documentation/config from `ap-south-1` to `ap-southeast-2`.
4. Confirm with Members 1 and 2 whether case-insensitive fallback can later be removed (allowing `ApiLambdaRole` to drop `Scan` on `AirQualityForecasts`).
5. Share deployed `ApiGatewayBaseUrl` output with Member 1.

### Validation Tests Required
- Empty-table live checks: `GET /stations` → `404 DATA_NOT_AVAILABLE`, `GET /recommendations` → `404 FORECAST_UNAVAILABLE` (no mock fallback).
- Live `GET /stations` with Member 2's written rows (`aqi: null` stays `null`, valid `0` stays `0`, Haversine distance matches `lat`/`lon`, latest `timestamp` wins).
- Live `GET /recommendations` confirming exact-case `location_id` hits `Query` path and skips `null` forecast hours.
- Verify `Repository failure` logs trigger `ApiRepositoryErrorsAlarm` metric filter on simulated storage/permission failure.
- Negative IAM test confirming API role **cannot** run `dynamodb:PutItem` or `dynamodb:BatchWriteItem`.

---

## 5. Coordination Sequence Once AWS Access Is Restored

1. Member 4 verifies `aws sts get-caller-identity --profile clearair-window --region ap-southeast-2` matches **Pooji1107's** `New Project`.
2. Member 4 runs `scripts/deploy.ps1 -DryRun`, gets approval, deploys `clear-air-window-infra-dev`, and verifies via `scripts/verify.ps1`.
3. Member 4 shares CloudFormation Outputs (`ReadingsTableName`, `ForecastsTableName`, `CollectorLambdaRoleArn`, `ApiLambdaRoleArn`, log group names) with Members 2 and 3.
4. Members 1, 2, and 3 complete their handovers above, then the team runs live end-to-end verification (Member 2 → DynamoDB → Member 3 → Member 1 → CloudWatch).
