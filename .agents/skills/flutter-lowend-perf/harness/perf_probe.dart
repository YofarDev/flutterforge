// Copy to <app>/integration_test/support/perf_probe.dart.
// Needs dev dependencies: integration_test (sdk), flutter_test (sdk),
// vm_service (`flutter pub add dev:vm_service`).
//
// Frame-timing probe for a scripted take of the real app in profile mode.
// Reports to `build/integration_response_data.json` (via
// `integrationDriver`) under the key `perf`:
//
//   perf.all      whole-take frame stats
//   perf.phases   the same per phase (a phase runs from one mark() to the
//                 next)
//   perf.traces   (trace mode) widget-build / engine-event totals for a few
//                 seconds after selected marks
//   perf.extra    anything the take adds with probe.extra[...] = ...
//
// Times are in ms. "jank" = a frame whose UI (build) or raster time went
// over 16.7 ms; "severe" = total span over 33 ms.
import 'dart:async';
import 'dart:developer' as developer;
import 'dart:isolate';

import 'package:flutter/rendering.dart';
import 'package:flutter/scheduler.dart';
import 'package:flutter/widgets.dart';
import 'package:integration_test/integration_test.dart';
import 'package:vm_service/vm_service.dart' as vm;
import 'package:vm_service/vm_service_io.dart';

/// `PERF_TRACE=true`: also trace widget builds (debugProfileBuildsEnabled)
/// for [PerfProbe.traceWindow] after each mark listed in `PERF_TRACE_ON`
/// (comma separated; first occurrence only).
const bool perfTrace = bool.fromEnvironment('PERF_TRACE');
const String _traceOnArg = String.fromEnvironment('PERF_TRACE_ON');

class PerfProbe {
  PerfProbe(
    this.binding, {
    this.traceWindow = const Duration(seconds: 3),
    List<String>? traceOn,
  }) : traceOn =
           traceOn ??
           _traceOnArg.split(',').where((String s) => s.isNotEmpty).toList();

  final IntegrationTestWidgetsFlutterBinding binding;
  final Duration traceWindow;
  final List<String> traceOn;

  /// Run clock: ms 0 = [start].
  final Stopwatch clock = Stopwatch();
  final List<Map<String, Object?>> events = <Map<String, Object?>>[];
  final List<Map<String, int>> timings = <Map<String, int>>[];
  final Map<String, Object?> extra = <String, Object?>{};

  final Map<String, Object?> _traces = <String, Object?>{};
  Future<void> _tracing = Future<void>.value();
  bool _started = false;

  /// Own VM-service connection for CPU samples (trace mode).
  vm.VmService? _service;
  String? _isolateId;

  /// Call FIRST in the test body, before any HttpOverrides / network
  /// lockdown: the binding caches its VM-service websocket, and a lockdown
  /// that refuses localhost makes every later trace fail.
  Future<void> connect() async {
    if (perfTrace) {
      await binding.enableTimeline(streams: const <String>['Dart', 'Embedder']);
      // The Dart CPU profiler runs in profile mode: its samples name the
      // functions that tick per frame (an AnimationController listener, a
      // raw Ticker, a Rive advance) where the timeline only says "BeginFrame".
      try {
        final developer.ServiceProtocolInfo info =
            await developer.Service.getInfo();
        final Uri? ws = info.serverWebSocketUri;
        _isolateId = developer.Service.getIsolateId(Isolate.current);
        if (ws != null && _isolateId != null) {
          _service = await vmServiceConnectUri(ws.toString());
          await _service!.clearCpuSamples(_isolateId!);
        }
      } on Object catch (e) {
        debugPrint('PERF cpu samples unavailable: $e');
      }
    }
  }

  /// Starts the clock and the frame-timing callback.
  void start() {
    if (_started) {
      return;
    }
    _started = true;
    if (perfTrace) {
      debugProfileBuildsEnabled = true;
      // One timeline event per painting RenderObject: names what repaints
      // when PAINT runs every frame with no widget build (a CustomPainter
      // driven by `repaint:`, a raw Ticker, a Rive view).
      debugProfilePaintsEnabled = true;
    }
    clock.start();
    SchedulerBinding.instance.addTimingsCallback(_onTimings);
  }

