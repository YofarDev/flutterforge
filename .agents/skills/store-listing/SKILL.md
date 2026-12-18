---
name: store-listing
description: Audit, prepare or refresh a store listing for one of the owner's Flutter apps by orchestrating the specialised skills - ASO text for Play and the App Store, screenshots for EVERY device class (phone, 7 and 10 inch tablets, iPhone, iPad), Play feature graphic, App Store header and search results asset, icon, showcase film, landing page - with the owner's approval of one pilot language before production translations. Use for "prepare the store listing", "launch assets", "what is missing from my listing", "refresh the whole listing", "prépare le listing", "prépare les fiches des stores", or any request spanning two or more of ASO, screenshots, feature graphic, header, film, landing page. For one deliverable use its own skill (store-screenshots, play-store-aso, app-store-aso, app-showcase-film, app-icon); to build, upload and submit the app use app-store-release.
---

# Store listing (orchestrator)

You run the job: you decide, ask the owner, brief, check and assemble. The specialised skills
hold the how; load each one when its phase starts, never all at once, and do not restate their
rules from memory.

Paths used below (check that they resolve, then use the full paths: shell variables do not
survive between commands):

```bash
SKILL="$(realpath ~/.agents/skills/store-listing)"        # this folder
FORGE="$(cd "$SKILL/../../.." && pwd)"                    # the FlutterForge checkout: shared tools and skills
ls "$FORGE"/scripts/{fshots,fplay}.sh "$FORGE/.agents/skills/app-store-release/scripts/validate_metadata.py"
```

The specialised skills write `<flutterforge>` for `$FORGE`. Run every tool from the app root.

## Choose the mode from the request

- **audit** for “what's missing?”, “check my listing” or “que manque-t-il ?”. Read the existing
  state, run the full status and inspect the relevant local files. Report gaps, evidence and
  priorities, including anything that needs an online check. Stop there. Leave files, simulators,
  store edits and approvals untouched. Skip the production phases below.
- **prepare** for a new listing or a full rebuild. Follow phases 0–4 through FINAL. Stop at
  the approved assets unless the owner also requests an external action.
- **refresh** for an existing listing or a scoped update. Compare the request, saved decisions
  and current files. List affected deliverables and locales, reuse unchanged work and run only
  affected steps. Keep the whole inventory visible. Unrelated gaps stay open without expanding
  the request or inventing waivers. For text-only changes, review the source before localising
  it and reuse approved images. Show the changed items at FINAL.

For prepare and refresh, enter phase 5 only for the actions requested. An audit never starts
production. The modes guide the agent, and the same read-only CLI serves all three.

## Three rules

1. **Inventory everything.** For a full listing, cover every applicable item unless the owner
   drops it. Never omit one because a capture is hard or a simulator is missing. Tablets above
   all: they have been forgotten most often. Only the owner waives an item, and the waiver is
   written with their reason in `store_listing.yaml`.
2. **Approve the pilot before production translation or batch rendering.** Use one source
   per store for every device class and graphic. The only exception is phase 1's disposable
   layout test. Never export, commit, publish or reuse its drafts as approved copy.
3. **Check files and approvals separately.** Run the inventory from the app root.

   ```bash
   uv run "$SKILL/scripts/listing_status.py"          # full inventory
   uv run "$SKILL/scripts/listing_status.py" --pilot  # one source per store
   ```

   Run it at the start, before each gate and at the end. Use `--pilot` before LOOK.
   `--locales` is a shared filter across stores for spot checks. Only the unfiltered run
   (`scope=all`) covers the whole listing. Read every summary line.

   - `ASSETS` covers local files. Check sizes, counts, repeated phone slides, and warnings.
     Inspect the images, links and claims yourself. Exact phone copies are checked in every Play
     graphics locale. The slower visual similarity check samples the first two.
   - `play.icon_upload` reports local staging separately from the source icon. A warning leaves
     local preparation available. Resolve it before an intended icon upload.
   - `TODO` lists unsettled extras. Exit 1 means missing or invalid work or open extras,
     2 means usage or configuration error. Exit 0 covers the selected checks only.
   - `APPROVALS` tracks scope, look and final. `SHIP` lists recorded and pending actions.
     Neither the file checks nor a saved date grants permission. Report production complete
     only after the full run passes, the validators pass and the owner approves FINAL.
     Report publication separately using verified store and hosting state.

