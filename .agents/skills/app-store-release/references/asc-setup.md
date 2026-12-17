# App Store Connect setup: what, who answers, how

Checked on la_cabine's first version, 2026-12-17 (`asc` 7.18.2). `asc <cmd> --help` is the final word on flags.
The ids are those of `listing_status.py`'s extras. Draft every answer from the code first, then ask the owner
for all the decisions in **one** round, at the store-listing SCOPE gate or before Phase 5. Never one at a time.

| Extra | Owner decides | How |
|---|---|---|
| `app_privacy` | confirms the draft, then says "publish" | `asc web privacy`, below. Do not click through the web form |
| `age_rating` | confirms the draft | `asc age-rating edit`, then `view`. AI images or user photos: look at "user-generated content" and "mature or suggestive themes" |
| `content_rights` | where every image, font and sound comes from | `asc apps update --id APP --content-rights …` |
| `dsa_trader` | trader or not; which address, phone and email go public in the EU | web only, owner's click, below |
| `review_contact` | phone number for Apple's reviewers | `asc review details-create` / `details-update`; notes: how to reach the paywall, what is sent to an AI service, demo account if there is a login |
| `purchase_shots` | nothing | [purchase-shots.md](../../store-screenshots/references/purchase-shots.md) |
| `appstore_settings` | billing grace period, Mac and Vision Pro availability | `asc subscriptions grace-periods update --id … --duration … --opt-in true` (`asc apps subscription-grace-period view --app APP` gives the id); Mac and Vision Pro: web, Pricing and Availability. Off when not tested there |

Once settled, write each one in `store_listing.yaml` with the date, or `n/a: why`.

## Privacy label without the browser

By hand it took 23 browser rounds for 9 data types. With `asc web` it is one file. This route comes from `asc`'s
help and has not been run on one of the owner's apps yet: correct this section after the first use.

1. The owner signs in once, in a terminal (password and 2FA are theirs): `asc web auth login --apple-id EMAIL`.
   Check with `asc web auth status`.
2. `asc web privacy pull --app APP --out docs/app-store/privacy.json` gives the format, `asc web privacy catalog`
   the tokens. Write the answers from the code, the SDKs and `ios/Runner/PrivacyInfo.xcprivacy`: the two must agree
   on the data types and linked or not, including crash data. Tracking is the exception: an app with AdMob and the
   ATT prompt answers "used for tracking" here while its manifest keeps `NSPrivacyTracking` false. Never set it to
   true just to match the label: without tracking domains that manifest is invalid (`ios-readiness`, privacy manifest).
3. `plan`, show the owner the result in plain words, `apply`, `pull` again and compare.
4. `publish --confirm` only after the owner's yes: it is public.

If the owner declines the sign-in, use Chrome and read the saved label back against the draft.

## EU trader status: two places

- **Account**: Business → Compliance → Digital Services Act. The owner fills in the form; Apple reviews it.
- **Each app**: App Compliance → Digital Services Act → Edit. It stays on non-trader even after the account form.
  Its last screen states in the owner's name that the app complies with EU law and shows the address, phone and
  email that become public. Stop there: the owner checks them and clicks Confirm. Then read the page back.

An app that sells something is normally a trader app; the choice is the owner's. The other App Compliance items
(China, Vietnam game license, medical devices) stay empty unless they apply.

## Purchases

- Names and descriptions in every language: one JSON file per product and `asc iap versions localizations import`,
  `asc subscriptions versions localizations import`, `asc subscriptions groups versions localizations import`
  (`--dry-run`, then `--confirm`). No script to write. See `asc-subscription-localization`.
- The listing must only sell what exists. The stores can differ: Play may have a weekly plan iOS does not.

  ```bash
  uv run --no-project python -I "$SKILL/scripts/store_products.py" check APP_ID --also web-host/support.html
  ```

  It finds billing periods nobody sells, in every language, in `metadata/` and the pages passed to `--also`. Read
  each line it prints: it matches words. It does not check prices or credit amounts.

## Reading it back

`asc validate --app APP --version X.Y.Z --platform IOS`: errors block the submission. `MISSING_METADATA` on a purchase
goes away once its name, price and review screenshot are there. It cannot see whether the privacy label is published.
