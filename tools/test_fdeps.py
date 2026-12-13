"""Tests for scripts/fdeps.py (feature graph and `tests-for` mapping).

Run: uv run --no-project --with pytest pytest -q -p no:cacheprovider tools/test_fdeps.py
"""

import importlib.util
import subprocess
import sys
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
FDEPS = SCRIPTS / "fdeps.py"
_spec = importlib.util.spec_from_file_location("fdeps", FDEPS)
fdeps = importlib.util.module_from_spec(_spec)
sys.modules["fdeps"] = fdeps
_spec.loader.exec_module(fdeps)


def git(cwd, *args):
    result = subprocess.run(
        ["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
        cwd=cwd, capture_output=True, text=True,
    )
    assert result.returncode == 0, result.stderr
    return result.stdout


def write(app, rel, text="// x\n"):
    path = app / rel
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text)


def module(f, pascal, camel, path_expr, register=True):
    reg = f"void register{pascal}Feature(GetIt getIt) {{}}\n" if register else ""
    return f"{reg}List<RouteBase> {camel}Routes(GetIt getIt) => [GoRoute(path: {path_expr})];\n"


@pytest.fixture
def app(tmp_path):
    app = (tmp_path / "app").resolve()
    write(app, "pubspec.yaml", "name: fx\n")
    write(app, "lib/main.dart")
    write(app, "lib/core/router/route_constants.dart",
          "abstract final class Routes {\n  static const String a = '/a';\n"
          "  static const String b = '/b';\n  static const String s = '/s';\n}\n")
    write(app, "lib/core/router/app_router.dart",
          "final r = [...aRoutes(g), ...bRoutes(g), ...sRoutes(g)];\n")
    write(app, "lib/core/di/service_locator.dart",
          "void setup() {\n  registerAFeature(g);\n  registerBFeature(g);\n}\n")
    for f in "abcd":
        write(app, f"lib/features/{f}/{f}.dart", "library;\n")
        write(app, f"lib/features/{f}/presentation/screens/{f}_screen.dart")
        write(app, f"test/features/{f}/{f}_test.dart", "void main() {}\n")
    write(app, "lib/features/a/a_module.dart", module("a", "A", "a", "Routes.a"))
    write(app, "lib/features/b/b_module.dart", module("b", "B", "b", "'/b'"))
    write(app, "lib/features/a/domain/uses_b.dart", "import 'package:fx/features/b/b.dart';\n")
    write(app, "lib/features/c/domain/uses_b.dart", "import '../../b/b.dart';\n")
    write(app, "lib/features/d/domain/uses_a.dart", "import 'package:fx/features/a/a.dart';\n")
    write(app, "lib/features/b/domain/repositories/b_repository.dart",
          "abstract class IBRepository {}\nabstract interface class IBOtherRepository {}\n")
    write(app, "lib/features/b/presentation/bloc/b_cubit.dart",
          "class BCubit extends Cubit<int> {}\nclass BBloc extends Bloc<E, int> {}\n")
    # Screen-only feature: routes, no DI, no barrel.
    write(app, "lib/features/s/s_module.dart", module("s", "S", "s", "Routes.s", register=False))
    write(app, "test/outside_b_test.dart",
          "import 'package:fx/features/b/b.dart';\nvoid main() {}\n")
    write(app, "test/architecture_test.dart", "void main() {}\n")
    write(app, "test/core/di/service_locator_test.dart", "void main() {}\n")
    write(app, "test/app_test.dart", "void main() {}\n")
    write(app, "test/support/helper.dart")
    write(app, "README.md", "# x\n")
    git(app, "init", "-q", "-b", "main")
    git(app, "add", "-A")
    git(app, "commit", "-qm", "base")
    return app


def mapping(app, *files, ref="HEAD"):
    for f in files:
        write(app, f, "// changed\n")
    changed, used, reason = fdeps.changed_files(app, None)
    assert reason is None
    return fdeps.tests_for(app, changed, used)


def cli(app, *args):
    return subprocess.run([sys.executable, str(FDEPS), *args], cwd=app, capture_output=True, text=True)


# -- graph ---------------------------------------------------------------------

def test_graph_uses_and_used_by(app):
    a = fdeps.App(app)
    assert a.info("a")["uses"] == ["b"]
    assert a.info("b")["used_by"] == ["a", "c"]
    assert a.info("c")["uses"] == ["b"]  # relative barrel import
    assert fdeps.App(app).transitive_consumers("b") == {"a", "c", "d"}


def test_graph_state_repositories_routes_wiring(app):
    b = fdeps.App(app).info("b")
    assert b["state"] == ["BBloc", "BCubit"]
    assert b["repositories"] == ["IBOtherRepository", "IBRepository"]
    assert b["routes"] == ["/b"]  # literal path
    assert fdeps.App(app).info("a")["routes"] == ["/a"]  # resolved constant
    assert (b["di"], b["router"]) == ("yes", "yes")
    s = fdeps.App(app).info("s")
    assert (s["di"], s["router"]) == ("-", "yes")
    c = fdeps.App(app).info("c")
    assert (c["di"], c["router"]) == ("-", "-")