  void _onTimings(List<FrameTiming> list) {
    for (final FrameTiming t in list) {
      timings.add(<String, int>{
        'ms': clock.elapsedMilliseconds,
        'build': t.buildDuration.inMicroseconds,
        'raster': t.rasterDuration.inMicroseconds,
        'total': t.totalSpan.inMicroseconds,
      });
    }
  }

  /// Starts a phase. Phases name what the screen is doing ("menu",
  /// "question", "packOpen"...), so the report reads per screen.
  void mark(
    String phase, [
    Map<String, Object?> more = const <String, Object?>{},
  ]) {
    events.add(<String, Object?>{
      'ms': clock.elapsedMilliseconds,
      'type': phase,
      ...more,
    });
    // A device log line per phase: lets a power trace recorded outside the
    // driver (iOS xctrace with the os_log instrument, power_report.py) cut
    // its samples by phase. Flutter's print reaches os_log / logcat in
    // profile mode.
    debugPrint('PERF_MARK $phase');
    if (perfTrace && traceOn.contains(phase) && !_traces.containsKey(phase)) {
      _traces[phase] = null;
      _tracing = _tracing.then((_) async {
        final int? t0 = (await _service?.getVMTimelineMicros())?.timestamp;
        final vm.Timeline t = await binding.traceTimeline(
          () => Future<void>.delayed(traceWindow),
          streams: const <String>['Dart', 'Embedder'],
        );
        final Map<String, Object?> report = _traceReport(t);
        final int? t1 = (await _service?.getVMTimelineMicros())?.timestamp;
        if (t0 != null && t1 != null) {
          try {
            report['cpu'] = _cpuReport(
              await _service!.getCpuSamples(_isolateId!, t0, t1 - t0),
            );
          } on Object catch (e) {
            report['cpu'] = <String, Object?>{'error': '$e'};
          }
        }
        _traces[phase] = report;
      });
    }
  }

  /// UI-thread build time over [measure] real time, after [lead] to let a
  /// change take effect. [pump] keeps the engine producing frames (pass the
  /// tester's pump in a live-policy test).
  Future<Map<String, Object?>> buildWindow({
    required Future<void> Function() pump,
    Duration lead = const Duration(milliseconds: 500),
    Duration measure = const Duration(milliseconds: 2500),
  }) async {
    await pump();
    await Future<void>.delayed(lead);
    final int from = clock.elapsedMilliseconds;
    await Future<void>.delayed(measure);
    await pump();
    final List<Map<String, int>> w = timings
        .where((Map<String, int> t) => t['ms']! >= from)
        .toList();
    if (w.isEmpty) {
      return <String, Object?>{'frames': 0};
    }
    List<int> sorted(String k) =>
        w.map((Map<String, int> t) => t[k]!).toList()..sort();
    double mean(List<int> v) => double.parse(
      (v.reduce((int a, int c) => a + c) / v.length / 1000).toStringAsFixed(2),
    );
    final List<int> b = sorted('build');
    final List<int> r = sorted('raster');
    return <String, Object?>{
      'frames': w.length,
      'build_mean': mean(b),
      'build_p90': b[((b.length - 1) * 0.9).round()] / 1000,
      'raster_mean': mean(r),
      'raster_p90': r[((r.length - 1) * 0.9).round()] / 1000,
    };
  }

  /// Stops collecting and hands the report to the driver.
  Future<void> finish() async {
    SchedulerBinding.instance.removeTimingsCallback(_onTimings);
    debugPrint('PERF_MARK _finish');
    await _tracing;
    debugProfileBuildsEnabled = false;
    debugProfilePaintsEnabled = false;
    await _service?.dispose();
    binding.reportData = <String, dynamic>{
      'perf': <String, Object?>{
        ..._report(),
        if (perfTrace) 'traces': _traces,
        if (extra.isNotEmpty) 'extra': extra,
      },
    };
  }

