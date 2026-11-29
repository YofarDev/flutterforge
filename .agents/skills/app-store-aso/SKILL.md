---
name: app-store-aso
description: Audit and optimise the Apple App Store listing of one of the owner's Flutter apps, pre-launch (metadata only) and post-launch (App Analytics, product page tests, custom product pages). Researches competitors and search intents, runs a separate DISCOVERABILITY audit (name, subtitle, keywords, category, locales) and CONVERSION audit (icon, first screenshots, captions, previews, promo text, ratings), writes metadata in the asc canonical layout and validates it, then plans localisation, PPO A/B tests and custom product pages. Use for "App Store ASO", "App Store keywords", "subtitle", "optimise App Store listing", "custom product page", "App Store A/B test", "App Store conversion", "keyword field", "improve my iOS listing".
---

# App Store ASO

Maximise relevant App Store discovery and product-page conversion for one app. Orchestrates the vendored `asc-*` skills and the
owner's tools; it does not duplicate them. Mirrors `play-store-aso` (same honesty rules); store-agnostic reasoning lives in
`~/.claude/skills/play-store-aso/references/aso-rules.md` (claims must exist in the app, no invented numbers, one variable per test).

Read before anything else:

1. `LESSONS.md` (this folder). One line per past lesson; follow it.
2. `references/apple-aso-rules.md` (every rule with a source URL and a label APPLE / REC / OBS / UNVERIFIED).
3. `references/practitioner-observations.md` when planning changes or reading analytics (field reports from indie devs, 2026,
   tagged DATA / CONSENSUS / VENDOR / CONTESTED; all OBS, never Apple facts).
4. `references/target-languages.md` when choosing locales: 24 app languages by default (tiers 1-2, tier 3 on demand),
   about 30 App Store listing locales including regional variants (en-GB, en-AU, en-CA, es-ES, fr-CA, pt-PT), the
   translation pipeline and the screenshot tiers.

Apple does not publish its ranking algorithm. Never present an OBS or UNVERIFIED item as an Apple ranking factor.

## Modes

| Mode | When | What is possible |
| --- | --- | --- |
| **Pre-launch** | no App Store Connect (ASC) access or app not live | metadata audit and drafts in `metadata/`, competitor research, keyword strategy, screenshot recommendations, validation |
| **Post-launch** | app live in ASC | everything above plus App Analytics, tags review, PPO tests, custom product pages, keyword/rank data. Every post-launch step is tagged **[POST-LAUNCH]** and is skipped (with a note) in pre-launch mode |

State the mode at the top of the audit. In pre-launch mode never write "performance", "ranking improved" or invent a baseline.

## Operating principles

- Every claim in the listing must exist in the app on **iOS** (guideline 2.3). Android-only features (e.g. inbound share intent) do not belong.
- Distinguish Apple requirements, recommendations (REC), industry observations (OBS) and hypotheses. Label them in the audit.
- Never invent search volumes, popularity, rankings, difficulty or competitor metrics. No data = write "no volume data".
- Keep existing metadata files; edit via the Edit tool and show old -> new for name, subtitle, keywords.
- **Drafts are not publishing.** Never run `asc metadata push`, create/submit CPPs or PPO tests, or change anything in ASC without explicit approval.
- Do not touch screenshots, icon or code in an ASO task; screenshot findings go in the audit only (another skill makes them).
- Do not stuff keywords, use competitor names or trademarks, repeat category words, or put prices in metadata.

## 0. Preconditions and inputs

- Repo layout: `metadata/app-info/<locale>.json` (name, subtitle, privacyPolicyUrl) and `metadata/version/<ver>/<locale>.json`
  (description, keywords, promotionalText, supportUrl, marketingUrl; no `whatsNew` on a first version). Exactly one version folder.
  Format is the `asc-metadata-sync` canonical layout; locale codes follow ASC (`en-US`, `fr-FR`, `de-DE`, `es-ES`, `it`, `ja`, `ko`, `pt-BR`, `zh-Hans`).
- Existing notes: `docs/app-store/listing-notes.md`, `docs/app-store/STATUS.md`, `docs/play-store/listing-*-aso.txt` (the Play copy is the source, rewritten for Apple fields).
- Output folder: `<repo>/docs/app-store/aso/<YYYY-MM-DD>-audit.md`. If `docs/` is gitignored (e.g. unrot), use `<repo>/metadata/aso/` instead.
  Check with `git check-ignore docs`. Keep this folder out of `metadata/version/` and `metadata/app-info/` so `asc metadata push` and the validator ignore it.
- Tools in this order of preference: Apple Ads keyword suggestions (account needed), Astro MCP (via `asc-aso-audit` phase 2), the free
  iTunes Search endpoint + `apps.apple.com` pages for competitor discovery. State which was used.

## 1. Gather app facts (local, read-only)

