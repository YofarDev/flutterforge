# Practitioner observations (r/AppStoreOptimization, Aug-Nov 2026)

Digest of 971 posts and 6.8k comments (export dated 2026-11-29), of which 227 substantive threads were read in full. Every item is
**OBS** in the sense of `apple-aso-rules.md`: practitioners' reports, not Apple statements. Strength tags:

| Tag | Meaning |
| --- | --- |
| **DATA** | one or more devs posted real numbers (still n=1 per app, usually confounded) |
| **CONSENSUS** | several independent, credible commenters agree; no numbers |
| **VENDOR** | from an ASO-tool author; self-reported, unvalidated |
| **CONTESTED** | credible commenters disagree; do not build on it |

Thread ids (7 chars) refer to `reddit.com/r/AppStoreOptimization/comments/<id>`. No thread reported a controlled keyword test or a
PPO/CPP/In-App Event result with a usable sample. Most of the subreddit is tool promotion and "rate my screenshots" taste.

## 1. Discoverability

- **DATA** Putting the searched phrase in name and subtitle, and removing name/subtitle repeats from the keyword field, gave the
  cleanest before/after: "BIShare: File Transfer" + "Fast & Private File Sharing" -> "BIShare: File Transfer to PC" + "Send Large Files
  to Android"; daily first downloads 2.5 -> 10 within 6 days, later 22-52/day with other changes overlapping (1xeq4zr).
- **DATA** Removing the proven category phrase from the title for a differentiator costs traffic at once: "AI Code Editor & IDE" ->
  "Offline AI Agents & IDE" took downloads from 100-120/day to ~80 (one day ~40); putting "Code Editor" back recovered it (1xzng0t;
  confounded, 7 commenters blamed the title). Rule derived: never swap the high-intent phrase for a slogan.
- **DATA / VENDOR** Rank responds to name changes within about a day, not weeks: rename moved "procrastination timer" from #81-97 to #8
  the next day (1y5guzc); a tool vendor claims +22 positions the same day for a keyword entering the title over 918 changes (1wu0hu7).
  A bad update therefore costs rank on day one: keep the previous values to revert. Settling of conversion still takes 1-3 weeks
  (CONSENSUS: 1vzc0eo, 1x7dbtf, 1xhj83d).
- **DATA** Launch spike ("new app boost") decays fast: 6, 24, 18, 27, 40, 38, 21, 11, 6, 4, 1, 3, 2 downloads/day, then a 2-5/day baseline
  (1y1i8xv); several devs say recent launches got 10-20 impressions on day 1 where older apps got ~1k (1w4sguh). CONTESTED as a
  mechanism, consistent as a pattern: measure a baseline only after ~2 weeks.
- **CONSENSUS** Long-tail screen for small apps: type the phrase slowly in the App Store search bar (it must autocomplete), then look at
  the top-10 rating counts (`userRatingCount` from `itunes.apple.com/search`): a phrase whose top 10 are mostly apps with <500 ratings
  is winnable; one with several 10k+ apps is not for a new app (1xax1nb, 1xbnqpo, 1y563e8). VENDOR adds: whether top-10 titles contain
  the exact phrase weighs about as much as their rating counts (1x2hy2g). Autocomplete misses some short head terms ("map").
- **DATA** A brand-like or competitor term in the keyword field (`snkrs` in es-ES) produced ~19 days of 50-60 search impressions/day
  with almost no taps, then faded; review did not catch it (1ww8rfh). Impressions without taps in one territory = remove the term.
- **CONSENSUS** Same language, different storefront wording: "BIDMAS"/"BODMAS" (UK/AU/IN) vs "PEMDAS" (US) belong in en-GB vs en-US
  fields (1x9sp19). Indonesians search "dari HP ke laptop", not "ke PC" (1xeq4zr, found via a Google keyword tool: Google volume is
  only a proxy for App Store search, but it beats guessing the wording).
- **CONSENSUS** iPad-only apps barely appear in iPhone searches, where most searching happens (1xax1nb, 1xwcxm0).
- **CONSENSUS** Do not spend title characters on the company name ("by Cascadia Software"); Apple indexes the developer name (1wyprrq).
- **CONTESTED / UNVERIFIED** (do not adopt): "keyword before brand in the title ranks better", "Title > Subtitle > Keywords weight
  order", "special characters break tokenisation", "revenue per install lifts rank", "supporting iPhone Duo boosts rank" (1y68d0m,
  1wh16o1, 1xgttte). Stemming of run/running (1w3adfu) is consistent with Apple's plural rule, nothing more.
