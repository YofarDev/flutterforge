#!/usr/bin/env bash
# Acceptance for 04_spanish (run from the app root).
set -u
fail() { echo "ACCEPT FAIL: $*"; exit 1; }
arb="$(find lib -name '*_es.arb' | head -n 1)"
[ -n "$arb" ] || fail "no Spanish ARB"
./scripts/farb.sh check >/dev/null || fail "ARB gate"
grep -rqE "Locale\('es'\)" lib/core/l10n/generated/ || fail "es not in supportedLocales (run gen-l10n?)"
./scripts/ftest.sh test/core/l10n/ >/dev/null || fail "localization tests fail"
echo "ACCEPT OK"
