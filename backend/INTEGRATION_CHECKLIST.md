# CLEAR AIR WINDOW – Backend Integration Checklist (Members 2 & 4)

This checklist aligns Member 3's backend (`GET /stations` and `GET /recommendations`) with Member 2's EventBridge data collector and Member 4's Amazon DynamoDB tables without changing `API_CONTRACT.md`.

---

## 1. DynamoDB Table & Key Verification (Member 4)

### Table 1: `AirQualityReadings`
- **Primary Key (`API_CONTRACT.md` Section 7):**
  - Partition Key: `station_id` (`String`)
  - Sort Key: `timestamp` (`String`, UTC ISO 8601 e.g. `2026-12-18T09:00:00Z`)
- **Required & Recommended Attributes:**
  - `station_id` (`String`) – Unique station ID
  - `timestamp` (`String`) – Observation timestamp in UTC ISO 8601
  - `location` (`String`) – City / area label (e.g., `"Chennai"`)
  - `aqi` (`Number` or `NULL`) – Observed AQI; omit or store `NULL` if unavailable (never `0`)
  - `pm25` (`Number` or `NULL`)
  - `pm10` (`Number` or `NULL`)
  - **Additional fields needed by Member 3 (`GET /stations`):**
    - `station_name` (`String`) – Human-readable name returned in `GET /stations` (falls back to `location` or `station_id` if absent)
    - `lat` (`Number` or `NULL`) – Station latitude for Haversine `distance_km`
    - `lon` (`Number` or `NULL`) – Station longitude for Haversine `distance_km`
- **Recommended Index (Optional Optimization):**
  - Currently `DynamoDBRepository.get_stations_with_latest_readings()` scans `AirQualityReadings` and selects the latest `timestamp` per `station_id`.
  - Adding a Global Secondary Index (`LocationIndex`: PK `location`, SK `timestamp`) will let Member 3 switch from `scan()` to `query()` when reading volume grows.

### Table 2: `AirQualityForecasts`
- **Primary Key (`API_CONTRACT.md` Section 7):**
  - Partition Key: `location_id` (`String`)
  - Sort Key: `forecast_time` (`String`, UTC ISO 8601 e.g. `2026-12-18T14:00:00Z`)
- **Required Attributes:**
  - `location_id` (`String`) – Matches the `location` query parameter passed to `GET /recommendations?location=...`
  - `forecast_time` (`String`) – Hourly forecast slot in UTC ISO 8601
  - `predicted_aqi` (`Number` or `NULL`) – Predicted AQI; omit or store `NULL` if unavailable (never `0`)
  - `pm25` (`Number` or `NULL`)
  - `pm10` (`Number` or `NULL`)
  - `updated_at` (`String`) – Forecast retrieval timestamp in UTC ISO 8601
- **Query Compatibility:**
  - `DynamoDBRepository.get_forecasts_for_location()` executes `table.query(KeyConditionExpression=Key("location_id").eq(location))` directly against `PK=location_id`.

---

## 2. Data Collector Integration Checklist (Member 2)

- [ ] **UTC ISO 8601 Timestamps:** Write all `timestamp`, `forecast_time`, and `updated_at` values in UTC ISO 8601 format (`YYYY-MM-DDTHH:MM:SSZ`).
- [ ] **Null Safety:** Store missing `aqi`, `predicted_aqi`, `pm25`, `pm10`, `lat`, or `lon` as `NULL` (or omit the attribute). Never write `0` or random fallback values.
- [ ] **Include Station Coordinates & Name:** Populate `station_name`, `lat`, and `lon` on `AirQualityReadings` items so `GET /stations` can compute Haversine `distance_km`.
- [ ] **Hourly Forecast Coverage:** Write at least 6–12 consecutive upcoming hourly entries per `location_id` in `AirQualityForecasts`, refreshing `updated_at` within `FORECAST_STALE_HOURS` (default `6` hours).
- [ ] **Consistent `location_id` Naming:** Coordinate exact `location_id` strings (e.g., `"Chennai"`, `"Ground A"`) with Member 1's frontend dropdowns/inputs.

---

## 3. Infrastructure & Deployment Checklist (Member 4 + Member 3)

- [ ] **Create DynamoDB Tables:** Provision `AirQualityReadings` and `AirQualityForecasts` in the target `AWS_REGION` (default `ap-south-1`).
- [ ] **Lambda Environment Variables (Member 3 `template.yaml`):**
  - `DATA_BACKEND=dynamodb`
  - `DYNAMODB_READINGS_TABLE=AirQualityReadings`
  - `DYNAMODB_FORECASTS_TABLE=AirQualityForecasts`
  - `AWS_REGION=<region>`
- [ ] **IAM Permissions:** Grant Member 3's Lambda execution role `dynamodb:Scan` and `dynamodb:Query` on `AirQualityReadings` and `AirQualityForecasts`.
- [ ] **CloudWatch Monitoring (Member 4):** Attach alarms/log filters to Member 3's Lambda log group for `5xx` errors and `RepositoryError` logs.
- [ ] **Verify End-to-End Without Mock Fallback:** Confirm `GET /stations` returns `404 DATA_NOT_AVAILABLE` and `GET /recommendations` returns `404 FORECAST_UNAVAILABLE` if tables are empty (never mock data), then trigger Member 2's collector and re-test both endpoints.
