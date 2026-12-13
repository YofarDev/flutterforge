enum ItemKind { small, large, _hidden }

enum _PrivateKind { a, b }

String describeKind(ItemKind kind) => 'kind: $kind';

int _privateHelper() => 1;
