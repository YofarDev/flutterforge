# App Review screenshots of the purchases

Apple wants one screenshot per in-app purchase and subscription, for the reviewer only: the real shop in English,
no caption, no frame. Run it once per app, and again when a product or the shop changes.

## The shop must show the iOS products

Do not reuse the fake shop of the store harness without checking it. La Cabine's had a weekly plan and a 40% sale that
do not exist on iOS. List the real ones with `asc iap list` and `asc subscriptions list`, then build a fake purchase
gateway with those ids, prices and periods and no promotion. Map them through the app's own catalog code, so titles
and credits are the ones users see. Nothing changes in `lib/`.

## Config: `iap_shots.yaml` at the app root

```yaml
version: "1.0.0"
harness: integration_test/iap_review_shots_test.dart
capture_dir: build/iap_review/captures   # never the store captures' folder
work_dir: build/iap_review
shots: [app.sub.yearly, app.sub.monthly, app.credits.50]   # the product ids
devices:
  iphone: {simulator: "ASC 6.9", udid: …, size: [1320, 2868], folder: iphone-6.9, promo: assets/appstore/promo/promo.json}
locales:
  en-GB: {app: en, tier: R}   # an English locale of the promo config
```

## Harness

Same fake world and kit as the store harness:

```dart
await setupStoreServices();                              // the app's fake world
final catalog = IosCatalog();                            // the real iOS products, no promotion
getIt.registerSingleton<IPurchaseGateway>(catalog);      // after the fake world, which it replaces
await tester.pumpWidget(const MyApp());
final StoreKit k = StoreKit(tester, binding);
final StoreConfig cfg = StoreConfig.fromEnvironment();
await k.runLocales(cfg, setLocale: (_) async {}, body: (_) async {
  AppRouter.router.go(Routes.shop);
  for (final (int i, offer) in catalog.offers.indexed) {
    if (!cfg.wanted(offer.storeProductId)) continue;
    // open this product's tab and card, so its name, price and period are readable
    await k.shot('0${i + 1}_${offer.storeProductId}');   // NN_<product id>
  }
});
```

Full example: `la_cabine/integration_test/iap_review_shots_test.dart`.

## Capture, look, upload

```bash
<flutterforge>/scripts/fshots.sh capture --config iap_shots.yaml      # in the background
S=<flutterforge>/.agents/skills/app-store-release/scripts/store_products.py
uv run --no-project python -I $S shots APP_ID --dir build/iap_review/captures            # dry run
uv run --no-project python -I $S shots APP_ID --dir build/iap_review/captures --apply    # after the owner's yes
```

Look at each image first: right product, right price, no strike-through, no sale banner. Let `fshots` boot the
simulator. Booting it yourself while other runs are queued keeps it idle, and the next capture refuses to start or
shuts it down.
