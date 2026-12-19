# Local offline validation script for Member 4 infrastructure & tests.
# Does NOT require AWS credentials and does NOT modify or deploy any AWS resources.

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

Write-Host "=== CLEAR AIR WINDOW - Member 4 Local Validation ===" -ForegroundColor Cyan

# 1. Validate all JSON files parse cleanly
$JsonFiles = @(
    "infrastructure/dynamodb/air_quality_readings.schema.json",
    "infrastructure/dynamodb/air_quality_forecasts.schema.json",
    "infrastructure/dynamodb/location_index.optional.json",
    "infrastructure/iam/collector-lambda-trust-policy.json",
    "infrastructure/iam/collector-lambda-policy.json",
    "infrastructure/iam/api-lambda-trust-policy.json",
    "infrastructure/iam/api-lambda-policy.json",
    "infrastructure/cloudwatch/logging-config.json",
    "infrastructure/cloudwatch/monitoring-alarms.template.json",
    "infrastructure/templates/clear-air-window-infra.template.json",
    "infrastructure/templates/parameters.ap-southeast-2.json"
)

foreach ($File in $JsonFiles) {
    if (-not (Test-Path $File)) {
        throw "Missing required file: $File"
    }
    Get-Content -Raw -Path $File | ConvertFrom-Json | Out-Null
    Write-Host "[OK] JSON valid: $File" -ForegroundColor Green
}

# 2. Parse-check all PowerShell scripts
$PsScripts = @("scripts/validate.ps1", "scripts/deploy.ps1", "scripts/verify.ps1")
foreach ($Script in $PsScripts) {
    $ParseErrors = $null
    [System.Management.Automation.Language.Parser]::ParseFile((Resolve-Path $Script), [ref]$null, [ref]$ParseErrors) | Out-Null
    if ($ParseErrors) {
        throw "PowerShell syntax error in ${Script}: $($ParseErrors[0].Message)"
    }
    Write-Host "[OK] PowerShell syntax valid: $Script" -ForegroundColor Green
}

# 3. Check no hardcoded AWS access key / private key patterns exist in ANY repo file
$KeyPattern = "(AKIA[0-9A-Z]{16}|ASIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY-----|ghp_[A-Za-z0-9]{36}|xoxb-[A-Za-z0-9-]+)"
$AllFiles = Get-ChildItem -Recurse -File | Where-Object { $_.FullName -notmatch '\\\.git\\' -and $_.FullName -notmatch '\\__pycache__\\' } | Select-Object -ExpandProperty FullName
$MatchesFound = Select-String -Path $AllFiles -Pattern $KeyPattern -ErrorAction SilentlyContinue
if ($MatchesFound) {
    throw "Potential hardcoded secret detected: $MatchesFound"
}
Write-Host "[OK] No hardcoded AWS access keys or private keys found across $($AllFiles.Count) files" -ForegroundColor Green

# 4. Verify Python test suite (database + integration tests)
Write-Host "`nRunning Python unittest suite..." -ForegroundColor Cyan
python -m unittest discover -s tests -p "test_*.py" -v
if ($LASTEXITCODE -ne 0) {
    throw "Unit/integration tests failed with exit code $LASTEXITCODE"
}

Write-Host "`n[PASS] All local offline validations succeeded." -ForegroundColor Green
Write-Host "NOTE: CloudFormation server-side validation requires active AWS credentials." -ForegroundColor Yellow
