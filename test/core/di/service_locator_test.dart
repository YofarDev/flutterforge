import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:flutter_test/flutter_test.dart';
import 'package:my_flutter_app/core/di/service_locator.dart';
import 'package:my_flutter_app/features/counter/data/datasources/counter_local_datasource.dart';
import 'package:my_flutter_app/features/counter/data/repositories/counter_repository_impl.dart';
import 'package:my_flutter_app/features/counter/domain/repositories/counter_repository.dart';
import 'package:my_flutter_app/features/counter/domain/services/counter_service.dart';
import 'package:my_flutter_app/features/counter/presentation/bloc/counter_cubit.dart';
import 'package:my_flutter_app/features/home/data/datasources/home_remote_datasource.dart';
import 'package:my_flutter_app/features/home/data/repositories/home_repository_impl.dart';
import 'package:my_flutter_app/features/home/domain/repositories/home_repository.dart';
import 'package:my_flutter_app/features/home/presentation/bloc/home_cubit.dart';

/// DI smoke test: every registration resolves through the real composition
/// (feature modules included). `fgen` adds a line per generated feature at
/// the marker; add one for every hand-written registration.
void main() {
  tearDown(() async {
    await getIt.reset();
  });

  test('registers and resolves every dependency', () async {
    await setupServiceLocator();

    expect(getIt<ICounterLocalDataSource>(), isA<CounterLocalDataSource>());
    expect(getIt<IHomeRemoteDataSource>(), isA<HomeRemoteDataSource>());
    expect(getIt<ICounterRepository>(), isA<CounterRepository>());
    expect(getIt<IHomeRepository>(), isA<HomeRepository>());
    expect(getIt<CounterService>(), isA<CounterService>());
    // fgen:resolve
  });

  // A lifetime contract, not plumbing: a shared cubit would come back already
  // closed after its route was popped. The architecture test rejects
  // singleton registrations; this catches a factory returning one instance.
  test('route cubits resolve as fresh instances', () async {
    await setupServiceLocator();

    expectFreshInstances<CounterCubit>();
    expectFreshInstances<HomeCubit>();
    // fgen:route-cubits
  });
}

/// Resolves [T] twice: each route must get its own instance.
void expectFreshInstances<T extends BlocBase<Object?>>() {
  final T first = getIt<T>();
  final T second = getIt<T>();
  addTearDown(first.close);
  addTearDown(second.close);
  expect(identical(first, second), isFalse, reason: '$T');
}
