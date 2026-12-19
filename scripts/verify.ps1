# Read-only post-deployment verification script for CLEAR AIR WINDOW (Member 4).

param(
    [string]$Profile = "clearair-window",
    [string]$Region = "ap-southeast-2",
    [string]$StackName = "clear-air-window-infra-dev",
    [string]$ReadingsTable = "AirQualityReadings",
    [string]$ForecastsTable = "AirQualityForecasts"
)

$ErrorActionPreference = "Stop"

function Invoke-AwsChecked {
    param([string[]]$ArgsList)
    & aws @ArgsList
    if ($LASTEXITCODE -ne 0) {
        throw "AWS CLI command failed with exit code ${LASTEXITCODE}: aws $($ArgsList -join ' ')"
    }
}

Write-Host "=== CLEAR AIR WINDOW - AWS Verification (Read-Only) ===" -ForegroundColor Cyan

Write-Host "`n[1/6] Caller Identity" -ForegroundColor Cyan
Invoke-AwsChecked @("sts", "get-caller-identity", "--profile", $Profile, "--region", $Region, "--output", "json")

Write-Host "`n[2/6] CloudFormation Stack Status" -ForegroundColor Cyan
Invoke-AwsChecked @(
    "cloudformation", "describe-stacks",
    "--stack-name", $StackName,
    "--profile", $Profile,
    "--region", $Region,
    "--query", "Stacks[0].{Status:StackStatus,Outputs:Outputs}",
    "--output", "json"
)

Write-Host "`n[3/6] DynamoDB Tables & Key Schemas" -ForegroundColor Cyan
foreach ($Table in @($ReadingsTable, $ForecastsTable)) {
    Write-Host "--- $Table ---"
    Invoke-AwsChecked @(
        "dynamodb", "describe-table",
        "--table-name", $Table,
        "--profile", $Profile,
        "--region", $Region,
        "--query", "Table.{Name:TableName,Status:TableStatus,KeySchema:KeySchema,BillingMode:BillingModeSummary.BillingMode,SSE:SSEDescription.Status,ItemCount:ItemCount,GSIs:GlobalSecondaryIndexes[].IndexName}",
        "--output", "json"
    )
    Invoke-AwsChecked @(
        "dynamodb", "describe-continuous-backups",
        "--table-name", $Table,
        "--profile", $Profile,
        "--region", $Region,
        "--query", "ContinuousBackupsDescription.PointInTimeRecoveryDescription",
        "--output", "json"
    )
}

Write-Host "`n[4/6] IAM Execution Roles" -ForegroundColor Cyan
foreach ($Role in @("clear-air-window-collector-role-dev", "clear-air-window-api-role-dev")) {
    Invoke-AwsChecked @("iam", "get-role", "--role-name", $Role, "--profile", $Profile, "--query", "Role.{Name:RoleName,Arn:Arn}", "--output", "json")
}

Write-Host "`n[5/6] CloudWatch Log Groups" -ForegroundColor Cyan
Invoke-AwsChecked @(
    "logs", "describe-log-groups",
    "--log-group-name-prefix", "/aws/lambda/clear-air-window",
    "--profile", $Profile,
    "--region", $Region,
    "--query", "logGroups[].{Name:logGroupName,RetentionInDays:retentionInDays}",
    "--output", "table"
)

Write-Host "`n[6/6] CloudWatch Alarms" -ForegroundColor Cyan
Invoke-AwsChecked @(
    "cloudwatch", "describe-alarms",
    "--alarm-name-prefix", "clear-air-window-",
    "--profile", $Profile,
    "--region", $Region,
    "--query", "MetricAlarms[].{Name:AlarmName,State:StateValue,Metric:MetricName}",
    "--output", "table"
)
