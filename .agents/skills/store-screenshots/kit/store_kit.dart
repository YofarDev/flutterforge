// Store screenshot harness kit (FlutterForge).
//
// Copied into apps as `integration_test/support/store_kit.dart` by
// `fshots.sh kit`. DO NOT EDIT THE APP COPY: change the FlutterForge one
// (.agents/skills/store-screenshots/kit/store_kit.dart) and re-run the
// command, so every app keeps the same driver.
//
// Imports only Dart / Flutter / flutter_test / material_ui: no app code.
//
// Formatting is off on purpose: apps run different `dart format` styles and
// this file must stay byte-identical in all of them.
// dart format off
import 'dart:io';
import 'dart:math' as math;
import 'dart:ui' as ui;

import 'package:flutter/foundation.dart';
import 'package:flutter/rendering.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:material_ui/material_ui.dart';

/// Logs which storyboard step is running. The harness output is the only
/// progress signal while a run is in flight, and the fshots runner parses it.
void step(String message) {
  // ignore: avoid_print
  print('STORE step $message');
}

/// The app [Locale] for an fshots app code (`store_shots.yaml` `app:`):
/// `zh_Hant` carries a script (`Locale('zh_Hant')` would be a bogus
/// language), `pt_BR` a country, `en` a bare language.
Locale storeLocale(String code) {
  final List<String> parts = code.split(RegExp('[_-]'));
  if (parts.length == 1) return Locale(parts[0]);
  final String second = parts[1];
  final bool isScript = second.length == 4;
  return Locale.fromSubtags(
    languageCode: parts[0],
    scriptCode: isScript ? second : (parts.length > 2 ? parts[2] : null),
    countryCode: isScript ? (parts.length > 2 ? parts[2] : null) : second,
  );
}

/// First line of an error, for single-line protocol output.
String _firstLine(Object e) => e.toString().split('\n').first;

/// Set by fshots when it drives an Android emulator (`avd:`), which does not
/// see the Mac's files: shots are then written on the device and sent there.
const String _bridge = String.fromEnvironment('FSHOTS_BRIDGE');

/// Without the app's own `HttpOverrides` (a harness often blocks the network).
class _RealHttp extends HttpOverrides {}

Future<Uint8List> _http(String method, String path, [Uint8List? body]) =>
    HttpOverrides.runWithHttpOverrides(() async {
      final HttpClient client = HttpClient();
      try {
        final HttpClientRequest request =
            await client.openUrl(method, Uri.parse('$_bridge$path'));
        if (body != null) {
          request.contentLength = body.length;
          request.add(body);
        }
        final HttpClientResponse response = await request.close();
        if (response.statusCode != HttpStatus.ok) {
          throw HttpException('capture bridge answered ${response.statusCode}',
              uri: request.uri);
        }
        return await consolidateHttpClientResponseBytes(response);
      } finally {
        client.close();
      }
    }, _RealHttp());

/// Run settings, read from `--dart-define`s so the shell runner and the test
/// never disagree. `OUT` is required; the rest have defaults.
class StoreConfig {
  /// Builds a config from explicit values (tests of the kit itself).
  StoreConfig({
    required this.out,
    required this.locales,
    this.shots = const <String>{},
    required this.device,
    required this.repo,
  });

  /// Reads `OUT`, `LOCALES`, `SHOTS`, `DEVICE`, `REPO`. [defaultLocales] is
  /// used when `LOCALES` is empty: each app knows which languages it ships.
  factory StoreConfig.fromEnvironment({
    List<String> defaultLocales = const <String>['en'],
  }) {
    const String out = String.fromEnvironment('OUT');
    const String locales = String.fromEnvironment('LOCALES');
    const String shots = String.fromEnvironment('SHOTS');
    const String device = String.fromEnvironment(
      'DEVICE',
      defaultValue: 'iphone',
    );
    const String repo = String.fromEnvironment('REPO');
    if (out.isEmpty) fail('OUT is required (--dart-define=OUT=<dir>)');
    return StoreConfig(
      out: _bridge.isEmpty ? out : '${Directory.systemTemp.path}/store_shots',
      locales: locales.isEmpty
          ? defaultLocales
          : locales.split(',').where((String c) => c.isNotEmpty).toList(),
      shots: shots.isEmpty ? const <String>{} : shots.split(',').toSet(),
      device: device,
      repo: repo,
    );
  }

  /// Output root; shots go to `<out>/<locale>/<device>/<name>.png`.
  final String out;

  /// App locale codes to capture, in order.
  final List<String> locales;

  /// Shot ids to capture; empty means all.
  final Set<String> shots;

