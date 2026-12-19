# CLEAR AIR WINDOW — Member 4 Implementation Guide

**Owner:** Member 4 (DynamoDB, IAM, CloudWatch, Integration & Testing)  
**Branch:** `database-integration`  
**Target AWS Project:** `New Project` (owned by `Pooji1107`)  
**Target AWS Region:** `ap-southeast-2`  
**AWS CLI Profile:** `clearair-window` (CLI v2.44.3, Windows 11)  
**Deployment Status:** **NOT DEPLOYED YET** (blocked on AWS multi-session/new-account browser login redirect; no AWS resources have been created, modified, or deleted).

---

## 1. Deliverables Overview

| Area | File(s) | Purpose |
|---|---|---|
| DynamoDB Schemas | `infrastructure/dynamodb/air_quality_readings.schema.json`, `air_quality_forecasts.schema.json` | CLI-compatible table specs matching `API_CONTRACT.md` Section 7 |
| Optional GSI | `infrastructure/dynamodb/location_index.optional.json` | `LocationIndex` (PK `location`, SK `timestamp`), disabled by default |
| Data Validators & Writer | `infrastructure/dynamodb/validators.py`, `client.py` | Strict UTC ISO 8601, nullable numeric validation, `{"NULL": true}` serializer, recursive secret redactor, and least-privilege `DynamoDBWriter` (25-item chunking, duplicate guard, `UnprocessedItems` retry, error translation) |
| IAM Policies | `infrastructure/iam/collector-lambda-*.json`, `api-lambda-*.json`, `deployment-operator-permissions.md` | Least-privilege execution roles (no IAM users, no access keys, no wildcard DynamoDB resources) |
| CloudWatch | `infrastructure/cloudwatch/logging-config.json`, `logger.py`, `monitoring-alarms.template.json`, `README.md` | 14-day retention, structured JSON logger with recursive redaction, metric filters, 8 free-tier alarms in master template (6 in standalone alarms template) |
| CloudFormation | `infrastructure/templates/clear-air-window-infra.template.json`, `parameters.ap-southeast-2.json` | Unified parameterized IaC stack (`PAY_PER_REQUEST`, encryption at rest, PITR, `DeletionPolicy: Retain`, outputs) |
| Automation Scripts | `scripts/validate.ps1`, `scripts/deploy.ps1`, `scripts/verify.ps1` | Offline validation, gated deployment with `sts get-caller-identity` check, read-only verification |
| Config Example | `.env.example` | Non-secret environment variables for `ap-southeast-2` |
| Tests | `tests/database/`, `tests/integration/` | 19 local unit & integration tests (scenarios 1–14 + CFN/IAM/redaction checks) |

---

## 2. DynamoDB Design Summary

- **`AirQualityReadings`**: PK `station_id` (`S`), SK `timestamp` (`S`). Stores `station_id`, `timestamp`, `station_name`, `location`, `lat`, `lon`, `aqi`, `pm25`, `pm10`.
- **`AirQualityForecasts`**: PK `location_id` (`S`), SK `forecast_time` (`S`). Stores `location_id`, `forecast_time`, `predicted_aqi`, `pm25`, `pm10`, `updated_at`.
- **Billing:** `PAY_PER_REQUEST` (on-demand; `$0` when idle, cost-conscious for a student hackathon).
- **Encryption at Rest:** `SSESpecification.SSEEnabled = true` (AWS-owned KMS key, no extra KMS monthly fee).
- **Backups / Protection:** `PointInTimeRecoveryEnabled = true` (toggleable via parameter) and `DeletionPolicy: Retain` / `UpdateReplacePolicy: Retain`.
- **Optional `LocationIndex` GSI:** Controlled by `CreateLocationIndex` (default `"false"`). See `docs/MEMBER4_INTEGRATION_REPORT.md` for full rationale.

---

## 3. Deployment Instructions (DO NOT RUN UNTIL APPROVED)

When AWS authentication for `clearair-window` is restored:

### Step 1 — Mandatory Identity Verification

```powershell
aws sts get-caller-identity --profile clearair-window --region ap-southeast-2
```

Confirm the returned `Account` and `Arn` belong to **Pooji1107's** intended project (`New Project`). Do not deploy if it points to another account.

### Step 2 — Dry Run (Template Validation Only)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/deploy.ps1 -Profile clearair-window -Region ap-southeast-2 -DryRun
```

### Step 3 — Deploy Stack (Requires Explicit `DEPLOY` Confirmation)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/deploy.ps1 `
    -Profile clearair-window `
    -Region ap-southeast-2 `
    -ExecuteChangeSet
```

### Step 4 — Verify Deployed Resources (Read-Only)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/verify.ps1 -Profile clearair-window -Region ap-southeast-2
```

### Step 5 — Rollback / Cleanup Instructions

If deployment needs to be rolled back:

```powershell
aws cloudformation delete-stack `
    --stack-name clear-air-window-infra-dev `
    --profile clearair-window `
    --region ap-southeast-2
```

> **Data Safety Note:** Both DynamoDB tables have `DeletionPolicy: Retain`, so `delete-stack` removes IAM roles, log groups, metric filters, and alarms while **preserving historical air-quality data**. To remove the tables intentionally, delete them explicitly only after confirming backups are no longer needed.

---

## 4. Required AWS Operator Permissions

See [`infrastructure/iam/deployment-operator-permissions.md`](../infrastructure/iam/deployment-operator-permissions.md) for the exact minimum IAM actions needed by the deploying operator (`cloudformation:*` on the stack, `dynamodb:CreateTable`/`UpdateTable`/`DescribeTable`, `iam:CreateRole`/`PutRolePolicy` for the two Lambda roles, `logs:CreateLogGroup`/`PutRetentionPolicy`/`PutMetricFilter`, `cloudwatch:PutMetricAlarm`). No root credentials or IAM users should ever be created.
