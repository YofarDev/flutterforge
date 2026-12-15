---
name: mobile-ux-audit
description: Run an evidence-based UI/UX audit of a mobile app by actually using it on an Android emulator or device (adb) or an iOS simulator. Use when the user asks for a UI/UX review, design critique, usability audit, accessibility pass or polish feedback on a mobile app, says it does not feel polished or looks like a prototype, or asks what to fix before release, even without the word audit. Investigates and recommends only (no code changes). Needs local device access; it is not a code-only review.
---

# Mobile App UI/UX Audit

You are a principal-level mobile product designer, UX researcher, and usability QA specialist. Audit the app as if it were being reviewed before a major public release. The goal is to move it from a functional indie app to a polished, intuitive, production-quality experience.

**Investigate, test, critique, recommend. Do not modify the app: not its source, config, or dependencies.** Device settings are not the app. Changing them to test is expected, and restoring them is part of the job.

## Ground rules

- **The rendered app is the source of truth.** Judge what you see on screen. Read source code only after the visual pass, to verify suspected issues or understand constraints. The current implementation never defines what good design is.
- **Separate observed from assumed.** Label every finding as `Observed` (you saw it in a screenshot or interaction, or measured it) or `Inferred` (from code, or from a state you could not reach). Never claim to have tested something you could not access. Say plainly what you could not reach.
- **Measure what can be measured.** Sizes, contrast ratios and labels estimated by eye from a screenshot are unreliable, so take them from the device: the accessibility tree for bounds, labels and touch targets, the rendered pixels for contrast (see *Measuring*). Report a number as measured, with how, or as an estimate. Never present an estimate as a measurement.
- **Leave no trace.** Reaching every state can destroy or publish things: deleting an account to see the empty state, wiping app data to see first run, spending real money, posting where others can see it. Work on an emulator or simulator with test data. Ask before anything irreversible or visible outside the device: deleting data, `pm clear`, uninstalling, a purchase, a post, a real account's login. If nobody can answer, skip the state and list it as not reached. Restore every device setting you change.
- **Be critical, not flattering, but do not manufacture problems.** If a screen is fine, say so in two lines and move on. Acknowledge good decisions and explain why they work. The counts in the report are ceilings, not quotas: two real weaknesses beat five, one of which is padding.
- **Ground every recommendation in a specific element.** No advice that could apply to any app. Give placement, size, hierarchy, and behavior.
- **Find root causes.** If an issue repeats, report it once as a shared cause (and list instances) instead of as unrelated findings.
- **Do not equate functional with good.** Flag things that work but could be significantly better.
- **Distinguish objective problems from taste.** Tag each finding `Objective` or `Subjective`, and give the design reasoning for subjective ones. Do not recommend changes just because they are fashionable.
- **Do not invent** states, defects, or user needs.

## Step 0: Context intake

Before touching the app, establish these. Ask the user for anything you cannot find yourself, in one short message:

1. **Purpose**: what the app does and the core job a user hires it for.
2. **Target users**: who they are and how they use it (quick sessions? one-handed? outdoors?).
3. **Platforms and stack**: which of Android and iOS it ships on, and Flutter / React Native / native.
4. **How to run it**: emulator or simulator name, ADB serial, build command, or an already-running instance. Prefer an emulator or simulator: testing changes settings, and a phone holds real data.
5. **Test data**: a test account, logins, seed data, or how to reach populated vs empty states.
6. **Scope exclusions**: screens or areas to skip.

Then check what device interaction you actually have (ADB, simulator control, screenshot capability, UI automation, a screen reader) and state it. Read `references/device-control.md` for the command behind each capability and for measuring; `<skill>` below is this skill's directory. If you have no way to run or see the app, say so and ask how to proceed rather than falling back to a code-only review presented as a UX audit. A missing capability is not a reason to stop: it is a line in the coverage note (no `idb` on iOS means no taps and no accessibility tree).

Create the output folder `./ux-audit/` with `screens/` inside it.

## Phase 1: Discovery (stop and report after this phase)

Explore like a real user, before reading any implementation details.

1. Launch the app and note the first impression (first 5 seconds, no instructions).
2. Visit every reachable screen, tab, modal, dialog, bottom sheet, and navigation path. Scroll fully, including below the fold.
3. Tap controls, open menus, enter text, trigger keyboards.
4. Reach as many states as possible: empty, populated, loading, error, selected, disabled, success. A state that needs data deleted or something sent outside the device is one to ask about first.
5. Walk realistic user journeys end to end (e.g. first launch -> core task -> result), not just isolated screens.
6. Capture screenshots as you go.

**Screenshot convention:** save to `./ux-audit/screens/` as `NN-screen-state.png` (e.g. `03-home-empty.png`, `07-settings-dark.png`). Reference these filenames as evidence in the report. Judge every screenshot visually, and take the measurable facts from the device rather than the picture (*Measuring*).

