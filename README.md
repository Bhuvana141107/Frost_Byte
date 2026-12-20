# ❄️ CLEAR AIR WINDOW

### Location-Aware Winter Air Quality Intelligence Platform

**Winter Hacks 2026 | Team Frost_Byte**

---

## 🌨️ About the Project

CLEAR AIR WINDOW is a location-aware air quality intelligence platform designed to help people make more informed decisions about outdoor activities during winter pollution conditions.

During winter, air pollution can vary across nearby locations and throughout the day. People planning outdoor activities may not know which nearby area has relatively better air quality or when pollution levels are expected to be comparatively lower.

CLEAR AIR WINDOW addresses this challenge by combining air-quality observations, monitoring-station comparisons, data freshness analysis and hourly forecasts.

The platform aims to identify relatively better outdoor activity windows rather than simply displaying pollution numbers.

## 🎯 Key Features

- **Air Quality Dashboard:** Displays available air-quality information and pollution indicators.
- **Nearby Station Comparison:** Compares monitoring stations based on available readings and distance.
- **Data Freshness Monitoring:** Classifies observations as Fresh, Delayed, Stale or Unknown.
- **Hourly Forecast Analysis:** Processes hourly particulate-matter forecasts.
- **Clear Air Window Recommendations:** Identifies relatively better forecast periods when sufficient data is available.
- **Location-Based Exploration:** Supports selection of different locations.
- **Data Validation:** Handles missing, invalid and outdated measurements.
- **Demo Mode:** Allows users to explore the application using clearly labelled illustrative data.

## 🏗️ System Architecture

```text
          External Data Sources
          ┌───────────────────┐
          │    OpenAQ v3      │
          │    Open-Meteo     │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │  Data Collection  │
          │     Module        │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │    AWS Lambda     │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │ Amazon DynamoDB   │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │  Python Backend   │
          │ Recommendation    │
          │     Engine        │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │  API Gateway      │
          └─────────┬─────────┘
                    |
                    v
          ┌───────────────────┐
          │ React Frontend    │
          │   Dashboard       │
          └───────────────────┘
```

The repository also contains a local integration server that connects the application modules using an in-memory data store for development and testing.

## 🛠️ Technology Stack

| Layer | Technologies |
|---|---|
| Frontend | React, TypeScript, Vite |
| Backend | Python |
| Data Collection | OpenAQ v3, Open-Meteo API |
| Database | Amazon DynamoDB |
| Serverless Computing | AWS Lambda |
| API Management | Amazon API Gateway |
| Scheduling | Amazon EventBridge |
| Monitoring | Amazon CloudWatch |
| Infrastructure | AWS CloudFormation |
| Version Control | Git, GitHub |

## 📂 Repository Structure

```text
Frost_Byte/
│
├── backend/
│   ├── src/
│   ├── tests/
│   ├── fixtures/
│   ├── requirements.txt
│   └── template.yaml
│
├── clear_air_window/
│   ├── config/
│   ├── data_collector/
│   ├── tests/
│   ├── requirements.txt
│   └── README.md
│
├── frontend/
│   ├── public/
│   ├── src/
│   │   ├── components/
│   │   ├── context/
│   │   ├── data/
│   │   ├── hooks/
│   │   ├── pages/
│   │   ├── services/
│   │   ├── types/
│   │   └── utils/
│   ├── package.json
│   └── .env.example
│
├── infrastructure/
│   ├── cloudwatch/
│   ├── dynamodb/
│   ├── iam/
│   ├── integration/
│   └── templates/
│
├── config/
│   └── stations.template.json
│
├── docs/
│   ├── FULL_APPLICATION_INTEGRATION_REPORT.md
│   ├── MEMBER4_IMPLEMENTATION.md
│   ├── MEMBER4_INTEGRATION_REPORT.md
│   ├── MEMBER4_TEAM_HANDOVER.md
│   └── MEMBER4_TEST_REPORT.md
│
├── scripts/
│   ├── validate.ps1
│   ├── deploy.ps1
│   └── verify.ps1
│
├── tests/
│   ├── database/
│   └── integration/
│
├── API_CONTRACT.md
├── .env.example
└── README.md
```

## 🚀 Getting Started

### Prerequisites

- Python 3.12 or later
- Node.js and npm
- Git
- AWS CLI (only for AWS-connected operations)

### 1. Clone the Repository

```bash
git clone https://github.com/Bhuvana141107/Frost_Byte.git
cd Frost_Byte
```

### 2. Run the Frontend

```bash
cd frontend
npm install
```

Create a local environment file using `.env.example`.

For interface exploration, retain demo mode:

```env
VITE_DEMO_MODE=true
VITE_API_BASE_URL=
```

Start the development server:

```bash
npm run dev
```

Open the local URL displayed by Vite.

### 3. Run the Backend Integration Server

The integration server uses the Member 3 backend branch as a read-only source. Fetch that branch before running it if it is not already available locally:

```bash
git fetch origin recommendation-engine
```

From the repository root:

```bash
python infrastructure/integration/local_app_server.py --seed-demo --estimate-aqi
```

The local integration server runs at:

```text
http://127.0.0.1:8000
```

It uses an in-memory data store and illustrative demo records. It does not connect to live AWS resources.

