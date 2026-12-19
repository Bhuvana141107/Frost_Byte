# CLEAR AIR WINDOW — Member 4 Test Report

**Date:** 2026-12-19  
**Environment:** Windows 11, Python 3.14.0 (stdlib `unittest`), PowerShell 5.1  
**Branch:** `database-integration`  
**Execution Command:** `powershell -NoProfile -ExecutionPolicy Bypass -File scripts/validate.ps1`

> [!IMPORTANT]
> **Local vs. Live AWS Test Distinction**  
> All test results below are **LOCAL offline tests** using local fakes/mocks (`tests/database/fake_dynamodb.py` and `_FakeLowLevelDynamoClient` inside `test_client_and_logger.py`). **Zero live AWS tests or deployments have been executed** because `clearair-window` authentication is currently blocked by the AWS multi-session/new-account redirect.

---

## 1. Local Offline Validation Summary (Latest Run)

- **JSON Syntax Validation:** **11 / 11 passed** (table schemas, optional GSI spec, IAM trust & least-privilege policies, CloudWatch logging config, standalone alarms template, master CloudFormation template, `ap-southeast-2` parameters).
- **PowerShell Syntax Validation (`Parser::ParseFile`):** **3 / 3 passed** (`scripts/validate.ps1`, `scripts/deploy.ps1`, `scripts/verify.ps1`).
- **Hardcoded Secret / Private Key Scan:** **32 / 32 files scanned, 0 matches found**.
- **Python Automated Test Suite:** **28 passed, 0 failed, 0 skipped** (`0.389s`).
- **Live AWS / Server-Side CloudFormation Validation:** **Not yet run** (requires active `clearair-window` session).

---

## 2. Phase 3 Additions Covered by This Run

