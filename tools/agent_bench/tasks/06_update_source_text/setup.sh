#!/usr/bin/env bash
# Gives the app a third language (Spanish), so that updating one source text
# means touching three ARB files, not two.
set -eu
here="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
cp "$here/app_localizations_es.arb" lib/core/l10n/app_localizations_es.arb
flutter gen-l10n >/dev/null