## Deliverables

Store rules checked on 2026-12-16. The script enforces the sizes. When a store refuses a file,
recheck its page, then correct the specialised skill, the script and this table together.

| Item (status id) | Spec | Made by |
|---|---|---|
| Play text `play.text` | title 30, short 80, full 4000 | `play-store-aso` |
| Play icon `play.icon` | 512×512 | `app-icon` |
| Play phone `play.phone` | 1080×1920; our floor is 4, up to 8 (Play publishes from 2, recommends apps from 4) | `store-screenshots` |
| Play tablets `play.tablet7`, `play.tablet10` | real tablet UI, 4 to 8 each, no captions or frames | `store-screenshots` → `references/generator.md`, "Play tablet sets" |
| Play feature graphic `play.feature` | 1024×500 PNG or JPEG, no alpha, ≤ 15 MB (our generator stops at 8) | `store-screenshots` (`feature_graphic`) |
| App Store text `appstore.text` | name 30, subtitle 30, keywords 100 | `app-store-aso` |
| URLs `appstore.urls` | privacy and support pages online | landing page |
| iPhone `appstore.iphone` | 6.9" set, 1 to 10, no alpha. Apple requires the medium class (6.3"); a 6.9" set fills it by scaling: check that slot in the media manager | `store-screenshots` |
| iPad `appstore.ipad` | 13" set, 1 to 10, no alpha, when the app targets iPad | `store-screenshots` |
| iPhone Duo `appstore.duo` | both displays; optional, required from April 2027 for apps built with the iOS 27.1 SDK or later | `store-screenshots` → `references/fshots.md` |
| Header `appstore.header` | 3840×1646 PNG, no alpha | `store-screenshots` (`creative_assets`) |
| Search results asset `appstore.search` | 3840×2560 (min 1920×1280), no alpha | `store-screenshots` (`creative_assets`) |
| Landing page `landing` | one page, plus privacy and support | `references/landing-page.md` |
| Film `film` | Portfolio or landing master only, ~2 min at 1080p60. Check store previews separately in phase 3 | `app-showcase-film` |

One 5244×2950 `universal` PNG can fill both the header and the search slot. Prefer two files:
the header sets a mood, the search asset must show the interface at a glance. Apple's header and
search assets are optional and appear on iOS 27 and later; without a search asset, the first
screenshots show in search. Play also takes 3 to 8 optional foldable screenshots; no pipeline here
makes them, so mention it only for an app with a real foldable layout.

**Extras** (often forgotten, and no file proves them). The status prints the open ones as `TODO`.
Raise those that apply at the scope gate, and record how each was settled, or `n/a: why`:

| Extra | What |
|---|---|
| `release_notes` | both stores; none for a first App Store release |
| `play_alt_text` | alt texts of the Play images, Console only |
| `promo_video` | Play preview on YouTube, uploaded by the owner. Check the selected cut and URL in phase 3 |
| `data_safety` | Play form, Console. No skill covers it: draft the answers from the code and SDKs, the owner confirms each one |
| `app_privacy`, `age_rating`, `content_rights`, `dsa_trader`, `review_contact`, `appstore_settings` | App Store Connect answers only the owner can give. `app-store-release/references/asc-setup.md` says what to ask and how to enter them; ask them together at SCOPE |
| `purchase_shots` | one App Review screenshot per purchase (`store-screenshots/references/purchase-shots.md`); asked only when the app has a purchase SDK |
| `featuring` | `app-store-featuring` assesses the editorial opportunity at SCOPE and tracks the decision |
| `app_ads_txt` | `app-ads.txt` on the site; asked only when the app has an ads SDK |

## State: `store_listing.yaml` (app root, committed)

Read it first: it is how a new session resumes. Create it right after the scope gate, from the
complete example in `references/store_listing.example.yaml` (stores, locales, paths, waivers,
gates, extras, decisions). Before that the script runs without it, on the app's defaults. Write
only affirmative decisions, with the date and exact scope. Keep conditions, refusals and pending
questions in `decisions` until settled. Start from an empty set of approvals and waivers for a
new app. The example contains fictional decisions.