def test_graph_lists_outside_test_that_imports_the_feature(app):
    tests = fdeps.App(app).info("b")["tests"]
    assert tests == ["test/features/b/", "test/outside_b_test.dart"]


def test_cli_feature_block_and_run_line(app):
    out = cli(app, "graph", "--feature", "b")
    assert out.returncode == 0, out.stderr
    lines = out.stdout.splitlines()
    assert lines[0] == "b — /b — DI ✓ — router ✓"
    assert lines[1].split() == ["Uses", "—"]
    assert lines[2].replace(" ", "") == "Usedbya,c"
    assert "IBRepository" in out.stdout
    assert lines[-1].startswith("Run")
    assert "./scripts/ftest.sh test/features/b/ test/outside_b_test.dart test/features/a/ test/features/c/" in lines[-1]


def test_cli_unknown_feature_lists_known_and_exits_2(app):
    out = cli(app, "graph", "--feature", "zzz")
    assert out.returncode == 2
    assert "a, b, c, d, s" in out.stdout


def test_cli_json(app):
    import json
    data = json.loads(cli(app, "graph", "--json").stdout)
    assert [d["feature"] for d in data] == ["a", "b", "c", "d", "s"]


# -- tests-for mapping ---------------------------------------------------------------

def test_changed_test_file(app):
    kind, paths, _ = mapping(app, "test/features/c/c_test.dart")
    assert (kind, paths) == ("PATHS", ["test/features/c/c_test.dart"])


def test_feature_file_runs_feature_and_direct_consumers(app):
    kind, paths, summary = mapping(app, "lib/features/b/presentation/screens/b_screen.dart")
    assert kind == "PATHS"
    assert paths == [
        "test/features/b/", "test/outside_b_test.dart", "test/features/a/",
        "test/features/c/", "test/architecture_test.dart",
    ]
    assert "b (+ consumers a, c)" in summary and "5 paths" in summary


def test_barrel_change_adds_transitive_consumers(app):
    kind, paths, _ = mapping(app, "lib/features/b/b.dart")
    assert kind == "PATHS"
    assert "test/features/d/" in paths  # d uses a uses b


def test_module_change_adds_di_and_app_tests(app):
    kind, paths, _ = mapping(app, "lib/features/a/a_module.dart")
    assert kind == "PATHS"
    assert paths == [
        "test/features/a/", "test/features/d/",
        "test/core/di/service_locator_test.dart", "test/app_test.dart",
        "test/architecture_test.dart",
    ]


def test_feature_added_is_full(app):
    kind, paths, _ = mapping(app, "lib/features/new_one/new_one.dart")
    assert kind == "FULL" and paths == ["lib/features/new_one/new_one.dart"]


def test_feature_deleted_is_full(app):
    import shutil
    shutil.rmtree(app / "lib/features/c")
    changed, used, _ = fdeps.changed_files(app, None)
    kind, paths, _ = fdeps.tests_for(app, changed, used)
    assert kind == "FULL" and paths[0].startswith("lib/features/c/")


def test_feature_renamed_is_full(app):
    (app / "lib/features/c").rename(app / "lib/features/cc")
    changed, used, _ = fdeps.changed_files(app, None)
    assert fdeps.tests_for(app, changed, used)[0] == "FULL"


@pytest.mark.parametrize("rel", [
    "lib/core/router/app_router.dart", "lib/app_state/x.dart", "lib/app.dart", "lib/main.dart",
    "build.yaml", "pubspec.yaml", "pubspec.lock", "lib/core/l10n/app_en.arb", "l10n.yaml",
    "analysis_options.yaml", "test/flutter_test_config.dart",
    "test/support/helper.dart",       # helper under test/
    "test/helpers.dart",              # non *_test.dart anywhere
    "lib/other/unknown.dart",         # unplaceable lib file
    "tool/gen.dart",                  # unknown dir with .dart
])
def test_full_rows(app, rel):
    kind, paths, summary = mapping(app, rel)
    assert kind == "FULL" and paths == [rel]
    assert summary == f"{rel} → full suite"


def test_docs_only_is_none(app):
    kind, paths, summary = mapping(app, "README.md", "docs/x.md", "assets/logo.png")
    assert (kind, paths, summary) == ("NONE", [], "nothing to test")


def test_untracked_new_file_is_counted(app):
    write(app, "test/features/a/new_test.dart", "void main() {}\n")
    changed, used, _ = fdeps.changed_files(app, None)
    assert changed == ["test/features/a/new_test.dart"]
    assert fdeps.tests_for(app, changed, used)[1] == ["test/features/a/new_test.dart"]


def test_staged_change_is_counted(app):
    write(app, "test/features/a/a_test.dart", "void main() { }\n")
    git(app, "add", "-A")
    assert fdeps.changed_files(app, None)[0] == ["test/features/a/a_test.dart"]