  Map<String, Object?> _report() {
    final List<Map<String, Object?>> phases = <Map<String, Object?>>[];
    for (int i = 0; i < events.length; i++) {
      final int from = events[i]['ms']! as int;
      final int to = i + 1 < events.length
          ? events[i + 1]['ms']! as int
          : 1 << 30;
      final List<Map<String, int>> f = timings
          .where((Map<String, int> e) => e['ms']! >= from && e['ms']! < to)
          .toList();
      if (f.isEmpty) {
        continue;
      }
      phases.add(<String, Object?>{
        'phase': events[i]['type'],
        'from_ms': from,
        ...frameStats(f),
      });
    }
    return <String, Object?>{'all': frameStats(timings), 'phases': phases};
  }
}

/// Frame stats in ms; budget 16.7 ms (60 Hz).
Map<String, Object?> frameStats(List<Map<String, int>> f) {
  if (f.isEmpty) {
    return <String, Object?>{'frames': 0};
  }
  double pct(String k, double p) {
    final List<int> v = f.map((Map<String, int> e) => e[k]!).toList()..sort();
    return v[((v.length - 1) * p).round()] / 1000;
  }

  return <String, Object?>{
    'frames': f.length,
    'build_p50': pct('build', 0.5),
    'build_p90': pct('build', 0.9),
    'build_p99': pct('build', 0.99),
    'raster_p50': pct('raster', 0.5),
    'raster_p90': pct('raster', 0.9),
    'raster_p99': pct('raster', 0.99),
    'worst_ms': pct('total', 1),
    'jank_16ms': f
        .where(
          (Map<String, int> e) => e['build']! > 16667 || e['raster']! > 16667,
        )
        .length,
    'severe_33ms': f.where((Map<String, int> e) => e['total']! > 33333).length,
  };
}

/// Engine + widget events in one traced window: per name the category,
/// count and total ms, top 40 by count. With debugProfileBuildsEnabled every widget
/// build is an event named after its type: a widget whose count ≈ the
/// frame count rebuilds every frame.
Map<String, Object?> _traceReport(vm.Timeline t) {
  final Map<String, List<num>> by = <String, List<num>>{};
  final Map<String, String> cat = <String, String>{};
  final Map<int, List<Map<String, dynamic>>> open =
      <int, List<Map<String, dynamic>>>{};
  int frames = 0;
  void add(String name, num durUs, Object? category) {
    cat[name] ??= '${category ?? ''}';
    final List<num> v = by.putIfAbsent(name, () => <num>[0, 0]);
    v[0] += 1;
    v[1] += durUs / 1000;
  }

  for (final vm.TimelineEvent e in t.traceEvents ?? <vm.TimelineEvent>[]) {
    final Map<String, dynamic> j = e.json!;
    final String name = '${j['name']}';
    final String ph = '${j['ph']}';
    final int tid = (j['tid'] as num?)?.toInt() ?? 0;
    if (name == 'Animator::BeginFrame' && ph != 'E') {
      frames++;
    }
    if (ph == 'X') {
      add(name, (j['dur'] as num?) ?? 0, j['cat']);
    } else if (ph == 'B') {
      open.putIfAbsent(tid, () => <Map<String, dynamic>>[]).add(j);
    } else if (ph == 'E') {
      final List<Map<String, dynamic>>? st = open[tid];
      if (st != null && st.isNotEmpty) {
        final Map<String, dynamic> b = st.removeLast();
        add('${b['name']}', (j['ts'] as num) - (b['ts'] as num), b['cat']);
      }
    }
  }
  final List<MapEntry<String, List<num>>> top = by.entries.toList()
    ..sort(
      (MapEntry<String, List<num>> a, MapEntry<String, List<num>> b) =>
          b.value[0].compareTo(a.value[0]),
    );
  return <String, Object?>{
    'frames': frames,
    'events': t.traceEvents?.length ?? 0,
    'top': <Map<String, Object?>>[
      for (final MapEntry<String, List<num>> e in top.take(40))
        <String, Object?>{
          'name': e.key,
          'cat': cat[e.key],
          'n': e.value[0],
          'ms': double.parse(e.value[1].toStringAsFixed(2)),
        },
    ],
  };
}

