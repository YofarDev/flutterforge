#!/usr/bin/env bash
# Acceptance for 01_static_help (run from the app root).
set -u
fail() { echo "ACCEPT FAIL: $*"; exit 1; }
grep -Eq "static const String help[A-Za-z]* = '/help" lib/core/router/route_constants.dart \
  || fail "no /help route constant"
grep -rEq "Routes\.help" lib/features/home || fail "Home does not navigate to the help route"
./scripts/farb.sh check >/dev/null || fail "ARB gate"
grep -rqi "help" lib/core/l10n/app_localizations_fr.arb || fail "no help strings in the French ARB"
echo "ACCEPT OK"
