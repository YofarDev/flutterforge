import '../domain/shelf_item.dart';

abstract interface class IShelfStore {
  List<ShelfItem> load();
}

class ShelfStore implements IShelfStore {
  const ShelfStore({this.verbose = false, this.timeout = const Duration(seconds: 3)});

  final bool verbose;
  final Duration timeout;

  @override
  List<ShelfItem> load() => const <ShelfItem>[ShelfItem('First'), ShelfItem('Second')];
}
