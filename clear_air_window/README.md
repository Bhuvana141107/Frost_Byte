# CLEAR AIR WINDOW — Data Collection Module (Member 2)

Data-collection component for **CLEAR AIR WINDOW** (Winter Hacks 2026, Team Frost_Byte).
It collects latest air-quality observations and hourly particulate forecasts, validates
and normalizes records to UTC ISO 8601, and writes them to Amazon DynamoDB via AWS Lambda.

## Module Purpose

- Collect pollutant concentration observations from **OpenAQ v3**.
- Collect hourly PM2.5 and PM10 forecasts from **Open-Meteo Air Quality API**.
- Preserve canonical frontend/backend identifiers without exposing external API IDs as primary keys.
- Write schema-compliant items to `AirQualityReadings` and `AirQualityForecasts` with explicit `null` handling, deduplication, and `UnprocessedItems` retry logic.
- Execute reliably on a schedule via **AWS Lambda** and **Amazon EventBridge**.

## Canonical Locations and Stations

Configured in [`config/locations.json`](config/locations.json):

| Location | `location_id` | Primary `station_id` | External Mapping Status |
|---|---|---|---|
| Northridge Valley | `loc-northridge` | `st-nr-01` | Unconfigured (`null`) |
| Harborfront District | `loc-harborfront` | `st-hf-01` | Unconfigured (`null`) |
| Cedarwood Heights | `loc-cedarwood` | `st-cw-01` | Unconfigured (`null`) |
| Metro Civic Center | `loc-civic` | `st-mc-01` | Unconfigured (`null`) |
| Pinecrest Basin | `loc-pinecrest` | `st-pb-01` | Unconfigured (`null`) |

- `location_id` and `station_id` are always stored separately.
- External OpenAQ station IDs are never used as canonical `station_id` values; when configured, they are recorded in `external_station_id`.
- No fake coordinates or external station IDs are invented. Entries remain unconfigured (`lat: null`, `lon: null`, `openaq_location_id: null`, `configured: false`) until verified with Members 1 and 3.
- Coordinate validation enforces finite numeric values (excluding booleans) within `lat ∈ [-90, 90]` and `lon ∈ [-180, 180]`, with both values provided or both `null`.

## External Data Sources & Credentials