Same discipline as the Play skill, for iOS:

- Bundle id (`ios/Runner.xcodeproj/project.pbxproj`, `PRODUCT_BUNDLE_IDENTIFIER`); it can differ from the Android id.
- `CFBundleDisplayName` (home-screen name) vs the store name: Apple 2.3.8 expects them to be similar.
- What the app really does on iOS: count content from data files; list features; check each description bullet against code
  (`grep` for the capability; check `ios/` for extensions, entitlements, permissions). **Android-only features must not be claimed.**
- Languages: UI locales (`CFBundleLocalizations`, `lib/l10n/`) vs listing locales in `metadata/`; record separately.
- Monetisation (ads, IAP/subscription), account requirement, iPad support, review prompt (`in_app_review`).
- Categories chosen in `listing-notes.md` (primary and secondary): note their words (they are indexed; keywords must not repeat them).
- Existing screenshots/promo assets (`assets/appstore/`): list only; if another agent is generating them, do not modify.

## 2. Competitor and search-intent research

Goal: find the 5-8 apps a user meets for the app's intents in each target storefront, then build an **intent map** (never a keyword dump).

1. **Intents**: write 6-10 per locale: category ("comic maker"), function ("add speech bubbles to photo"), content/format ("comic strip", "meme"),
   audience, use case. Use the user's words in that language, not translations.
2. **Competitor discovery (free, no account)**: for each intent and storefront
   `curl -s "https://itunes.apple.com/search?term=<q+q>&country=<cc>&entity=software&limit=10&lang=<xx_xx>"` and read `trackName, sellerName,
   primaryGenreName, averageUserRating, userRatingCount, screenshotUrls, languageCodesISO2A, price`. Not the same as in-app ranking:
   say so, record date + storefront, and never write "ranks #n".
3. **Subtitle and IAP** are not in that API: fetch `https://apps.apple.com/<cc>/app/id<ID>` (WebFetch) for the 3-5 closest apps.
4. **Keyword popularity** (optional): Apple Ads keyword suggestion tool (relative indicator only), or Astro MCP through `asc-aso-audit`
   phase 2 (`get_keyword_suggestions`, `extract_competitors_keywords` per store). If neither exists: "no volume data" and rely on competitor naming evidence.
   Apple's popularity covers only the top terms per genre/country: a **5 on a long-tail term means "no data", not "low demand"**.
   Third-party popularity/difficulty scores disagree with each other; never quote them as volume.
4b. **Free long-tail screen** (works pre-launch, OBS): (a) the phrase autocompletes when typed slowly in the App Store search bar
   (ask the owner, or note "not checked"); (b) top-10 `userRatingCount` from the search endpoint: mostly <500 ratings = winnable for a
   new app, several 10k+ = not yet; (c) whether top-10 names contain the exact phrase. Record the three per candidate phrase.
4c. **Local wording**: same language, different storefront terms (en-US "PEMDAS" vs en-GB "BIDMAS"); a Google keyword tool or local
   forums/reviews show how people phrase it (proxy only, label it). **[POST-LAUNCH]** the Apple Ads Search Terms report from a small
   exact-match campaign is the only source of real query strings (ASC shows none); needs owner approval (spending gate).
5. Record per competitor: name, subtitle, category, rating and count, price model, screenshot count, languages, last update, what it
   says in the first screenshot. Do not copy their text. Never put a competitor name in our keywords.
6. Output: intent table (phrase, intent, relevance to our real features, evidence, competitors seen, destination field
   name / subtitle / keywords / CPP / none, confidence).

## 3. DISCOVERABILITY audit (separate from conversion)

Question: "do we appear for the right searches?" Per locale:

1. **Field inventory** with lengths: name /30, subtitle /30, keywords /100, plus category words.
2. **Indexed token set** = name + subtitle tokens (+ category words + developer name). Keyword field must not repeat them, nor plurals.
   Run `asc-aso-audit` phase 1 (waste, utilisation, separators, cross-locale) and our validator (step 5).
3. **Coverage matrix**: intents x fields: which intent words are covered, which only by combination (OBS: Apple combines words of one
   localization), which missing. Flag generic or unproven words (`app`, `free`, feature words nobody searches).
4. **Budget**: keywords >=90/100 used; subtitle 20-30; name not stuffed. Bytes vs characters for accents and CJK (rules file section 2).
5. **Competitor naming pattern**: which terms top apps place in name/subtitle (e.g. maker/creator): are we missing a pattern?
6. **Category**: primary should match the dominant competitor category; secondary adds a second browse surface; irrelevant category
   = rejection risk (Apple search page).
7. **Locale strategy**: which storefronts matter; localized keywords per market (not translations); which languages the app can really serve.
   OBS only: other localizations may index in the same storefront (rules file section 5). Pre-launch: do not exploit; post-launch: experiment.
   Post-launch, pick new locales from territories that already show impressions/downloads; field reports show many locales add
   impressions but no downloads.