- **CONTESTED** Cross-localization (es-MX read in the US store etc.) is repeated in comments (1xzdeij, 1xax1nb, 1y5guzc) with no clean
  test; one dev filled extra locales' hidden keyword fields with English terms and saw a big lift, confounded by a launch (1xzdeij).
  Skill stance unchanged.
- **CONTESTED** Apple Ads and organic rank: one dev saw keywords drop from #2 to >50 one to two weeks after stopping ads; a ~$50k/month
  advertiser says rank moves 20+ positions both ways regardless (1x0cnnl, 1x04cpj). Ads rent visibility; they do not buy durable rank.
  Paid installs left zero ratings in one case (47 installs, 1x04cpj).

## 2. Keyword research data sources

- **DATA / VENDOR** Apple Ads popularity covers only the top ~500 terms per genre per country (~7,500, about popularity >=45); the
  long tail returns a flat **5**, which means "no data", not "low demand" (1w5o0m7, 1vqvbsk, 1wehdij, 1wu9by4). Third-party tools
  disagree wildly on the same phrase (AppFollow 37 vs Appfigures 5, 1wh16o1); their difficulty scores are unvalidated.
- **CONSENSUS** App Store Connect never shows organic query strings. The only real query source is the Apple Ads **Search Terms**
  report: a small exact-match campaign (new accounts get a ~$100 credit) shows impressions, taps and installs per term and
  impression share; >90% share with few impressions = the niche is demand-limited (1vw9ii7 at $5/day for ~20 days, 1xuv50m, 1wmufuc).
- **DATA** Search Match on small budgets served the ad on unrelated brand searches ("Google Drive", "SanDisk"); run it in a separate
  discovery group with the exact terms as negatives (1xho1ct).
- **DATA** (ads ROI, ~$60k across 88 countries, ~10 subscription apps, 1y4okfk): US ~1.3x, UK 1.1x, Canada 0.9x, Germany 2.0x,
  DE/FR/NL group 1.8x, Japan 0.4x and Korea 0.2x despite localization. Lesson: one country per campaign, localize the page first,
  judge by paying users not cost per tap. Not a rule for organic ASO.

## 3. Conversion

- **CONSENSUS** For most users the search card is the whole listing: ~2-3.5% of impressions become product page views in posted funnels
  (1xeq4zr 62.6K -> 2.09K; 1wmufuc; 1y2k34q). Lead screenshot 1 with the outcome or the exact searched phrase in large words; tiny
  grey sub-captions are unreadable at search size (the first screenshot gets about a third of the card width); one idea per shot;
  check legibility at ~1/6 size; view the icon next to real results at small sizes.
- **CONTESTED** Video in slot 1: one reports 1-2% -> 4%, another's A/B "did a lot worse" than static shots (1w5vddy, 1woyuuk). Test, do
  not assume.
- **DATA (debunked)** "One screenshot +189%" came from ~140 impressions per treatment; one download swings it by ~50 points (1xjr70i).
- **DATA** Review re-reads metadata on any later update: "Send Large Files to Android" passed ~6 weeks of updates, then 2.3.10 flagged
  "Android" (subtitle, description) and 2.3.7 flagged "Free" / "5 GB free" in screenshot captions (1xeq4zr). Passing once is not safe.
- **CONSENSUS / CONTESTED** Review risk: device frames or hands in app previews (rejections reported, one passed, 1wuwfx7);
  iPhone/iPad mockups in screenshots flagged by some reviewers (1xfqgxe); "Roleplay" in a subtitle, "forecasts/signals" in finance
  (1xgttte, 1wzh9fi); the word "prompt" in UI triggered a 5.1.1 AI data question (1vy2t6y).
- **DATA** New 2026 header and search-result assets (1x0y3ds, 1x9l7j6, 1wyxgx0; details in `apple-aso-rules.md` section 4): no
  conversion data from anyone yet; one dev thinks a safe-area-limited search image is weaker than screenshots 1-2 already tuned for search.
- **CONSENSUS** Paid-upfront apps convert far worse from search than free + unlock (1wr9x8n: 148 page views -> 6 downloads at $1.99;
  1wj4vpz). A paywall/trial setup does not change the listing, but storefront language mismatch changed who arrived (1wowjew: China
  trials cancelling, zh-Hans description with English name/subtitle).
