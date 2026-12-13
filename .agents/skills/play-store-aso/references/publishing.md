# Publishing a Play listing

Read this before §6–7 of the skill. `fplay.sh` (Play Developer API) is the default; a browser is the fallback for what the API cannot do.

`<flutterforge>` is the FlutterForge template checkout: the folder that holds
`scripts/fplay.sh`. The tool is not copied into generated apps, so run it from the app root as
`<flutterforge>/scripts/fplay.sh` (in the template repository itself, `./scripts/fplay.sh`).

## fplay.sh

It pushes the title, short and full description, video, screenshots and feature graphic for
**every language in one edit**, and skips whatever is already identical live (images are
compared by SHA-256). It replaces the per-language Chrome loop: minutes and no tokens instead
of hours of clicking. Config: `play_listing.yaml` at the app root (format in the header of
`scripts/fplay.py`), e.g.

```yaml
package: fr.yofardev.who_made_this_movie
listing: docs/play-store/listing-{locale}-aso.txt   # sections APP NAME / SHORT DESCRIPTION / FULL DESCRIPTION
images: docs/play-store/store-assets/{locale}        # phone/, tablet7/, tablet10/, feature_graphic.png
```

| Command | Effect |
|---|---|
| `check -v` | Offline gate: limits, metadata-policy lint, image format/alpha/size/dimensions, screenshot eligibility. `ERR` lines block `push`; `WARN` lines (shown with `-v`) need a human look. |
| `diff` | Read-only: `NEW`/`TEXT`/`IMAGES`/`LIVE-ONLY` lines, and `build/play_listing/plan.json`. |
| `push --pending-checked` | Uploads what differs, validates, commits **as a draft** (changes not sent for review). |
| `push --pending-checked --submit` | Same, but the commit **sends the changes for review**. §7 only. |
| `push --validate-only` | Uploads and validates, then discards everything. |
| `pull` | Live listing to `build/play_listing/live/<locale>.txt` (same section format) + `images.json`. |
| `notes FILE --track production --version-code N --pending-checked` | "What's new" from `<xx-YY>...</xx-YY>` blocks; draft by default, `--submit` like `push`. |

Options: `--locales a,b`, `--text-only`, `--images-only`, `--force-images`, `--jobs N`.

### Before every write

1. Inspect Play Console → Publishing overview for the exact package immediately before
   committing. Record pending and in-review items, managed publishing status and scope.
   A trusted owner report can supply this when the browser is unavailable. The API cannot
   enumerate pending changes. Wait for active review to finish. Stop if scope is unknown
   or unrelated items lack approval.
2. Confirm the result with `--pending-checked` on both `push` and `notes` (except
   `--validate-only`). Omitting it exits 2 before creating an edit. This flag attests
   to the Console check. Submission still requires explicit approval. Repeat the check
   on retries. Every commit, including the draft probe, sends `ERROR_IF_IN_REVIEW`.
3. Reuse the approved filters for diff and push. Notes merge by language with the target
   release, preserving omitted locales. Confirm the track and version code. Use
   `notes FILE --version-code N --locales fr-FR --validate-only` for a dry run.
4. Even `pull` and `diff` open temporary edits. Concurrent local fplay runs for the
   same package and service account exit 3 while busy. Coordinate other machines,
   OS users and external tools separately. A concurrent commit or Console change can
   invalidate an edit. Refresh the diff before retrying.

See [edits.commit](https://developers.google.com/android-publisher/api-ref/rest/v3/edits/commit)
and [edit lifetime](https://developers.google.com/android-publisher/edits).

### Drafts and submission

- `push` without `--submit` first commits an empty edit as a draft (`stage=draft-probe`,
  ~3 s). An app that sends every change for review refuses it: fplay stops before uploading
  anything and says so. For that app every commit is a submission, so only `--submit` goes
  through, and it needs the owner's explicit yes (§7).
- Managed Publishing does NOT make the API accept drafts (verified on who_made_this_movie,
  2026-12-01). It holds approved changes until the owner clicks Publish, so with it on,
  approval and the pending-change check are still required.
- A commit with `--submit` also sends changes already pending in Publishing overview, and the
  API cannot list them. Before any `--submit`, the owner (or Chrome, read-only) checks
  Publishing overview and reports what is pending.

Run `push` in the background (one upload per image; 24 languages × 19 images ≈ 5–10 min when
everything changed). It prints one `UPLOADED <locale> <set> <n>` line per set and a final
`FPLAY push ok|fail ...` line. On failure the edit is discarded: nothing goes live.

**Not in the API** (Console/Chrome only): custom store listings, store listing experiments,
default language, category/tags, contact details, app content forms, pricing, alt text on
screenshots and the feature graphic, the Publishing overview list, Android Vitals.

### One-time setup (the owner does it: it creates a credential)

Exit 3 with "no service-account key" means this is missing:

1. Google Cloud Console (any project): enable the **Google Play Android Developer API**,
   create a service account, create a JSON key. With gcloud:
   `gcloud services enable androidpublisher.googleapis.com`,
   `gcloud iam service-accounts create play-publisher`,
   `gcloud iam service-accounts keys create ~/.config/flutterforge/play-service-account.json --iam-account play-publisher@<project>.iam.gserviceaccount.com`.
2. Play Console → Users and permissions → Invite new users → the service account email →
   App permissions: the app(s), with **Manage store presence** (add **Release to production,
   exclude devices, and use Play App Signing** for `notes` on production). Access can take a
   few minutes to apply.
3. Keep the key at `~/.config/flutterforge/play-service-account.json` (or `$FPLAY_KEY`).
   `fplay` refuses keys inside the repository. One key serves every app the account is
   invited to.

## Chrome fallback (owner's session)

Use Chrome only for what the API cannot do (list above) or when the owner has no key.

Use available browser controls to inspect the visible Console and verify each saved field.

### Account

Open `https://play.google.com/console`.

- `/u/0/` may be a different Google account and show the developer-account signup screen.
  Never click through an account-creation flow.
- Try `https://play.google.com/console/u/1/developers` (the account index varies) and use the
  "Choose developer account" picker.
- If the right account cannot be established, stop and ask the owner to switch accounts.
- Check the package name of the selected app before editing.

### Reach the listing

Deep links to the listing editor may redirect to Home. Use the interface: Home → app row →
click the row's **arrow button** (clicking the title text may not navigate) → app dashboard →
Store presence / Store listings → the listing's edit link. JavaScript can click a discovered
link, e.g. `[...document.querySelectorAll('a[href$="/store-listings/default/edit"]')][0].click()`.

Never assume the default listing is the requested locale.

### Fill and save a draft

1. `find` the App name, Short description and Full description fields; `form_input` them.
2. Check the counters (e.g. `30 / 30`, `74 / 80`, `N / 4000`); re-run `find` and read the fields
   back.
3. Touch screenshots, icon, feature graphic, video or translated listings only if they are in
   the approved scope.
4. Click **Save as draft** and confirm the "Draft saved" notification. Stop and report.

Saving a draft needs only the copy approval.

### Submit for review (only after the §7 yes)

1. On the edit page click **Next**, review the listing, click **Save**.
2. Open Publishing overview (`.../app/<id>/publishing`).
3. Check that the listed changes match the approved draft, and nothing else is pending that the
   owner has not approved.
4. Click **Submit N changes for review**, check the dialog, click **Send changes for review**.
5. Confirm the success notification and that the changes show as in review.
