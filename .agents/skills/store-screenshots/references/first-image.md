# First image review before localization

Run this once for a new storyboard, a changed first image or a new market positioning.
For a routine refresh, reuse the recorded choice when the hook, UI and claim still hold.
Keep previews under `build/store_shots/pilot/` and outside the upload folders.

1. Choose the most important search intent, a supported source locale and the actual
   search surface for each store. Record the date, device, store, country and language.
   Use the five closest competitors from the corresponding ASO audit or research them.
   Check the first screenshot, the whole search card and any preview shown instead.
2. Render **two or three** candidates from real source captures. Try an outcome and
   the main interaction, or change one variable such as the headline. Keep a control
   and describe the hypothesis. Set `SKILL` to the `store-screenshots` folder. Use temporary promo configs with distinct slugs, one
   slide each and `output.count` set to 1. Render without export and with the feature
   graphic skipped. Keep the final configuration and accepted baseline untouched.
3. Measure the actual tile width from the target surface in logical pixels (physical
   screenshot width of the tile divided by display scale). At 100% zoom compare the
   candidates and five competitors side by side. Use permitted local images when
   available. Otherwise inspect competitor listings separately and link them in the
   review. If the surface is unavailable, state the proxy width and missing evidence.
   Never reuse competitor material in the listing or commit the comparison images.

```bash
uv run python -I "$SKILL/scripts/compare_hooks.py" \
  --market "Play FR · fr · phone search" --width "$TILE_WIDTH" \
  --variant "$A" --variant "$B" \
  --competitor "$C1" --competitor "$C2" --competitor "$C3" \
  --competitor "$C4" --competitor "$C5" --out build/store_shots/pilot/review.html
```

4. Record the review next to the storyboard. Give each criterion a reason and a
   score of 0 (unclear), 1 (partial) or 2 (clear). Assess the benefit after a two-second
   glance, then check small text, visible real UI and differences from the five references.
   Label the assessment as editorial judgment. Keep actual user test results separate.

| Variant | Benefit in two seconds | Legibility at measured size | Distinctive feature | Evidence and risks |
|---|---|---|---|---|
| A | | | | |
| B | | | | |

5. Reject unsupported claims, illegible copy or UI that fails to demonstrate the promise.
   If no candidate qualifies, revise the pilot. Show the comparison, record the selected
   direction and rationale, then localize only that direction. Retain the alternative
   as a test hypothesis. A preference is not measured conversion lift.
