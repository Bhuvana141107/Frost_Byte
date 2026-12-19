# Safe AWS CloudFormation deployment script for CLEAR AIR WINDOW (Member 4).
# Enforces sts get-caller-identity verification and explicit human confirmation
# before executing any AWS write operation.

param(
    [string]$Profile = "clearair-window",
    [string]$Region = "ap-southeast-2",
    [string]$StackName = "clear-air-window-infra-dev",
    [string]$ParametersFile = "infrastructure/templates/parameters.ap-southeast-2.json",
    [switch]$DryRun,
    [switch]$ExecuteChangeSet
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$TemplateFile = "infrastructure/templates/clear-air-window-infra.template.json"

if ($DryRun -and $ExecuteChangeSet) {
    throw "Cannot pass both -DryRun and -ExecuteChangeSet."
}

# Validate TargetRegion parameter matches requested -Region
$ParamsJson = Get-Content -Raw -Path $ParametersFile | ConvertFrom-Json
$TargetRegionParam = ($ParamsJson | Where-Object { $_.ParameterKey -eq "TargetRegion" }).ParameterValue
if ($TargetRegionParam -and $TargetRegionParam -ne $Region) {
    throw "Region mismatch: -Region '$Region' does not match TargetRegion '$TargetRegionParam' in $ParametersFile."
}

Write-Host "=== CLEAR AIR WINDOW - Deployment Preflight ===" -ForegroundColor Cyan
Write-Host "Profile : $Profile"
Write-Host "Region  : $Region"
Write-Host "Stack   : $StackName"
Write-Host "Template: $TemplateFile"
Write-Host "Params  : $ParametersFile"

# Step 1: Verify AWS caller identity first (MANDATORY GATE)
Write-Host "`n[1/4] Verifying AWS identity via sts get-caller-identity..." -ForegroundColor Cyan
$IdentityJson = aws sts get-caller-identity --profile $Profile --region $Region --output json
if ($LASTEXITCODE -ne 0) {
    Write-Host "[BLOCKED] AWS authentication is not active for profile '$Profile'." -ForegroundColor Red
    Write-Host "No AWS resources were created or modified." -ForegroundColor Yellow
    exit 1
}
Write-Host $IdentityJson

# Step 2: Validate CloudFormation template server-side (read-only)
Write-Host "`n[2/4] Validating CloudFormation template with AWS..." -ForegroundColor Cyan
aws cloudformation validate-template `
    --template-body "file://$TemplateFile" `
    --profile $Profile `
    --region $Region | Out-Null
if ($LASTEXITCODE -ne 0) {
    throw "CloudFormation template validation failed."
}
Write-Host "[OK] CloudFormation template validated by AWS." -ForegroundColor Green

if (-not $ExecuteChangeSet) {
    Write-Host "`n[DRY RUN COMPLETE] Pass -ExecuteChangeSet only after confirming the AccountId/ARN above belongs to Pooji1107's intended project." -ForegroundColor Yellow
    exit 0
}

# Step 3: Explicit human approval prompt
$Confirm = Read-Host "`nConfirm the AWS identity above is Pooji1107's intended project in $Region and deploy '$StackName'? Type DEPLOY to continue"
if ($Confirm -ne "DEPLOY") {
    Write-Host "[ABORTED] Deployment cancelled by user. No changes applied." -ForegroundColor Yellow
    exit 0
}

# Step 4: Deploy CloudFormation stack
Write-Host "`n[3/4] Deploying CloudFormation stack '$StackName'..." -ForegroundColor Cyan
aws cloudformation deploy `
    --stack-name $StackName `
    --template-file $TemplateFile `
    --parameter-overrides "file://$ParametersFile" `
    --capabilities CAPABILITY_NAMED_IAM `
    --profile $Profile `
    --region $Region `
    --no-fail-on-empty-changeset
if ($LASTEXITCODE -ne 0) {
    throw "CloudFormation deploy failed."
}

Write-Host "`n[4/4] Stack outputs:" -ForegroundColor Cyan
aws cloudformation describe-stacks `
    --stack-name $StackName `
    --profile $Profile `
    --region $Region `
    --query "Stacks[0].Outputs" `
    --output table

Write-Host "`n[DONE] Deployment complete. Run scripts/verify.ps1 to verify resources." -ForegroundColor Green
