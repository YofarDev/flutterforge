export 'cycle_b.dart';

class CycleA extends Object implements Comparable<CycleA> {
  CycleA(this.name, {this.size = 3}) {
    print('constructor body must not leak');
  }

  CycleA._internal() : name = 'x';

  final String name;
  final int size;
  int _private = 0;
  static const int limit = 10;

  @visibleForTesting
  int testOnly = 1;

  bool canAfford(int price) {
    if (price > size) {
      return false;
    }
    return true;
  }

  int get total => size * 2;

  int compareTo(CycleA other) => size - other.size;

  @override
  String toString() => 'CycleA';

  @override
  bool operator ==(Object other) => other is CycleA;

  @override
  int get hashCode => size;
}

class HiddenThing {
  void secret() {}
}