7b. **Name and locale-name risk**: every localized name must be free of local trademarks (a generic-looking word can be registered:
   Apple forwarded a complaint over a zh-Hans name word; check the local office, China = CNIPA) and must not equal a competitor's app
   name in any locale (one report: account termination, 5.6.2). Flag "trademark search not done" in the audit for each new locale name.
7c. **iPad-only apps**: most searches happen on iPhone; say so if the app is iPad-only.
8. **Tags** (US, en-US-driven): keep en-US metadata accurate; **[POST-LAUNCH]** review tags, deselect wrong ones; `asc app-tags list`.
9. **CPP keyword opportunities**: intents that deserve their own page; keywords must already be in the version keyword field
   (`references/custom-product-pages.md`). List only; do not create.
10. **Surfaces**: In-App Events / promoted IAP as additional discovery (only if there is a real occasion). **[POST-LAUNCH]**.

## 4. CONVERSION audit

Question: "does the page turn a visit into a download?" Inspect the actual assets, not their descriptions. State what could not be inspected.

| Element | Check |
| --- | --- |
| Icon | recognisable small, distinct from competitors, no alpha (APPLE), matches name (2.3.8) |
| First 3 screenshots | what search shows (for most users the search card IS the listing: ~2-3% of impressions open the page); core value in 2 s; real UI in use (2.3.3); one benefit each; slot 1 = outcome or the searched phrase in large words, legible at ~1/6 size; the differentiator (e.g. a feature in the subtitle) is visible |
| Review-risk wording | no price words in captions ("Free", "5 GB free": flagged under 2.3.7), no other platforms anywhere (2.3.10), no device frames/hands in previews; review can flag text it passed on earlier versions |
| Sequence | story order, 1-10 shots, iPad shots real iPad UI, dark mode shot if supported, no repeated images |
| Captions | readable at thumbnail size, natural feature words, no stuffing; do not claim they rank (UNVERIFIED) |
| App preview | <=30 s, device capture, works muted, first seconds compelling; optional; weak video is worse than none |
| Promotional text | <=170, not indexed, use all of it for value/seasonal hook (editable without review) |
| Description | first sentence = what + for whom; bullets; accurate; no prices; IAP terms and links as validator requires |
| Ratings | count and value per storefront, review themes, prompt timing (<=3/365 d), reply policy |
| Expectation match | free vs Premium surprise, ads, watermark, permissions; wording must match behaviour (2.3.1) |
| Localised assets | each locale has its own screenshot text; a CPP needs screenshots in each localization it uses |
| New 2026 assets | product page header / search result assets exist; optional; Apple states no ranking effect; sizes, safe area, iOS 27 gating and per-language placement in rules file section 4; nobody has conversion data yet |

Rate each finding: impact / confidence / effort (high-medium-low); separate facts from hypotheses.

## 5. Write metadata (asc canonical) and validate

Edit `metadata/app-info/<locale>.json` and `metadata/version/<ver>/<locale>.json` with Edit (not `sed -i`).
Rules to apply (details in rules file): name = brand + best niche phrase; subtitle = value statement without name words; keywords =
specific, comma without spaces, no name/subtitle/category words, no plurals duplicates, no trademarks/competitors, >=90/100; promo
text uses most of 170; description first sentence strong; remove any claim not true on iOS.

Validate (must print `0 violations`, exit 0):

```bash
uv run python -I ~/.claude/skills/app-store-release/scripts/validate_metadata.py <repo> [--subscription]
```

The validator does not check: category words, byte length of accented/CJK keywords, truthfulness of claims, sticker-like wrong
keywords. Check those by hand and in the audit. Optionally run the vendored `asc metadata validate --dir ./metadata` and the
`asc-aso-audit` offline phase when `asc` is installed.

Change policy: change a field only when the audit shows a clear improvement backed by evidence (competitor pattern, rule violation,
unused budget, false claim). Otherwise leave it and say why. Show old -> new for name, subtitle, keywords. Hypotheses stay labeled.

- **Never remove a proven intent phrase** (the category term people search, e.g. "Code Editor") from the name to make room for a
  differentiator or slogan; field reports show rank and downloads drop within a day and recover only when it comes back.
- Rank reacts to name/subtitle changes within about a day; conversion needs 1-3 weeks. Record the previous values in the audit so a
  bad update can be reverted in the next version.
- **[POST-LAUNCH]** one field group per release; stagger: name/subtitle/keywords first, new locales 1-2 weeks later, screenshots after,
  so each lift is readable. A brand new app: no conclusions during the launch spike (first ~2 weeks).

## 6. Localisation per market

- Use `asc-localize-metadata` for translations of description / promo / subtitle; but **keywords are researched per market**, not
  translated (its own rule). The name usually stays the brand + a local niche phrase.
