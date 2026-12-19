# Required AWS Permissions for Deployment Operator

Do **not** use root credentials or long-lived IAM access keys. Authenticate via the project's approved AWS SSO / `aws login` session using profile `clearair-window` in region `ap-southeast-2`.

## Minimum Permissions Needed to Deploy `clear-air-window-infra.template.json`

| Service | Actions | Scope |
|---|---|---|
| STS (Preflight verification) | `sts:GetCallerIdentity` | `*` (read-only identity check) |
| CloudFormation | `cloudformation:ValidateTemplate`, `cloudformation:CreateChangeSet`, `cloudformation:DescribeChangeSet`, `cloudformation:ExecuteChangeSet`, `cloudformation:CreateStack`, `cloudformation:UpdateStack`, `cloudformation:DeleteStack`, `cloudformation:DescribeStacks`, `cloudformation:DescribeStackEvents`, `cloudformation:DescribeStackResources`, `cloudformation:GetTemplate` | Stack `clear-air-window-infra-*` in `ap-southeast-2` |
| DynamoDB | `dynamodb:CreateTable`, `dynamodb:UpdateTable`, `dynamodb:DescribeTable`, `dynamodb:DescribeContinuousBackups`, `dynamodb:UpdateContinuousBackups`, `dynamodb:DescribeTimeToLive`, `dynamodb:TagResource`, `dynamodb:UntagResource`, `dynamodb:ListTagsOfResource` | Tables `AirQualityReadings`, `AirQualityForecasts` in `ap-southeast-2` |
| IAM (for Lambda execution roles only) | `iam:CreateRole`, `iam:GetRole`, `iam:UpdateAssumeRolePolicy`, `iam:PutRolePolicy`, `iam:GetRolePolicy`, `iam:DeleteRolePolicy`, `iam:DeleteRole`, `iam:TagRole`, `iam:PassRole` | Roles `clear-air-window-*-role-*` (no IAM users, no access keys) |
| CloudWatch Logs | `logs:CreateLogGroup`, `logs:DescribeLogGroups`, `logs:PutRetentionPolicy`, `logs:PutMetricFilter`, `logs:DeleteMetricFilter`, `logs:DeleteLogGroup`, `logs:TagResource`, `logs:ListTagsForResource` | Log groups `/aws/lambda/clear-air-window-*` |
| CloudWatch Alarms | `cloudwatch:PutMetricAlarm`, `cloudwatch:DescribeAlarms`, `cloudwatch:DeleteAlarms`, `cloudwatch:TagResource` | Alarms `clear-air-window-*` |
| SNS (only if `AlarmEmail` parameter is provided) | `sns:CreateTopic`, `sns:GetTopicAttributes`, `sns:SetTopicAttributes`, `sns:Subscribe`, `sns:Unsubscribe`, `sns:DeleteTopic`, `sns:TagResource` | Topic `clear-air-window-alerts-*` |

## Additional Notes

- Notice `dynamodb:DeleteTable` is intentionally omitted above because both tables use `DeletionPolicy: Retain` to protect historical air-quality data.
- Member 2 and Member 3's Lambda **deployment** stacks (CodeUri, Lambda function creation, EventBridge rule, API Gateway) require separate `lambda:*`, `events:*`, and `apigateway:*` permissions owned by those respective modules.
- If the shared project restricts `iam:CreateRole` (common in sandboxed/shared AWS projects), ask the project owner (**Pooji1107**) to either deploy this CloudFormation stack directly or pre-create the two roles using `infrastructure/iam/*.json`.