  /// Output folder name and demo-picture variant (`iphone`, `ipad`, ...).
  final String device;

  /// The checkout path, for harnesses that read fixtures from the repo.
  final String repo;

  /// Whether the storyboard step [id] was requested (no filter: all are).
  bool wanted(String id) => shots.isEmpty || shots.contains(id);

  /// The bytes of a fixture, [path] relative to the checkout (on an emulator,
  /// only below `integration_test/`).
  Future<Uint8List> readRepo(String path) => _bridge.isEmpty
      ? File('$repo/$path').readAsBytes()
      : _http('GET', '/repo/${Uri.encodeFull(path)}');

  /// The (created) output folder of [locale].
  Directory dirFor(String locale) =>
      Directory('$out/$locale/$device')..createSync(recursive: true);
}

/// Drives the real app with synthesised device touches and captures the
/// render view at the device's native pixel size (no status bar, as the store
/// wants). App-specific helpers extend this class.
class StoreKit {
  /// [busy] are extra "still loading" finders for [waitForIdle]; [obstructions]
  /// are extra floating widgets that swallow taps (a custom nav bar);
  /// [forbidden] are extra finders [assertClean] rejects (an app's own error
  /// state). [tapSettle] is the pause after each tap, for the app's animations.
  StoreKit(
    this.tester,
    this.binding, {
    this.busy = const <Finder>[],
    this.obstructions = const <Finder>[],
    this.forbidden = const <Finder>[],
    this.tapSettle = const Duration(milliseconds: 350),
    this.calm = const bool.fromEnvironment('STORE_CALM'),
    this.calmQuiet = const Duration(milliseconds: 250),
  });

  /// The widget tester of the running test.
  final WidgetTester tester;

  /// The live binding: real frames, real time, device pointer events.
  final LiveTestWidgetsFlutterBinding binding;

  /// Extra finders meaning "something is still loading".
  final List<Finder> busy;

  /// Extra finders for widgets floating above content that swallow taps.
  final List<Finder> obstructions;

  /// Extra finders that must not appear in a shot.
  final List<Finder> forbidden;

  /// Pause after each tap, to let the tap's animation play.
  final Duration tapSettle;

  /// `--dart-define=STORE_CALM=true` (`defines:` in store_shots.yaml): the
  /// kit's own pauses end once the app stops asking for frames, see [rest].
  final bool calm;

  /// How long without a frame counts as calm.
  final Duration calmQuiet;

  /// Where [shot] writes; set per locale by [runLocales].
  Directory? outDir;

  int _pointer = 900;

  /// Pumps, lets real time pass, pumps again: the live binding animates in
  /// real time, so a fake-async pump alone would not advance anything.
  Future<void> settle(Duration time) async {
    await tester.pump();
    await Future<void>.delayed(time);
    await tester.pump();
  }

  /// A pause for animations, of at most [ceiling]. With [calm] it ends as
  /// soon as no frame has been asked for [calmQuiet]; an endless animation
  /// keeps the full [ceiling]. Use [settle] to wait for something that draws
  /// nothing until it lands (a timer, a fetch with no spinner).
  Future<void> rest(Duration ceiling) async {
    if (!calm) return settle(ceiling);
    await tester.pump();
    final Stopwatch total = Stopwatch()..start();
    final Stopwatch still = Stopwatch()..start();
    while (total.elapsed < ceiling && still.elapsed < calmQuiet) {
      await Future<void>.delayed(const Duration(milliseconds: 16));
      if (binding.hasScheduledFrame) still.reset();
    }
    await tester.pump();
  }

  /// Polls until [f] matches something; fails with the finder when it never
  /// does, since a missing widget is a lost tap or a locale-specific label.
  Future<void> waitFor(
    Finder f, {
    Duration timeout = const Duration(seconds: 25),
  }) async {
    final Stopwatch w = Stopwatch()..start();
    while (f.evaluate().isEmpty) {
      if (w.elapsed > timeout) fail('timed out waiting for $f');
      await settle(const Duration(milliseconds: 100));
    }
  }

  /// Polls until [f] matches nothing (a sheet closed, a spinner gone).
  Future<void> waitGone(
    Finder f, {
    Duration timeout = const Duration(seconds: 25),
  }) async {
    final Stopwatch w = Stopwatch()..start();
    while (f.evaluate().isNotEmpty) {
      if (w.elapsed > timeout) fail('timed out waiting for $f to go away');
      await settle(const Duration(milliseconds: 100));
    }
  }

