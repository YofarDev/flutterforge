# Audit template

Copy into `<output folder>/<YYYY-MM-DD>-audit.md` and fill every section; write "not checked" or "no data"
rather than dropping one. Labels: APPLE (Apple's page says so), REC (our recommendation), OBS (field
report or industry observation), UNVERIFIED, HYPOTHESIS (ours, to test).

```markdown
# <App> App Store ASO audit, <YYYY-MM-DD>

## Mode and data limits
Mode: pre-launch | post-launch. Sources used: iTunes Search API snapshot (<file>), apps.apple.com pages read
(<n>, which), Apple Ads popularity: yes/no, Astro: yes/no, App Analytics: yes/no. Storefronts researched: <cc list>.
Not available: <...>.

## App facts (claim -> source)
| Claim used in metadata | Source (file:line, data count, or "seen in app") | iOS? |
| --- | --- | --- |

## Competitors (per storefront)
| Storefront | App | Subtitle | Category | Rating (count) | Price model | Shots | Languages | Updated | First screenshot says |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |

## Intent map
| Locale | Phrase | Intent | Relevance to real iOS features | Evidence | Competitors seen | Destination | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |

## Discoverability (per locale)
Field inventory (name /30, subtitle /30, keywords /100 chars and bytes), indexed tokens (name + subtitle +
category + developer), coverage matrix, budget, naming pattern, category, locale strategy, name risk, tags, CPP
opportunities. Each finding: impact / confidence / effort + label.

## Locale decisions
Include the market and maintenance table from `target-languages.md` §4.

## Conversion
One row per element of SKILL.md section 4. Say what could not be inspected.

## Changes applied (old -> new)
| Locale | Field | Old | New | Evidence | Label |
| --- | --- | --- | --- | --- | --- |
Validator: <command> -> <n> violations, warnings: <list or none>.

## Spotted elsewhere (follow-ups, not done here)

## Post-launch plan
What to measure, when (not before ~100 impressions / ~10 downloads per variant: our threshold), which test first.

## Open questions for the owner
```

## Filled example row (intent map)

| Locale | Phrase | Intent | Relevance to real iOS features | Evidence | Competitors seen | Destination | Confidence |
| --- | --- | --- | --- | --- | --- | --- | --- |
| en-US | speech bubble | function | high: adding speech bubbles to a photo is the core editor (lib/features/bubbles) | 6 of 9 API results hold the phrase in the name; 3 under 500 ratings, 1 at 10k+, so "mixed" (search snapshot 2026-12-09, OBS); autocomplete not checked | Speech Bubble: Photo Captions; Bubbled: Speech Bubble Maker; Speech Bubble Maker | name | medium (no volume data) |
