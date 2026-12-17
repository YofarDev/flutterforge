---
name: app-store-featuring
description: Assess, write and track App Store editorial featuring nominations for launches, major updates and new content. Use for “Getting Featured”, “Featuring Nominations”, “mise en avant Apple” or “candidature éditoriale App Store”. Route product page optimization to app-store-aso and app review submissions to app-store-release.
---

# App Store featuring

Work from the app root. Match the requested scope. Advice and audits are read-only.
Preparation ends with a local pitch. Saving an App Store Connect draft and submitting
it each need explicit approval for that action. A release approval covers neither.

## Decide early

Use the release plan, version diff, real UI and existing ASO fact sheet. Compare with
the public version if available. Identify the audience, the moment someone would use
the app, what changed, and why an editor would care now. Pick the strongest angle.

| Opportunity | Type | Evidence |
|---|---|---|
| First release or pre-order | APP_LAUNCH | A distinctive experience a reviewer can try |
| Significant improvement | APP_ENHANCEMENTS | A concrete before-and-after user journey |
| New material, event or offer | NEW_CONTENT | What people can access, where and when |

Recommend **pitch**, **defer** with the missing proof or **skip** with a reason.
Routine fixes and metadata-only refreshes usually warrant a skip. Consider usability,
visual craft, originality, accessibility, localization and product page quality.
Show actual strengths and gaps. Avoid invented scores, selection odds and promises.

Work backwards from the first public day in the release timezone. Report the date,
days remaining, a target window of 4–6 weeks ahead and the three-week planning
deadline. For a range use the first day. If late, flag it and propose a realistic
next step without moving the release. If undated, prepare the story and ask for the
window before creating a remote draft. For an already live launch, assess the next
substantial change instead.

[Apple’s editorial guidance](https://developer.apple.com/app-store/getting-featured/)
asks for at least two weeks and suggests up to three months for broader consideration.
[App Store Connect Help](https://developer.apple.com/help/app-store-connect/manage-featuring-nominations/nominate-your-app-for-featuring/)
recommends at least three weeks. Use the longer minimum for planning.

## Write for an editor

For a requested preparation, save the recommendation and pitch in
`docs/app-store/featuring/<version>-<topic>.md`. Reuse the existing file on refresh.
Keep internal evidence and review notes separate from the text Apple will see.

- Write a specific English name of at most 60 characters and a concise English
  description unless the owner requests another language. Lead with a scene a reader
  can picture. Explain the new experience, why it matters now and how to try it.
  For updates and content, explain the objective and priority. Cut generic praise,
  keyword lists and feature inventories.
- Include verified details about accessibility, local relevance, Apple technologies
  and the team when they strengthen the story. Check the actual shipped behavior.
  A dependency alone proves nothing. Keep a source path or demo step for each claim.
- Record app ID, bundle ID, type, planned dates and timezone, devices, markets,
  locales, pre-order and event details as applicable. Separate planned work from
  what an editor can try today.
- Select up to five relevant, shareable URLs, strongest first. Explain what each
  demonstrates. Check access signed out. Prefer an existing demo, artwork, landing
  page or owner-approved public TestFlight link. Omit private links and credentials.
  Never publish material or enable public testing to fill a slot.

With `store-listing`, raise the recommendation at SCOPE. Record the decision and
next step in `extras.featuring`, including a reason for a skip. Keep the pitch path,
dates, separate draft and submission approvals, nomination ID and last verified state
under `decisions.featuring`. Preserve the history when the release changes. Leave
unresolved decisions open. The inventory tracks the decision, not Apple’s response.

## App Store Connect

For a requested remote operation, verify the account and app identity first. Check
installed `asc nominations <command> --help`. Use the confirmed numeric app ID and
read the existing nominations before writing. For a status request, stop after
reporting the matching record, verification time and next useful action.

```bash
asc nominations list --app "$APP_ID" --status DRAFT,SUBMITTED,ARCHIVED --paginate --output json
asc nominations view --id "$ID" --include relatedApps,supportedTerritories,inAppEvents --output json
```

Match on app, type, subject and release window. Resolve ambiguity before a write.
Show the owner the exact payload and destination. After draft approval run only the
applicable command below, adding verified optional fields to that command before
execution. Use RFC3339 dates with explicit offsets. For a range add
`--publish-end-date`. Use `--device-families`, `--locales`, `--supported-territories`
and `--supplemental-materials-uris` for approved comma-separated values. Check the
full replacement lists on edits. Keep internal notes out of the pitch.

```bash
# New draft
asc nominations create --app "$APP_ID" --type "$TYPE" --name "$NAME" \
  --description "$DESCRIPTION" --publish-start-date "$START" --submitted=false --output json
```

```bash
# Existing DRAFT only, include just the approved changes
asc nominations update --id "$ID" --description "$DESCRIPTION" --submitted=false --output json
```

Save the returned ID and read it back with `view`. Compare the saved fields and
relationships to the approved plan. If a field is unavailable through the CLI,
use the individual nomination form with the same approval boundaries. CSV imports
submit automatically. Never use them for drafts.

For submission, display the saved draft and obtain separate approval for that exact
record. Recheck the ID, app, DRAFT state and contents immediately before sending.
If anything changed, reconcile it first.

```bash
asc nominations update --id "$ID" --submitted=true --output json
asc nominations view --id "$ID" --include relatedApps --output json
```

Report SUBMITTED only after confirmation. Editorial selection requires independent
evidence. On timeout, re-read before retrying. Never duplicate, withdraw, archive or
delete a nomination to recover. If access is missing, deliver the local pitch and
identify the remaining step in App Store Connect → Featuring → Nominations.