1. **OpenAQ v3 API** (`https://api.openaq.org/v3`)
   - Endpoints used: `GET /locations/{id}` and `GET /locations/{id}/latest`
   - Requires an API key passed via the `X-API-Key` header (`OPENAQ_API_KEY` environment variable).
   - Obtain a key from [explore.openaq.org](https://explore.openaq.org/).
   - Placeholder value `replace_me` is rejected at runtime.
   - API keys are never hardcoded or logged.
2. **Open-Meteo Air Quality API** (`https://air-quality-api.open-meteo.com/v1/air-quality`)
   - Parameters requested: `hourly=pm2_5,pm10`, `forecast_hours`, `timezone=UTC`.
   - No API key required.
   - `us_aqi` is intentionally **not** requested or mapped to `predicted_aqi`.

## Configuration Variables

See [`.env.example`](.env.example):

| Variable | Default | Description |
|---|---|---|
| `AWS_REGION` | `ap-southeast-2` | AWS region hosting Member 4's DynamoDB tables |
| `DYNAMODB_READINGS_TABLE` | `AirQualityReadings` | Readings table name (falls back to `OBSERVATIONS_TABLE` if set) |
| `DYNAMODB_FORECASTS_TABLE` | `AirQualityForecasts` | Forecasts table name (falls back to `FORECASTS_TABLE` if set) |
| `LOG_LEVEL` | `INFO` | Logging verbosity (`DEBUG`, `INFO`, `WARNING`, `ERROR`) |
| `OPENAQ_API_KEY` | *(required for OpenAQ)* | OpenAQ v3 API key (never commit real keys) |
| `LOCATIONS_FILE` | `config/locations.json` | Optional path to canonical station configuration |
| `FORECAST_HOURS` | `12` | Number of hourly forecast steps to fetch |
| `REQUEST_TIMEOUT_SECONDS` | `25` | HTTP timeout per external API request |

## Observation Collection Process

Implemented in `data_collector/openaq_collector.py`:

1. Validates location entry and canonical IDs.
2. Skips stations with `openaq_location_id: null` (logs warning, returns `None`).
3. Fetches location metadata and latest readings with timeout and explicit logging for HTTP 401/403 (auth failure), 404, 429, timeouts, and invalid JSON.
4. Resolves parameter names from inline `parameter.name` or by mapping `sensorsId` from location metadata `sensors`.
5. Normalizes all timestamps to UTC ISO 8601 (`YYYY-MM-DDTHH:MM:SSZ`); invalid or missing timestamps are skipped.
6. Validates numeric measurements (rejects booleans, `NaN`, `inf`, and negative sentinel values such as `-999`), storing missing or invalid values as `null`.
7. Deduplicates per pollutant by keeping the newest valid timestamped reading; also provides `deduplicate_observations()` keyed by `(station_id, timestamp)`.
8. Leaves `aqi` explicitly `null` (OpenAQ does not provide Indian CPCB AQI).

### `AirQualityReadings` Payload

Partition key: `station_id` (`S`), Sort key: `timestamp` (`S`, UTC ISO 8601).

```json
{
  "station_id": "st-nr-01",
  "timestamp": "2026-12-19T10:00:00Z",
  "location": "loc-northridge",
  "station_name": "Northridge Valley",
  "lat": null,
  "lon": null,
  "aqi": null,
  "pm25": null,
  "pm10": null,
  "external_source": "openaq_v3",
  "external_station_id": "2178",
  "source": "OpenAQ v3",
  "source_url": "https://api.openaq.org/v3/locations/2178/latest"
}
```

Additional verified pollutants (e.g., `no2`, `so2`, `o3`, `co`), if returned by OpenAQ, are stored under `additional_pollutants`. `external_station_name` is included when returned by OpenAQ metadata.

## Forecast Collection Process

Implemented in `data_collector/forecast_collector.py`:

1. Validates location entry and coordinates; skips entries with `lat`/`lon` set to `null`.
2. Calls Open-Meteo for hourly `pm2_5` and `pm10` in UTC.
3. Stores `updated_at` separately from each `forecast_time`, both in UTC ISO 8601 (`...Z`).
4. Validates numeric values and stores missing/invalid values as `null`.
5. Deduplicates records by `(location_id, forecast_time)`, preferring the more complete entry.
6. Keeps `predicted_aqi` explicitly `null`.

### `AirQualityForecasts` Payload

Partition key: `location_id` (`S`), Sort key: `forecast_time` (`S`, UTC ISO 8601).

```json
{
  "location_id": "loc-northridge",
  "forecast_time": "2026-12-19T12:00:00Z",
  "updated_at": "2026-12-19T10:00:00Z",
  "predicted_aqi": null,
  "pm25": null,
  "pm10": null,
  "aqi_index_note": "Open-Meteo US AQI is not CPCB India AQI; predicted_aqi is intentionally left null until a verified CPCB-compatible AQI source or validated conversion method is integrated.",
  "source": "Open-Meteo Air Quality API",
  "source_url": "https://air-quality-api.open-meteo.com/v1/air-quality"
}
```

## DynamoDB Writer Behaviour

Implemented in `data_collector/dynamodb_writer.py`:

- Converts Python `float` values to `Decimal` (non-finite floats converted to `None`).
- Preserves explicit `null` attributes (`None` → DynamoDB `NULL`).
- Uses conditional `put_item` (`attribute_not_exists(station_id) AND attribute_not_exists(#ts)`) for observations by default so repeated runs do not overwrite or duplicate existing readings (`ConditionalCheckFailedException` returns `False` and is counted as `observations_skipped_duplicates`).
- Uses chunked `batch_write_item` (max 25 items per request) with in-memory deduplication before writing and explicit exponential-backoff retry handling for `UnprocessedItems` (raises `RuntimeError` if items remain unprocessed after max retries).
- Logs AWS `ClientError` / `BotoCoreError` with table name and error code before propagating to the Lambda handler.

## Lambda Execution & EventBridge Scheduling

- **Handler:** `data_collector.lambda_function.lambda_handler`
- **Recommended runtime:** Python 3.12+ (tested on Python 3.14)
- **IAM permissions needed (least privilege):**
  - `dynamodb:PutItem` and `dynamodb:BatchWriteItem` on `AirQualityReadings` and `AirQualityForecasts` in `ap-southeast-2`
  - CloudWatch Logs (`logs:CreateLogGroup`, `logs:CreateLogStream`, `logs:PutLogEvents`)
- **Fault isolation:** An API or DynamoDB failure for one location/kind is logged and recorded in `failures` without aborting other locations or the remaining observation/forecast task.
- **Lazy writer initialization:** When all configured locations are unconfigured, Lambda completes cleanly without opening AWS DynamoDB connections.
- **EventBridge schedule:** Configure an EventBridge rule (e.g., `rate(1 hour)` or `rate(30 minutes)`) targeting this Lambda function. Optional event override: `{"forecast_hours": 12}`.
- **Note:** This repository does **not** deploy to AWS or modify AWS resources.

## Known Limitations

1. **CPCB AQI Unresolved (Critical Dependency):**
   - Neither OpenAQ v3 nor Open-Meteo supplies verified **Indian CPCB AQI**.
   - Open-Meteo's `us_aqi` is **not** equivalent to CPCB AQI and is intentionally not mapped to `predicted_aqi`.
   - Both `aqi` (observations) and `predicted_aqi` (forecasts) remain `null` until a verified CPCB-compatible AQI source or team-validated CPCB conversion method is integrated.
   - Downstream AQI-based recommendations (Member 3 / frontend) are blocked on this dependency and should handle `null` AQI gracefully.
2. **External Station Mappings & Coordinates Unverified:**
   - All five canonical stations in `config/locations.json` are currently marked `configured: false` with `lat: null`, `lon: null`, and `openaq_location_id: null` because verified real-world mappings were not included in this workspace.
3. **Member 4 Schema Files Not Present in Workspace:**
   - No separate Member 4 schema/integration files existed in this repository snapshot, so DynamoDB table names, keys, region (`ap-southeast-2`), and attribute contracts were aligned directly with the team specification.

## Running Tests Locally

Install dependencies (for production/Lambda packaging or running with real `requests`/`boto3`/`pytest`):

```bash
pip install -r requirements.txt
```

Run the unit tests using Python's built-in `unittest` (works offline with mocked APIs and mocked DynamoDB clients, even if `requests`/`boto3` are not installed):

```bash
python -m unittest discover -s tests -v
```

If `pytest` is installed:

```bash
pytest -v
```
