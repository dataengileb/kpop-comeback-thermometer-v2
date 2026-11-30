#!/usr/bin/env bash
# Runs the eval suite, then packages the Lambda code and deploys the stack. Nothing deploys while an
# eval fails (docs/adr/0005). The gold evals run the SQL in this checkout against the deployed eval
# database; on the very first deploy that database doesn't exist yet, so they run right after it.
# Usage: ALERT_EMAIL=you@example.com ./scripts/deploy.sh   (with requirements-dev.txt installed)
set -euo pipefail

export STACK="${STACK:-comeback-thermometer-v2}"
export AWS_REGION="${AWS_REGION:-us-east-1}"
: "${ALERT_EMAIL:?Set ALERT_EMAIL}"
cd "$(dirname "$0")/.."

echo "== Gate: E1, E4, E5, E6 (local)"
python3 -m pytest -q
FIRST_DEPLOY=false
if aws cloudformation describe-stacks --region "$AWS_REGION" --stack-name "$STACK" >/dev/null 2>&1; then
  echo "== Gate: E2, E3, E4 (Athena)"
  python3 evals/gold.py
else
  FIRST_DEPLOY=true
fi

ACCOUNT="$(aws sts get-caller-identity --query Account --output text)"
ARTIFACTS="${STACK}-artifacts-${ACCOUNT}"
if ! aws s3api head-bucket --bucket "$ARTIFACTS" 2>/dev/null; then
  aws s3 mb "s3://${ARTIFACTS}" --region "$AWS_REGION"
fi

aws cloudformation package \
  --region "$AWS_REGION" \
  --template-file infra/template.yaml \
  --s3-bucket "$ARTIFACTS" \
  --output-template-file infra/.packaged.yaml

aws cloudformation deploy \
  --region "$AWS_REGION" \
  --stack-name "$STACK" \
  --template-file infra/.packaged.yaml \
  --capabilities CAPABILITY_IAM \
  --parameter-overrides "AlertEmail=${ALERT_EMAIL}"

if [ "$FIRST_DEPLOY" = true ]; then
  echo "== First deploy: E2, E3, E4 (Athena)"
  python3 evals/gold.py || {
    echo "Gold evals failed on the first deploy. Disable the schedule before 07:00:" >&2
    echo "  aws scheduler update-schedule ... --state DISABLED, or delete the stack" >&2
    exit 1
  }
fi
