#!/usr/bin/env bash
# Deploy one image to a Cloud Run service without risk to live traffic:
#   new revision with no traffic -> health check on its own address -> shift traffic -> check again -> roll back if that fails.
# Usage: deploy_service.sh SERVICE IMAGE [HEALTH_PATH]     (needs PROJECT and REGION)
# Leave HEALTH_PATH out for private services; Cloud Run's startup probe is then the check.
set -euo pipefail
: "${PROJECT:?set PROJECT}" "${REGION:?set REGION}"
service=$1 image=$2 health=${3:-}
run=(gcloud run --project "$PROJECT" --quiet)

check() { # url
  for i in $(seq 1 10); do
    code=$(curl -s -o /dev/null -m 20 -w '%{http_code}' "$1" || true)
    [ "$code" = 200 ] && { echo "healthy: $1"; return 0; }
    echo "attempt $i: $1 returned $code"; sleep 6
  done
  return 1
}

previous=$("${run[@]}" services describe "$service" --region "$REGION" --format json | jq -r '[.status.traffic[]? | select((.percent // 0) > 0)] | max_by(.percent) | .revisionName // empty')
echo "live revision before: ${previous:-none}"

"${run[@]}" deploy "$service" --region "$REGION" --image "$image" --no-traffic --tag candidate
state=$("${run[@]}" services describe "$service" --region "$REGION" --format json)
candidate=$(jq -r '.status.latestCreatedRevisionName' <<<"$state")
url=$(jq -r '.status.url' <<<"$state")
if [ -n "$health" ]; then
  check "$(jq -r '.status.traffic[] | select(.tag == "candidate") | .url' <<<"$state")$health" || { echo "candidate is unhealthy; live traffic was not touched"; exit 1; }
fi

"${run[@]}" services update-traffic "$service" --region "$REGION" --to-revisions "$candidate=100"
if [ -n "$health" ] && ! check "$url$health"; then
  [ -n "$previous" ] && "${run[@]}" services update-traffic "$service" --region "$REGION" --to-revisions "$previous=100" && echo "rolled back to $previous"
  exit 1
fi
echo "$service now serves $candidate (previous: ${previous:-none})"
