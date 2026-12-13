#!/usr/bin/env bash
# Acceptance for 07_three_features (run from the app root).
set -u
fail() { echo "ACCEPT FAIL: $*"; exit 1; }
consts=lib/core/router/route_constants.dart
for f in about notes settings; do
  [ -d "lib/features/$f" ] || fail "no lib/features/$f"
  grep -Eq "static const String $f[A-Za-z]* = '/" "$consts" || fail "no route constant for $f"
  grep -rEq "Routes\.$f" lib/features/home || fail "Home does not navigate to $f"
done
[ -d lib/features/settings/domain/services ] || fail "settings has no domain service"
./scripts/farb.sh check >/dev/null || fail "ARB gate"
./scripts/fverify.sh >/dev/null 2>&1 || fail "fverify"
echo "ACCEPT OK"