- **CONTESTED** Ratings from friends/family may not display (1x0ssln, 1x04cpj): do not count on them. Review prompts after a success
  moment (after first successful transfer, after 3 core actions across 2 sessions) are the common pattern (1xeq4zr, 1vw9ii7).
  Review-gating libraries violate 5.6.1 (1vqiyxq).

## 4. Localization

- **DATA** Results are mixed and mostly appear where the storefront already finds the app: +62% impressions but flat downloads after 8
  languages over 25 days, Japan 8 -> 95 impressions with 0 downloads (1y7lrwl); "little to no impact" for 6 languages (1vvq2e7); 95% of
  downloads still from the US after localizing (1xod0gy); positive: localized regions 22% of impressions for BIShare (1xeq4zr), "best ROI
  in India" for dead apps (1wvrdo1). Judge a locale on Search-source impressions and conversion per territory, not total downloads;
  Browse-only impressions are Apple testing you in lists.
- **DATA** A localized **name** can hit a local trademark: Apple forwarded a Notice of Complaint over the zh-Hans word `倒数日` (registered
  in China since 2010), the app's best China keyword (1xhlu15). Search the local trademark office (China: CNIPA) before a generic-looking
  local word goes in a name. Promotional text was fixed first because it needs no review.
- **DATA** A localized name that exactly matched a competitor's app name in one locale was followed by account termination under 5.6.2
  (all apps, payouts frozen; cause unconfirmed, 1xxjpje). Check every locale's name against competitor names.
- **CONSENSUS** Native phrasing beats translation; machine-translated screenshots broke German text wrapping (1w0nvlb); German
  subtitles truncate (1w3c2sk); Japan/Korea need denser, different screenshot styles, not only translation (1y4okfk comments).
- **CONSENSUS** Stagger changes: rename + keywords first, add locales 1-2 weeks later so each lift is readable (1xeq4zr).
- Flutter-relevant tooling: render store screenshots from widget/integration tests with demo data so all locales regenerate in one
  command (1xeq4zr, 1wtynzj).

## 5. Analytics pitfalls (all CONSENSUS or DATA)

- Blended conversion is dominated by traffic mix: a referrer spike took one app from 0.92% to 9.5% with nothing changed (1xza8db);
  updates bring Browse impressions that drag the rate down while Search conversion stays flat (1vv6mu5, 1wliq5c). Always split by
  source, then territory, then device (Mac vs iPhone rates differed 9.25% vs 1.39% impressions -> page views, 1wmufuc).
- Downloads / page views is not page conversion: many users tap Get on the search card (1.74K page views vs 1.75K downloads, 1x7rh31).
- The App Store Search source includes Apple Ads installs: do not judge organic ASO from it while ads run (1x2sw4j, 1x7rgci).
- "Institutional Purchase" spikes (9,999 downloads in a day from Japan, Apple School/Business Manager) must be excluded from baselines
  (1x2sw4j). Days Apple has not published yet are not zeros (1x2os1r).
- Campaign links need `pt` (provider token) and `ct`; build them with the App Analytics campaign link generator (1xza8db, 1x7rh31).
  Referrers list (Sources > App Referrer / Web Referrer) can show `chatgpt.com` as its own line.
- The ASC Overview "+930%" compares 90 days with the 90 before: check daily figures before quoting it (1xeq4zr).
- Compare conversion at the same rank, not keyword shares across competitors at different positions (1wh16o1).
- Folk benchmarks ("4% is good", "15-20%") mix impression and page-view denominators; use the ASC peer-group percentile.

## 6. AI-assistant discoverability (weak evidence)

- **DATA (anecdote)** ChatGPT-referred traffic shows up as App Referrer / Web Referrer `chatgpt.com` and converted well in two small
  apps (1x04cpj: 34 of 84 page views; 1y68d0m comment: 58% of early downloads). One dev reports a week of 60 -> 152 downloads after
  adding a plain "facts" section to the landing page and not blocking AI crawlers, confounded by a release (1vvq2e7).
- **CONTESTED / VENDOR** Claims that LLMs cite store pages for ~47% of app answers (1wv0q3h) and that it takes 30-90 days are vendor
  marketing. Free hygiene only: one consistent plain sentence (what the app does, for whom) on the listing, the website and profiles.
