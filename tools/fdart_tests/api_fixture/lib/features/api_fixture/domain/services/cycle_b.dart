export 'cycle_a.dart';

mixin class Marker {}

final class CycleB<T> {
  const CycleB(this.value);

  final T value;

  Future<void> run() async {
    await Future<void>.delayed(Duration.zero);
  }
}