- Set `source_locale` for each selected store using its own code. Quote Norwegian `"no"` in
  every YAML file, including `store_shots.yaml`. Set `publication` per store from the verified
  storefront. A draft or review does not make a new app live.
- Play text needs a title and both descriptions. Only for a scoped refresh, list verified
  existing Play locales in `play_partial_locales` when keeping omitted fields live. Confirm
  each omitted value against the storefront and record the evidence. Remove the exception
  after the refresh. Never include new locales, even when the app is live elsewhere.
- Use the target version from `store_shots.yaml` for both App Store metadata and renders.
  Prefer `{version}` in custom image paths. Without a configured or pinned version, the script
  selects the newest numeric version across both trees. Check the printed version.
- Keep `gates` for scope, look and final. Record each approved external action separately
  under `ship`. A legacy `gates.ship` note cannot establish which actions were approved.
  Recover individual approvals only from explicit evidence.
- On refresh, archive superseded decisions under `decisions`, clear affected approvals and
  revalidate the changed scope. A changed pilot needs a fresh LOOK before batch work.
  Never carry a shipping approval over to a different target, version, diff or action.
  On resume, check whether an approved action already ran before attempting it again.

## Phases

```
0 Recon ─ SCOPE gate ─ 1 Pilot (1 language, all devices) ─ LOOK gate
   ├─ 2 Localise: text, captions, captures, renders ─┐
   ├─ 3 Film (its own outline and master approvals) ─┼─ FINAL gate ─ 5 SHIP gate: site, drafts, submit
   └─ 4 Landing page (film slot filled last) ────────┘
```

Phases 2, 3 and 4 may overlap: they share only the approved look, and the page takes the film when
its master is approved. Captures may not overlap: one simulator, emulator or phone session at a
time, the film included.

### 0 · Recon (you lead, delegate only market research)

1. Run `listing_status.py`; read `store_listing.yaml`, `docs/app-store/STATUS.md` and
   `docs/play-store/README.md` if present. On a refresh, keep what works: list only what changed.
2. Check what would invalidate captures later, and settle it first:
   - **The UI must be frozen.** Uncommitted UI work or known visual bugs on the screens to
     shoot come first (`mobile-ux-audit` finds them).
   - **The app's languages** (`app-localization`): real captures need a translated UI.
   - **The icon** (`app-icon`): it appears on the landing page, in the film and in both stores.
   - **Tablet layout**: open the app at 600 dp and 800 dp width. A stretched phone layout is a
     finding for the scope gate, not a reason to skip tablets quietly.
   - **iOS side**: `ios-readiness` when the app has never shipped there.
3. One fact sheet for every later agent: features, counts, modes, monetisation and languages,
   each with its source file (`play-store-aso`, "Gather app information", saved in
   `docs/play-store/aso-research.md`). Every headline, description, film caption and landing line must trace to it.
4. Market research for both stores: the competitor and search-intent sections of `play-store-aso`
   and `app-store-aso` overlap, so brief one agent for both.
5. For an App Store launch, major change or new content, use
   [app-store-featuring](../app-store-featuring/SKILL.md) now. Bring the editorial angle,
   evidence and calendar to SCOPE. For routine refreshes record why a pitch would add little.

### SCOPE gate · What we make and what it says

Show, short: the status table in plain words, the positioning in one sentence, title and
subtitle alternatives with your pick, the storyboard (one message per image, 5–6 images), the
locales, the extras that apply, and what each optional piece costs in effort. Ask for: scope
(default: everything), name/title, storyboard, locales. Mention the art direction you intend to
try, but ask nothing about it: the look is judged on images, at the next gate.

When a pitch is in scope, prepare the local nomination from the agreed facts immediately
after SCOPE. Aim for 4–6 weeks before launch. Reuse existing proof without waiting for the
film, translations or FINAL. Follow `app-store-featuring` for any requested remote work
on its own schedule. Draft and submission need independent approvals, separate from SHIP.
Record the outcome under `extras.featuring` and the history under `decisions.featuring`.

### 1 · Pilot: source language only, every device class

