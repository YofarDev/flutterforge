import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:fpdart/fpdart.dart';

import '../../../../core/models/failure.dart';
import '../../../../core/utils/logger.dart';
import '../../domain/models/home_data.dart';
import '../../domain/repositories/home_repository.dart';
import 'home_state.dart';

class HomeCubit extends Cubit<HomeState> {
  final IHomeRepository _homeRepository;

  HomeCubit(this._homeRepository) : super(const HomeState.initial());

  Future<void> initialize() => _load();

  Future<void> refresh() => _load();

  Future<void> _load() async {
    emit(const HomeState.loading());
    final Either<Failure, HomeData> result = await _homeRepository
        .getHomeData();
    if (isClosed) {
      return;
    }
    result.fold(
      (Failure failure) {
        AppLogger.warning(
          'Failed to load home data (${failure.runtimeType})',
          tag: 'HomeCubit',
        );
        emit(HomeState.failure(failure: failure));
      },
      (HomeData homeData) =>
          emit(HomeState.loaded(welcomeMessage: homeData.welcomeMessage)),
    );
  }
}
