# Plan: keep FlutterForge apps small on disk

Status: 2026-12-10. Steps 0, 1 and 2 are implemented, tested and committed. The gege_quizz script fixes (step 1) and the D5 hook are still open.

## Why

Measured on 2026-12-10:

| Source | Weight | Cause |
| --- | --- | --- |
| gege_quizz `build/` | 14 GB | The iOS app built three times: Flutter's `build/ios` plus `build/ios_dev_dd` and `build/ios_sim_dd` from app scripts passing `-derivedDataPath build/...`. `flutter-lowend-perf` does the same (`build/perf-ios/dd`). |
| Xcode DerivedData | 17 GB, 92 `Runner-*` folders | One folder per checkout path: every agent worktree that builds iOS leaves one behind (studyo alone: 20 orphans, 3.4 GB). |
| Agent worktrees | 9.9 GB in gege_quizz this morning; 473 MB under `~/.zcode-executor/worktrees` | Never removed after their branch is merged. Each one is a full checkout plus its own `build/` and `.dart_tool`. |
| Rendered media inside repos | comic_bubble 2.5 GB of store renders; who_made_this_movie 1.4 GB `node_modules`, 473 MB of screens | Skills write captures and renders under the app root. |
| Screenshots committed to git | who_made_this_movie `docs/` 553 MB, unrot `audit/` 152 MB, gege_quizz `docs/` 137 MB | Review and store screenshots are committed. They stay in `.git` forever and get copied into every worktree. |

Already on `/Volumes/ExternalDiskYo` (a PCIe SSD): Android emulators, Gradle, simulator devices.
`iOS DeviceSupport` holds only the current iPhone (6.5 GB), so cleaning it gains nothing.

## Steps

Order: 1 → 2 → 3 → 4, then 5 per app. Steps 1 and 2 are small and independent. Step 4 needs step 3's `media/` folder.

### 0. `scripts/fclean.sh` (done)

This is the safety net for everything below. It's a dry run by default and covers four categories: `build`, `renders`, `deps`, `worktrees`. It only removes paths that git ignores and that hold no tracked file, and it only removes worktrees that are clean and idle (their branches are kept). Tests: `tools/test_fclean.py`, wired into `verify_template.sh`.

### 1. One iOS build folder per app (done, except gege_quizz)

Goal: no tool or agent builds iOS into a second folder inside the checkout.

- `.agents/skills/flutter-lowend-perf/scripts/perf_run.py`: drop `-derivedDataPath`. Read the `.app` location from `xcodebuild -showBuildSettings -json` (`BUILT_PRODUCTS_DIR`). Update `REFERENCE.md` line ~150 to match.
- `AGENTS.md` (shipped to apps, read by every agent, opencode included), section `# Flutter`, add: "Build iOS with `flutter build ios [--simulator]` or `flutter run`; never pass `-derivedDataPath`, `BUILD_DIR` or `SYMROOT` pointing into the checkout. To install on a simulator: `xcrun simctl install booted build/ios/iphonesimulator/Runner.app`."
- Guard in `tools/test_template.py`: no shipped skill script or template file contains `-derivedDataPath` (the vendored `asc-*` docs are exempt).
- gege_quizz only (in its own session, not the template): fix `tool/ios/sim_build.sh` and `tool/motion/capture.sh` the same way, then delete `build/ios_*_dd`.

Done when: `verify_template.sh` passes with the new guard, and a perf run on an iPhone still finds the `.app`.
Who: main session (two files and a doc line).

### 2. Worktree lifecycle (done, except the D5 hook)

Shipped as: merged `worktree-*` and `task/*` branches are deleted inside the `worktrees` category, with no separate `--branches` flag. Agent folders outside the app are covered, and `--xcode-orphans` works even outside an app.

Goal: a merged agent worktree disappears without anyone thinking about it.

- **Merge rule.** In `AGENTS.md`, add a "Merging agent branches" line: after merging a worktree branch, run `git worktree remove <path>` and `git branch -d <branch>`. This covers the opencode "commit, merge and push" flow. In the global `~/.claude/CLAUDE.md` "Worktree agents" bullet, the orchestrator does the same after reviewing and merging.
- **fclean extensions:**
  - `--branches`: deletes merged `worktree-*` and `task/*` branches whose worktree is gone, using `git branch -d`, which refuses unmerged branches.
  - Registered worktrees outside the app root, under the known agent roots: `~/.zcode-executor/worktrees/` and `../_worktrees/`. Same rules: clean, idle, branch kept.
  - `--xcode-orphans`: machine-wide removal of every DerivedData folder whose recorded `WorkspacePath` no longer exists, wherever the project lived. This catches the deleted `_worktrees/*-fshots` checkouts and other repos.
- **Automatic sweep (needs your yes).** A `SessionEnd` hook in `~/.claude/settings.json` runs `./scripts/fclean.sh --only worktrees --apply --no-pub-get` when the project has `scripts/fclean.sh`. It is safe by construction: only clean worktrees idle for 3 hours or more, with branches kept.

Done when: the new fclean flags have tests (orphan DerivedData outside the root, a worktree in an agent root, merged versus unmerged branch), and a dry run on studyo lists the 20 orphans with `--xcode-orphans`.
Who: main session for the docs; fclean extensions to `sonnet` (medium) with a brief listing the cases above.