  /// What is still loading on screen, or null when the screen is ready.
  String? _busyReason() {
    final List<String> why = <String>[];
    for (final Finder f in <Finder>[
      // Only indeterminate indicators mean loading: one with a value is part
      // of the screen (a goal bar, a reward meter) and never goes away.
      find.byWidgetPredicate(
        (Widget w) => w is ProgressIndicator && w.value == null,
        description: 'indeterminate progress indicator',
      ),
      ...busy,
    ]) {
      if (f.evaluate().isNotEmpty) why.add('$f');
    }
    final Rect screen =
        Offset.zero & (tester.view.physicalSize / tester.view.devicePixelRatio);
    int pending = 0;
    for (final Element e in find.byType(RawImage).evaluate()) {
      final RenderObject? ro = e.renderObject;
      if (ro is! RenderBox || !ro.attached || !ro.hasSize || ro.size.isEmpty) {
        continue;
      }
      if (!(ro.localToGlobal(Offset.zero) & ro.size).overlaps(screen)) continue;
      if ((e.widget as RawImage).image == null) pending++;
    }
    if (pending > 0) why.add('$pending image(s) not decoded yet');
    return why.isEmpty ? null : why.join(', ');
  }

  /// Waits until no spinner shows and every on-screen image has decoded, then
  /// a short settle for fade-ins, so a shot never catches a half-loaded UI.
  Future<void> waitForIdle({
    Duration timeout = const Duration(seconds: 20),
  }) async {
    final Stopwatch w = Stopwatch()..start();
    await rest(const Duration(milliseconds: 400));
    while (true) {
      final String? why = _busyReason();
      if (why == null) break;
      if (w.elapsed > timeout) {
        fail('still busy after ${timeout.inSeconds}s: $why');
      }
      await settle(const Duration(milliseconds: 150));
    }
    await rest(const Duration(milliseconds: 900));
  }

  /// [f] scoped to the topmost bottom sheet. A label can exist both in a sheet
  /// and on the screen behind it (seen in ja), so scope taps to the overlay.
  Finder inSheet(Finder f) =>
      find.descendant(of: find.byType(BottomSheet).last, matching: f);

  /// [f] scoped to the topmost dialog.
  Finder inDialog(Finder f) =>
      find.descendant(of: find.byType(Dialog).last, matching: f);

  /// [f] scoped to whatever overlay is on top: a sheet, else a dialog, else
  /// the whole screen.
  Finder inTop(Finder f) {
    if (find.byType(BottomSheet).evaluate().isNotEmpty) return inSheet(f);
    if (find.byType(Dialog).evaluate().isNotEmpty) return inDialog(f);
    return f;
  }

  void _send(PointerEvent e) {
    // The default source is `device`: the app sees real touches.
    binding.handlePointerEventForSource(e);
  }

  /// A touch tap at [at] (global logical pixels), then [after] to settle
  /// (default [tapSettle]).
  Future<void> tapAt(Offset at, {Duration? after}) async {
    final TestPointer p = TestPointer(_pointer++);
    _send(p.down(at));
    await tester.pump();
    await Future<void>.delayed(const Duration(milliseconds: 70));
    _send(p.up());
    await rest(after ?? tapSettle);
  }

  /// Rects of the floating bars that can swallow a tap (excluding bars that
  /// contain [target], which is the thing being tapped).
  List<Rect> _obstructionRects(Element target) {
    final List<Rect> rects = <Rect>[];
    for (final Finder f in <Finder>[
      find.byType(NavigationBar),
      find.byType(BottomNavigationBar),
      find.byType(BottomAppBar),
      ...obstructions,
    ]) {
      for (final Element e in f.evaluate()) {
        final RenderObject? ro = e.renderObject;
        if (ro is! RenderBox || !ro.attached || !ro.hasSize) continue;
        bool containsTarget = false;
        target.visitAncestorElements((Element a) {
          if (identical(a, e)) containsTarget = true;
          return !containsTarget;
        });
        if (containsTarget) continue;
        rects.add(ro.localToGlobal(Offset.zero) & ro.size);
      }
    }
    return rects;
  }

