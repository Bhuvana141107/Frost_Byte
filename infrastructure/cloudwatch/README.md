# CloudWatch Logging & Monitoring Configuration

## Pre-created Log Groups

CloudFormation pre-creates both Lambda execution log groups with a **14-day retention policy** (cost-conscious default; configurable via `LogRetentionDays`):

- Collector Lambda (Member 2): `/aws/lambda/clear-air-window-collector`
- Backend API Lambda (Member 3): `/aws/lambda/clear-air-window-api`

Because CloudFormation pre-creates these log groups, the Lambda execution roles only need `logs:CreateLogStream` and `logs:PutLogEvents` scoped to those exact log group ARNs (not `logs:CreateLogGroup` and not `*`).

## Secret & Sensitive Data Protection

Never log:
- AWS credentials or session tokens (`AWS_ACCESS_KEY_ID`, `AWS_SECRET_ACCESS_KEY`, `AWS_SESSION_TOKEN`)
- External air-quality API keys (`api_key`, `apikey`, `X-Api-Key`, `Authorization`)
- Full HTTP request headers or raw `os.environ`
- Full external API response payloads (log only metadata such as `station_id`, `location`, `timestamp`, `written_count`, `skipped_count`, `error_code`, and `duration_ms`)

## Alarms Included (8 Alarms — Within CloudWatch Free Tier of 10)

1. `clear-air-window-collector-errors-<env>`: Fires when Member 2 collector Lambda has >= 1 error in 5 minutes.
2. `clear-air-window-collector-throttles-<env>`: Fires when collector Lambda is throttled (>= 1 throttle in 5 minutes).
3. `clear-air-window-api-errors-<env>`: Fires when Member 3 API Lambda has >= 1 error in 5 minutes.
4. `clear-air-window-api-throttles-<env>`: Fires when API Lambda is throttled (>= 1 throttle in 5 minutes).
5. `clear-air-window-api-repository-errors-<env>`: Metric filter alarm matching `Repository failure`, `RepositoryError`, or `AccessDeniedException` in API Lambda logs (aligns with Member 3's `logger.error("Repository failure: %s", exc)` in `backend/src/lambda_handler.py`).
6. `clear-air-window-collector-write-errors-<env>`: Metric filter alarm matching `ERROR`, `AccessDeniedException`, `ValidationError`, or `ClientError` in Member 2 collector Lambda logs.
7. `clear-air-window-readings-throttles-<env>`: Fires on DynamoDB `ThrottledRequests` >= 1 for `AirQualityReadings`.
8. `clear-air-window-forecasts-throttles-<env>`: Fires on DynamoDB `ThrottledRequests` >= 1 for `AirQualityForecasts`.

## Monitoring Recommendations Beyond MVP

- Add an EventBridge dead-letter queue (SQS) for failed scheduled collector invocations once Member 2 deploys the collector Lambda.
- Add a CloudWatch Logs Insights saved query to inspect API latency and `404 DATA_NOT_AVAILABLE` / `FORECAST_UNAVAILABLE` spikes.
- If `AlarmEmail` is set during deployment, confirm the SNS subscription email sent by AWS to receive alarm notifications.
