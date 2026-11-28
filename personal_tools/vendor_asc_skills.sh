#!/usr/bin/env bash
# =============================================================================
# vendor_asc_skills.sh — refresh the vendored rorkai `asc-*` skills.
#
# Upstream: https://github.com/rorkai/app-store-connect-cli-skills (MIT,
# licence copied to docs/asc-skills-LICENSE). Only the subset below is
# vendored into .agents/skills/; our own ios-readiness / app-store-release
# skills orchestrate them for Flutter apps.
#
# Usage:
#   ./personal_tools/vendor_asc_skills.sh          # show upstream diff only
#   ./personal_tools/vendor_asc_skills.sh --apply  # overwrite vendored copies
#
# After --apply: review `git diff .agents/skills/asc-*` (upstream text becomes
# agent instructions — read it), then update the pinned commit in
# docs/vendored-asc-skills.md.
# =============================================================================
set -euo pipefail

SKILLS=(
  asc-cli-usage asc-id-resolver asc-signing-setup asc-app-create-ui
  asc-build-lifecycle asc-testflight-orchestration asc-metadata-sync
  asc-localize-metadata asc-whats-new-writer asc-release-flow
  asc-submission-health asc-aso-audit asc-screenshot-resize
  asc-revenuecat-catalog-sync asc-crash-triage asc-subscription-localization
  asc-xcode-build
)

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
APPLY=false
[[ "${1:-}" == "--apply" ]] && APPLY=true

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
git clone -q --depth 1 https://github.com/rorkai/app-store-connect-cli-skills.git "$TMP/up"
echo "upstream commit: $(git -C "$TMP/up" rev-parse HEAD)"

for s in "${SKILLS[@]}"; do
  if [[ ! -d "$TMP/up/skills/$s" ]]; then
    echo "MISSING upstream: $s (renamed or removed?)"
    continue
  fi
  if diff -rq "$TMP/up/skills/$s" "$ROOT/.agents/skills/$s" >/dev/null 2>&1; then
    echo "same     $s"
  else
    echo "CHANGED  $s"
    if $APPLY; then
      rm -rf "$ROOT/.agents/skills/$s"
      cp -R "$TMP/up/skills/$s" "$ROOT/.agents/skills/$s"
    fi
  fi
done
cp "$TMP/up/LICENSE" "$ROOT/docs/asc-skills-LICENSE"
$APPLY || echo "(dry run — pass --apply to overwrite)"
