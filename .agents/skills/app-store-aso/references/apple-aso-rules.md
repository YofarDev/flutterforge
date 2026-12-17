# Apple App Store ASO rules (verified 2026-11-28)

Every rule carries a label and a source URL.

| Label | Meaning |
| --- | --- |
| **APPLE** | Stated on an Apple page (URL given). Re-check the page if it is older than ~6 months. |
| **REC** | Our recommendation, reasoned from APPLE rules. Not an Apple statement. |
| **OBS** | Industry observation (ASO vendors, press). Not confirmed by Apple. Treat as a hypothesis and test it. |
| **UNVERIFIED** | Claimed somewhere, no usable source found. Do not build a strategy on it. |

Apple does not publish its ranking algorithm. Never present an OBS as an Apple ranking factor.
Store-agnostic principles (claims must exist in the app, no invented numbers, no incentivised reviews,
one variable per experiment) are in `../../play-store-aso/references/aso-rules.md`; they apply here too.

## 1. Ranking inputs

- **APPLE** Search relevance uses text matches on **app name, subtitle, keywords and primary category**, plus user behaviour
  (**downloads, ratings and reviews**, "and more"). Primary and optional secondary category "are indexed".
  <https://developer.apple.com/app-store/search/>
- **APPLE** Ratings and reviews "can influence how your app ranks in App Store search" and show in search results.
  <https://developer.apple.com/app-store/search/>
- **APPLE** Apple's keyword page says "Your app is searchable by app name and company name": do not repeat those in the keyword list.
  <https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information>
- **APPLE** Promotional text "doesn't affect your app's search ranking". <https://developer.apple.com/app-store/product-page/>
- **OBS** The description is not indexed for search. Apple only says "don't add unnecessary keywords"; the "not indexed"
  statement is industry consensus (also in the vendored `asc-aso-audit` rules). Write the description for conversion.
