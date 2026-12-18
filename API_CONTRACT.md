# CLEAR AIR WINDOW
## API CONTRACT

**Project:** Winter Air Quality Intelligence System  
**Purpose:** Define common API endpoints, JSON response formats and data structures for all four team members.

---

# 1. TECHNOLOGY STACK

| Component | Technology |
|---|---|
| Frontend | React + Vite |
| Backend | Python |
| API Communication | AWS API Gateway |
| Cloud Functions | AWS Lambda |
| Database | Amazon DynamoDB |
| Automation | Amazon EventBridge |
| Hosting | AWS Amplify |

# 2. TEAM RESPONSIBILITIES

| Member | Responsibility |
|---|---|
| Member 1 | Frontend, UI/UX and AWS Amplify |
| Member 2 | Data collection, external APIs, Lambda and EventBridge |
| Member 3 | Station comparison, recommendation engine, Lambda and API Gateway |
| Member 4 | DynamoDB, CloudWatch, integration and testing |

# 3. API BASE URL

During development:

`http://localhost:8000`

After AWS deployment:

`API_GATEWAY_BASE_URL`

The actual AWS API Gateway URL will replace this placeholder.

All endpoints must return JSON responses.

# 4. API ENDPOINTS

## API 1: GET /air-quality

**Owner:** Member 2

**Purpose:** Retrieve the latest available air-quality information for a selected location.

### Sample Response

```json
{
  "success": true,
  "location": "Chennai",
  "station_name": "Station A",
  "aqi": 112,
  "pm25": 45.0,
  "pm10": 78.0,
  "timestamp": "2026-12-18T09:00:00Z",
  "data_age_minutes": 10,
  "freshness": "Fresh"
}
```

### Field descriptions

| Field | Data type | Description |
|---|---|---|
| success | Boolean | Request status |
| location | String | Selected location |
| station_name | String | Monitoring station |
| aqi | Number/null | AQI value |
| pm25 | Number/null | PM2.5 concentration |
| pm10 | Number/null | PM10 concentration |
| timestamp | String | Observation timestamp in UTC |
| data_age_minutes | Number/null | Age of observation |
| freshness | String | Fresh, Delayed, Stale or Unknown |

---

## API 2: GET /stations

**Owner:** Member 3

**Purpose:** Retrieve and compare nearby air-quality monitoring stations.

### Sample Response

```json
{
  "success": true,
  "location": "Chennai",
  "stations": [
    {
      "station_id": "ST001",
      "station_name": "Station A",
      "aqi": 112,
      "distance_km": 2.4,
      "freshness": "Fresh",
      "timestamp": "2026-12-18T09:00:00Z"
    },
    {
      "station_id": "ST002",
      "station_name": "Station B",
      "aqi": 145,
      "distance_km": 4.1,
      "freshness": "Delayed",
      "timestamp": "2026-12-18T08:00:00Z"
    }
  ]
}
```

### Field descriptions

| Field | Data type | Description |
|---|---|---|
| station_id | String | Unique station identifier |
| station_name | String | Station name |
| aqi | Number/null | Latest available AQI |
| distance_km | Number/null | Distance from selected location |
| freshness | String | Reading freshness |
| timestamp | String/null | Observation timestamp |

---

## API 3: GET /recommendations

**Owner:** Member 3

**Purpose:** Identify relatively better time windows using hourly air-quality forecasts.

### Sample Response

```json
{
  "success": true,
  "location": "Ground A",
  "recommended_window": {
    "start": "09:00",
    "end": "10:00"
  },
  "forecast_aqi": 110,
  "assessment": "Relatively better",
  "reason": "Predicted pollution levels are lower than surrounding hours.",
  "forecast_updated_at": "2026-12-18T08:00:00Z"
}
```

### Field descriptions

| Field | Data type | Description |
|---|---|---|
| location | String | Selected ground/location |
| recommended_window | Object | Suggested time interval |
| start | String | Starting time |
| end | String | Ending time |
| forecast_aqi | Number/null | Predicted AQI |
| assessment | String | Relative air-quality assessment |
| reason | String | Explanation of recommendation |
| forecast_updated_at | String | Forecast retrieval timestamp |

---

# 5. ERROR RESPONSE FORMAT

All API errors must follow this common structure.

### Sample Error Response

```json
{
  "success": false,
  "error": {
    "code": "DATA_NOT_AVAILABLE",
    "message": "Air-quality information is currently unavailable."
  }
}
```

Possible error codes:

| Error code | Meaning |
|---|---|
| DATA_NOT_AVAILABLE | No available readings |
| INVALID_LOCATION | Invalid location |
| API_FAILURE | External API failure |
| INTERNAL_ERROR | Backend processing error |
| FORECAST_UNAVAILABLE | Forecast information unavailable |

Use appropriate HTTP status codes, such as 400 for invalid requests, 404 for missing resources and 500 for server errors.

---

# 6. COMMON DATA RULES

All four members must follow these rules.

1. Use the exact JSON field names defined in this document.
2. Use UTC timestamps in ISO 8601 format.
3. Use numbers for AQI and pollutant measurements.
4. Use null when information is unavailable.
5. Never replace missing readings with random values or zero.
6. Clearly distinguish observed readings from forecast values.
7. Display the observation timestamp and data freshness.
8. Do not present stale readings as current readings.
9. Recommendations must be based on available forecast data.
10. Recommendations indicate relatively better conditions, not guaranteed safe outdoor conditions.

# 7. DATABASE INFORMATION

**Database owner:** Member 4

Amazon DynamoDB will store the following information.

### Table 1: AirQualityReadings

| Attribute | Description |
|---|---|
| station_id | Monitoring station ID |
| timestamp | Observation timestamp |
| location | Station location |
| aqi | AQI value, if available |
| pm25 | PM2.5 concentration |
| pm10 | PM10 concentration |

Suggested primary key:
- Partition key: station_id
- Sort key: timestamp

### Table 2: AirQualityForecasts

| Attribute | Description |
|---|---|
| location_id | Location identifier |
| forecast_time | Forecast time |
| predicted_aqi | Predicted AQI |
| pm25 | Forecast PM2.5 |
| pm10 | Forecast PM10 |
| updated_at | Forecast retrieval timestamp |

Suggested primary key:
- Partition key: location_id
- Sort key: forecast_time

The database owner should coordinate the final schema with Members 2 and 3 before creating the tables.

# 8. AWS INTEGRATION

| AWS Service | Responsibility |
|---|---|
| AWS Amplify | Host React frontend |
| AWS Lambda | Process backend operations |
| Amazon DynamoDB | Store air-quality readings and forecasts |
| Amazon EventBridge | Schedule automatic data collection |
| Amazon API Gateway | Expose backend API endpoints |
| Amazon CloudWatch | Monitor Lambda execution and errors |

# 9. DEVELOPMENT RULES

1. Each member must work on their assigned GitHub branch.
2. Do not directly modify another member's module without coordination.
3. Follow the JSON response formats defined above.
4. Test individual modules before integration.
5. Commit and push code regularly.
6. Create pull requests before merging into main.
7. Update this document only when all affected members agree.

# 10. FINAL INTEGRATION FLOW

Frontend (React)
       |
       v
AWS Amplify
       |
       v
API Gateway
       |
       v
AWS Lambda
       |
       v
Amazon DynamoDB

Automated data collection:

Amazon EventBridge
       |
       v
AWS Lambda
       |
       v
External Air Quality APIs
       |
       v
Amazon DynamoDB

Amazon CloudWatch monitors backend execution.

---

**END OF API CONTRACT**
