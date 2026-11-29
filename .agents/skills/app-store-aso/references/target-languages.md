# Target languages (all owner apps, current and future)

Owner policy (2026-11-29): **more languages is better**. LLM translation is cheap and good enough; a native review is only
worth it for the biggest markets of each app. Every app aims for **all 45 app languages below** and every App Store / Play
listing locale they map to. Shared by `app-store-aso`, `play-store-aso`, `play-store-screenshots`, `ios-readiness`.

Two different things:
- **App languages** = ARB files in the app (UI). Each one costs every future string × N, plus layout QA.
- **Listing locales** = store metadata. One app language can feed several listing locales (en → en-US, en-GB, en-AU, en-CA…).
  On the App Store every listing locale adds a 100-char keyword field (cross-localization, see `apple-aso-rules.md` §5).

## App languages, by rollout tier

| Tier | Languages | Notes |
|---|---|---|
| 1 — core (16) | en, fr, de, es, it, pt-BR, ja, ko, zh-Hans, ru, tr, ar, hi, id, th, vi | Already in la_cabine and unrot. Every new app starts here. |
| 2 — Europe + rest of Apple list (18) | zh-Hant, pt-PT, nl, pl, sv, da, nb (Norwegian), fi, cs, sk, uk, el, ro, hu, hr, ca, he, ms | Latin/Cyrillic/Greek/Hebrew scripts. he is RTL. Plurals: pl, cs, sk, uk, ru, hr are complex — use ICU plurals, never string concatenation. |
| 3 — South Asia + Slovenian (11) | bn, mr, ta, te, gu, kn, ml, pa, or, ur, sl | Apple added these in 2025. Indic scripts need fonts with glyphs (custom display fonts usually lack them → fall back to Noto). ur is RTL. |
| 4 — Play-only extras (optional) | fil, fa, sw, bg, sr, lt, lv, et, af, az, kk, uz, ka, hy, mk, is, mn, ne, si, km, lo, my, zu, am, be, ky, gl, eu | Google Play only (no App Store locale). fa is RTL. Add when an app wants extra Android reach. |

Tiers 1-3 = 45 languages = every language App Store Connect accepts. Tier 4 adds Play-only reach.

## Listing locales

App Store (50 locales, list from `asc-localize-metadata`): ar-SA, bn-BD, ca, cs, da, de-DE, el, en-AU, en-CA, en-GB, en-US,
es-ES, es-MX, fi, fr-CA, fr-FR, gu-IN, he, hi, hr, hu, id, it, ja, kn-IN, ko, ml-IN, mr-IN, ms, nl-NL, no, or-IN, pa-IN, pl,
pt-BR, pt-PT, ro, ru, sk, sl-SI, sv, ta-IN, te-IN, th, tr, uk, ur-PK, vi, zh-Hans, zh-Hant.

- Regional variants with no new app language: en-GB, en-AU, en-CA (light spelling/keyword changes, mostly new keyword
  fields), es-MX (from es), fr-CA (from fr). Fill them all; keywords must differ from en-US to add reach.
- Locales without screenshots fall back to the primary locale's screenshots (UNVERIFIED for the current ASC UI — check on
  first upload). Ship text-only listings for tier 3 first, localized screenshots when the harness allows.

Google Play: map each app language to its Play code. Codes that differ from Apple and are easy to get wrong (verify in Play
Console when adding): Hebrew `iw-IL`, Norwegian `no-NO`, Chinese `zh-CN` / `zh-TW` / `zh-HK`, Latin-American Spanish `es-419`
(+ `es-US`), English `en-US`, `en-GB`, `en-AU`, `en-CA`, `en-IN`, `en-SG`, `en-ZA`, Filipino `fil`, Persian `fa`.

## Per-language checklist (what "translated" means)

1. ARB file complete (no fallback-to-English keys); ICU plurals/selects correct for the language.
2. Flutter: locale in `supportedLocales`, `GlobalMaterialLocalizations` delegates present.
3. iOS: language in `CFBundleLocalizations` + `<lang>.lproj/InfoPlist.strings` (permission strings, ATT text) — the
   `ios-readiness` audit checks this. Android: `locales_config.xml` / `resourceConfigurations` if the app restricts them.
4. Fonts: every visible font has glyphs for the script, or a fallback is declared (CJK, Indic, Thai, Arabic, Hebrew).
5. RTL (ar, he, ur, fa): layout mirrors, directional icons flip, no hardcoded left/right paddings.
6. Layout: long languages (de, fi, ru, el, hu, ta, ml) fit — the app's layout-matrix / screenshot harness covers every locale.
7. Store: name, subtitle, keywords, description, promo text in the listing locale(s); validator passes
   (`app-store-release/scripts/validate_metadata.py`); App Store keyword limits counted per locale.
8. Screenshots: captions per locale in `assets/appstore/promo/copy/<locale>.json` (and Play equivalent); real localized UI
   when the app has a capture harness.

## Cost notes (from the 4 apps so far)

- Screenshot capture: ~0.5 min/locale (la_cabine) to ~3 min/locale/device (comic_bubble). 45 locales × 2 devices can take
  hours — batch overnight, one simulator at a time.
- Layout-matrix tests scale with locales (unrot's matrix runs ~6 min for 16): keep them, but tag them so focused runs skip them.
- Every new UI string after rollout must be added in all languages in the same change (`fstr`-style tooling or an LLM batch);
  `fl10n`-style scans catch gaps.

## Current coverage (2026-11-29)

| App | App languages | Missing to reach tiers 1-3 |
|---|---|---|
| comic_bubble | 9: en fr de es it pt ja ko zh | tier 1: ru tr ar hi id th vi; tiers 2-3 |
| who_made_this_movie | 10: en fr de es it pt ru tr ko zh | tier 1: ja ar hi id th vi; tiers 2-3 |
| la_cabine | 16 (tier 1) | tiers 2-3 |
| unrot | 16 (tier 1) | tiers 2-3 |