- Per locale repeat steps 2-5 with local intents and local competitors (FR example: "bulle bd", "créer une bd", "phylactère").
- Prioritise real markets and languages the app serves; not every UI language needs a listing, but each listing needs matching screenshots.
- Check for keywords that name features the app lacks (stickers, filters, AI) in every locale; remove them.
- ASC now supports 50 localizations (2026-03-31); adding one needs a new version and screenshots.
- What's New: `asc-whats-new-writer`; not on the first version (validator forbids `whatsNew` there).
- Screenshots and feature art: `play-store-screenshots` (owner's generator), sized/validated with `asc-screenshot-resize`.

## 7. [POST-LAUNCH] experiments, CPP, analytics

Skip entirely in pre-launch mode; write the plan into the audit instead.

- **Analytics**: cadence, metric definitions and the diagnosis table in `references/analytics-diagnosis.md`. Run the discoverability
  and conversion audits separately: low impressions -> discoverability; impressions ok but low conversion -> conversion.
  Never conclude below ~100 impressions or ~10 downloads.
- **PPO (A/B)**: up to 3 treatments, 90 days, icon / screenshots / previews only, app must be live, one test at a time. Plan and rules in
  `references/custom-product-pages.md`. One variable, hypothesis first, 90% confidence. Low-traffic apps: skip and ship the reasoned variant.
- **CPP**: up to 70 pages, different screenshots/previews/promo text/keywords, unique URL. Create only with a distinct intent and
  enough traffic. Keywords come from the version keyword field.
- **Tags review (US)**, **In-App Events**, **ratings prompt** health, **Apple Ads** keyword insights as a research input
  (Search Terms report; exact match; Search Match in its own group with exact terms as negatives). Ads rent visibility, they do not
  buy durable organic rank; never recommend ad spend "to boost ranking".
- **AI-assistant referrals** (weak evidence): check Sources > App/Web Referrer for `chatgpt.com`; recommend only free hygiene (one
  consistent plain sentence about what the app does and for whom, on listing, website and profiles).
- **Cross-locale keyword test** (OBS): only with rank tracking; one change per version; record the outcome in LESSONS.md.
- Each experiment/CPP/event needs explicit approval before creation or submission.

## 8. Approval gates and write-back

Gates (stop and ask each time):

1. Before editing live ASC data (`asc metadata push`, `asc metadata keywords apply`, `asc apps info edit`, CPP/PPO/event creation).
   Saving local drafts needs no approval.
2. Before **submission for review** of anything.
3. Before spending (Apple Ads) or creating accounts.
4. Before changing screenshots, icon, categories or price.

Push path when approved (via `asc-metadata-sync`): `asc metadata validate` -> `asc metadata push ... --dry-run` -> show diff -> push.
The app record must exist (see `app-store-release`).

Wrap up:

- Audit file written in the output folder (sections: mode and data limits, app facts, competitors, discoverability, conversion,
  changes applied old -> new, spotted-elsewhere, post-launch plan, open questions).
- Update `docs/app-store/STATUS.md` only if it tracks listing status; do not overwrite unrelated text.
- Append dated lessons to `LESSONS.md` (symptom -> cause -> fix), including vendored-skill rules that proved wrong.
- Report to the owner: what was audited, which fields changed (old -> new), what is only a hypothesis, what is blocked on ASC access,
  the next highest-impact action (from the audit, not a generic list).

## Source map

| Need | Where |
| --- | --- |
| Verified Apple rules, labels, URLs | `references/apple-aso-rules.md` |
| CPP and PPO facts, plans | `references/custom-product-pages.md` |
| Metrics, cadence, diagnosis table, analytics pitfalls | `references/analytics-diagnosis.md` |
| Indie field reports (what moved numbers, what got flagged) | `references/practitioner-observations.md` |
| Offline keyword audit, Astro phase | `asc-aso-audit` |
| Metadata files, pull/push | `asc-metadata-sync` |
| Translation, release notes | `asc-localize-metadata`, `asc-whats-new-writer` |
| Screenshots | `play-store-screenshots`, `asc-screenshot-resize` |
| Validator, release phases | `app-store-release` (Phase 4), `ios-readiness` (`references/review-rules.md`, 2.3) |
| Play counterpart | `play-store-aso` |

Official pages: <https://developer.apple.com/app-store/search/>, <https://developer.apple.com/app-store/product-page/>,
<https://developer.apple.com/app-store/product-page-optimization/>, <https://developer.apple.com/app-store/custom-product-pages/>,
<https://developer.apple.com/app-store-connect/analytics>, <https://developer.apple.com/app-store/review/guidelines/>,
<https://developer.apple.com/news/>. When Apple's pages and this skill disagree, Apple's current page wins; update the rules file and LESSONS.md.