To test empty-table behaviour, run without `--seed-demo`:

```bash
python infrastructure/integration/local_app_server.py --empty
```

### 4. Data Collection Module

Navigate to the collector directory:

```bash
cd clear_air_window
pip install -r requirements.txt
```

Run its offline unit tests:

```bash
python -m unittest discover -s tests -v
```

Live collection requires verified station mappings, coordinates, an OpenAQ API key and AWS configuration.

Refer to `clear_air_window/README.md` for details.

## 🔌 API Endpoints

The unified integration layer supports the following routes:

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/health` | Check local application health |
| GET | `/air-quality` | Retrieve air-quality information |
| GET | `/stations` | Retrieve monitoring-station comparisons |
| GET | `/recommendations` | Retrieve forecast-based recommendations |
| GET | `/config/stations` | Retrieve canonical station configuration |

The integration adapter supports both the original snake_case API contract and the frontend camelCase format.

Example:

```http
GET /stations?locationId=loc-northridge&format=frontend
```

For the original API contract:

```http
GET /stations?location=Chennai
```

See [`API_CONTRACT.md`](API_CONTRACT.md) for the original API definitions and data structures.

## 🗄️ Database Design

The application is designed around two primary DynamoDB tables.

### AirQualityReadings

Stores air-quality observations.

| Attribute | Description |
|---|---|
| station_id | Canonical station identifier |
| timestamp | Observation timestamp |
| location | Location identifier |
| station_name | Station name |
| aqi | Observed AQI, if available |
| pm25 | PM2.5 concentration |
| pm10 | PM10 concentration |
| lat, lon | Verified station coordinates |

Primary key:
- Partition key: `station_id`
- Sort key: `timestamp`

### AirQualityForecasts

Stores hourly forecast records.

| Attribute | Description |
|---|---|
| location_id | Canonical location identifier |
| forecast_time | Forecast timestamp |
| updated_at | Retrieval timestamp |
| predicted_aqi | Predicted AQI, if available |
| pm25 | Forecast PM2.5 |
| pm10 | Forecast PM10 |

Primary key:
- Partition key: `location_id`
- Sort key: `forecast_time`

## 🧪 Testing and Validation

The integration report records the following local verification results:

| Check | Result |
|---|---|
| Member 2 Python tests | 39 passed |
| Member 3 Python tests | 50 passed |
| Member 4 and integration Python tests | 44 passed |
| Total Python tests reported | 133 passed |
| Frontend production build | Passed |
| Frontend lint | Passed, with 5 non-blocking warnings |
| Local HTTP smoke test | 7/7 successful responses |

These are local offline test results, not live AWS deployment tests.

### Run Infrastructure and Integration Tests

On Windows PowerShell, from the repository root:

```powershell
powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate.ps1
```

### Run Frontend Build

```bash
cd frontend
npm run build
```

### Run Frontend Lint

```bash
npm run lint
```

## 🔐 Data Reliability and Responsible Use

CLEAR AIR WINDOW follows explicit data-quality rules:

- Missing values are represented as `null`, not artificial zero values.
- Observation timestamps and forecast timestamps are handled separately.
- Data freshness is calculated from observation timestamps.
- External station identifiers are kept separate from canonical station identifiers.
- Unverified station coordinates are not fabricated.
- US AQI is not silently presented as Indian CPCB AQI.
- Estimated AQI values, when explicitly enabled, retain their provenance.
- Recommendations are comparative and do not guarantee safe outdoor conditions.

## ⚠️ Current Development Status

| Component | Status |
|---|---|
| React frontend | Implemented |
| Python backend | Implemented |
| Data collection module | Implemented; live station configuration pending |
| Recommendation engine | Implemented |
| API integration adapters | Implemented |
| DynamoDB infrastructure templates | Prepared |
| IAM and CloudWatch configuration | Prepared |
| Local integration testing | Completed as reported |
| Verified real station mappings | Implemented |
| Live AWS deployment | Implemented |
| End-to-end live data verification | Implemented |

### Important Data Limitation

The five canonical locations currently have unverified coordinates and OpenAQ location IDs. Their configurations remain disabled until real monitoring stations are verified.

OpenAQ and Open-Meteo do not directly provide verified Indian CPCB AQI in the current implementation.

The optional US EPA PM-based estimator is an estimate using 24-hour breakpoints applied to hourly concentrations. It is not an official regulatory AQI or NowCast.

## 👥 Team Frost_Byte

| Member | Responsibility |
|---|---|
| Pandeti Poojitha| Frontend Development and UI/UX |
| Chamarthi Nishitha | Data Collection and External API Integration |
| Bhuvana Rani | Backend Development and Recommendation Engine |
| Bhavana Laxmi | Database, AWS Infrastructure and Integration |

## 📌 Project Information

- **Project Name:** CLEAR AIR WINDOW
- **Hackathon:** Winter Hacks 2026
- **Team:** Frost_Byte
- **Repository:** [GitHub – Frost_Byte](https://github.com/Bhuvana141107/Frost_Byte)
- **github deployed link :** https://bhuvana141107.github.io/Frost_Byte/
- **AWS Deployed Link:** https://csij6a1df2--frost-byte.amplify.app/
---

### Know your air. Compare your surroundings. Find a relatively better window. ❄️
