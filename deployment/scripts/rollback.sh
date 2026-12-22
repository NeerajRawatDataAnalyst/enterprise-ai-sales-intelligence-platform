#!/usr/bin/env bash
# Send all traffic of a service back to an earlier revision.
# Usage: rollback.sh SERVICE [REVISION]     (needs PROJECT and REGION; without REVISION, the newest ready one that is not live)
set -euo pipefail
: "${PROJECT:?set PROJECT}" "${REGION:?set REGION}"
service=$1 target=${2:-}
run=(gcloud run --project "$PROJECT" --quiet)
if [ -z "$target" ]; then
  live=$("${run[@]}" services describe "$service" --region "$REGION" --format json | jq -r '[.status.traffic[] | select((.percent // 0) > 0) | .revisionName] | first')
  target=$("${run[@]}" revisions list --service "$service" --region "$REGION" --format json |
    jq -r --arg live "$live" '[.[] | select(.metadata.name != $live) | select(any(.status.conditions[]; .type == "Ready" and .status == "True"))] | sort_by(.metadata.creationTimestamp) | last | .metadata.name // empty')
fi
[ -n "$target" ] || { echo "no earlier healthy revision found"; exit 1; }
"${run[@]}" services update-traffic "$service" --region "$REGION" --to-revisions "$target=100"
echo "$service now serves $target"
