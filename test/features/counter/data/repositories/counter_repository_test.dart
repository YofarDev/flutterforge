import 'package:flutter_test/flutter_test.dart';
import 'package:fpdart/fpdart.dart';
import 'package:my_flutter_app/core/models/failure.dart';
import 'package:my_flutter_app/features/counter/data/datasources/counter_local_datasource.dart';
import 'package:my_flutter_app/features/counter/data/models/counter_settings_dto.dart';
import 'package:my_flutter_app/features/counter/data/repositories/counter_repository_impl.dart';
import 'package:my_flutter_app/features/counter/domain/models/counter_settings.dart';

/// Persistence seam whose write fails. The read-failure path is covered by
/// `home_flow_test.dart` and `counter_cubit_test.dart` (default-settings
/// fallback); error classification by `exception_mapper_test.dart`.
class _FailingSaveDataSource implements ICounterLocalDataSource {
  @override
  Future<CounterSettingsDto> getSettings() async => const CounterSettingsDto();

  @override
  Future<void> saveSettings(CounterSettingsDto settings) async {
    throw Exception('write broke');
  }
}

void main() {
  test('reads default settings when nothing was saved', () async {
    final CounterRepository repository = CounterRepository(
      CounterLocalDataSource(),
    );

    final Either<Failure, CounterSettings> result = await repository
        .getSettings();

    expect(result, const Right<Failure, CounterSettings>(CounterSettings()));
  });

  test('saved settings, milestones included, are read back equal', () async {
    final CounterRepository repository = CounterRepository(
      CounterLocalDataSource(),
    );
    const CounterSettings settings = CounterSettings(
      stepSize: 4,
      minValue: -5,
      maxValue: 50,
      showMilestones: true,
      milestoneInterval: 7,
    );

    final Either<Failure, void> saved = await repository.saveSettings(settings);
    final Either<Failure, CounterSettings> read = await repository
        .getSettings();

    expect(saved.isRight(), true);
    expect(read, const Right<Failure, CounterSettings>(settings));
  });

  test('a failing write becomes a Failure instead of throwing', () async {
    final CounterRepository repository = CounterRepository(
      _FailingSaveDataSource(),
    );

    final Either<Failure, void> result = await repository.saveSettings(
      const CounterSettings(stepSize: 2),
    );

    expect(result.isLeft(), true);
  });
}
