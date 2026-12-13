# Google Play acquisition and conversion

## Baseline

Pick a primary metric and a guardrail before changing the listing. Use Play Console's
reported definitions, denominators, dates and filters. Keep store listing visitors,
acquisitions, install clicks and first opens separate. Capture conversion as displayed
by the Console. If calculating it from a matching cohort, divide acquisitions by
visitors and leave a zero denominator unavailable.

Separate country, language, traffic source (Search, Explore, ads and referrals), device
and listing variant. Check query-level data only where available. Mark hidden or missing
values as unavailable. For a first launch record the plan, then wait for a stable baseline.
Review at +7 days for regressions. For a first directional comparison use complete,
weekday-matched 14-day windows before and after the public change, extending them for
low traffic. Exclude rollout days. Record campaign, price, release, seasonality and
Vitals changes. A before/after comparison alone cannot establish cause.

## Diagnosis

| Observation within the same segment | Check first | Candidate action |
|---|---|---|
| Search visitors down, conversion stable | Intent coverage, market terms, availability, Vitals | Research a missing query and test one metadata change |
| Explore visitors down, Search stable | Featuring changes, eligible assets, crashes and ANRs | Address eligibility or quality first |
| Visitors stable, acquisitions down | First screenshot, icon, recent reviews, price and paywall expectations | Test one visual hypothesis |
| Conversion falls overall but stable per source | Traffic mix and campaign dates | Hold copy constant and report mix shift |
| One country underperforms | Native terminology, caption fit, language fallback | Pilot local copy or imagery |
| Acquisitions up, first opens or retention down | Crashes, first run, mismatch between promise and app | Investigate product quality and correct unsupported claims |
| Little traffic or inconclusive experiment | Sample size, interval, detectable effect | Collect more data or record uncertainty |

Use Store Listing Experiments for causal comparisons when traffic permits. Keep one
variable per experiment and respect the Console's confidence interval and verdict.
Treat an inconclusive result as unresolved. Never roll back or publish automatically.

## Change history

Append to `docs/play-store/aso-changes.md` before proposing a rollout. Update the same
entry with actual publication time and follow-up. Preserve earlier entries and distinguish
draft, submitted and public states.

```markdown
### YYYY-MM-DD · package · version · listing · market · language · status

- Evidence and hypothesis
- Single change, old → new, source files and previous revision for rollback
- Primary metric, guardrail, success criterion and planned review date
- Approval scope, public start date and experiment ID if applicable

| Dates | Source and filters | Visitors | Acquisitions | Conversion | Guardrail | Evidence link |
|---|---|---|---|---|---|---|
| Before | | | | | | |
| After | | | | | | |

- Difference in percentage points, uncertainty, confounders and experiment verdict
- Decision and reason (keep, revert or collect more evidence)
- Follow-up date and approved rollback status if relevant
```
