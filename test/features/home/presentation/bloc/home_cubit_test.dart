import 'package:bloc_test/bloc_test.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:fpdart/fpdart.dart';
import 'package:mocktail/mocktail.dart';
import 'package:my_flutter_app/core/models/failure.dart';
import 'package:my_flutter_app/features/home/domain/models/home_data.dart';
import 'package:my_flutter_app/features/home/domain/repositories/home_repository.dart';
import 'package:my_flutter_app/features/home/presentation/bloc/home_cubit.dart';
import 'package:my_flutter_app/features/home/presentation/bloc/home_state.dart';

class MockHomeRepository extends Mock implements IHomeRepository {}

/// Tests for the HomeCubit.
///
/// The plain loading → loaded / failure path is observed by
/// `home_flow_test.dart`; these pin what only the cubit owns: the failure
/// state keeps its diagnostics, and a reload from a loaded state goes back
/// through loading. Latest-request-wins ordering and close safety come from the
/// shared `LatestRequestWins` mixin and are tested once in
/// `test/core/bloc/latest_request_wins_test.dart`.
void main() {
  setUpAll(() {
    registerFallbackValue(
      HomeData(welcomeMessage: '', lastUpdated: DateTime(2024)),
    );
  });

  group('HomeCubit', () {
    late HomeCubit homeCubit;
    late MockHomeRepository mockHomeRepository;

    setUp(() {
      mockHomeRepository = MockHomeRepository();
      homeCubit = HomeCubit(mockHomeRepository);
    });

    tearDown(() {
      homeCubit.close();
    });

    group('initialize', () {
      blocTest<HomeCubit, HomeState>(
        'retains the failure category and its diagnostics in the state',
        setUp: () {
          when(() => mockHomeRepository.getHomeData()).thenAnswer(
            (_) async => const Left<Failure, HomeData>(
              // Diagnostics travel in state for logs/telemetry only; the UI
              // renders the localized category instead.
              Failure.serverError(message: 'diagnostic-internal-details'),
            ),
          );
        },
        build: () => homeCubit,
        act: (HomeCubit cubit) => cubit.initialize(),
        expect: () => <HomeState>[
          const HomeState.loading(),
          const HomeState.failure(
            failure: Failure.serverError(
              message: 'diagnostic-internal-details',
            ),
          ),
        ],
      );
    });

    group('refresh', () {
      blocTest<HomeCubit, HomeState>(
        'reloads data from the loading state',
        setUp: () {
          when(() => mockHomeRepository.getHomeData()).thenAnswer(
            (_) async => Right<Failure, HomeData>(
              HomeData(
                welcomeMessage: 'Refreshed!',
                lastUpdated: DateTime(2024),
              ),
            ),
          );
        },
        build: () => homeCubit,
        seed: () => const HomeState.loaded(welcomeMessage: 'Stale'),
        act: (HomeCubit cubit) => cubit.refresh(),
        expect: () => <HomeState>[
          const HomeState.loading(),
          const HomeState.loaded(welcomeMessage: 'Refreshed!'),
        ],
      );
    });
  });
}