/// Dart CPU samples of one trace window. `self`: the innermost frame of
/// each sample. `app`: the innermost frame outside the Dart SDK and the
/// Flutter framework (the app's or a package's code: what to fix), with its
/// share of the samples. A ticker callback that runs every idle frame shows
/// up here by name.
Map<String, Object?> _cpuReport(vm.CpuSamples s) {
  final List<vm.ProfileFunction> fns = s.functions ?? <vm.ProfileFunction>[];
  final List<vm.CpuSample> samples = s.samples ?? <vm.CpuSample>[];

  String qualified(Object? f, [int depth = 0]) {
    if (f is vm.FuncRef) {
      final Object? owner = f.owner;
      final String name = f.name ?? '?';
      if (depth < 3 && owner is vm.FuncRef) {
        return '${qualified(owner, depth + 1)}.$name';
      }
      if (owner is vm.ClassRef) return '${owner.name}.$name';
      return name;
    }
    if (f is vm.NativeFunction) return f.name ?? 'native';
    return '$f';
  }

  // The library URI of the owner chain (`package:app/...`); the
  // resolvedUrl is a file path in profile builds.
  String urlOf(vm.ProfileFunction pf) {
    Object? o = pf.function;
    for (int d = 0; d < 4 && o != null; d++) {
      if (o is vm.LibraryRef) return o.uri ?? '';
      if (o is vm.ClassRef) return o.library?.uri ?? '';
      o = o is vm.FuncRef ? o.owner : null;
    }
    return pf.resolvedUrl ?? '';
  }

  bool isApp(String url) =>
      url.startsWith('package:') &&
      !url.startsWith('package:flutter/') &&
      !url.startsWith('package:flutter_test/') &&
      !url.startsWith('package:integration_test/') &&
      !url.startsWith('package:vm_service/') &&
      !url.startsWith('package:stack_trace/') &&
      !url.startsWith('package:test_api/');

  final Map<String, int> self = <String, int>{};
  final Map<String, int> app = <String, int>{};
  // Who runs as a frame callback (a Ticker, a Rive render box): the two
  // frames called by SchedulerBinding._invokeFrameCallback.
  final Map<String, int> callbacks = <String, int>{};
  for (final vm.CpuSample sample in samples) {
    final List<int> stack = sample.stack ?? <int>[];
    if (stack.isEmpty) continue;
    for (int k = 1; k < stack.length; k++) {
      if (qualified(fns[stack[k]].function).endsWith('_invokeFrameCallback')) {
        final String chain = <String>[
          for (int j = k - 1; j >= 0 && j >= k - 3; j--)
            qualified(fns[stack[j]].function),
        ].join(' > ');
        callbacks[chain] = (callbacks[chain] ?? 0) + 1;
        break;
      }
    }
    final String top = qualified(fns[stack.first].function);
    self[top] = (self[top] ?? 0) + 1;
    for (final int i in stack) {
      final String url = urlOf(fns[i]);
      if (isApp(url)) {
        final String name =
            '${qualified(fns[i].function)}  (${url.split('/').take(2).join('/')})';
        app[name] = (app[name] ?? 0) + 1;
        break;
      }
    }
  }
  List<Map<String, Object?>> top(Map<String, int> m, int n) {
    final List<MapEntry<String, int>> e = m.entries.toList()
      ..sort(
        (MapEntry<String, int> a, MapEntry<String, int> b) =>
            b.value.compareTo(a.value),
      );
    return <Map<String, Object?>>[
      for (final MapEntry<String, int> x in e.take(n))
        <String, Object?>{'name': x.key, 'n': x.value},
    ];
  }

  return <String, Object?>{
    'samples': samples.length,
    'periodUs': s.samplePeriod,
    'self': top(self, 12),
    'app': top(app, 15),
    'callbacks': top(callbacks, 10),
  };
}