### 3. A `media/` folder on the external disk

Goal: heavy generated media (captures, renders, films, audit screens) lives outside the internal disk and outside git, while skills keep using one stable relative path.

Convention:
- `<app>/media` is a symlink to `<media-root>/<app>/`, ignored by git (`/media/` in `template-gitignore`).
- `<media-root>` comes from `FORGE_MEDIA_ROOT`, else `~/.config/flutterforge/media-root` (one line), else it's unset.
- New shipped script `scripts/fmedia.sh`:
  - `init` creates the folder and the symlink. If no root is set, or the disk is not mounted, it makes a plain local `media/` folder and says so.
  - `status` prints where `media/` points and its size, and warns about a local fallback.
  - `adopt <path>...` moves existing folders into `media/` and leaves nothing behind (used in step 5).
- `fclean` never follows the symlink (already the case) and reports the size of a local fallback.

Output moves (relative paths stay inside the app, so configs stay portable):

| Producer | Today | After |
| --- | --- | --- |
| store-screenshots (`fshots.py` defaults) | `assets/appstore/<version>/`, `assets/appstore/promo/screens`, `build/store_shots/captures` | `media/store/appstore/<version>/`, `media/store/promo-screens`, `media/store/captures`. An explicit `out_dir` in `store_shots.yaml` still wins. |
| Play assets (`fplay.py`, `play-store-aso`) | `docs/play-store/store-assets/{locale}` (tracked) | `media/store/play/{locale}`; the `images:` key in `play_listing.yaml` still wins. |
| mobile-ux-audit | `ux-audit/screens/` | `media/ux-audit/screens/`; the markdown reports stay in `ux-audit/` and stay tracked. |
| app-showcase-film (user-level skill in `~/.claude/skills`, not in this repo) | `film/work/` (~1 GB per minute of capture), `film/out/` | `media/film/work/`, `media/film/out/`. `film/video/node_modules` stays local: a Node project on an external disk is slow and breaks when unplugged. |

What never moves: `build/`, `.dart_tool/`, `node_modules/`, `.venv/`. Xcode, Dart and Node are slow there and fail when the disk is unplugged.

Done when: `test_fshots.py` and `test_fplay.py` cover the new defaults and the explicit-path override, `fmedia.sh` has tests (root set, root missing, disk unmounted, adopt), and `verify_template.sh --full` passes.
Who: needs decisions D1 first, then one `sonnet` (medium) brief: `fshots.py`, `fplay.py`, `fmedia.sh`, the three skill docs in this repo, and `template-README`/`AGENTS.md`. app-showcase-film is a separate small edit in `~/.claude/skills`.

### 4. Stop committing screenshot dumps

Goal: `.git` and every worktree stop growing with review images.

- `template-gitignore`: `/media/`, `/ux-audit/screens/`, `/film/work/`, `/film/out/`.
- Skills that write reviews (mobile-ux-audit, impeccable critiques, `docs/ui_review`-style folders) link images from `media/` instead of committing them. One sentence in each skill.
- Commit guard (`fguard.sh`, decision D2): refuse a commit that adds more than 2 MB of images or video outside `assets/`, `test/**/goldens/`, `android/`, `ios/`, `macos/`, `web/`, `lib/`. Override once with `FORGE_ALLOW_MEDIA=1 git commit`, or permanently with `git config flutterforge.allowmedia true`.

Done when: a fast-suite test commits a 3 MB PNG under `docs/` and the hook refuses it, the same file under `assets/` passes, and the override passes.
Who: `sonnet` (medium), after step 3.

### 5. Per-app migration (each app, in its own session)

1. Upgrade the app to the new template (`flutterforge-upgrade` skill): this ships `fclean.sh` and `fmedia.sh`.
2. `./scripts/fmedia.sh init`, then `fmedia.sh adopt` the old render and screen folders.
3. `./scripts/fclean.sh`, read the dry run, then `--apply`.
4. Optional, decision D4: purge old screenshots from git history (`git filter-repo`, then force-push every branch), the way opencode did for who_made_this_movie. Candidates: who_made_this_movie `docs/` (553 MB), unrot `audit/` (152 MB), gege_quizz `docs/` (137 MB), yofardev_ai `rive/` (175 MB, check first whether those are app assets).

### 6. Machine one-off (not FlutterForge)

- DerivedData on the external SSD (decision D3): `defaults write com.apple.dt.Xcode IDECustomDerivedDataLocation /Volumes/ExternalDiskYo/Xcode/DerivedData`, then delete `~/Library/Developer/Xcode/DerivedData`. This saves 17 GB internally today. The cost: iOS builds fail while the disk is unplugged, the same as the simulators already do.
- Leave `~/.pub-cache` (7.2 GB) where it is: every `pub get` reads it, and the only cleanup is a full re-download.

## Decisions needed

- **D1, media root.** Is `/Volumes/ExternalDiskYo/forge-media` the right root? And when the disk is unplugged, should tools fall back to a local `media/` (recommended: work never blocks) or fail?
- **D2, commit guard for media.** Refuse with an override (recommended), or only warn?
- **D3, DerivedData.** Move Xcode DerivedData to the external SSD: yes or no?
- **D4, history rewrites.** Which apps, if any? Each one is a force-push.
- **D5, worktree sweep.** Install the automatic `SessionEnd` sweep hook: yes or no?
