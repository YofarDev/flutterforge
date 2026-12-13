import 'dart:async';

import 'package:flutter_test/flutter_test.dart';
import 'package:fpdart/fpdart.dart';
import 'package:PACKAGE/core/models/failure.dart';
import 'package:PACKAGE/features/home/domain/models/home_data.dart';
import 'package:PACKAGE/features/home/domain/repositories/home_repository.dart';
import 'package:PACKAGE/features/home/presentation/bloc/home_cubit.dart';
import 'package:PACKAGE/features/home/presentation/bloc/home_state.dart';

class _Held implements IHomeRepository {
  final List<Completer<Either<Failure, HomeData>>> calls =
      <Completer<Either<Failure, HomeData>>>[];
  @override
  Future<Either<Failure, HomeData>> getHomeData() {
    final Completer<Either<Failure, HomeData>> call =
        Completer<Either<Failure, HomeData>>();
    calls.add(call);
    return call.future;
  }
}

Right<Failure, HomeData> _data(String message) => Right<Failure, HomeData>(
  HomeData(welcomeMessage: message, lastUpdated: DateTime(2026)),
);

void main() {
  test('an older response never overwrites a newer one', () async {
    final _Held repository = _Held();
    final HomeCubit cubit = HomeCubit(repository);
    final Future<void> first = cubit.refresh();
    final Future<void> second = cubit.refresh();
    repository.calls[1].complete(_data('newest'));
    await second;
    repository.calls[0].complete(_data('older'));
    await first;
    expect(cubit.state, const HomeState.loaded(welcomeMessage: 'newest'));
    await cubit.close();
  });
}
