#!/usr/bin/env bash
# Checks a deployed portal from outside. Usage: verify.sh https://PORTAL_URL
set -euo pipefail
base=${1%/} failed=0
expect() { # description, wanted status, curl args...
  local name=$1 want=$2 got; shift 2
  got=$(curl -s -o /dev/null -m 30 -w '%{http_code}' "$@" || true)
  if [ "$got" = "$want" ]; then echo "ok    $name"; else echo "FAIL  $name: wanted $want, got $got"; failed=1; fi
}
expect "portal responds" 200 "$base/healthz"
expect "portal page loads" 200 "$base/"
expect "API reaches the warehouse" 200 "$base/api/ready"
expect "data needs a session" 401 "$base/api/dashboards/executive"
expect "development sign-in is off" 404 -X POST -H 'X-Requested-With: sales-portal' -H 'Content-Type: application/json' -d '{"email":"admin@grdg.example"}' "$base/api/auth/dev-login"
expect "cross-site posts are refused" 403 -X POST "$base/api/auth/logout"
expect "API documentation is off" 404 "$base/api/docs"
expect "sign-in redirects to Google" 302 "$base/api/auth/login"
exit $failed
