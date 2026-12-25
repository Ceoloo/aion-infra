#!/usr/bin/env bash
# Read-only identity and traffic probe for the exact reviewed staging release.
set -euo pipefail
umask 077
case "${1:-}" in
  prior) image="$STAGE_PRIOR_IMAGE"; sha="$STAGE_PRIOR_SHA" ;;
  candidate) image="$STAGE_CANDIDATE_IMAGE"; sha="$STAGE_CANDIDATE_SHA" ;;
  *) echo "Expected prior or candidate" >&2; exit 1 ;;
esac
python3 scripts/reviewed-staging-release.py request >/dev/null
dir="$(mktemp -d "${RUNNER_TEMP}/aion-staging-observe.XXXXXXXX")"
trap 'rm -f -- "$dir/service" "$dir/revision"; rmdir -- "$dir"' EXIT
# Config and observer logs may contain private topology; do not print them in
# this public repo's Actions output or upload them as artifacts.
gcloud run services describe aion-staging-runtime --project "$STAGE_PROJECT" --region "$REGION" --format=json > "$dir/service" 2>/dev/null ||
  { echo "Cannot read approved staging service" >&2; exit 1; }
rev="$(python3 scripts/reviewed-staging-release.py service < "$dir/service")"
gcloud run revisions describe "$rev" --project "$STAGE_PROJECT" --region "$REGION" --format=json > "$dir/revision" 2>/dev/null ||
  { echo "Cannot read serving staging revision" >&2; exit 1; }
python3 scripts/reviewed-staging-release.py revision "$image" "$sha" "$rev" < "$dir/revision"
URL="$(gcloud run services describe aion-staging-runtime --project "$STAGE_PROJECT" --region "$REGION" --format='value(status.url)' 2>/dev/null)"
[[ "$URL" == https://* ]] || { echo "Missing HTTPS staging URL" >&2; exit 1; }
TOKEN="$(gcloud auth print-identity-token 2>/dev/null)" || { echo "Missing authorized staging invoker token" >&2; exit 1; }
[[ -n "$TOKEN" ]] || { echo "Missing authorized staging invoker token" >&2; exit 1; }
TOKEN="$TOKEN" URL="$URL" EXPECTED_SHA="$sha" bash scripts/smoke-test.sh >/dev/null ||
  { echo "Staging readiness/release smoke failed" >&2; exit 1; }
echo "Approved staging revision identity and readiness matched."
