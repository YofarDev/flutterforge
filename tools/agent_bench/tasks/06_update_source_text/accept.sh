#!/usr/bin/env bash
# Acceptance for 06_update_source_text (run from the app root).
set -u
fail() { echo "ACCEPT FAIL: $*"; exit 1; }
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
dir=lib/core/l10n
value() { python3 -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$1" "$2" 2>/dev/null; }

[ "$(value "$dir/app_localizations_en.arb" tryCounterDemo)" = "Open the counter demo" ] || fail "English text not updated"
fr="$(value "$dir/app_localizations_fr.arb" tryCounterDemo)"
[ -n "$fr" ] && [ "$fr" != "Essayer la démo du compteur" ] || fail "French text not updated"
es="$(value "$dir/app_localizations_es.arb" tryCounterDemo)"
[ -n "$es" ] && [ "$es" != "Probar la demo del contador" ] || fail "Spanish text not updated"

# Every other Spanish text is unchanged.
python3 - "$here/app_localizations_es.arb" "$dir/app_localizations_es.arb" <<'EOF' || fail "other Spanish texts changed"
import json, sys
before, after = (json.load(open(p)) for p in sys.argv[1:3])
changed = [k for k in before if k != "tryCounterDemo" and after.get(k) != before[k]]
sys.exit(1 if changed else 0)
EOF

./scripts/farb.sh check >/dev/null || fail "ARB gate"
./scripts/ftest.sh test/core/l10n/ >/dev/null || fail "localization tests fail"
echo "ACCEPT OK"