def test_deleted_test_file_alone_is_none(app):
    (app / "test/features/a/a_test.dart").unlink()
    changed, used, _ = fdeps.changed_files(app, None)
    assert fdeps.tests_for(app, changed, used)[0] == "NONE"


def test_explicit_ref_scopes_to_a_branch(app):
    git(app, "checkout", "-qb", "work")
    write(app, "lib/features/c/presentation/screens/c_screen.dart", "// changed\n")
    git(app, "add", "-A")
    git(app, "commit", "-qm", "work")
    out = cli(app, "tests-for", "--ref", "main")
    assert out.stdout.splitlines()[0] == "PATHS"
    assert "test/features/c/" in out.stdout


# -- git edge cases ---------------------------------------------------------------

def test_no_commits_is_full(tmp_path):
    app = tmp_path / "fresh"
    write(app, "pubspec.yaml", "name: fx\n")
    git(app, "init", "-q", "-b", "main")
    out = cli(app, "tests-for")
    assert out.returncode == 0
    assert out.stdout.splitlines()[0] == "FULL no commits yet"


def test_invalid_explicit_ref_is_an_error(app):
    out = cli(app, "tests-for", "--ref", "nope")
    assert out.returncode == 2
    assert "does not resolve" in out.stderr


def test_not_a_git_repo_is_full(tmp_path):
    app = tmp_path / "nogit"
    write(app, "pubspec.yaml", "name: fx\n")
    out = cli(app, "tests-for")
    assert out.stdout.splitlines()[0] == "FULL not a git repository"
    assert cli(app, "tests-for", "--ref", "main").returncode == 2


def test_cli_paths_argument(app):
    out = cli(app, "tests-for", "lib/features/a/presentation/screens/a_screen.dart")
    lines = out.stdout.splitlines()
    assert lines[0] == "PATHS" and "test/features/a/" in lines and "test/features/d/" in lines
    assert lines[-1].startswith("SUMMARY a (+ consumers d)")


def test_explicit_ref_uses_merge_base_not_ref_tip(app):
    git(app, "checkout", "-qb", "work")
    write(app, "lib/features/c/presentation/screens/c_screen.dart", "// changed\n")
    git(app, "add", "-A")
    git(app, "commit", "-qm", "work")
    git(app, "checkout", "-q", "main")
    write(app, "lib/features/d/presentation/screens/d_screen.dart", "// main moved\n")
    git(app, "add", "-A")
    git(app, "commit", "-qm", "main moves on")
    git(app, "checkout", "-q", "work")
    out = cli(app, "tests-for", "--ref", "main")
    assert out.stdout.splitlines()[0] == "PATHS"
    assert "test/features/c/" in out.stdout
    assert "test/features/d/" not in out.stdout.replace("uses_a", "")


# -- imports / dead ------------------------------------------------------------


def test_imports_graph_resolves_forms(tmp_path):
    app = (tmp_path / "app").resolve()
    write(app, "pubspec.yaml", "name: fx\n")
    write(app, "lib/main.dart",
          "import 'package:fx/a.dart';\nimport 'package:other/o.dart';\nimport 'dart:io';\n"
          "import 'sub/../b.dart' if (dart.library.io) 'c.dart' show X;\n"
          "export 'd.dart';\npart 'e.dart';\n")
    for n in "abcde":
        write(app, f"lib/{n}.dart", "part of 'main.dart';\n" if n == "e" else "")
    out = subprocess.run([sys.executable, str(FDEPS), "imports"], cwd=app, capture_output=True, text=True)
    assert out.returncode == 0, out.stderr
    import json
    graph = json.loads(out.stdout)
    assert graph["lib/main.dart"] == ["lib/a.dart", "lib/b.dart", "lib/c.dart", "lib/d.dart", "lib/e.dart"]
    assert graph["lib/e.dart"] == []  # `part of` is not an edge


def test_directive_uris_all_conditional_branches():
    text = "import 'a.dart'\n    if (dart.library.io) 'b.dart'\n    if (dart.library.html) 'c.dart';\n"
    assert fdeps.directive_uris(text) == ["a.dart", "b.dart", "c.dart"]


def test_dead_report_shortest_test_path_and_cluster():
    graph = {
        "lib/main.dart": [], "lib/x.dart": ["lib/y.dart"], "lib/y.dart": [],
        "lib/a.dart": ["lib/b.dart"], "lib/b.dart": ["lib/a.dart"],
        "test/t_test.dart": ["lib/x.dart"],
    }
    rep = fdeps.dead_report(graph, False)
    assert rep["clusters"] == [["lib/a.dart", "lib/b.dart"]]
    paths = {t["file"]: t["path"] for t in rep["test_only"]}
    assert paths["lib/y.dart"] == ["test/t_test.dart", "lib/x.dart", "lib/y.dart"]
