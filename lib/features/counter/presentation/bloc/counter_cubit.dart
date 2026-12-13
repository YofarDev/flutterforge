import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:fpdart/fpdart.dart';

import '../../../../core/models/failure.dart';
import '../../../../core/utils/logger.dart';
import '../../domain/models/counter_settings.dart';
import '../../domain/services/counter_service.dart';
import 'counter_state.dart';

/// Increments and decrements are writes, not superseding reads: every one
/// applies, in the order the user made them. Clamping makes them
/// non-commutative (at the lower bound, + then - is not - then +), so they
/// run one after another in a queue instead of as their settings reads
/// return. `reset()` drops the operations still queued, and new operations
/// never wait behind them.
class CounterCubit extends Cubit<CounterState> {
  final CounterService _counterService;

  /// Advanced by [reset]; an operation queued under an older generation is
  /// dropped.
  int _generation = 0;

  /// The last queued operation (null: none); the next one starts when it
  /// ends. No future is created up front: one made in the constructor would
  /// schedule its callbacks in the zone that built the cubit (a test's
  /// setUp, say) rather than the gesture's.
  Future<void>? _tail;

  CounterCubit(this._counterService) : super(const CounterState()) {
    AppLogger.debug('CounterCubit initialized', tag: 'CounterCubit');
  }

  Future<void> increment() => _step(_applyIncrement);

  Future<void> decrement() => _step(_applyDecrement);

  Future<void> _step(int Function(CounterSettings settings) apply) {
    final Future<void> run = _afterPrevious(_tail, apply, _generation);
    _tail = run;
    return run;
  }

  Future<void> _afterPrevious(
    Future<void>? previous,
    int Function(CounterSettings settings) apply,
    int generation,
  ) async {
    if (previous != null) {
      await previous; // never throws: _run catches everything
    }
    await _run(apply, generation);
  }

  Future<void> _run(
    int Function(CounterSettings settings) apply,
    int generation,
  ) async {
    // Stale before the read: a reset or close since the gesture.
    if (isClosed || generation != _generation) {
      return;
    }
    try {
      final Either<Failure, CounterSettings> result = await _counterService
          .getSettings();

      // Stale after the read.
      if (isClosed || generation != _generation) {
        return;
      }

      result.fold(
        (Failure failure) {
          // Apply the user's action with default settings rather than drop it.
          AppLogger.warning(
            'Falling back to default settings (${failure.runtimeType})',
            tag: 'CounterCubit',
          );
          _updateCount(apply(const CounterSettings()), const CounterSettings());
        },
        (CounterSettings settings) {
          _updateCount(apply(settings), settings);
        },
      );
    } catch (error, stackTrace) {
      // One failed operation must not block the ones queued after it.
      AppLogger.error(
        'Counter operation failed',
        tag: 'CounterCubit',
        error: error,
        stackTrace: stackTrace,
      );
    }
  }

  int _applyIncrement(CounterSettings settings) {
    return _counterService.applyStepSize(state.count, settings);
  }

  int _applyDecrement(CounterSettings settings) {
    return _counterService.applyStepSizeDown(state.count, settings);
  }

  void _updateCount(int newValue, CounterSettings settings) {
    final int clampedValue = _counterService.clampValue(newValue, settings);
    AppLogger.debug(
      'Updating count to $clampedValue (from $newValue)',
      tag: 'CounterCubit',
    );
    emit(state.copyWith(count: clampedValue));
  }

  void reset() {
    AppLogger.info('Resetting counter', tag: 'CounterCubit');
    _generation++;
    // A new queue: an older operation still waiting on its read (dropped
    // anyway) must not hold up the ones that follow the reset.
    _tail = null;
    emit(const CounterState());
  }
}
