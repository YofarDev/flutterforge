# Landing page

One page that turns a curious visitor into an install, and hosts the URLs both stores require.
It starts after the look gate, because it reuses the approved palette, captions and renders.

## Before writing

1. **Look for the existing site first**: `firebase.json` → `hosting` (one or several sites; the
   folder is often `hosting/`, `web-host/` or `web2/`), and `supportUrl`, `marketingUrl`,
   `privacyPolicyUrl` in `metadata/`. Improve that site and keep its URLs: the published app and
   both stores link to them. Never move or delete a privacy, terms, support or account-deletion
   page, `app-ads.txt`, `.well-known/` or a deep-link page.
2. Default stack: static HTML, CSS and a little JavaScript in `hosting/` on Firebase Hosting, as
   in the owner's other apps. No framework, no build step, no external font or script.
3. Design with the `impeccable` skill (persuade mode). The brief is the approved art direction:
   theme of the promo config, icon, storyboard and fact sheet. The page must look like the app,
   not like a template.

## Content, in order

1. **First screen:** icon and name, the approved promise in one line, one real screen or the
   film's poster, store buttons. The visitor understands the app without scrolling.
2. **Film** when there is one: compressed MP4 (a few MB, H.264, `muted playsinline`, poster image,
   `preload="none"`), never autoplaying sound.
3. **Three to five benefits**, each with the real capture that proves it. Same claims as the
   listing, from the same fact sheet.
4. **Facts:** platforms, price model, languages, offline use, account needed or not, data
   collected. Plain sentences; they also serve search engines and assistants.
5. **Questions** users really ask (reviews, support mail). Skip it rather than invent.
6. **Footer:** privacy, terms, support contact, account deletion when the app has accounts.

Never: invented reviews, ratings, download counts, press logos or awards.

## Store buttons

- Official badges only, from Google's and Apple's badge pages, unmodified, in the page's language.
- Show a store only when the app is live there. Otherwise hide the button (see
  who_made_this_movie's `hosting/stores.js`: an empty `APP_STORE_ID` hides the badge).
- Record each selected store as `live` or `prelaunch` in `store_listing.yaml` under
  `publication`. A prelaunch page can have no buttons. Each live store needs its own link.
  Until publication state is specified, the inventory keeps the older one-link check.
  Check visible buttons in the browser, since a URL in JavaScript can exist behind a hidden
  button. After a launch, verify the public listing, update the state and badge, and review
  the site change before any approved redeployment.
- Play link: `https://play.google.com/store/apps/details?id=<applicationId>`. App Store link:
  `https://apps.apple.com/app/id<ID>`.
- The landing page may show both badges. Store images may not name the other store.

## Technical minimum

- `<title>`, meta description, canonical, `og:title`, `og:description`, `og:image` (1200×630, from
  the feature graphic's artwork; recompose, do not stretch), `twitter:card`, favicon, `lang`.
- JSON-LD `SoftwareApplication` with facts only: no `aggregateRating` without real data.
- `<meta name="apple-itunes-app" content="app-id=<ID>">` once the iOS app is live.
- Images in WebP or AVIF with width and height set; below the first screen `loading="lazy"`.
- Languages: at least the source language and English. One URL per language with `hreflang`, never
  an automatic redirect. Translate from the approved source with the cheap tier.
- No analytics or cookies by default. Adding some is the owner's decision and needs a consent banner
  and a privacy policy update.

## Done

- `listing_status.py` prints `OK landing`.
- Looked at on a phone width (375) and a desktop width (1440), in every language, with no console
  error, no horizontal scroll and every link followed, the footer included.
- Lighthouse on mobile: performance, accessibility, best practices and SEO ≥ 90.
- Text contrast passes, the page is usable with the keyboard, and `prefers-reduced-motion` is
  respected.
- The owner saw a local preview (`firebase emulators:start --only hosting`, or any static server).
  **Deploying is public and needs its own yes.** With several hosting sites, name the target:
  `firebase deploy --only hosting:<target>`. Then open the live URLs and check them again.