- **DynamoDB Runtime Writer Adapter** (`infrastructure/dynamodb/client.py`): Least-privilege `DynamoDBWriter` (`PutItem` / `BatchWriteItem` only) with lazy `boto3` import, validation via `validators.py`, insert-only `ConditionExpression` option, 25-item batch chunking, duplicate detection or explicit deduplication, bounded `UnprocessedItems` backoff retry, and typed errors (`DatabaseError`, `PermissionDeniedError`, `DuplicateRecordError`, `ThrottlingError`, `ServiceUnavailableError`).
- **Structured CloudWatch JSON Logging** (`infrastructure/cloudwatch/logger.py`): `StructuredJsonLogger` emitting single-line JSON matching `infrastructure/cloudwatch/logging-config.json` (`timestamp`, `level`, `service`, `request_id`, `event`, `status`), `LOG_LEVEL` filtering, and `sanitize_message()` scrubbing `Bearer`, `AKIA`/`ASIA`, and key/token patterns inside exception strings.
- **Recursive Secret Redaction** (`infrastructure/dynamodb/validators.py`): Updated `redact_log_record()` with `_redact_value()` to recurse into nested `dict`, `list`, and `tuple` structures.
- **`CollectorWriteErrorsAlarm` & Metric Alignment** (`infrastructure/templates/clear-air-window-infra.template.json`, `infrastructure/cloudwatch/logging-config.json`): Added `CollectorWriteErrorsAlarm` targeting `ClearAirWindow/Application` / `CollectorWriteErrors-${Environment}` (8 total alarms in the master template, within CloudWatch's 10-alarm free tier) and aligned metric names in `logging-config.json`.

---

## 3. Detailed Test Matrix (28 Local Tests — All Passed)

### A. Database Writer, Structured Logger & Alarm Alignment (`tests/database/test_client_and_logger.py` — 9 passed)

| Test Function | Covers | Local | Live AWS |
|---|---|---|---|
| `test_put_reading_overwrite_and_insert_only` | `PutItem` overwrite, explicit `NULL`, insert-only `ConditionExpression`, `DuplicateRecordError`, structured log output | PASS | Not run |
| `test_put_forecast_insert_only_and_null_handling` | Forecast insert-only write, `predicted_aqi: NULL`, duplicate rejection | PASS | Not run |
| `test_validation_error_never_calls_dynamodb` | Invalid timestamp rejected before calling DynamoDB | PASS | Not run |
| `test_batch_chunks_over_25_items` | 30 readings chunked across 2 `BatchWriteItem` calls (25 + 5) | PASS | Not run |
| `test_batch_duplicate_rejection_and_explicit_deduplication` | Rejects duplicates by default (`deduplicate=False`); keeps latest when `deduplicate=True` | PASS | Not run |
| `test_batch_retries_unprocessed_items_and_reports_exhaustion` | Retries `UnprocessedItems` with backoff and reports leftovers after max retries | PASS | Not run |
| `test_error_translation_for_aws_failure_modes` | Maps `AccessDeniedException`, throttling, connection/outage, conditional failure, and generic errors | PASS | Not run |
| `test_recursive_list_redaction_and_structured_logger` | Nested dict/list/tuple redaction, `DEBUG` suppression, required JSON fields, `Bearer`/key sanitization | PASS | Not run |
| `test_collector_write_errors_alarm_and_logging_config_alignment` | Verifies `CollectorWriteErrorsAlarm`, `logging-config.json` metric match, and 8 total alarms (≤ 10 free tier) | PASS | Not run |

### B. Schema Validation, IAM, CloudFormation & Error Cases (`tests/database/test_dynamodb_and_validation.py` — 13 passed)

| # | Scenario | Test Function | Local | Live AWS |
|---|---|---|---|---|
| 1 | Empty DynamoDB tables | `test_01_empty_dynamodb_tables` | PASS | Not run |
| 2 | Valid observation writes | `test_02_valid_observation_write` | PASS | Not run |
| 3 | Valid forecast writes | `test_03_valid_forecast_write` | PASS | Not run |
| 4 | Missing optional attributes | `test_04_missing_optional_attributes_become_explicit_nulls` | PASS | Not run |
| 5 | Explicit null measurements | `test_05_explicit_null_measurements_preserved` | PASS | Not run |
| 6 | Invalid timestamps | `test_06_invalid_timestamps_rejected` | PASS | Not run |
| 7 | Duplicate records | `test_07_duplicate_records_behavior` | PASS | Not run |
| 8 | Incorrect location IDs & case hint | `test_08_incorrect_location_ids_rejected` | PASS | Not run |
| 9 | Missing AQI preserved as `NULL` | `test_09_missing_aqi_preserved_as_null` | PASS | Not run |
| 10 | Incorrect attribute data types | `test_10_incorrect_attribute_data_types_rejected` | PASS | Not run |
| 11 | Insufficient IAM permissions | `test_11_insufficient_iam_permissions` | PASS | Not run |
| 12 | DynamoDB unavailable | `test_12_dynamodb_unavailable` | PASS | Not run |
| B1 | CFN refs, double-`:*` regression guard, KeySchemas, params, `aqi=0`, redaction | `test_cloudformation_template_and_redaction` | PASS | Not run |

### C. Member 3 Backend Integration (`tests/integration/test_member3_integration.py` — 6 passed)

Loads Member 3's unmodified backend read-only from `origin/recommendation-engine` via `git archive`.

| # | Scenario | Test Function | Local | Live AWS |
|---|---|---|---|---|
| 13a | `/stations` empty table (`404 DATA_NOT_AVAILABLE`) | `test_13_stations_empty_table_returns_404` | PASS | Not run |
| 13b | `/stations` history, pagination, nulls, Haversine & exact contract keys | `test_13_stations_integration_with_history_and_nulls` | PASS | Not run |
| 13c | `/stations` IAM denied & outage (`500 INTERNAL_ERROR`) | `test_13_stations_handles_iam_denied_and_outage` | PASS | Not run |
| 14a | `/recommendations` empty table (`404 FORECAST_UNAVAILABLE`) | `test_14_recommendations_empty_table_returns_404` | PASS | Not run |
| 14b | `/recommendations` exact `Query`, case-insensitive `Scan` fallback, nulls & contract keys | `test_14_recommendations_integration_query_and_nulls` | PASS | Not run |
| 14c | `/recommendations` IAM denied & outage (`500 INTERNAL_ERROR`) | `test_14_recommendations_handles_iam_denied_and_outage` | PASS | Not run |

---

## 4. Notable Findings Caught & Fixed Across Runs

1. **Role separation caught during initial integration run:** Seeded test items under the Collector role (`PutItem`/`BatchWriteItem`) before switching to the API role (`Scan`/`Query`).
2. **PowerShell array parameter bug fixed:** Fixed `Select-String -Path` nested array handling in `scripts/validate.ps1`.
3. **CloudFormation `LogGroup.Arn` double `:*` bug fixed:** Replaced `${CollectorLogGroup.Arn}:*` / `${ApiLogGroup.Arn}:*` with `{"Fn::GetAtt": [..., "Arn"]}` since `LogGroup.Arn` already ends in `:*`.
4. **Script & validator hardening:** Added `-DryRun` and `TargetRegion` validation in `scripts/deploy.ps1`, `$LASTEXITCODE` checks in `scripts/verify.ps1`, PowerShell parse checks + full-repo secret scan in `scripts/validate.ps1`, and `.strip()` in `detect_duplicate_keys()`.
5. **Test secret-pattern false positive fixed:** Replaced AWS's literal example key string inside `test_client_and_logger.py` with a dynamically constructed test key (`"AKIA" + "TESTKEY012345678"`) so static secret scanners report 0 matches across all 32 files.
6. **Expected error logs:** Tests `13c` and `14c` emit `ERROR:src.lambda_handler:Repository failure: ...`, matching the CloudWatch `ApiRepositoryErrorMetricFilter` pattern.

---

## 5. Pending Live AWS Validation (After Authentication Is Restored)

1. Confirm identity: `aws sts get-caller-identity --profile clearair-window --region ap-southeast-2` (must match Pooji1107's `New Project`).
2. Server-side validation (dry-run): `powershell -ExecutionPolicy Bypass -File scripts/deploy.ps1 -Profile clearair-window -Region ap-southeast-2 -DryRun`.
3. Deploy stack only after explicit approval (`-ExecuteChangeSet` + typing `DEPLOY`).
4. Post-deployment read-only verification via `scripts/verify.ps1`.
5. Live empty-table API checks (`404 DATA_NOT_AVAILABLE`, `404 FORECAST_UNAVAILABLE`).
6. Live end-to-end test: Member 2 collector write → DynamoDB → Member 3 API read → CloudWatch log groups, metric filters, and 8 alarms.
7. Negative IAM test verifying API role cannot call `PutItem` and Collector role cannot call `Scan`.

---

## 6. Pending Integration Dependencies on Other Team Members

- **Member 1 (`origin/frontend`):** Branch is currently empty; coordinate the final list of exact `location` / `location_id` strings for dropdowns and queries.
- **Member 2 (`origin/data-collection`):** Branch is currently empty; once pushed, verify real collector payloads, EventBridge schedule, `station_name`/`lat`/`lon` presence, secret storage (Secrets Manager / SSM), and integration with `DynamoDBWriter` + `StructuredJsonLogger`.
- **Member 3 (`origin/recommendation-engine`):**
  - `backend/src/config.py` and `backend/INTEGRATION_CHECKLIST.md` still default `AWS_REGION` to `ap-south-1` (project targets `ap-southeast-2`; coordinate update, though Lambda overrides it at runtime).
  - `backend/template.yaml` still uses broad SAM `DynamoDBReadPolicy`; coordinate attaching Member 4's least-privilege `ApiLambdaRoleArn` output instead.
