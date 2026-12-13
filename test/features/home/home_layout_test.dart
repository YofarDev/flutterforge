// ftest:isolate
import 'package:flutter_bloc/flutter_bloc.dart';
import 'package:my_flutter_app/features/home/presentation/bloc/home_cubit.dart';
import 'package:my_flutter_app/features/home/presentation/bloc/home_state.dart';
import 'package:my_flutter_app/features/home/presentation/screens/home_screen.dart';

import '../../support/layout_matrix.dart';

/// Minimal cubit that holds a fixed state: the screen is only laid out.
class _FixedHomeCubit extends Cubit<HomeState> implements HomeCubit {
  _FixedHomeCubit(super.initialState);

  @override
  dynamic noSuchMethod(Invocation invocation) => null;
}

/// Layout of the Home screen across the layout matrix (sizes, languages,
/// text scales, RTL). Run with `./scripts/flayout.sh`.
void main() {
  testLayout(
    'HomeScreen (loaded)',
    () => BlocProvider<HomeCubit>.value(
      value: _FixedHomeCubit(
        const HomeState.loaded(welcomeMessage: 'Welcome to the app'),
      ),
      child: const HomeScreen(),
    ),
  );
}
