import 'dart:async';

import 'package:flutter/gestures.dart';
import 'package:flutter/widgets.dart';

// Copy to lib/core/... (flutter-lowend-perf skill, iOS energy fix).
//
/// An idle screen's ambient motion rests, on every device.
///
/// A zone around a screen that players leave open untouched (a hub, a
/// results screen). After [after] with no pointer down inside it, [of] turns
/// true for its subtree and the ambient effects rest on their current frame
/// like lite motion: Rive wrappers rest after their settle (RiveRest), a
/// shader backdrop stops stepping, particles freeze, glints stop. Each
/// effect reads [of] in didChangeDependencies next to its lite/tier flag.
/// Nothing disappears; the screen stops redrawing (case study: an idle hub
/// cost ~46 % of a core on an iPhone SE 3, ~4 % once rested).
///
/// Wakes on a pointer down anywhere in the zone, on the app resuming, and on
/// its route becoming current again. Outside a zone, or while not [active],
/// [of] is always false: screens with gameplay never freeze.
///
/// Inert while [enabled] is false: set it false in widget tests that must
/// not leave a pending timer, true in the tests of the zone itself.
class IdleRestZone extends StatefulWidget {
  const IdleRestZone({
    super.key,
    this.active = true,
    this.after = defaultAfter,
    required this.child,
  });

  /// Global switch (tests).
  static bool enabled = true;

  /// Untouched time before the zone rests (owner's call; 20 s in the case
  /// study).
  static const Duration defaultAfter = Duration(seconds: 20);

  /// Whether the zone counts at all (a gameplay route is a zone only while
  /// it shows its results).
  final bool active;

  final Duration after;
  final Widget child;

  /// Whether ambient motion at [context] should rest now. Subscribes.
  static bool of(BuildContext context) =>
      context.dependOnInheritedWidgetOfExactType<_IdleRestInherited>()?.idle ??
      false;

  @override
  State<IdleRestZone> createState() => _IdleRestZoneState();
}

class _IdleRestZoneState extends State<IdleRestZone>
    with WidgetsBindingObserver {
  Timer? _timer;
  bool _idle = false;
  bool? _current;

  @override
  void initState() {
    super.initState();
    WidgetsBinding.instance.addObserver(this);
    _wake();
  }

  @override
  void didChangeDependencies() {
    super.didChangeDependencies();
    final bool current =
        TickerMode.valuesOf(context).enabled &&
        (ModalRoute.of(context)?.isCurrent ?? true);
    if (current && _current == false) _wake();
    _current = current;
  }

  @override
  void didUpdateWidget(IdleRestZone oldWidget) {
    super.didUpdateWidget(oldWidget);
    if (oldWidget.active != widget.active || oldWidget.after != widget.after) {
      _wake();
    }
  }

  @override
  void didChangeAppLifecycleState(AppLifecycleState state) {
    if (state == AppLifecycleState.resumed) _wake();
  }

  /// Back to awake and re-arms the countdown.
  void _wake() {
    _timer?.cancel();
    _timer = null;
    if (_idle) setState(() => _idle = false);
    if (!widget.active || !IdleRestZone.enabled) return;
    _timer = Timer(widget.after, () {
      _timer = null;
      if (mounted) setState(() => _idle = true);
    });
  }

  @override
  void dispose() {
    _timer?.cancel();
    WidgetsBinding.instance.removeObserver(this);
    super.dispose();
  }

  @override
  Widget build(BuildContext context) => Listener(
    behavior: HitTestBehavior.translucent,
    onPointerDown: (PointerDownEvent _) => _wake(),
    onPointerSignal: (PointerSignalEvent _) => _wake(),
    child: _IdleRestInherited(idle: _idle, child: widget.child),
  );
}

class _IdleRestInherited extends InheritedWidget {
  const _IdleRestInherited({required this.idle, required super.child});

  final bool idle;

  @override
  bool updateShouldNotify(_IdleRestInherited oldWidget) =>
      oldWidget.idle != idle;
}
