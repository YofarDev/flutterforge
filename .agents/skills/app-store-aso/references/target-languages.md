# Target languages (all owner apps, current and future)

Policy revised 2026-11-29. Shared by `app-store-aso`, `play-store-aso`, `store-screenshots`, `app-store-release`,
`ios-readiness`. Markers: **V** = seen on the cited page on 2026-11-29; **U** = UNVERIFIED (search snippet, secondary
source or inference); **EST** = our own estimate from the owner's apps.

## 0. Decisions

1. **App UI languages: 24 by default** (tier 1 = the 16 already in la_cabine and unrot, plus tier 2 = 8 cheap, high-iOS
   languages). Tier 3 (10 more) only when an app shows traction in that market. Skip the 9 new Indic App Store languages,
   Urdu and the Play-only extras. Ceiling: 34 languages.
2. **Store listing candidates** (up to about 30 App Store locales, select per §4). These are the 24 app languages plus 6 regional variants of
   languages the UI already has: en-GB, en-AU, en-CA, es-ES (or es-MX), fr-CA and pt-PT. Each variant adds its own
   keyword field and recurring copy, asset and QA work. Never add a listing locale for a language the UI lacks.
3. **Translation:** small models write the strings, inside a deterministic, blocking ARB gate. Advisory semantic checks
   then flag weak strings, which a stronger model re-translates. All tools are free and use commercial-safe licences.
   CometKiwi and xCOMET are non-commercial, so they are excluded.
4. **Screenshots:**
   - Real localized captures for 11 locales.
   - Localized captions over the en-US capture for the other app languages.
   - Regional variants get a copy of their parent language's set, never an empty slot. An empty slot falls back to the
     *primary* language (English), not to the parent.

## 1. Reach facts

### 1.1 Stores

| Fact | Value | Source | |
|---|---|---|---|
| App Store storefronts | 175 countries/regions | <https://www.apple.com/newsroom/2026/06/app-store-ecosystem-reaches-1-point-4-trillion-usd-as-developers-thrive-globally/> | V |
| App Store weekly users | over 850 M on average (2025) | same | V |
| App Store Connect metadata localizations | 50, 11 added 2026-03-31 (bn gu kn ml mr or pa sl ta te ur) | <https://developer.apple.com/news/?id=97t4mt64> | V |
| Google Play listing languages | 86 codes (iw-IL, no-NO, fil, es-419, zh-CN/TW/HK, en-IN/SG/ZA…) | <https://support.google.com/googleplay/android-developer/answer/9844778> | V |
| Google Play countries / users | "190 countries" (2016), "2.5 B monthly users" (undated blog) | <https://android-developers.googleblog.com/2016/08/expand-your-global-reach-on-google-play.html> | U |
| Mobile OS share, world, Oct 2026 | Android 72.4 %, iOS 27.6 % | <https://gs.statcounter.com/os-market-share/mobile/worldwide> | V |

### 1.2 Which listing language each App Store storefront shows

From Apple's storefront table (<https://developer.apple.com/help/app-store-connect/reference/app-information/app-store-localizations>, V).
Each storefront has a default language plus additional languages.

- **English (U.K.) is available in 172 of 175 storefronts.** It is the *default* in 135 of them, including the UK,
  India, Israel, the Gulf, Poland, Nordics except Sweden, SE Asia and Africa. So en-GB is the English most of the world
  sees, not a niche variant.
- Spanish (Mexico) is the default in 16 storefronts (all of Latin America) and is also offered in the US.
  Spanish (Spain) is offered only in Spain.
- Chinese (Traditional) is the default in Taiwan, Hong Kong and Macao (one locale for all three) and is also offered in
  the US.
- The **US** storefront offers, besides en-US: ar, zh-Hans, zh-Hant, fr, ko, pt-BR, ru, es-MX and vi.
- Single-storefront languages:
  - Hebrew: Israel.
  - Catalan: Spain.
  - Malay: Malaysia.
  - Slovenian: Slovenia.
  - Thai: Thailand.
  - The 10 Indic languages: India only. Urdu is also offered in Pakistan. Bangladesh has no storefront in the table.
