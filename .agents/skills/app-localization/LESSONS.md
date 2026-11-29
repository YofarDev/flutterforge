# app-localization lessons

- 2026-11-29 Haiku low + farb gate translated 3 apps × 8-15 languages (331-656 keys) at 0 failures, ~150-240k tokens per agent for 2-4 languages. One agent per 3-4 languages; 2 at once.
- Take CLDR plural categories from target-languages.md §5, never from memory (a brief said vi = other only; CLDR has one/other → 14 failures).
- Language-picker endonyms, emails, URLs: mark `x-doNotTranslate` in the template BEFORE translating, or the script rule pushes translators to "translate" them (ru "Французский" for Français).
- Existing translations had real bugs the gate exposed: plurals flattened to `{count}`, missing CLDR categories, placeholders dropped, brand names altered (fr appTitle "Application Flutter"). Run `farb.sh check` on the existing files first and fix them before adding languages.
- Code that compares user input to a translated word: la_cabine's delete-account dialog checked `== 'DELETE'` while the hint showed LÖSCHEN/削除 → non-English users could not delete their account (App Review 5.1.1(v) risk). Grep for string literals compared to input when a key is a confirmation word.
- letterSpacing on translated text splits Devanagari conjuncts and Thai clusters (and Arabic joining): route tracked styles through a script-aware helper (who_made_this_movie `MarqueeTracking.untracked`).
- Glossary `do_not_translate` must match what existing translations do: comic_bubble listed "Premium" but every locale localizes it → 43 false failures. YAML: quote terms containing `?` or `:`.
- Wiring agent checklist that caught real issues: hand-written supportedLocales lists (replace with AppLocalizations.supportedLocales), zh_Hant parsed as a country code in saved-locale strings, device zh_TW/HK/MO → zh_Hant, no/nn → nb.