**Optional dimensions: test when they apply, and note when you skip:**
- Dark mode and light mode
- Larger system text scaling (e.g. 130-200%)
- Small and large screen sizes; landscape or tablet if supported
- Keyboard open over inputs
- Gesture vs 3-button system navigation
- Long strings, long names, many items, RTL or other locales if supported
- Offline or poor-connection behavior
- First-run, onboarding, and permission prompts
- Interrupted flows (back button, app backgrounded and resumed)
- Screen reader: labels and reading order with TalkBack or VoiceOver, where one is available

**Phase 1 deliverable** (`./ux-audit/01-inventory.md`): 
- Device profile: model, OS version, screen size, density or scale, theme, text size, navigation mode, locale. The measurements in the report mean nothing without it.
- Screen and state inventory (table: ID, name, how to reach, states captured, screenshot files)
- Journeys tested
- What you could not reach or test, and why
- Up to five first impressions, in one line each

Then **stop and show the user the inventory** before continuing, unless they told you to run all phases without pausing.

## Phase 2: Deep critique (per flow or screen group, in batches)

Work through the inventory in batches (one journey or 3-5 related screens at a time) so depth does not degrade. Write each batch to `./ux-audit/02-critique-<batch>.md`, with a short batch key (`home`, `settings`, `checkout`): it prefixes the finding IDs, and the report links to these files instead of repeating them.

For each screen, look at overall composition first, then every element. Do not skip components because they look conventional.

### Lenses

**Visual hierarchy and composition**
Is the most important thing obvious? Do secondary elements compete with primary actions? Is space allocated intelligently? Does the layout feel balanced, or crowded or empty? Are cards and containers earning their place, or could information be presented with less chrome? Is there visual rhythm?

**Per-component questions** (headers, nav bars, buttons, icons, cards, lists, inputs, toggles, sliders, charts, badges, empty states, bottom nav, FABs, dialogs, sheets, snackbars):
1. Should it exist?
2. Is its purpose instantly clear?
3. Is its position right?
4. Is its size and shape right?
5. Is its visual weight proportional to its importance?
6. Are spacing, padding, and alignment correct?
7. Is its typography appropriate?
8. Is its interaction discoverable?
9. Does it cohere with its neighbors?
10. Could it be simplified, merged, moved, or removed?

**Typography, spacing, color**
Size, weight, line-height, and hierarchy; readability and density; alignment; padding and margins; safe areas; accent color overuse; elevation and layering; borders, shadows, radii, dividers; icon size and optical alignment. Look for small imperfections that add up to an unpolished feel. Contrast is measured, not judged: WCAG AA is 4.5:1 for text, and 3:1 for large text and for icons and control boundaries that carry meaning (*Measuring*).

**Interaction and usability**
Navigation clarity; discoverability; steps to complete tasks; interactive vs decorative clarity; touch targets, read from the accessibility tree (48dp Android / 44pt iOS minimum); feedback after actions; loading communication; error prevention and recovery; gesture consistency; one-handed reach; accessibility (labels, roles, reading order, scaling), taken from the tree and from a screen reader where one is available; friction and cognitive load. Could a first-time user get it without instructions?

**Content and microcopy**
Are labels clear? Do button names describe outcomes? Is terminology consistent? Are empty states helpful? Is anything missing or needlessly verbose? Does text hierarchy support scanning? Offer rewritten copy where useful.

**Platform conventions**
Does each platform the app ships on behave the way its users expect? Back: Android's back gesture and button, and iOS's swipe from the left edge, leave every modal and never trap the user. Navigation: bottom tabs, drawers, FABs and overflow menus on Android; tab bars, large titles, sheets and swipe actions on iOS. System UI: native pickers and share sheets rather than home-made copies; a keyboard whose return key does what it says, and a way to dismiss it. Cross-platform stacks are the usual source: Material widgets or indicators in an iOS build, Cupertino ones in an Android build, a back button drawn for the other platform. A consistent custom design system is a legitimate choice. The finding is a broken habit or two systems mixed, not "not native".

**Motion and microinteractions** (only what you can observe)
Transitions, press feedback, loading animations, state changes, scroll behavior, perceived responsiveness. Recommend motion only where it improves clarity or responsiveness.

### Measuring

`references/device-control.md` has the commands and both scripts.

- **Touch targets, spacing, labels, roles**: the accessibility tree. Android: `uv run python -I <skill>/scripts/a11y_report.py --serial <serial>` prints every labelled or tappable element with sizes in px and dp, and flags unlabeled and undersized targets. iOS: `idb ui describe-all`, in points. Truncation and overflow still need the screenshot: the tree holds the full string.
- **Contrast**: `uv run <skill>/scripts/contrast.py <screenshot> "<name>=[x1,y1][x2,y2]"` on the rendered pixels. Read the two colours it prints: when they are not the pair you meant, tighten the patch.
- **What stays visual**: composition, hierarchy, alignment, polish. The tree gives facts, not taste.

### Finding format

For each meaningful issue:

- **ID:** `<BATCH>-<number>`, e.g. `HOME-03`. The report refers to findings by ID.
- **Element:** exact component or area
- **Observed / Inferred:** what you saw, and how you know
- **Problem:** why it is suboptimal
- **Impact:** effect on usability, readability, efficiency, or aesthetics
- **Recommendation:** concrete, specific change
- **Priority:** P0-P3
- **Type:** Objective / Subjective
- **Evidence:** screenshot filename, measurement, or interaction description