- Fallback for users: "If no localization matches a user's language setting, the next most relevant localization is
  used. In other countries or regions, your metadata displays in the primary language."
  (<https://developer.apple.com/help/app-store-connect/manage-app-information/localize-app-information>, V)
- Users "can search using localized keywords in all countries or regions where the App Store supports" that language
  (same page, quoted in `apple-aso-rules.md` §5). So every added listing locale is one more keyword field in every
  storefront that offers it. US cross-indexing of other locales is a vendor observation (U); see §5 of that file.

### 1.3 iOS share in the main markets (StatCounter mobile OS, Oct 2026, V)

Via the CSV endpoint of <https://gs.statcounter.com/os-market-share/mobile/worldwide>.

| ≥ 45 % iOS | 30-45 % | 20-30 % | < 15 % |
|---|---|---|---|
| DK 67, SE 56, JP 54, US 52, NO 52, TW 52, GB 50, HK 46 | SA 42, UA 39, KR 39, PL 39, VN 38, IT 38, MY 37, FR 36, CZ 33, FI 32, NL 31, CN 30 | GR 29, PT 29, IL 29, RU 28, DE 28, ES 27, HU 27, BR 26, RO 26, MX 26, TH 24, TR 23, ID 21 | AE 19, EG 18, PH 14, IR 9, PK 8, BD 7, IN 5 |

### 1.4 Downloads, speakers, English proficiency

- **Downloads, 2025** (AppTweak, <https://www.apptweak.com/en/reports/app-downloads-by-country>, V):
  - India is #1 overall (19.1 B), but only #6 on iOS (1.1 B).
  - Brazil is #3 overall (9.0 B) and #4 on iOS.
  - Indonesia is #4 overall (6.1 B) but outside the iOS top 10.
  - Turkey is #7 overall; Germany is #9 overall and #8 on iOS.
  - On iOS, Japan is #3, Vietnam #9 and France #10.
  - The same page also says India had "over 28 B" Google Play downloads, which contradicts its own table (U).
- **Spending by country:** no verified 2025 ranking found.
  - Sensor Tower: US spend nearly $60 B in 2025, with the UK, DE and FR leading Western European growth
    (<https://sensortower.com/blog/state-of-mobile-2026>, V).
  - Japan is described as the #3 consumer-spend market at $16.5 B in 2024 (U).
- **Total speakers, L1+L2, Ethnologue 2026** (<https://en.wikipedia.org/wiki/List_of_languages_by_total_number_of_speakers>, V),
  in millions: en 1,493, zh 1,183, hi 611, es 561, ar (MSA) 335, fr 334, bn 274, pt 269, id 255, ur 246.
  Other languages were not retrieved, and internet users per language were not retrieved (the Internet World Stats
  certificate had expired).
- **English proficiency** (EF EPI, <https://www.ef.com/wwen/epi/>, V): SE #1, DK #3, DE #4, NL #5, NO #8, PL #15, FI #17.
  Japan is in the "very low" band (U). High proficiency means an English UI is *usable* there. It does not mean it
  converts as well as the native language.
- **India:** in 2016, 234 M Indian-language internet users against 175 M English users (KPMG-Google 2017 report, U).
  We found no recent data on which UI language Indian phone users choose.
- **Localization uplift** (vendor or anecdotal, U):
  - Distimo (old, iPhone, 12 countries): +128 % downloads per localized country.
  - Pedometer++ (2014): +60 % overall downloads after 8 languages
    (<https://www.david-smith.org/blog/2014/02/11/effectiveness-of-localization/>).
  - No Apple or Google figure exists.

## 2. What one more app language really costs

LLM tokens are close to free. The rest is not:

| Cost | Scales with | Owner-app numbers |
|---|---|---|
| Every future UI string × N | strings changed × languages | ARB sizes: comic_bubble 331 keys / 6 k chars, la_cabine 626 / 15 k, who_made_this_movie 656 / 17 k, unrot 696 / 19 k (EST, counted 2026-11-29). At 24 languages, each new key means 23 translations that must pass the gate. |
| Context to translate well | keys without `@key.description` | Descriptions per app: la_cabine 481/626, unrot 313/696, comic_bubble 95/331, who_made_this_movie 44/656 → backfill first. |
| Plural rules | ICU plurals × categories | Today 0-16 plural keys per app. ar needs 6 categories; ru, uk, pl and cs need 4 (§5). |
| Fonts / glyphs | new scripts | Custom display fonts (unrot pixel/Tektur, who_made_this_movie display serif, comic_bubble ComicTokens) are Latin-centric. Missing glyphs fall back to the system font, so the text does not break but the look is mixed (U, verify per app on the simulator). CJK, Thai, Devanagari and Arabic are already covered by tier 1. Tier 2 adds no new script. Tier 3 adds Greek and Hebrew. Indic adds 9 scripts. The screenshot generator (headless Chrome) needs the fonts too (`theme.fonts.by_locale`). |
| RTL | ar, he, ur, fa | Mirroring, directional icons and paddings. Paid once with ar (tier 1). Each extra RTL language is mostly QA. |
| Text length | long languages | de, fi, ru, el, hu, ta and ml overflow first. Indic scripts are also tall: line height and clipping. |
| Layout-matrix tests | locales × screens | unrot: about 6 min for 16 locales → about 9 min for 24 (EST, linear). Tag them so focused runs skip them. |
| Screenshot capture | locales × devices | 31 s/locale (la_cabine) to 2.8 min/locale/device (comic_bubble), one simulator at a time. |
| Store metadata upkeep | listing locales × releases | Apple fields validated with `validate_metadata.py` and Play fields with `fplay.sh check -v`. |
| Translation quality risk | language resource level | Small models are weakest on low-resource languages (or, pa, kn, ml, te, mr…), and free checkers cover them least (§6.3). Mistakes go unnoticed because nobody on the team reads them. |

## 3. App UI languages

| Tier | Languages | Decision |
|---|---|---|
| 1 — core (16) | en, fr, de, es, it, pt-BR, ja, ko, zh-Hans, ru, tr, ar, hi, id, th, vi | Every app. Already in la_cabine and unrot. |
| 2 — default additions (8) | zh-Hant, nl, pl, uk, sv, da, nb, fi | Every app. No new script, no new RTL; pl/uk plurals equal ru's. |
| 3 — on demand (10) | he, cs, ro, hu, el, ms, ca, sk, hr, sl | Only after store analytics show that market. |
| Not recommended | bn, mr, ta, te, gu, kn, ml, pa, or, ur; Play-only fil, fa, sw, bg, sr, lt, lv, et… | See why below. |

**Why tier 2:**
- **zh-Hant:** default in TW, HK and MO, offered in the US. iOS share is 52 % in TW and 46 % in HK. CJK fonts are already
  there, and it needs only the `other` plural.
- **nl:** default listing in NL; offered in Belgium and Suriname. iOS 31 %.
- **pl:** iOS 39 %. Its plurals use the same 4 categories as ru.
- **uk:** iOS 39 %. Many Ukrainian users won't want a Russian fallback.
- **sv, da, nb:** the highest iOS shares anywhere (56, 67, 52 %) and rich markets. Swedish is Sweden's *default* listing
  language. English proficiency is high, so the gain is conversion rather than usability.
- **fi:** iOS 32 %. Finnish words are long, so it is the layout canary for the Nordics.
- **Cost:** all 8 use Latin, Cyrillic or Han scripts the app already renders.

**Why tier 3 only on demand:**
- Small populations with mostly low iOS shares: CZ 33, GR 29, IL 29, HU 27, RO 26 %.
- Each one brings something new:
  - cs and sk: 4 plural categories each.
  - sl: a `two` category.
  - hr and ro: `few`.
  - el: Greek glyphs in custom fonts.
  - he: a second RTL language, with plural one/two/other.
- ca and ms each reach a single storefront (Spain, Malaysia), and their users mostly also read es or English.
- Add one when App Analytics or the Play Console shows real impressions from that country.
  Play's own "language recommendations" banner is a free signal
  (<https://support.google.com/googleplay/android-developer/answer/9844778>, V).

**Why not the Indic languages, Urdu and the Play-only extras:**
- **Low iOS reach and the weakest checks.** India is 5 % iOS, Pakistan 8 %, Bangladesh 7 %, and Bangladesh has no
  App Store storefront in Apple's table. These are the lowest-resource languages for small models, and free checkers
  cover them least.
- **Hindi and English already cover the market.** The Indian App Store defaults to English (U.K.). Hindi (tier 1) already
  covers the largest Indian-language group.
- **New scripts, long text.** Each Indic language adds a new script, and ta/ml text runs long.
- **ur:** RTL Nastaliq, whose very tall lines break fixed-height layouts.
- **fa:** Iran is not a Play or App Store paying market (U).
- **fil, sw:** their users read English well (U).
- **Revisit** only for an app with India-specific traction, starting with bn, mr and ta.

## 4. Listing locales

Choose per app and per store. The table is a candidate pool. Keep current listing coverage
unless explicitly asked to retire it. Evaluate new locales before translation or capture.

| Locale and store | UI support | Demand evidence and date | Opportunity | Initial effort | Effort per release | Decision and review date |
|---|---|---|---|---|---|---|
| | | | | | | | |

- Before launch use audience fit, local query wording and comparable products as proxies.
  Start with the primary market and supported markets with a clear use case. Label uncertainty.
- After launch use territory-level search visits or impressions, conversion, retention,
  revenue where available, and review requests. Compare matched sources and time windows.
- Estimate translation, keyword research, capture time by device, font and RTL QA, review
  and recurring release notes. Where time or money is unknown, use low/medium/high with reasons.
- Add a locale when demand and expected benefit justify maintaining it. Pilot one market
  when evidence is weak. Defer unsupported UI or high-cost markets with little evidence.
  Revisit quarterly and after material traffic changes. Never infer demand from speaker count alone.

Rules:
- One app language feeds its listing locale plus its regional variants. Never list a language the UI lacks: users install
  for it, then churn. Apple's product page also lists the binary's languages; that it reads them from the binary's
  `.lproj` folders is U.
- On the App Store, a variant's keyword field holds *different* words from its parent's to add reach only where that
  storefront also offers the parent. A variant that is the main localization of its language in a storefront (en-GB in the
  UK, fr-CA in Canada) needs the core set (lesson from la_cabine, 2026-11-30).
- On Apple, adding a locale needs a new app version (`apple-aso-rules.md` §5).

| App language | App Store locales | Play codes |
|---|---|---|
| en | en-US (primary), **en-GB**, en-AU, en-CA | en-US (default), en-GB, en-AU, en-CA (en-IN optional) |
| es | es-MX, es-ES | es-419, es-ES (es-US optional) |
| fr | fr-FR, fr-CA | fr-FR, fr-CA |
| pt-BR | pt-BR, pt-PT (listing adapted to European Portuguese; UI stays pt-BR) | pt-BR, pt-PT |
| zh-Hans / zh-Hant | zh-Hans / zh-Hant | zh-CN / zh-TW + zh-HK (copy of zh-TW) |
| de it ja ko ru tr ar hi id th vi | de-DE, it, ja, ko, ru, tr, ar-SA, hi, id, th, vi | de-DE, it-IT, ja-JP, ko-KR, ru-RU, tr-TR, ar, hi-IN, id, th, vi |
| nl pl uk sv da nb fi | nl-NL, pl, uk, sv, da, no, fi | nl-NL, pl-PL, uk, sv-SE, da-DK, no-NO, fi-FI |
| tier 3 | he, cs, ro, hu, el, ms, ca, sk, hr, sl-SI | iw-IL, cs-CZ, ro, hu-HU, el-GR, ms-MY, ca, sk, hr, sl |

- Totals: 24 languages give **30 App Store listing locales** and about 31 Play listings.
- **ASC codes:** from the `asc` locale list. Re-check against
  <https://developer.apple.com/documentation/appstoreconnectapi/managing-metadata-in-your-app-by-using-locale-shortcodes>
  when adding one (U).
- **Play codes:** V from answer 9844778.
- **Play has no keyword field.** Regional variants there only tailor copy, so en-AU, en-CA and en-IN can wait.
- **Play automatic translation:** for languages not added, users "can choose to view an automated translation"
  (V, same page). So Play reach beyond the 24 is partly free.
- **Play's Gemini "app strings translation"** only processes `strings.xml` (V, same page). It does not touch Flutter
  ARB strings, so do not rely on it for the UI.

## 5. Plural categories (CLDR via Babel 2.19.0, run 2026-11-29)

`uv run --with babel python -c "from babel import Locale; print(Locale.parse('ar').plural_form.tags)"`
(`other` is always required; chart: <https://www.unicode.org/cldr/charts/latest/supplemental/language_plural_rules.html>).

| Categories | Languages |
|---|---|
| other only | ja, ko, zh-Hans, zh-Hant, id, th, ms |
| one, other | en, de, nl, sv, da, nb, fi, tr, hi, vi, hu, el, bn, ta, ur |
| one, many, other | fr, es, it, pt, ca (`many` = millions, e.g. "1 000 000 de …") |
| one, few, other | ro, hr |
| one, two, other | he |
| one, two, few, other | sl |
| one, few, many, other | ru, uk, pl, cs, sk |
| zero, one, two, few, many, other | ar |

Flutter `gen-l10n` only requires `other`, so a missing category compiles and is silently wrong. The gate (§6.3) checks
each target plural against this table.

## 6. Translation pipeline for small models (Haiku low / GLM flash low)

### 6.1 Inputs that raise quality for free

- **Per-app glossary** (`l10n/glossary.yaml`, proposed):
  - Do-not-translate terms: brand, app name, feature and currency names.
  - Fixed translations per language.
  - Register per language: tu/vous, du/Sie, tú/usted, polite Japanese.
  - Tone, and max lengths for tight UI (buttons, chips).
- **`@key` metadata:** `description` (where the string appears and who reads it), `context`, and `placeholders.example`.
  Both the ARB spec (<https://github.com/google/app-resource-bundle/wiki/ApplicationResourceBundleSpecification>, V) and
  the Flutter docs (<https://docs.flutter.dev/ui/internationalization>, V) define these fields. ARB also allows custom
  `x-` keys; use `x-maxLength` for tight strings.
- **Two human sources:** `fstr.sh` already makes the owner write every key in English *and* French. Giving the model both
  sources clears up ambiguous English ("Close", "Book", "Match"). Multi-source translation is an established technique
  (Zoph & Knight 2016, <https://arxiv.org/abs/1601.00710>, U).
- **Reference translations of common UI words:**
  - Flutter's `flutter_localizations` `material_*.arb`: BSD-3, per the Flutter repo LICENSE (V). Use them for Cancel,
    OK, Share, Settings and so on, so the app matches the platform.
  - Microsoft Terminology TBX, nearly 100 languages
    (<https://learn.microsoft.com/en-us/globalization/reference/microsoft-terminology>, V; licence not shown, so use it as
    a lookup only, never redistribute).
  - Apple's localization glossaries, with an Apple ID login (<https://developer.apple.com/localization/resources/>, V).
    Their reuse terms are U, so use them as a lookup only.
- **Few-shot from the same app:** existing translations of neighbouring keys in the same feature keep terms consistent.
- **CLDR categories per target language** (§5), injected into the prompt for every plural key.

### 6.2 Steps

1. **Backfill descriptions** for keys that lack one. A cheap model reads the widget that uses the key. The owner skims
   them once.
2. **Translate per feature batch:** whole-feature context, glossary, EN+FR sources, CLDR categories, and the existing
   translations as few-shot examples. One language per call.
3. **Run the deterministic gate (blocking, §6.3)** and feed the failures back to the same model. Stop after 2 retries.
4. **Run the advisory semantic checks:** they flag strings but do not block.
5. **Escalate:** flagged strings only go to a stronger model (Sonnet) with a GEMBA-MQM-style error-annotation prompt
   (LLM-as-judge with MQM error spans; Kocmi & Federmann 2023, <https://arxiv.org/abs/2310.13988>, V). Its evidence is
   for GPT-4 judges; a small-model judge is untested, which is why the judge is the stronger model. It fixes or confirms
   each one.
6. **Layout:** run the app's layout-matrix tests and look at the screenshot contact sheets.
7. **Native review:** only the store listing text of the biggest markets per app, as the owner already does.

### 6.3 Checks

| Check | Tool (licence) | Blocking? |
|---|---|---|
| JSON valid; key set equal to `app_en.arb` | stdlib | yes |
| Placeholders `{name}` identical, ICU braces balanced, `plural`/`select` structure parses | own parser (stdlib); `flutter gen-l10n` is the final authority (strict by default, V) | yes |
| Every plural has the CLDR categories of its language (§5); `=0`/`=1` are extras | Babel (BSD-3, `uv add babel`, 2.19.0, 2026-11-24, V) | yes |
| Glossary: do-not-translate terms present verbatim; fixed terms used | own | yes |
| Script check: letters belong to the expected Unicode script (catches wrong-language or untranslated output); target ≠ source for strings over 3 words | stdlib `unicodedata` | yes |
| Same newline count, leading/trailing whitespace, ellipsis/colon endings | own | yes |
| Over `x-maxLength` (ARB `@key`) or glossary `max_length` (East Asian wide characters count 2) | own | yes |
| Length ratio over 1.8× the English source | own | warn |
| Cross-lingual similarity EN↔target below a threshold to calibrate | LaBSE (Apache-2.0, about 0.5 B, CPU OK, 109 languages, <https://huggingface.co/sentence-transformers/LaBSE>, V) via `sentence-transformers` (Apache-2.0) | warn |
| Back-translation by a *different* small model, chrF vs source | `sacrebleu` (Apache-2.0, 2.6.0, V) | warn |
| Reference-free QE score (optional, heavier) | MetricX-24 hybrid large, QE mode (code and checkpoints Apache-2.0, <https://github.com/google-research/metricx>, V; Mac CPU/MPS speed U) | warn |
| Grammar | LanguageTool self-hosted (LGPL-2.1+, Java; the public API forbids bulk use, V). Meaningful rule sets only for fr, de, es, pt, nl, pl, ca, uk, ru (and ja/zh without spelling) (<https://dev.languagetool.org/languages>, V). Weak for it, sv, da, el; none for tr, ko, hi, th, vi, id, cs, hu, fi. Python wrapper `language-tool-python` is GPL-3.0: fine for a dev script, never ship it. | warn |
| Spelling | Hunspell dictionaries (<https://github.com/LibreOffice/dictionaries>, V; per-dictionary licences U; no ja/zh). Python bindings are stale (spylls 2022, cyhunspell 2021), so this is low priority. | warn |

**Excluded:** CometKiwi (wmt22/23) and xCOMET are CC-BY-NC-SA-4.0 and gated, and commercial use needs Unbabel's
authorization (<https://huggingface.co/Unbabel/XCOMET-XL>, V). The apps are commercial, so they are out.
`Unbabel/wmt20-comet-qe-da` is Apache-2.0 (V) but old; it is not worth it next to LaBSE plus MetricX.

**Existing ARB LLM CLIs** (for reference, not adopted):
- `arb_translate` (LeanCode, Apache-2.0, last release about 2 years ago, V).
- `llmt` (MIT), `arb_ai` (BSD-3) (U).

None runs the checks above. The gate is the valuable part, and it is small.

### 6.4 Where it lives

1. **`scripts/farb.sh check [arb-dir] [--lang xx] [--glossary path]`** (built 2026-11-29). This is the deterministic
   gate for the blocking rows above, plus `max-length` from `@key.x-maxLength` or the glossary.
   - Pure Python via `uv` plus Babel and PyYAML, in seconds.
   - Prints one `file:key: rule: message` line per failure and exits 1 on any.
   - `fverify.sh` runs it when the app has ARB files and uv is installed.
2. **`scripts/farb.sh score <lang>`:** stub. LaBSE, back-translation and optional MetricX remain to build; the result
   will be advisory, written to `l10n_report.md`.
3. **Skill [app-localization](../../app-localization/SKILL.md):** the §6.2 loop as copy-paste briefs (Haiku translator,
   Sonnet escalation), the batch merge helper, the wiring checklist, and the glossary format
   ([glossary.example.yaml](../../app-localization/glossary.example.yaml) → `<app>/l10n/glossary.yaml`).
4. **`fstr.sh` extension (later):** keep EN+FR, add `--description` and `--max-length`, so every new key is born with
   context.

## 7. Screenshot tiers

Facts:
- **App Store:** "When you add a language to your app, screenshots and the properties for the new language default to
  those of the primary language, except for the description and keywords."
  (<https://developer.apple.com/help/app-store-connect/manage-app-information/localize-app-information>, V)
  - Submitting a localization without its own screenshots is allowed. This is inferred from that sentence (U).
  - Whether app previews inherit too: not stated.
- **Scaling:** ASC scales the largest required size down: "you only need to provide screenshots for the highest
  required resolution"
  (<https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications>, V).
- **Google Play:** "If you add text translations without localized graphic assets, your app's graphic assets show from
  the default language."
  (<https://support.google.com/googleplay/android-developer/answer/9844778>, V)
- **Consequence:** an empty fr-CA or en-GB slot shows the **en-US** screenshots, not fr-FR or en-US-adapted ones.
  Always upload the parent's set to variants.
- **Uplift evidence** (vendor case studies only, U):
  - Localized screenshots against English: +33 % (Paper, China) and +36 % (ZiMAD, Japan)
    (<https://splitmetrics.com/customers/fiftythree-localizes-screenshots-for-app-store/>,
    <https://splitmetrics.com/cases/zimad-app-store-screenshots-localization/>).
  - No test compares real localized UI against localized captions over an English UI.

| Tier | Locales | What |
|---|---|---|
| R — real UI + localized captions | en-US, ja, de, fr, ko, zh-Hans, zh-Hant, es, pt-BR, it, ar | Harness capture per locale on iPhone (and iPad when supported), plus the feature graphic on Play. High iOS share or spend, and low English acceptance (CJK). ar doubles as the RTL proof. |
| C — captions only | ru, tr, hi, id, th, vi, nl, pl, uk, sv, da, nb, fi (+ tier 3 when added) | Localized captions over the en-US captures (generator `fallback_locale`). Check the caption fonts per script. |
| P — parent's set, no render | en-GB, en-AU, en-CA ← en-US; fr-CA ← fr-FR; es-ES/es-MX ← es; pt-PT ← pt-BR; Play zh-HK ← zh-TW | Upload the same files. Never leave the slot empty (it falls back to the primary language). |

**Rule: fast harness → capture tier C for real too.** When an app's harness captures in about 1 min or less per locale
per device (la_cabine at 31 s), real captures for all 24 cost about 50 min unattended (EST), so prefer real UI for selected locales. The tiering exists
for slow harnesses like comic_bubble's 2.8 min/locale/device: 13 × 2 devices saves about 70 min per refresh, plus the
contact-sheet review.

The mixed-language effect of tier C (native caption, English UI) is untested (U). If an app has traffic in a tier-C
locale, A/B it with Apple Product Page Optimization against real captures.

## 8. Per-language checklist (what "translated" means)

1. ARB complete (no English fallback), and `./scripts/farb.sh check` green (the `app-localization` skill runs the loop).
2. Flutter: locale in `supportedLocales`, `GlobalMaterialLocalizations` delegates present.
3. iOS: language in `CFBundleLocalizations` plus `<lang>.lproj/InfoPlist.strings` (permission strings, ATT); the
   `ios-readiness` audit checks this. Android: `locales_config.xml` / `resourceConfigurations` if the app restricts them.
4. Fonts: each visible font has glyphs for the script, or the system fallback looks acceptable on a simulator screenshot.
5. RTL (ar, he): layout mirrors, directional icons flip, no hard-coded left/right.
6. Layout: long languages (de, fi, ru, el, hu) fit; the layout matrix covers every locale.
7. Store: selected locales per §4. Run `validate_metadata.py` with the correct release flag per `app-store-aso` §5. Keywords differ from the
   parent locale's where the storefront also offers the parent (otherwise the core set, §4 rules).
8. Screenshots: per §7 tier; captions in `assets/appstore/promo/copy/<locale>.json` (and the Play equivalent).

## 9. Current coverage (2026-11-29)

| App | App languages | Missing to reach tiers 1+2 (24) |
|---|---|---|
| comic_bubble | 9: en fr de es it pt ja ko zh | ru tr ar hi id th vi + zh-Hant nl pl uk sv da nb fi |
| who_made_this_movie | 10: en fr de es it pt ru tr ko zh | ja ar hi id th vi + zh-Hant nl pl uk sv da nb fi |
| la_cabine | 16 (tier 1) | zh-Hant nl pl uk sv da nb fi |
| unrot | 16 (tier 1) | zh-Hant nl pl uk sv da nb fi |
