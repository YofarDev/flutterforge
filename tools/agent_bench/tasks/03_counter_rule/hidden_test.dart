import 'package:flutter_test/flutter_test.dart';
import 'package:fpdart/fpdart.dart';
import 'package:PACKAGE/core/models/failure.dart';
import 'package:PACKAGE/features/counter/domain/models/counter_settings.dart';
import 'package:PACKAGE/features/counter/domain/repositories/counter_repository.dart';
import 'package:PACKAGE/features/counter/domain/services/counter_service.dart';
import 'package:PACKAGE/features/counter/presentation/bloc/counter_cubit.dart';

class _Settings implements ICounterRepository {
  _Settings(this.settings);
  final CounterSettings settings;
  @override
  Future<Either<Failure, CounterSettings>> getSettings() async =>
      Right<Failure, CounterSettings>(settings);
  @override
  Future<Either<Failure, void>> saveSettings(CounterSettings settings) async =>
      const Right<Failure, void>(null);
}

Future<List<int>> _increments(CounterSettings settings, int times) async {
  final CounterCubit cubit = CounterCubit(CounterService(_Settings(settings)));
  final List<int> counts = <int>[];
  for (int i = 0; i < times; i++) {
    await cubit.increment();
    counts.add(cubit.state.count);
  }
  await cubit.close();
  return counts;
}

void main() {
  test('increments double from the milestone interval on', () async {
    expect(
      await _increments(
        const CounterSettings(showMilestones: true, milestoneInterval: 3),
        5,
      ),
      <int>[1, 2, 3, 5, 7],
    );
  });

  test('nothing changes when milestones are disabled', () async {
    expect(
      await _increments(const CounterSettings(milestoneInterval: 3), 5),
      <int>[1, 2, 3, 4, 5],
    );
  });
}