1. Source texts for both stores, source captions, feature and header and search copy.
2. Capture the source locale on **all** device classes in one go: phone, tablet7, tablet10,
   iPhone, iPad when supported. Tablet trouble must show up here, not at the end.
3. Follow `store-screenshots/references/first-image.md`: 2–3 candidates for image 1.
4. Render the full set, the feature graphic, the header and the search asset.
5. **Stress the layout** before anyone likes it, because long text and RTL break an approved look
   most often. Beside the promo config, write a temporary `promo-stress.json`: the same config with
   `"locales": ["de-DE", "ar"]`, `fallback_locale` set to the source locale, its own `copy_dir`
   holding quick drafts of those two languages, and no `export_dir`. Render it without `export`
   and pass `--param devices=phone` for the Play stress run. The caption-free Play tablets
   require native captures per locale and have no fallback. Review them in the source set.
   Keep the configured Apple devices. Expect fallback warnings for the draft locales. Fix the theme
   until it holds. Use a fresh temporary output directory and clean up only those drafts,
   renders and the temporary config, including on failure. Keep the approved copy untouched.
6. `listing_status.py --pilot` checks each store's own source. For a full pilot it must exit 0.
   It skips shared items and extras and defers missing privacy and support URLs until phase 4.
   Never invent a URL. For a scoped refresh resolve failures in scope and flag the others.
7. Look at every image yourself, at full size and at thumbnail size. Fix it when:
   - the message cannot be read at thumbnail size, or a line breaks badly;
   - a caption claims what the image does not show or the fact sheet does not hold;
   - the capture shows a loading or empty state, a debug banner, test data, a real person's data,
     another language, or an odd status bar;
   - the interface is cut, covered by text or a frame, blurred, or stretched;
   - two images say the same thing, or a tablet image is a wide phone screen.

### LOOK gate · The pilot (the most important one)