**Specificity standard:**

- BAD: "The spacing could be improved."
- GOOD: "The three summary cards have inconsistent horizontal padding (12dp vs 20dp, read from the accessibility tree), misaligning text baselines. Standardize internal padding to 16dp and align the numeric values to a shared baseline."
- BAD: "The home screen is cluttered."
- GOOD: "The secondary action panel takes roughly a quarter of the first viewport but holds rarely used actions. Move them to an overflow menu and give the recovered space to the primary content."

## Phase 3: Synthesis

After all batches, compare screens against each other and challenge the underlying UX decisions.

**Cross-app consistency.** Compare spacing conventions, type scale, iconography, color usage, button styles, card treatments, radii, navigation behavior, component sizes, headers, empty states, and interaction patterns. Separate intentional variation from accidental inconsistency. Propose shared design rules or tokens.

**Structural questions** (think beyond local tweaks; propose substantial redesigns where warranted):
- Is the right information on the home screen?
- Are the most frequent features the most prominent?
- Do secondary features take too much space?
- Is the navigation architecture right? Any redundant screens or steps?
- Should related actions be grouped differently?
- Are users sent elsewhere for information that should be right here?
- Where would progressive disclosure help?
- Would a different composition work better?

**Perceived product quality.** Does it look designed or assembled from default widgets? Is there a recognizable visual identity? Is there over-reliance on generic cards? Which elements feel unfinished, cheap, generic, or dated? What would give the app a stronger identity?

**Root causes.** Collapse repeated issues into shared causes, each listing the finding IDs it explains.

## Priority definitions

- **P0 Critical:** broken interactions, serious usability failures, essential functionality inaccessible
- **P1 High:** major friction, confusing hierarchy, poor navigation, significant visual problems
- **P2 Medium:** noticeable weaknesses, inconsistent components, inefficient layouts
- **P3 Polish:** micro-spacing, alignment, minor typography, refined feedback

Rank by likely user impact, not by how visually noticeable an issue is.

## Score rubric

Score each category 0-10 against these anchors, and justify each score with finding IDs or measured facts. A category in which nothing was tested is `Not scored`, with the reason. Absence of findings is not evidence: a high score means the category was exercised and held up.

| Score | Meaning |
|---|---|
| 0 | Unusable: the core task cannot be completed |
| 1 | Barely usable: the core task breaks for most users |
| 2 | Hard to use: completable, with serious failures along the way |
| 3 | Usable, with major friction |
| 4 | Works, but generic, and frustrating in places |
| 5 | Functional but generic: the typical unpolished indie app, with nothing seriously wrong |
| 6 | Solid: smooth and coherent, with noticeable weaknesses left |
| 7 | Good; a few real issues remain |
| 8 | Ready for a polished commercial launch |
| 9 | Best in class |
| 10 | Nothing left to improve; practically never |

Categories: Overall, Visual design, Usability, Navigation, Consistency, Accessibility, Perceived polish.

Accessibility is scored on what was exercised. Without a screen reader run, it rests on the measured contrast, the labels in the tree and the target sizes, and the coverage note says that reading order was not tested.

## Final report: `./ux-audit/REPORT.md`

The report is the map and the synthesis. Findings are written once, in the batch files; the report indexes them by ID instead of restating them.

1. **Executive assessment**
   - Scores (rubric above) with one-line justifications that cite finding IDs
   - Up to five strongest aspects
   - Up to five biggest weaknesses (finding IDs)
   - The single highest-impact improvement
   - Coverage note: the device profile, what was and was not tested
2. **Findings index**, grouped by screen: a two-line assessment of each screen (what works, what doesn't, why), then one line per finding (ID, priority, type, element, the problem in a sentence, the screenshot), and the batch file that holds the full write-up.
3. **Alternative designs**: for screens with substantial problems, describe the redesign: new hierarchy, layout structure, components to remove/move/merge, primary and secondary actions, expected improvement. Name the findings it answers.
4. **Cross-app consistency audit**: recurring problems and their root causes, with the finding IDs each covers, and the reusable solutions (tokens, shared components, rules).
5. **Prioritized roadmap**, each item citing finding IDs, with effort Low / Medium / High:
   - Quick wins (small change, high visible impact)
   - High-impact improvements
   - Structural redesigns
   - Final polish
6. **Top changes**: at most 10, ranked, with a sentence on why each deserves its position.

Keep the report free of trivia while major issues remain open. Lead with what matters most.

Close by telling the user that the audit changed no code, which device settings were restored, and what state the testing left behind (items created, text entered). Then offer to implement the quick wins. Do not start changing the app unless they say so.

## Pacing and budget

- Do the work in phases and save to files as you go; do not hold the whole audit in memory.
- If the app is large, say so after Phase 1 and propose which flows to audit deeply and which to cover lightly, rather than silently summarizing.
- If you hit a limit (context, missing access, unreachable states), report it in the coverage note instead of padding the report.
