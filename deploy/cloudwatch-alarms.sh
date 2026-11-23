#!/usr/bin/env bash
# Sets up the log group, an error metric and the alarms for IMS.
#
#   ALERT_EMAIL=you@example.com INSTANCE_ID=i-0abc123 ./deploy/cloudwatch-alarms.sh
#
# Optional: DB_INSTANCE_ID (RDS), LOG_GROUP, AWS_REGION, DRY_RUN=1 (print only).
# Safe to run again: everything is created or updated in place.
set -euo pipefail

: "${ALERT_EMAIL:?Set ALERT_EMAIL to the address that should get alarm emails}"
: "${INSTANCE_ID:?Set INSTANCE_ID to the EC2 instance id}"

REGION="${AWS_REGION:-us-east-1}"
LOG_GROUP="${LOG_GROUP:-/ims/app}"
TOPIC_NAME="ims-alerts"

run() {
  if [ -n "${DRY_RUN:-}" ]; then
    echo "+ $*"
  else
    "$@"
  fi
}

aws_cli() { run aws --region "$REGION" "$@"; }

if [ -n "${DRY_RUN:-}" ]; then
  TOPIC_ARN="arn:aws:sns:${REGION}:000000000000:${TOPIC_NAME}"
else
  TOPIC_ARN=$(aws --region "$REGION" sns create-topic --name "$TOPIC_NAME" --query TopicArn --output text)
fi

aws_cli sns subscribe --topic-arn "$TOPIC_ARN" --protocol email --notification-endpoint "$ALERT_EMAIL" --output text

aws_cli logs create-log-group --log-group-name "$LOG_GROUP" 2>/dev/null || true
aws_cli logs put-retention-policy --log-group-name "$LOG_GROUP" --retention-in-days 30

aws_cli logs put-metric-filter \
  --log-group-name "$LOG_GROUP" \
  --filter-name ims-errors \
  --filter-pattern "ERROR" \
  --metric-transformations metricName=AppErrors,metricNamespace=IMS,metricValue=1,defaultValue=0

alarm() {
  local name=$1; shift
  aws_cli cloudwatch put-metric-alarm \
    --alarm-name "$name" \
    --alarm-actions "$TOPIC_ARN" \
    --treat-missing-data notBreaching \
    "$@"
}

alarm ims-app-errors \
  --namespace IMS --metric-name AppErrors --statistic Sum \
  --period 300 --evaluation-periods 1 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold

alarm ims-ec2-cpu-high \
  --namespace AWS/EC2 --metric-name CPUUtilization --statistic Average \
  --dimensions Name=InstanceId,Value="$INSTANCE_ID" \
  --period 300 --evaluation-periods 2 --threshold 80 \
  --comparison-operator GreaterThanThreshold

alarm ims-ec2-status-check \
  --namespace AWS/EC2 --metric-name StatusCheckFailed --statistic Maximum \
  --dimensions Name=InstanceId,Value="$INSTANCE_ID" \
  --period 60 --evaluation-periods 2 --threshold 1 \
  --comparison-operator GreaterThanOrEqualToThreshold

if [ -n "${DB_INSTANCE_ID:-}" ]; then
  alarm ims-rds-cpu-high \
    --namespace AWS/RDS --metric-name CPUUtilization --statistic Average \
    --dimensions Name=DBInstanceIdentifier,Value="$DB_INSTANCE_ID" \
    --period 300 --evaluation-periods 2 --threshold 80 \
    --comparison-operator GreaterThanThreshold

  alarm ims-rds-low-storage \
    --namespace AWS/RDS --metric-name FreeStorageSpace --statistic Minimum \
    --dimensions Name=DBInstanceIdentifier,Value="$DB_INSTANCE_ID" \
    --period 300 --evaluation-periods 1 --threshold 2147483648 \
    --comparison-operator LessThanThreshold
fi

echo "Done. Confirm the subscription email sent to $ALERT_EMAIL, or alarms won't reach you."
