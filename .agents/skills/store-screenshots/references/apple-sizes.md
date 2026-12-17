# Apple screenshot selection

Shared by `app-store-aso`, `app-store-release` and `store-screenshots`. Checked 2026-12-16.
Recheck the [ASC size table](https://developer.apple.com/help/app-store-connect/reference/app-information/screenshot-specifications/)
and `asc screenshots sizes --all` before production. Resolve discrepancies in the target
version's media manager before uploading. The table below lists portrait pixels.
Swap width and height for landscape.

| Target | Capture and upload plan |
|---|---|
| iPhone with Dynamic Island, medium (6.3") | The only iPhone size in Apple's required-size summary. Prepare 1179×2556 or 1206×2622, or rely on scaling: Apple fills it from large Face ID, itself filled from large Dynamic Island. Verify ASC has supplied the scaled set. |
| iPhone with Dynamic Island, large | The dedicated ASC 6.9 simulator captures 1320×2868. Apple's size table permits a large Dynamic Island set in place of large Face ID and lists large Face ID as a scaling source for medium. Check the actual medium preview before relying on automatic scaling. |
| iPadOS supported | Supply the 13-inch iPad set at 2064×2752 or 2048×2732 from real iPad UI. |
| iPhone Duo (optional; see the SDK rule) | Outer display 1398×2034, inner display 2007×2853 (landscape swapped). Both go in one ASC display type, `APP_IPHONE_DUO`. The note in Apple's iPhone Duo row says: from April 2027, screenshots are required for any app built with the iOS 27.1 SDK or later. Supplying them already adds a "made for iPhone Duo" badge to the product page. The row documents no scaling from another size, so capture both displays. Upload: `asc` 7.18 knows the type; forum posts from September 2026 said App Store Connect had no Duo slot yet, later ones that it has. Not tried here: check the media manager. How: `fshots.md`, "Foldable devices". |

Product page header and search results asset: `generator.md`, "App Store creative assets".

1. Check supported device families and target SDK. Keep capture dimensions in
   `store_shots.yaml` equal to the simulator's native pixels. Name and verify each
   dedicated ASC simulator in the app config. Only boot one at a time.
2. Plan 1–10 real screenshots per required display size. Use opaque RGB files.
   Rely on scaling only for consistent layouts and after checking previews. For a missing
   size or a different layout, add a dedicated simulator for that class, its own promo
   config and output folder. Recapture and render. Never stretch a phone into an iPad.
3. For each locale and size, check order, legibility, safe areas and crops. Follow
   `asc-screenshot-resize` using the display type returned by the installed CLI.
   Run `asc screenshots validate --path <folder> --device-type <type>` on every set.
   Record the pixel sizes, target types and which scaled previews were verified.
   Local validation alone cannot prove ASC has filled every slot. If ASC is unavailable,
   flag preview verification as pending. Check upload dry runs before approved uploads.
