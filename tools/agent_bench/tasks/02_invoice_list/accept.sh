#!/usr/bin/env bash
# Acceptance for 02_invoice_list (run from the app root).
set -u
fail() { echo "ACCEPT FAIL: $*"; exit 1; }
[ -d lib/features/invoices ] || fail "no invoices feature"
grep -rEq "Routes\.invoices" lib/features/home || fail "Home does not navigate to invoices"
find test/features/invoices -name '*_test.dart' 2>/dev/null | grep -q . || fail "no invoices test"
grep -rq "getData" lib/features/invoices && fail "scaffold name getData survived"
./scripts/ftest.sh test/features/invoices/ >/dev/null || fail "invoices tests fail"
echo "ACCEPT OK"
