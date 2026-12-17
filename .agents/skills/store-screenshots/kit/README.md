# Store screenshot harness kit

`store_kit.dart` is the generic driver for App Store / Play Store captures. `fshots.sh kit` copies it
to `integration_test/support/store_kit.dart` in an app. Never edit the app copy: change this file and
re-run the command (`cmp` must show them identical).

## What the app harness provides
- A storyboard: `integration_test/app_store_screenshots_test.dart`, stepping through screens per locale.
- A fake world (deterministic, offline): faked remote services, Premium owned, no ads / dialogs /
  review prompts, fixed dates and demo data.
- App helpers in `support/store_driver.dart` (`class StoreDriver extends StoreKit`), if any.

## Defines (`StoreConfig.fromEnvironment`)
`OUT` (required), `LOCALES` (comma list of app codes), `SHOTS` (optional filter), `DEVICE` (default
`iphone`), `REPO` (optional). Shots go to `$OUT/<locale>/<DEVICE>/<name>.png`.

`STORE_CALM=true` (optional): `tap`, `drag`, `scrollTo`, `waitForIdle` and `rest` stop waiting
once no frame has been asked for 250 ms, their usual duration being the ceiling. `settle` stays a
fixed wait: keep it for what draws nothing until it lands (a timer, a fetch with no spinner);
use `rest` for animations. Turn it on, then compare with `fshots.sh diff`.

On an Android emulator `fshots` sets `FSHOTS_BRIDGE`: `OUT` becomes a folder of the device and
`shot` sends each file to the Mac. Read fixtures with `cfg.readRepo('integration_test/…')`.

## Protocol (stdout, parsed by the fshots runner; exact formats)
    STORE locale <code>       STORE step <msg>        STORE shot <name> <w>x<h>
    STORE retry <name> <n>/<max>: <first error line>  (n = the upcoming try)
    STORE fail <name>: <first error line>             STORE locale-done <code> <secs>s

## Running
`fshots.sh` runs `flutter test integration_test/app_store_screenshots_test.dart -d <sim>` with the
defines (one simulator at a time) and parses the `STORE ` lines.

## Skeleton
```dart
testWidgets('store shots', (WidgetTester tester) async {
  final StoreConfig cfg = StoreConfig.fromEnvironment(defaultLocales: <String>['en']);
  await setupFakeWorld();
  await tester.pumpWidget(const MyApp());
  final StoreKit k = StoreKit(tester, binding); // binding: fullyLive, device pointer events
  await k.runLocales(cfg, setLocale: (String c) => switchLocale(c), body: (String c) async {
    if (cfg.wanted('home')) {
      await k.attempt('home', () async {
        await k.tap(find.text('Start'));
        await k.shot('01_home');
      }, recover: goHome);
    }
  });
});
```
`setLocale` turns the app code into a Locale with `storeLocale(c)` (`zh_Hant` carries a
script). A locale that throws prints `STORE fail`, then the next one runs after `recover`
(default: close every route above the first); the test fails at the end. Idle waits on indeterminate progress indicators only; a bar with a `value` is
content. A desktop harness (`target: macos` in `store_shots.yaml`) works the same way.

`shot` waits for idle and asserts no dialog / sheet / error icon (`clean: false` to allow one).
`tap` scrolls the target clear of floating nav bars. Scope to overlays: `inSheet` / `inTop`.
