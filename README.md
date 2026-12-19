# CLEAR AIR WINDOW — Member 4 (Database, IAM, CloudWatch & Integration)

This branch (`database-integration`) contains Member 4's AWS infrastructure, DynamoDB schema definitions, validation utilities, least-privilege IAM policies, CloudWatch monitoring templates, automated tests, and deployment scripts for the **CLEAR AIR WINDOW** project.

## Current Status

- **Local implementation & tests:** Complete and runnable offline.
- **AWS deployment:** **Not executed yet** (blocked on `clearair-window` browser authentication redirecting to multi-session/new-account sign-up). No AWS resources have been created, modified, or deleted.
- **Target AWS Region:** `ap-southeast-2`
- **Target AWS Profile:** `clearair-window`

## Quick Start (Local Validation & Tests)

```powershell
powershell -ExecutionPolicy Bypass -File scripts/validate.ps1
```

Or run Python tests directly:

```powershell
python -m unittest discover -s tests -p "test_*.py" -v
```

## Directory Layout

- `infrastructure/dynamodb/` — DynamoDB table schemas, optional `LocationIndex` GSI rationale, and stdlib `validators.py`
- `infrastructure/iam/` — Least-privilege execution role trust policies, inline policies, and operator permissions checklist
- `infrastructure/cloudwatch/` — Structured JSON logging config, standalone alarms template, and secret-redaction guidance
- `infrastructure/templates/` — Master CloudFormation template (`clear-air-window-infra.template.json`) and `ap-southeast-2` parameters
- `scripts/` — `validate.ps1` (offline checks), `deploy.ps1` (gated CloudFormation deployment), `verify.ps1` (read-only post-deploy checks)
- `tests/database/` — Fake DynamoDB simulator + tests 1–12 + CloudFormation/IAM policy tests
- `tests/integration/` — End-to-end integration tests running Member 3's actual `lambda_handler` and `DynamoDBRepository` from `origin/recommendation-engine`
- `docs/` — Implementation, Integration, and Testing reports

## Documentation

- [MEMBER4_IMPLEMENTATION.md](docs/MEMBER4_IMPLEMENTATION.md)
- [MEMBER4_INTEGRATION_REPORT.md](docs/MEMBER4_INTEGRATION_REPORT.md)
- [MEMBER4_TEST_REPORT.md](docs/MEMBER4_TEST_REPORT.md)
