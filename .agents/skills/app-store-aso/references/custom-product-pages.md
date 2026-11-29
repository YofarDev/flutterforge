# Custom Product Pages (CPP) and Product Page Optimization (PPO)

Labels as in `apple-aso-rules.md` (APPLE / REC / OBS / UNVERIFIED). **Post-launch only**: both features need a live app.

## Custom Product Pages

Sources: <https://developer.apple.com/app-store/custom-product-pages/>,
<https://developer.apple.com/help/app-store-connect/create-custom-product-pages/configure-multiple-product-page-versions>,
<https://developer.apple.com/news/?id=gf6mgrs6> (2025-10-29).

**Facts (APPLE)**

- Up to **70** custom product pages per app (doubled on 2025-10-29; the older Tech Talk figure of 35 is outdated).
  Correction to "70 per app": it is 70 **published at a given time**, per the news post.
- Each page can differ in **screenshots, app previews, promotional text and keywords**, is localizable and has a **unique URL**
  (default page URL + a product-page ID parameter). It cannot change name, subtitle, icon, description or the app binary.
- Eligibility: app Ready for Distribution in at least one storefront; iOS/iPadOS 15+. Roles: Account Holder, Admin, App Manager, Marketing.
- **Keywords**: you assign keywords **from your latest approved app version's keyword list** (so the term must already be in the
  version's keywords), per localization; the CPP shows in search for those keywords **instead of the default page**. Each keyword
  combination must be unique to one page; pick a distinct set per page; keywords can be disabled one by one. The page is searchable
  only after it is **approved and set to visible**. This corrects the summary "each CPP has its own keywords": they are a
  subset/assignment of the version keywords, not a separate indexing field. Whether assigning a keyword to a CPP raises ranking:
  Apple says it changes **which page** is shown, not the ranking (UNVERIFIED either way).
- Without keywords or a link, nobody sees a CPP; the default page is shown. A CPP needs screenshots in each localization it uses.
- Review: metadata is reviewed independently of an app update; an edited approved page keeps its URL and goes live on approval.
  Disabled/deleted page URLs redirect to the default page. Deep link to in-app content needs iOS 18+ and approval.
- Other surfaces: Apple Ads (Today, Search tab, search results ads), StoreKit-rendered ads (`customProductPageIdentifier`),
  editorial stories, social/email links.
- Analytics: App Analytics > Acquisition; impressions, downloads, conversion per page; available after **5 first-time downloads**;
  compare against the default page. Apple's reported averages (+2.5 pts conversion, 1.6% default average) are marketing statistics,
  not a forecast for this app.
- PPO tests do **not** run on custom product pages.

**When to recommend CPPs (REC)**

Only when all hold: the app has >=2 genuinely different search intents or audiences; each intent can be served by different
screenshots or promo text; there is enough traffic to read results (>=5 first-time downloads per page is only the display
threshold, not statistical power); someone will maintain the pages. Do not create pages automatically during a metadata update.
Do not create a CPP per keyword for the sake of using the quota.

**Candidate matrix (fill in the audit)**

| Page | Intent / keywords (must be in version keywords) | Audience | Different assets | Locales | Traffic source | KPI |
| --- | --- | --- | --- | --- | --- | --- |
| Default | brand + core | all | generic story | all | all | conversion |
| CPP-A | e.g. `meme`, `caption` | meme makers | caption-first screenshot 1, meme example | en | search | conversion vs default |
| CPP-B | e.g. `strip`, `collage` | comic strip users | strip layouts first | en, fr | search, social links | conversion vs default |

Rules: one variable per page vs the default (the screenshot order or the promo line, not both); the CPP promise must be true
for the default in-app flow (App Review 2.3); localized pages need localized screenshots; tag every shared link with the page ID
so Analytics attributes it.

**Process**: (1) audit proposes the matrix (2) owner approves scope (3) assets via `play-store-screenshots` + `asc-screenshot-resize`
(4) create in ASC (or API; `asc` has `product-pages`-style commands: check `asc --help`; UNVERIFIED which exist in the installed version)
(5) submit for review only with explicit approval (6) read Analytics after >=2 weeks and >=5 downloads per page (7) record in LESSONS.md.

## Product Page Optimization (A/B tests)

Sources: <https://developer.apple.com/app-store/product-page-optimization/>,
<https://developer.apple.com/help/app-store-connect/create-product-page-optimization-tests/create-a-test>,
<https://developer.apple.com/help/app-store-connect/create-product-page-optimization-tests/overview-of-product-page-optimization>.

**Facts (APPLE)**

- Testable: **app icon, screenshots, app previews**. Apple names only these three; name, subtitle, keywords, description and promotional
  text are not testable (confirmed by omission: no Apple page lists them).
- Up to **3 treatments** against the original; **runs up to 90 days** or until stopped; you choose a traffic proportion
  (e.g. 30% with 3 treatments = 10% each); users keep the same treatment; iOS/iPadOS 15+; localizations can be limited, and a user in an
  excluded localization is not in the test; more treatments or localizations take longer.
- Eligible only for an app that is **Ready for Distribution (or Pre-Order Ready) and live**: not available before launch,
  and not for custom product pages, Apple Watch or iMessage pages.
- Alternate icons must ship in the app binary; new assets need App Review; tests without alternate icons can be submitted without a new
  app version. Only one test at a time; a running test cannot be edited (product-page-optimization page).
- Metrics: impressions, conversion rate, improvement vs baseline, confidence; Apple targets **90% confidence**. Applying a treatment
  during a running test ends it. Releasing a new app version while a test uses the same assets may bias results.

**Test plan template (REC)**

1. Hypothesis: "Showing the comic-strip layout in screenshot 1 raises conversion for search traffic because ...".
2. One variable: icon OR screenshot 1-3 order/content OR preview. Never combine.
3. Primary KPI: conversion rate from impressions (App Store Search source) for the tested localizations.
4. Traffic: pick the largest share the owner accepts; low-traffic apps (a few hundred impressions/week) cannot reach 90% in 90 days
   for small lifts: then skip the test and ship the better-reasoned variant from competitor research instead.
5. Do not stop at the first lead; read confidence, not just the delta. "Not enough data" is a result. Field example: a "+189%"
   screenshot lift came from ~140 impressions per treatment, where one download moves the lift by ~50 points (OBS, thread 1xjr70i).
   OBS: while a test runs, new header/search-result assets cannot be placed on the version; plan asset changes around tests.
6. Apply the winner, log hypothesis/variant/result in `docs/app-store/aso/` and LESSONS.md.

Priority order: icon > first screenshot > screenshot sequence > preview (same logic as the Play skill). Keep the test running through
at least one full weekly cycle; avoid launching it during a release or a big promotion.
