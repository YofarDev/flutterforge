# ios-readiness lessons

One dated line per lesson: symptom → cause → fix. Newest last. Read before every run.

- 2026-11-28 comic_bubble: `flutter build ios --simulator --debug` OK in 142 s on Xcode 27.2 / Flutter 3.50.1 (CocoaPods; Flutter suggests SwiftPM migration — not required).
- 2026-11-28 env: only iOS 26.5 simulator runtime installed while Xcode is 27.2 → flutter doctor warns; install iOS 27.x runtime in Xcode → Settings → Components to test on current OS.
- 2026-11-28 env: iPhone over Wi-Fi shows "disconnected / device locked" → unlock it (USB preferred) before `flutter run`.
- 2026-11-28 comic_bubble: sim build OK but red screen at launch ("Null check operator…") → firebase_options.dart throws UnsupportedError for iOS (FlutterFire configured Android-only) → register iOS app in Firebase + `flutterfire configure --platforms=android,ios`. Audit check `firebase-options-ios` added. Lesson: a green build proves nothing — always launch.
- 2026-11-28 audit script: grepping generated l10n files gave false PASSes (restore/terms/delete) → script skips app_localizations*, *.g.dart, *.freezed.dart.
- 2026-11-28 comic_bubble: `firebase apps:create IOS` → HTTP 400 INVALID_ARGUMENT → bundle id `fr.yofardev.comic_bubble_maker` has underscores (Apple allows only A-Z a-z 0-9 - .) → new iOS id `fr.yofardev.comicBubbleMaker`, Android package unchanged. Audit check `bundle-id-chars` added. Decide the iOS id BEFORE creating Firebase/AdMob/RevenueCat/ASC records.
- 2026-11-28 comic_bubble: Firebase iOS without flutterfire CLI: `firebase apps:create IOS "<name>" --bundle-id <id> --project <p>` then `firebase apps:sdkconfig IOS <appId> -o ios/Runner/GoogleService-Info.plist`; copy API_KEY/GOOGLE_APP_ID into a `static const FirebaseOptions ios` in firebase_options.dart (avoids flutterfire rewriting Android files).
- 2026-11-28 comic_bubble: AdMob iOS = separate AdMob app ("not listed on a store" until ASC exists) + its own ad units; then Privacy & messaging: add the iOS app (with privacy URL) to the EU message and create an IDFA explainer. UMP then shows GDPR form → ATT prompt itself — no app_tracking_transparency plugin needed. Verified on simulator.
- 2026-11-28 comic_bubble: icons had an alpha channel but no transparent pixel → `PIL convert("RGB")` is lossless; check min alpha first (transparent pixels would turn black).
- 2026-11-28 comic_bubble: localized InfoPlist.strings added to the Runner target with the xcodeproj gem (`new_variant_group("InfoPlist.strings")`, one `new_reference("<l>.lproj/InfoPlist.strings")` per locale + `known_regions`). Builds fine.
- 2026-11-28 comic_bubble: privacy policy omitted Firebase Analytics + ATT/IDFA, and the paywall linked RevenueCat's policy instead of the app's → rewrote from code evidence (SDK list, analytics events, consent flow). Before deploying a hosted policy, diff the live page against the repo copy (live had a different contact email) and ask which wins.