  /// Scrolls [f] into view when it sits in a scrollable and is off screen or
  /// under a floating bar; fails clearly when it cannot be uncovered.
  Future<void> _reveal(Finder f) async {
    final Rect screen =
        Offset.zero & (tester.view.physicalSize / tester.view.devicePixelRatio);
    for (int i = 0; i < 4; i++) {
      final Element e = f.evaluate().first;
      final RenderBox box = e.renderObject! as RenderBox;
      final Rect r = box.localToGlobal(Offset.zero) & box.size;
      final Offset c = r.center;
      Rect? blocker;
      for (final Rect o in _obstructionRects(e)) {
        if (o.contains(c)) blocker = o;
      }
      if (screen.contains(c) && blocker == null) return;
      final ScrollableState? scrollable = Scrollable.maybeOf(e);
      if (scrollable == null) {
        if (blocker != null) {
          fail('tap target $f is under a floating bar ($blocker): not '
              'scrollable, it would be lost');
        }
        return;
      }
      if (blocker == null) {
        await Scrollable.ensureVisible(
          e,
          alignment: 0.5,
          duration: const Duration(milliseconds: 1),
        );
      } else {
        // move the content away from the bar, towards the screen's middle
        final bool barAtBottom = blocker.center.dy > screen.center.dy;
        final double delta = barAtBottom
            ? c.dy - blocker.top + r.height / 2 + 8
            : c.dy - blocker.bottom - r.height / 2 - 8;
        final ScrollPosition p = scrollable.position;
        final Axis axis = axisDirectionToAxis(p.axisDirection);
        if (axis != Axis.vertical) {
          fail('tap target $f is under a floating bar ($blocker)');
        }
        final double sign = p.axisDirection == AxisDirection.down ? 1 : -1;
        p.jumpTo(
          (p.pixels + sign * delta)
              .clamp(p.minScrollExtent, p.maxScrollExtent),
        );
      }
      await rest(const Duration(milliseconds: 500));
    }
    final Element e = f.evaluate().first;
    final RenderBox box = e.renderObject! as RenderBox;
    final Offset c = (box.localToGlobal(Offset.zero) & box.size).center;
    for (final Rect o in _obstructionRects(e)) {
      if (o.contains(c)) fail('tap target $f stays under a floating bar ($o)');
    }
  }

  /// Taps the first match of [f]. With [scroll] it first scrolls the target
  /// into view and out from under any floating bar: a tap under a nav bar is
  /// silently lost, which shows up much later as a missing screen.
  Future<void> tap(Finder f, {bool scroll = true}) async {
    await waitFor(f);
    final Finder first = f.first;
    if (scroll) await _reveal(first);
    await tapAt(tester.getCenter(first));
  }

  /// Presses at [at] and keeps holding; call the returned function to release.
  Future<Future<void> Function()> hold(Offset at) async {
    final TestPointer p = TestPointer(_pointer++);
    _send(p.down(at));
    await tester.pump();
    return () async {
      _send(p.up());
      await rest(const Duration(milliseconds: 400));
    };
  }

  /// A finger drag from [from] to [to] with easing, so gesture recognisers
  /// and velocity-based widgets see a human-like move, not a teleport.
  Future<void> drag(Offset from, Offset to) async {
    final double distance = (to - from).distance;
    final int steps = math.max(8, (distance / 14).round()).clamp(8, 30);
    final TestPointer g = TestPointer(_pointer++);
    _send(g.down(from));
    await settle(const Duration(milliseconds: 120));
    for (int i = 1; i <= steps; i++) {
      final double t = i / steps;
      final double e = t < 0.5 ? 2 * t * t : 1 - math.pow(-2 * t + 2, 2) / 2;
      _send(g.move(Offset.lerp(from, to, e)!));
      await tester.pump();
      await Future<void>.delayed(const Duration(milliseconds: 12));
    }
    await settle(const Duration(milliseconds: 150));
    _send(g.up());
    await rest(const Duration(milliseconds: 350));
  }

  /// Scrolls [target] into the vertical viewport; [alignment] 0 = top edge.
  Future<void> scrollTo(Finder target, {double alignment = 0.1}) async {
    await waitFor(target);
    await Scrollable.ensureVisible(
      target.evaluate().first,
      alignment: alignment,
      duration: const Duration(milliseconds: 1),
    );
    await rest(const Duration(milliseconds: 700));
  }

  /// Jumps a vertical scroll view back to its top. [scrollableAncestor]
  /// narrows which one (its first Scrollable); default: the first vertical.
  Future<void> scrollToTop([Finder? scrollableAncestor]) async {
    final Finder target = scrollableAncestor == null
        ? find.byWidgetPredicate(
            (Widget w) =>
                w is Scrollable &&
                axisDirectionToAxis(w.axisDirection) == Axis.vertical,
          )
        : find.descendant(
            of: scrollableAncestor,
            matching: find.byType(Scrollable),
          );
    tester.state<ScrollableState>(target.first).position.jumpTo(0);
    await rest(const Duration(milliseconds: 700));
  }

  /// The on-screen rect of the first match of [f].
  Rect rect(Finder f) => tester.getRect(f.first);

