# Maintaining the template

## Skill drift checks

`tools/test_template.py` checks the app-facing skills (`flutter-architecture`,
`flutter-testing`) against the template sources, so a renamed file or class
fails `./scripts/verify_template.sh`.

| Check | Level | Rule |
| --- | --- | --- |
| Paths | fast | A backticked `lib/…`, `test/…` or `scripts/…` path must exist. Placeholders (`<f>`, `<name>`, `X`, `[feature]`, `...`) are skipped. |
| Classes | fast | A backticked PascalCase name (`HomeCubit`, `Either<…>`) must appear in the Dart files of `lib/` or `test/`. |
| Snippets | `--full` | A marked Dart block must pass `dart analyze` inside a generated app. |

Names that are absent on purpose go in `ILLUSTRATIVE_PATHS` or
`ILLUSTRATIVE_CLASSES` in the harness.

Fenced blocks are not read by the first two checks, so a wrong name inside a
snippet is only caught if the block is marked. To mark one, put this line right
before its fence:

````markdown
<!-- compile -->
```dart
import 'package:my_flutter_app/core/models/failure.dart';

const Failure example = Failure.unauthorized();
```
````

Each marked block is analyzed as its own library, so it must declare its own
imports. `package:my_flutter_app/` is rewritten to the generated app's name.
Most snippets are illustrative (`Auth*`, `Avatar*`) and stay unmarked.
