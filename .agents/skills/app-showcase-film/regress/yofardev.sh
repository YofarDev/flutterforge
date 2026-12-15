#!/bin/bash
# The skill's regression: rebuild the yofardev_ai film with the skill's own
# templates and pipeline from the existing captures, and compare it with the
# master. Reads yofardev_ai's film/ (never writes it); everything it makes
# lives under ~/.cache/app-showcase-film/regress/yofardev/.
#   regress/yofardev.sh            # check takes + full build + compare (~30–60 min)
#   SKIP_TAKES=1 regress/yofardev.sh
set -euo pipefail
SKILL="$(cd "$(dirname "$0")/.." && pwd)"
Y="${YOFARDEV_REPO:-$HOME/development/Projects/Flutter/yofardev_ai}"
YF="$Y/film"
R="${REGRESS_DIR:-$HOME/.cache/app-showcase-film/regress/yofardev}"
APP="$R/app"
FILM="$APP/film"
WORK="$R/work"
CAP="$YF/work/cap"
PY=(uv run --with numpy --with pillow --with soundfile --with scipy --with pedalboard --with pyloudnorm
    --with pretty_midi python -I)
[ -f "$YF/out/yofardev-ai-film.mp4" ] || { echo "no master at $YF/out/yofardev-ai-film.mp4" >&2; exit 1; }

[ -d "$CAP" ] || { echo "missing reference captures at $CAP" >&2; exit 1; }
echo "== scaffold $FILM"
if [ -e "$APP" ] || [ -e "$WORK" ]; then
  echo "regression outputs already present under $R, keep them and use a new directory" >&2
  exit 1
fi
mkdir -p "$APP" "$WORK"
"$SKILL/scripts/new_film.sh" "$APP" --app yofardev-ai
"${PY[@]}" - "$FILM/film.json" "$Y" <<'PYEOF'
import json, sys
path, repo = sys.argv[1], sys.argv[2]
json.dump({
    "app": "yofardev-ai", "wordmark": "Yofardev", "brandSuffix": "AI", "repoRoot": repo,
    "contentSize": [576, 1024], "recordSize": [1920, 1080], "displayOrigin": [672, 60],
    "clipAspect": [9, 16], "grabPxr": 0.25, "bpm": 96, "musicStyle": "storybook", "seed": 7,
    "bedsDir": "assets/foley",
    "sectionDb": {"cold": -5, "title": 0, "listen": -1.5, "tools": -1.5, "wardrobe": -1,
                  "journey": 0, "world": 1.5, "hood": -3.5, "finale": -1.5},
}, open(path, "w"), indent=1)
PYEOF

echo "== overlay the film-specific edit (the template lib stays)"
V="$FILM/video/src"
rm -rf "$V/scenes"
cp -R "$YF/video/src/scenes" "$V/scenes"
for f in Film.tsx Root.tsx DesignTest.tsx plans.ts sections.ts audio.ts; do cp "$YF/video/src/$f" "$V/$f"; done
cp "$YF/video/src/data/code.json" "$V/data/code.json"
cp "$YF/video/src/lib/consts.ts" "$V/lib/consts.ts"
cat >> "$V/lib/consts.ts" <<'TS'

export const [WIDTH, HEIGHT] = [1920, 1080];
TS
sed -i '' 's/export const Film: React.FC/const ReferenceFilm: React.FC/' "$V/Film.tsx"
cat >> "$V/Film.tsx" <<'TS'

import { ReadClock } from "./lib/readable";
export const Film: React.FC = () => <ReadClock><ReferenceFilm /></ReadClock>;
TS
(cd "$FILM/video" && npm ci --silent && npx tsc --noEmit)
echo "== typecheck OK"

if [ -z "${SKIP_TAKES:-}" ]; then
  echo "== check_take --all"
  "${PY[@]}" "$SKILL/qa/check_take.py" --film "$FILM" --work "$WORK" --cap "$CAP" --all || echo "(take problems listed above)"
fi

echo "== build"
"$SKILL/pipeline/build.sh" --film "$FILM" --work "$WORK" --cap "$CAP"

echo "== compare"
"${PY[@]}" "$SKILL/regress/compare.py" "$YF/out/yofardev-ai-film.mp4" "$FILM/out/yofardev-ai-film.mp4" \
  --master-edl "$YF/work/edl.json" --new-edl "$WORK/edl.json" \
  --master-sections "$YF/music/sections.json" --new-sections "$FILM/music/sections.json" \
  --master-sync "$YF/work/clips" --new-sync "$WORK/clips"