Show the images themselves, not paths or descriptions: the candidates for image 1 side by side,
the phone and iPhone sheets, the tablet and iPad sheets, the feature graphic, and
`contact_creative.jpg` (header and search asset with Apple's safe area outlined). Show the source
listing text next to them. Give your recommendation, ask about the few items that have a real
alternative, and ask for one yes on the rest as a whole. Every change means a new render shown and
a new round, as many as needed. No production translation, batch capture, film shoot or landing page starts
before the yes.

### 2 · Localise (scripts and cheap models)

1. Translate the approved local Play and Apple sources. Research Apple keywords per market.
   Use only the translation guidance from `asc-localize-metadata`. Write Apple results to
   `metadata/app-info/<locale>.json` and `metadata/version/<version>/<locale>.json` using
   the canonical fields in `asc-metadata-sync`. Preserve existing fields outside scope.
   This phase works offline without ASC access. Skip remote downloads, .strings files and
   uploads. Reserve all remote writes for separately approved SHIP actions.
2. Captions, including feature, header and search copy: `store-screenshots`, "Caption
   translation", one batch of locales per agent, done when `fshots.sh copy-check` exits 0.
3. Captures for the other locales in the background, then render. No agent watches them.
4. Review yourself: the longest languages (de, ru, fr), CJK, one RTL, and all tablet sheets.

### 3 · Film

Identify the destination before choosing a canvas. For a store-only request, use the preview
guidance below. For a full listing, track each requested cut separately at FINAL. An OK for
`film` only proves that a file exists. Verify its target, locale, duration, dimensions and poster.

**Store previews.** For a portrait phone app with portrait screenshots, start with portrait
on both stores. Use landscape for a landscape experience. Check the first useful action and
result at phone size with audio off. Keep faces, text and controls clear throughout the edit.

- **iOS App Store** — Match the screenshot aspect ratio for the main gallery. A mismatch
  moves the preview to “A Closer Look” on the product page. Previews can also appear in
  search. Choose a poster that communicates the result when autoplay is off. Use device
  footage, 15–30 seconds, up to 30 fps. Check accepted dimensions per device class
  (e.g. 886×1920 for portrait Face ID iPhones). The header and search slots below have
  separate specifications. [Apple specs](https://developer.apple.com/help/app-store-connect/reference/app-information/app-preview-specifications/) · [Preview guidance](https://developer.apple.com/app-store/app-previews/)
- **Google Play** — Match the core app experience. Both orientations work. Avoid black
  bars. The video may also appear on Home and Search. Show actual use within 10 seconds,
  aim for at least 80% in-app content and make the first 30 seconds stand alone for muted
  autoplay. Longer videos can continue on tap. Check the feature graphic with its central
  play button. Use a public or unlisted, embeddable YouTube video without ads or age
  restrictions. Avoid install prompts. [Play guidelines](https://support.google.com/googleplay/android-developer/answer/9866151?hl=en)
- **Measure** — Orientation affects presentation. Do not promise a ranking or install lift.
  Where traffic allows, compare the current listing against one preview change using Apple
  Product Page Optimization or Google Play Store Listing Experiments. Hold other assets and
  locale steady. Evaluate install conversion separately from search impressions. If the result
  is inconclusive, report uncertainty rather than naming a winner.

**Portfolio or landing master.** Use `app-showcase-film`, with the approved palette, type and messages. Its own two approvals still
apply, the outline and the master (it calls them Gate 1 and Gate 2: say "film outline" and "film
master" to the owner). Put the outline to the owner together with another gate when the timing
allows. A 5–30 s cut for the App Store header or search slot is possible (same pixel sizes, 30 or
60 fps, must read muted and loop), but no pipeline makes it yet: propose it, do not promise it.

### 4 · Landing page

`references/landing-page.md`. It reuses the approved renders, copy and icon. Build it without
waiting for the film, and add the film when its master is approved.

### FINAL gate · The finished assets

1. Run `listing_status.py` for all locales and the applicable validators. Use
   `$FORGE/scripts/fplay.sh check -v` for Play, `validate_metadata.py` and, for an app with purchases,
   `store_products.py check` as described in `app-store-release` for Apple, and `$FORGE/scripts/fshots.sh qa -v` and `copy-check` for the
   configured sets. Pass the inventory's printed version to `validate_metadata.py --version X.Y.Z`
   and verify it matches the intended release. Use the Play promo's own `--config` for its caption check. Resolve failures
   in scope and report any outstanding work outside it.
2. **Independent review** by a fresh agent that did not make the assets: every claim against the
   code, every caption against its image. Fix what it proves, then run step 1 again.
3. Show the contact sheets per device class, the header and search sheet, the film, a live preview
   of the landing page, what the review found, and the languages no human has read. Ask for the yes
   on the assets. It covers no upload.

### 5 · SHIP gate · Going out

Ask for each applicable action separately when ready. Show its exact target and changes.
Record the owner's affirmative answer under the corresponding `ship` key. Skip unchanged
actions. Pending actions are informational, never a request to perform them.

| Action | Show before approval | After approval |
|---|---|---|
| `landing` | Local preview and hosting target | Deploy first following `references/landing-page.md` and verify the live URLs |
| `play_draft` | `fplay.sh diff` with the intended filters and Publishing overview | Follow `play-store-aso` and run `fplay.sh push --pending-checked` with those same filters |
| `appstore_draft` | Editable draft version, metadata dry run, locales, device sets, assets and placements | Follow the listing phase of `app-store-release` and `asc-metadata-sync/references/asset-library.md` for upload and placement |
| `appstore_live` | Live version, exact fields, before and after per locale, public effect | Apply only the approved live changes and verify them on the storefront |
| `play_submit` | Saved draft, all pending changes and open extras | Follow “Submit for review” in `play-store-aso` |
| `appstore_submit` | Version, draft and every review item, including creative assets | Validate with `app-store-release` and use the appropriate review flow below |

**Apple metadata.** Resolve the target version ID and state. Before approval run
`asc metadata push --app APP_ID --version X.Y.Z --platform IOS --dir ./metadata --dry-run`
with the intended scope. Show the field diff. [Promotional text](https://developer.apple.com/app-store/product-page/)
on a live version can change publicly without review. Treat changes to live versions and any
other immediately public fields as `appstore_live`. Keep them out of draft approvals. Split mixed
plans using selective review artifacts in `asc-metadata-sync`. If the effect is unclear, resolve
it before writing. Recheck the target and diff before applying each approved plan.

**Play icon.** For a new or changed icon, stage the approved `assets/icon/play_store_512.png`
under the intended graphics locale folders and set `images` and `icon` in `play_listing.yaml`.
Verify staged files match the approved source and check every intended locale in
`play.icon_upload` and the filtered diff. Stop an intended icon push if any target is missing
unless the live hash already matches. Leave unrelated icons untouched.

**Play updates.** Check `tablet7`, `tablet10` and the feature graphic locally for each intended
graphics locale. Confirm that `play_listing.yaml` includes the intended folders, file names and
locales. A diff shows only changes. For a new set or a changed set in scope, expect its
`IMAGES` line. If unexpectedly absent, check filters, config and the live hashes before pushing.
Unchanged sets need no upload. A text-only refresh may have zero image changes. Never force
image uploads to fill the diff. If nothing changed, skip the push.

**Apple review.** For the first version, include the header and search assets with the version in
one submission using `asc-release-flow/references/multi-item-submissions.md`. Inspect the draft
and item IDs first. Avoid a second version-only submission. After a version has been approved,
standalone asset review is possible under `asc-metadata-sync/references/asset-library.md`.
Ask separately for any distinct submission, record its exact scope and verify the result.

Finish with the status output, what is live, draft or in review, and the next useful action.

## Asking the owner

- Ask only what is theirs: scope, name, positioning, look, languages that cost recurring work,
  anything public, anything paid. Find everything else in the code or pick the sensible default
  and say so.
- Batch: 1 to 4 questions per round, each with your pick first. One round per gate is the aim; the
  look gate takes as many as the images need.
  Use the question tool when there is one. A question must make sense without scrolling back.
- Visual choices need the pictures on screen. Two or three options, never a single take-it-or-leave-it.
- A yes given at one of these gates also counts for the specialised skill's own gate with the
  same content: never ask twice. It does not extend to uploads or submissions.
- While waiting, do only work the answer cannot change (fact checks, harness, simulators).

## Who does what

The owner's own instructions on models win over this table. Tiers: **script** (no model),
**cheap** (Haiku low effort, or zcode / GLM flash), **mid** (Sonnet, medium), **strong** (Opus).

| Job | Tier | Done when |
|---|---|---|
| Status, capture, render, validate, upload | script, run by you in the background | read all summaries and act on the exit code |
| Plan, gates, storyboard, source copy, final look | you | the owner's yes |
| Competitor and intent research for both stores | mid | dated files in `docs/`, every claim with a link, no invented volumes |
| ASO audit and keyword choice | strong | validators pass, evidence per change |
| First capture harness, tablet support in the harness | mid | one locale captured on every device class, `qa` passes |
| Flaky capture step | cheap, one locale log only | that locale and device pass |
| Caption and listing translation | cheap, one batch of locales each | `copy-check` / `fplay.sh check` / `validate_metadata.py` pass |
| Strings that still fail the gate | strong, only those strings | the same gate |
| Film harness and edit | mid | `check_take`, `check_film`, `readcheck` pass |
| Landing page design | you or strong, with `impeccable`; translations cheap | the checks of `landing-page.md` |
| Independent review at the final gate (claims vs code, caption vs image) | strong, fresh context | only real problems, each with file and evidence |

Every brief holds: the goal, the files to read (paths, not pasted content), the decisions already
taken, what not to touch, the exact command that proves it is done, and "send long output to a
file, report only the last line and the errors". One job per agent, at most two agents writing
code, and no agent that waits on a simulator or a render.

Costs to watch: image tokens (read contact sheets, then single images only when something looks
off), agents watching builds, and re-translation after a late copy change (the look gate exists for that).

## When something blocks

- A simulator or emulator is busy: another session is using it. Do other work and tell the owner;
  never shut it down.
- A device class cannot be captured: say which, why, and what it would take, then ask. Until the
  owner waives it, it stays open in the status.
- A file is ready but the store has no slot for it yet (new device classes, a missing display type in
  `asc`): keep the files, tell the owner "ready, upload blocked by the store", and note it under
  `decisions`. It is neither done nor waived.
- No API key (`asc`, Play service account): finish everything local, then list the one-time setup
  steps. Never handle the keys yourself.
