# App Analytics: metrics and diagnosis (POST-LAUNCH)

Needs an App Store Connect account with a live app. Before launch there is no data: do not invent baselines.
Labels as in `apple-aso-rules.md`.

## Metric definitions (APPLE)

Sources: <https://developer.apple.com/help/app-store-connect/reference/app-metrics>,
<https://developer.apple.com/help/app-store-connect-analytics/acquisition/acquisition>,
<https://developer.apple.com/app-store-connect/analytics>.

| Metric | Apple definition (short) |
| --- | --- |
| Impressions | App viewed on Today, Games, Apps or Search tabs for **more than one second**; includes product page views |
| Product page views | Times the product page was viewed (includes StoreKit-loaded pages) |
| Conversion rate | Total downloads + pre-orders / **unique device impressions** (Apple's current definition; "product page conversion" = downloads from the page / unique page views) |
| First-time downloads | New downloads on a device; redownloads are separate; auto-updates and restores excluded |
| Source type | App Store Search, App Store Browse, App Referrer, Web Referrer, Institutional, App Clip, Unavailable; attribution resets on a manual redownload |
| Peer group benchmarks | Conversion rate, D1/D7/D28 retention, crash rate, proceeds per paying user, D35 download-to-paid; peer group = primary category + business model (+ download volume tier); shows 25th/50th/75th percentiles; "directional insight, not an exact ranking"; differential privacy noise; usage data only from opted-in users |

Data thresholds (APPLE): App Store metrics appear after **5 first-time downloads/pre-orders**; usage metrics need **5 active devices** and
only count users who share data; CPP metrics need 5 first-time downloads; some sources (referrers, campaign links) need a minimum
volume; In-App Event metrics need 5 first-time downloads from an event. A small app will see empty charts for weeks. Say so.

Where: ASC > Apps > <app> > Analytics > Acquisition (Sources). Compare sources on **conversion rate**, not on raw downloads.
Filter by territory and device. API for exports: Analytics Reports API (via `asc`).

## Cadence (REC)

| When | What | Output |
| --- | --- | --- |
| Launch + 7 days | Impressions, page views, conversion, source mix, rating count, crash rate | one paragraph in `docs/app-store/aso/<date>-review.md` |
| Every 2 weeks (first 2 months) | Per-territory conversion for en-US, fr-FR; search vs browse; CPP/PPO if running; new reviews themes | table + 1 decision |
| After each metadata/screenshot change | Compare >=14 days before/after, same source type; account for seasonality and a release spike | keep / revert |
| Monthly | Tags review (US), keyword refresh from Apple Ads popularity, competitor re-scan | updated audit |
| Quarterly | Localization performance: which locales earn their upkeep | add/drop locale |

Never conclude from <100 impressions or <10 downloads. Say "insufficient data".

## Diagnosis table (REC: hypotheses to test, not facts)

Separate the two audits: **DISCOVERABILITY** (are we found for the right searches?) and **CONVERSION** (does the page turn views into downloads?).

| Symptom | Likely area | First checks | Action (one variable at a time) |
| --- | --- | --- | --- |
| Low impressions, search source small | Discoverability | name/subtitle/keyword coverage vs intents; category; locale coverage; tags (US) | rewrite keyword field, add localized fields; consider CPP keywords |
| Impressions fine, product page views low | Search-result snippet | icon, name, subtitle, first 1-3 screenshots as shown in results, rating shown | icon/screenshot 1 test (PPO); subtitle rewrite |
| Page views fine, conversion low | Conversion | first 3 screenshots, caption clarity, preview, rating count/value, price/IAP surprise, description first lines | PPO on screenshots; fix rating prompt timing; clearer first line |
| Conversion low only in one territory | Localization | translated screenshots, local terms, local rating count | localize assets, adapt copy; do not copy en |
| Conversion good, volume flat | Discoverability ceiling | competitiveness of target terms; long-tail | long-tail keywords, CPP, events |
| High downloads, poor retention/crash | Product, not ASO | peer benchmark percentiles, crash rate | fix product before more acquisition |
| Browse high, Search low | Not matching queries | keyword/intents mismatch | re-research intents |
| Referrer traffic converts worse than search | Message mismatch | link target vs page | send campaign links to a CPP |
| Rating < peers' median and few ratings | Trust | review themes; prompt timing | in-app review at success moments (<=3 prompts/365 d), reply to reviews |

Benchmarks: compare conversion to the **peer group percentile** shown in ASC, never to a generic "good conversion is X%".

## Ratings and reviews monitoring

- Read new reviews each visit; classify bugs, missing features, misleading expectations (e.g. paywall surprise) and fix the
  listing wording if expectations are the issue. Reply in ASC (only latest review/response pair shows).
- Rating prompts: <=3 per 365 days by system limit; the repo's own throttle (e.g. 90 days) must stay under it.
- Never incentivise or ask for specific stars or keywords (5.6.1, 5.6.3).

## In-App Events and promoted IAP as discovery surfaces (APPLE)

Events appear in search (card for existing users, screenshots for new), on the product page and editorial surfaces; up to 10 published,
31 days max, submitted independently of app versions; metadata must be specific to the event (no prices, no "best"); analytics show
event impressions, page views, downloads (<https://developer.apple.com/app-store/in-app-events/>). **REC** use them for a genuine
occasion (a new feature pack, a seasonal theme), not as a keyword vehicle; no evidence in Apple's pages that event text feeds search
ranking (UNVERIFIED). Promoted IAP: can appear in search and link to the product page; requires configuration of promotable IAP.