  /// A store shot never shows a dialog, a sheet or an error state: fail here
  /// rather than ship a screenshot of a failure.
  void assertClean(String name) {
    expect(find.byType(Dialog), findsNothing, reason: 'dialog open in $name');
    expect(find.byType(BottomSheet), findsNothing, reason: 'sheet in $name');
    expect(find.byIcon(Icons.broken_image), findsNothing, reason: name);
    expect(find.byIcon(Icons.error_outline), findsNothing, reason: name);
    for (final Finder f in forbidden) {
      expect(f, findsNothing, reason: 'forbidden widget in $name');
    }
  }

  /// Writes the render view as `<name>.png` at the view's native pixel size.
  /// [idle] waits for [waitForIdle] first; [clean] runs [assertClean] (turn it
  /// off for a shot that deliberately shows a sheet).
  Future<void> shot(
    String name, {
    bool clean = true,
    bool idle = true,
  }) async {
    if (idle) await waitForIdle();
    if (clean) assertClean(name);
    final RenderView view = binding.renderViews.first;
    final Layer? layer = view.debugLayer;
    if (layer is! OffsetLayer) fail('no layer to capture');
    final double dpr = tester.view.devicePixelRatio;
    // Native resolution (pixelRatio defaults to 1.0 on the render view layer).
    final ui.Image image = await layer.toImage(Offset.zero & (view.size * dpr));
    final ByteData? data = await image.toByteData(
      format: ui.ImageByteFormat.png,
    );
    final int w = image.width;
    final int h = image.height;
    image.dispose();
    final File file = File('${outDir!.path}/$name.png')
      ..writeAsBytesSync(data!.buffer.asUint8List());
    await deliver(file);
    // ignore: avoid_print
    print('STORE shot $name ${w}x$h');
  }

  /// Puts a file written in [outDir] in the Mac's capture folder; nothing to do
  /// when the harness wrote it there. [shot] calls it.
  Future<void> deliver(File file) async {
    if (_bridge.isEmpty) return;
    final List<String> parts = file.uri.pathSegments;
    await _http('PUT', '/out/${parts.skip(parts.length - 3).join('/')}',
        await file.readAsBytes());
  }

  /// Runs one storyboard step, retrying (up to [max] tries) after a failure
  /// such as a tap lost to an animation or a slow locale. [recover] returns
  /// the app to a known state between tries. Prints `STORE retry` between
  /// tries (n = the upcoming try) and `STORE fail` before rethrowing.
  Future<void> attempt(
    String name,
    Future<void> Function() body, {
    Future<void> Function()? recover,
    int max = 3,
  }) async {
    for (int n = 1; n <= max; n++) {
      try {
        await body();
        return;
      } catch (e) {
        if (n == max) {
          // ignore: avoid_print
          print('STORE fail $name: ${_firstLine(e)}');
          rethrow;
        }
        // ignore: avoid_print
        print('STORE retry $name ${n + 1}/$max: ${_firstLine(e)}');
        if (recover != null) await recover();
      }
    }
  }

  /// Runs [body] once per locale in [config]: announces it, points [outDir]
  /// at the locale's folder, switches the app with [setLocale], and reports
  /// the time taken.
  ///
  /// A failing locale prints `STORE fail` and the next one still runs, after
  /// [recover] (default: close every route above the first). The test fails at
  /// the end, naming them.
  Future<void> runLocales(
    StoreConfig config, {
    required Future<void> Function(String code) setLocale,
    required Future<void> Function(String code) body,
    Future<void> Function()? recover,
  }) async {
    final List<String> failed = <String>[];
    for (final String code in config.locales) {
      final Stopwatch clock = Stopwatch()..start();
      // ignore: avoid_print
      print('STORE locale $code');
      outDir = config.dirFor(code);
      try {
        await setLocale(code);
        await body(code);
      } catch (e) {
        failed.add('$code (${_firstLine(e)})');
        // ignore: avoid_print
        print('STORE fail $code: ${_firstLine(e)}');
        try {
          await (recover ?? _closeRoutes)();
        } catch (e) {
          // ignore: avoid_print
          print('STORE step recovery failed: ${_firstLine(e)}');
        }
        continue;
      }
      // ignore: avoid_print
      print('STORE locale-done $code ${clock.elapsed.inSeconds}s');
    }
    if (failed.isNotEmpty) fail('locales failed: ${failed.join('; ')}');
  }

  Future<void> _closeRoutes() async {
    final Finder navigators = find.byType(Navigator);
    if (navigators.evaluate().isEmpty) return;
    tester
        .state<NavigatorState>(navigators.first)
        .popUntil((Route<dynamic> route) => route.isFirst);
    await settle(const Duration(milliseconds: 500));
  }
}
