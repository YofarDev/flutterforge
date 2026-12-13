import 'package:fpdart/fpdart.dart';
import 'package:meta/meta.dart';

abstract class IItemRepository {
  Future<Either<Failure, List<Item>>> loadAll();

  Future<Either<Failure, Map<String, List<T>>>> group<T extends Item>(
    String key, {
    required int limit,
    bool descending = false,
  });

  @visibleForTesting
  void resetForTests();

  void _secret();
}

abstract class IHiddenByShow {
  void nope();
}