- **OBS** Apple combines words across name + subtitle + keywords of ONE localization (so "comic" in the name + "maker" in keywords
  can match "comic maker"). Apple does not document the combination logic. Not combined across localizations
  (<https://appfigures.com/resources/guides/extend-keyword-list>, <https://www.apptweak.com/en/aso-blog/how-to-benefit-from-cross-localization-on-the-app-store>).

## 2. Field limits and keyword rules

| Field | Limit | Source |
| --- | --- | --- |
| Name | 30 chars | <https://developer.apple.com/app-store/product-page/>, guideline 2.3.7 |
| Subtitle | 30 chars (changeable only with a new version) | same + <https://developer.apple.com/app-store/product-page-updates/> |
| Keywords | 100 (see byte note) | <https://developer.apple.com/app-store/search/> |
| Promotional text | 170, editable any time without review | <https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information> |
| Description | 4000, plain text, no HTML | same |
| What's New | 4000, unavailable at first release and required on updates | same |
| Screenshots | 1 to 10 per device size | <https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications> |
| App previews | up to 3, up to 30 s, captured on device, autoplay muted | <https://developer.apple.com/app-store/product-page/> |
| In-App Event | name 30, short 50, long 120; 10 published / 15 approved; up to 31 days | <https://developer.apple.com/app-store/in-app-events/> |
| In-app purchase | up to 20 items; name 35, description 55 | <https://developer.apple.com/app-store/product-page/> |

**Keyword field rules** (<https://developer.apple.com/app-store/search/>, <https://developer.apple.com/app-store/product-page/>):

- **APPLE** Comma-separated, "no spaces" between terms; spaces are allowed inside a phrase (`Property,House,Real Estate`).
  Correction to the common advice "never use spaces": spaces inside a multi-word phrase are legal but cost a character.
- **APPLE** Do not repeat words from the **name, subtitle or category**; plurals of included words count as duplicates
  ("climbs"/"climb"); avoid generic terms ("app", "game"), filler words, special characters (# @), irrelevant terms.
- **APPLE** Never include trademarks, celebrity names, competing app names, offensive terms. Improper keywords are "a common
  reason for App Store rejections"; Apple may modify keywords at any time (guideline 2.3.7). <https://developer.apple.com/app-store/review/guidelines/>
- **APPLE (help page)** Each keyword must be longer than two characters. <https://developer.apple.com/help/app-store-connect/reference/app-information/platform-version-information>
- **Category names: exclude them.** APPLE: "Don't repeat any words [in] your app name, subtitle, or category" and the product-page
  page lists "category names or the word app" among things to avoid. The validator checks English category words when supplied. Check localized names by hand
  (Photo & Video -> `photo`, `video`; Graphics & Design -> `graphics`, `design`).
- **Bytes vs characters (UNVERIFIED which applies).** The ASC help page says "up to 100 bytes"; the search and product-page
  pages say "100 characters"; one Apple forum report shows the API counting characters
  (<https://developer.apple.com/forums/thread/705360>). The validator counts characters. **REC:** for locales with accents or
  CJK, keep the field <=100 bytes when it costs little, and confirm on first paste into ASC.
- **REC** Use relevant terms only. Unused space is fine. Single words give more combinations than phrases (OBS).
- **REC** Prefer specific terms over generic ones: Apple says popular terms "may drive a lot of traffic, but are highly competitive",
  less common ones are less competitive.

## 3. Name, subtitle, claims (guideline 2.3)

<https://developer.apple.com/app-store/review/guidelines/>

- 2.3 / 2.3.1: metadata must reflect the real core experience; misleading marketing is grounds for removal.
  Every description line must exist on iOS (pilot lesson: an Android-only share-intent claim survived into the iOS draft).
- 2.3.3 screenshots show the app in use (not only splash/login). 2.3.4 previews: screen captures of the app only.
- 2.3.7: unique name, <=30 chars; no trademarked terms, popular app names, prices, or irrelevant phrases; **subtitles must not
  reference other apps or make unverifiable product claims**.
- 2.3.8: metadata appropriate for a 4+ audience; "For Kids"/"For Children" reserved for the Kids category; name and icons similar.
- 2.3.10: do not mention other platforms ("Android", "Google Play") in metadata or imagery. OBS: enforcement is late, not absent:
  a subtitle with "Android" passed ~6 weeks of updates before being flagged, together with "Free" / "5 GB free" screenshot captions
  under 2.3.7. Platform names are accepted in the (hidden) keyword field by the same report, pending confirmation.
- 2.3.12 What's New: describe significant changes; generic text allowed for small fixes.
- 2.3.13 In-App Events: accurate metadata, deep link to the right place. 2.3.14 creative assets: no unverifiable claims, no prices.
- **APPLE** Name advice: "simple, memorable, easy to spell, hints at what your app does". Subtitle: summarise the app, avoid generic
  claims like "world's best app". <https://developer.apple.com/app-store/product-page/>
- **APPLE** Description: first sentence matters most; short paragraph then feature list; avoid specific prices.

## 4. Search-result surface (what a user sees)

- **APPLE** Search results show icon, name, subtitle, rating, and "up to three screenshots or app previews" depending on
  orientation; the first 1-3 screenshots show when no app preview is available.
  <https://developer.apple.com/app-store/search/>, <https://developer.apple.com/app-store/asset-best-practices/>
- **APPLE** In-App Events appear in search (the event card replaces screenshots for users who already installed the app).
  Promoted in-app purchases can appear in search and link to the product page. <https://developer.apple.com/app-store/search/>
- **APPLE (new, 2026)** Product page headers and search result assets (image/video, 3:2 for search, 21:9 header, 5-30 s video),
  a preview tool and an Asset Library in ASC. If no search-result asset is set, events, previews and screenshots appear.
  <https://developer.apple.com/news/?id=ljpl7kyn>, <https://developer.apple.com/app-store/asset-best-practices/>,
  <https://developer.apple.com/help/app-store-connect/reference/app-information/creative-assets-specifications>.
  Apple makes no ranking claim for them. Treat as a conversion/visibility asset, optional.
- **APPLE (specs page, checked 2026-12-16)** Header 3840x1646 PNG, art safe area 1646x661 at x 1097, y 493. Search result 3:2,
  1920x1280 to 3840x2560, PNG or JPEG, safe area at the maximum size 2168x1030 at x 836, y 765. Universal 5244x2950 PNG, safe area
  1402x962 at x 1921, y 660 (above the middle). No transparency. Video 5-30 s at 30 or 60 fps, loops, muted in search. Not allowed:
  prices/discounts, URLs, copyright symbols, unverifiable claims, awards or Apple badges you did not get, other platforms' logos,
  anything above a 4+ rating. Made by `store-screenshots` (`references/generator.md`, "App Store creative assets").
- **OBS (practitioners, Oct-Nov 2026)** Reviewed separately from builds (reports: 46-68 h for images,
  70 h to 5 days for video). Shown only on iOS 27; approved is not placed: assign the asset per language on the version's "header and
  search results" tab. Rollout looked partial by country in Oct 2026. While a PPO test runs, assets cannot be placed on the version,
  and sending an approved asset to PPO re-triggers review. Localized text broke the layout in 3 of 7 languages for one dev.
  Sources: threads 1x0y3ds, 1x9l7j6, 1wyxgx0 (see `practitioner-observations.md`).
- **APPLE** Use the [shared Apple screenshot size guide](../../store-screenshots/references/apple-sizes.md)
  for required sets, capture devices, scaling and current source links.

## 5. Screenshot captions, tags, cross-localization (the contested items)

- **Screenshot caption text and search - UNVERIFIED / OBS.** June 2025 reports (Appfigures) theorised Apple reads screenshot text.
  TechCrunch (2025-06-14) attributes screenshot-informed discoverability to AI tagging, "not OCR", and says tags did not yet inform
  search ranking in the iOS 26 beta (<https://techcrunch.com/2025/06/14/the-app-stores-new-ai-generated-tags-are-live-in-the-beta>).
  AppTweak sees no conclusive proof (<https://www.apptweak.com/en/aso-blog/ai-reshaping-app-store-relevance>). Apple's pages
  (search, product page) say nothing about reading screenshot text. **REC:** write captions for people (they drive conversion);
  use the real feature words naturally; never stuff or rely on them for ranking. The vendored `asc-aso-audit` rule
  "captions are OCR-indexed" is an OBS, not a fact.
- **App Store tags - APPLE.** Tags are "based on the App Store metadata you provide in App Store Connect, artificial intelligence, and
  human curation"; default tags derive from **en-US metadata only**; shown **only in the United States** for now; they appear in search
  results and on the product page and are tappable. Developers can **deselect** tags (App Information > App Store Tags); the page
  does not describe adding tags. "Deselecting all tags may affect your discoverability." Roles: Account Holder, Admin, App Manager,
  Marketing. <https://developer.apple.com/help/app-store-connect/manage-app-information/manage-app-tags>.
  **How to influence them (REC, derived):** keep the en-US name, subtitle, keywords and description accurate and specific, since
  en-US is the source; review the proposed tags after launch and deselect wrong ones. `asc app-tags list` reads them
  (via `asc-aso-audit`). Whether screenshots are an input: press says yes (TechCrunch, WWDC25), Apple's help page does not list them (UNVERIFIED).
- **Keywords from other localizations in the same storefront - OBS (not Apple-confirmed).** Apple only says users can search
  "using localized keywords in all countries or regions where the App Store supports" that language and that metadata falls back
  to the primary language elsewhere (<https://developer.apple.com/help/app-store-connect/manage-app-information/localize-app-store-information/>).
  Vendors' tests (2022-2023 data, may be stale) report that the **US storefront also indexes** es-MX, ru, zh-Hans, zh-Hant, ar, fr-FR,
  pt-BR, vi, ko keyword fields; UK indexes en-AU; FR indexes en-GB (<https://www.apptweak.com/en/aso-blog/how-to-benefit-from-cross-localization-on-the-app-store>,
  <https://appfigures.com/resources/guides/extend-keyword-list>). The same sources call it "frowned upon" (AppTweak) and note
  no publicised rejections. **REC:** do not exploit it before launch. Post-launch, if rankings data exists, test it as an experiment
  (see SKILL.md step 7). Adding a locale needs a new app version.
- **Languages.** ASC supports 50 localizations since 2026-03-31 (11 added: Bangla, Gujarati, Kannada, Malayalam, Marathi, Odia,
  Punjabi, Slovenian, Tamil, Telugu, Urdu). <https://developer.apple.com/news/?id=97t4mt64>.
  Localized metadata is separate from binary localization. When a language is added, screenshots default to the primary language
  but description and keywords do not. A custom product page needs screenshots in each localization it uses.

## 6. Ratings and reviews

- **APPLE** Prompt for ratings with SKStoreReviewController / `requestReview`; **at most three times in a 365-day period**; the
  system may not show it. <https://developer.apple.com/app-store/product-page/>
- **APPLE** Guideline 5.6.1: use the provided API; "we will disallow custom review prompts". 5.6.3: manipulating reviews, search or
  referrals is not permitted. Guideline 3.2.2(x) (as quoted by the guidelines page): apps must not force users to rate or review. <https://developer.apple.com/app-store/review/guidelines/>
- **APPLE** Developers can respond in ASC; only the latest review and response per user show. <https://developer.apple.com/app-store/product-page/>
- **REC** Prompt after a success moment (e.g. after an export), never on launch, never after a negative signal. A "Rate us" button
  may open `https://apps.apple.com/app/id<ID>?action=write-review` (from Apple's StoreKit docs; page text not retrievable here: UNVERIFIED wording).
  Never ask for keywords in reviews. Ratings are per storefront (summary rating is "specific to each territory").

## 7. Research tools

- **Apple Ads (formerly Search Ads) keyword suggestions - APPLE.** The keyword tool in an Apple Ads account shows a relative popularity
  indicator "based on App Store searches" (five-circle scale); Recommendations page suggests terms searched for similar apps;
  Search Match uses your product page metadata. It is a relative indicator, not a volume. Needs an Apple Ads account
  (whether a payment method is required before browsing: UNVERIFIED).
  <https://ads.apple.com/app-store/best-practices/keywords>, <https://ads.apple.com/app-store/best-practices/recommendations>.
  Official API: `query app search term popularity data` in the Apple Ads Platform API; the `asc optimize search plan` command
  joins it with metadata coverage (see `asc-aso-audit`). **Do not infer organic rank or difficulty from paid data.**
  **OBS (several devs who queried the API, 2026):** popularity exists only for the top ~500 terms per genre per country (~7,500,
  roughly popularity >=45); long-tail terms return a flat 5 = no data. A tool vendor reports a change in how 5s are averaged since
  Sept 2025. The Search Terms report of a running campaign is the only place real queries appear (ASC shows none). New Apple Ads
  accounts reported a ~$100 credit. Search Match on small budgets served ads on unrelated brand searches.
- **Free pre-launch alternative:** `https://itunes.apple.com/search?term=<q>&country=<cc>&entity=software&limit=10` returns the top
  apps for a query with name, category, rating, rating count, screenshots count, languages. It is a different endpoint from the
  in-app search: use it for **competitor discovery**, never as a ranking claim. Subtitles are only on `apps.apple.com/<cc>/app/id<ID>`.
  **APPLE** It is limited to "approximately 20 calls per minute (subject to change)", and its `lang` parameter only knows `en_us`
  and `ja_jp`: the storefront comes from `country`. <https://performance-partners.apple.com/search-api>. `scripts/itunes_search.py`
  spaces calls (3.2 s), caches per day and writes the long-tail screen.
- **Third-party** (Astro MCP, AppTweak, MobileAction, Appfigures): useful for popularity and rank tracking; say which tool and date.
  Their popularity/difficulty numbers are modelled and disagree (AppFollow 37 vs Appfigures 5 for the same phrase in one report); rank
  trackers may track iPhone, not iPad, results.
- If none is available, say "no volume data" in the audit. Never fabricate volumes, difficulty or rank.

## 8. Other things to check at the start of every run

Apple changes these often; re-read before relying on them:
<https://developer.apple.com/news/> (2025-10-29 CPP doubled to 70 and keywords assignable; 2026-03-25 IAP analytics and benchmarks;
2026-03-31 50 languages; 2026-08/10 product page headers, search result assets, Asset Library, preview tool; 2026-10-05 iPhone Duo
screenshot specs, conditional requirement from April 2027, see the shared size guide), <https://developer.apple.com/app-store/product-page-updates/>.
