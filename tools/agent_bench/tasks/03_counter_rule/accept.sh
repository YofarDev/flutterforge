#!/usr/bin/env bash
# Acceptance: runs the task's hidden test inside the app (run from the app root).
set -u
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
package="$(sed -nE 's/^name:[[:space:]]*([a-z0-9_]+).*/\1/p' pubspec.yaml | head -n 1)"
mkdir -p test/bench_hidden
sed "s/PACKAGE/$package/g" "$here/hidden_test.dart" > test/bench_hidden/hidden_test.dart
./scripts/ftest.sh test/bench_hidden/hidden_test.dart > /dev/null 2>&1
status=$?
rm -rf test/bench_hidden
[ "$status" -eq 0 ] && echo "ACCEPT OK" || { echo "ACCEPT FAIL: hidden test"; exit 1; }
