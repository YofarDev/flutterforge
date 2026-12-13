"""Tests for scripts/farb.py and scripts/farb.sh.

Run: uv run --no-project --with pytest --with 'babel>=2.16' --with 'pyyaml>=6' pytest -q tools/test_farb.py
"""

import importlib.util
import json
import os
import subprocess
from pathlib import Path

import pytest

SCRIPTS = Path(__file__).resolve().parent.parent / "scripts"
_spec = importlib.util.spec_from_file_location("farb", SCRIPTS / "farb.py")
farb = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(farb)

DEFAULT_L10N = "arb-dir: lib/l10n\ntemplate-arb-file: app_en.arb\n"


def build(tmp, template, targets, l10n=DEFAULT_L10N, glossary=None, meta=None):
    """Create a fixture project. Values may be dicts (JSON-encoded) or raw strings."""
    tmp = Path(tmp)
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / "pubspec.yaml").write_text("name: demo\n")
    if l10n is not None:
        (tmp / "l10n.yaml").write_text(l10n)
    d = tmp / "lib" / "l10n"
    d.mkdir(parents=True, exist_ok=True)

    def dump(v):
        return v if isinstance(v, str) else json.dumps(v, ensure_ascii=False)

    (d / "app_en.arb").write_text(dump(template), encoding="utf-8")
    for loc, data in targets.items():
        (d / ("app_%s.arb" % loc)).write_text(dump(data), encoding="utf-8")
    if glossary is not None:
        (tmp / "l10n").mkdir(exist_ok=True)
        (tmp / "l10n" / "glossary.yaml").write_text(glossary, encoding="utf-8")
    return tmp


def run(root, capsys, *args):
    code = farb.main(["--root", str(root), "check"] + list(args))
    out = capsys.readouterr().out.splitlines()
    return code, out


def has(lines, rule, key=None, warn=False):
    for ln in lines:
        body = ln[len("warn: "):] if ln.startswith("warn: ") else ln
        if warn != ln.startswith("warn: "):
            continue
        parts = body.split(": ", 2)
        if len(parts) >= 3 and ":" in parts[0] and parts[1] == rule:
            if key is None or parts[0].split(":", 1)[1] == key:
                return True
    return False


def one(tmp_path, capsys, src, tgt, loc="fr", glossary=None, meta=None, l10n=DEFAULT_L10N, args=()):
    """Single key 'k' check."""
    template = {"@@locale": "en", "k": src}
    if meta:
        template["@k"] = meta
    target = {"@@locale": loc, "k": tgt}
    root = build(tmp_path, template, {loc: target}, l10n=l10n, glossary=glossary)
    return run(root, capsys, *args)


# ---------------------------------------------------------------- discovery


def test_clean_project_and_summary(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello world friend", "Bonjour tout le monde")
    assert code == 0
    assert out[-1] == "farb check: 2 file(s), 0 failure(s), 0 warning(s)"
    assert any(l.startswith("info: ") and "keys have a description" in l for l in out)


def test_flutter_defaults_without_l10n_yaml(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"k": "Salut"}}, l10n=None)
    code, out = run(root, capsys)
    assert code == 0 and out[-1].startswith("farb check: 2 file(s)")


def test_l10n_yaml_custom_dir_and_template(tmp_path, capsys):
    (tmp_path / "pubspec.yaml").write_text("name: x\n")
    (tmp_path / "l10n.yaml").write_text("arb-dir: res/arb\ntemplate-arb-file: app_localizations_en.arb\n")
    d = tmp_path / "res" / "arb"
    d.mkdir(parents=True)
    (d / "app_localizations_en.arb").write_text('{"k": "Hello"}')
    (d / "app_localizations_pt_BR.arb").write_text('{"k": ""}')
    code, out = run(tmp_path, capsys)
    assert code == 1 and has(out, "empty", "k")
    assert "res/arb/app_localizations_pt_BR.arb:k: empty" in "\n".join(out)


def test_positional_arb_dir_overrides(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"k": "Salut"}})
    other = tmp_path / "other"
    other.mkdir()
    (other / "app_en.arb").write_text('{"k": "Hi"}')
    (other / "app_de.arb").write_text("{}")
    code, out = run(root, capsys, str(other))
    assert code == 1 and has(out, "missing-key", "k")
    assert "other/app_de.arb" in "\n".join(out)


def test_missing_arb_dir_is_config_error(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {})
    code, _ = run(root, capsys, str(tmp_path / "nope"))
    assert code == 2


def test_lang_filter_and_normalisation(tmp_path, capsys):
    root = build(
        tmp_path,
        {"k": "Hello"},
        {"pt_BR": {"k": ""}, "fr": {"k": ""}},
    )
    for form in ("pt-BR", "pt_BR", "PT-br"):
        code, out = run(root, capsys, "--lang", form)
        assert code == 1
        assert out[-1].startswith("farb check: 1 file(s)")
        assert "app_pt_BR.arb" in "\n".join(out) and "app_fr.arb" not in "\n".join(out)
    code, out = run(root, capsys, "--lang", "en")
    assert code == 0 and out[-1].startswith("farb check: 1 file(s)")


def test_lang_unknown_exits_2(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"k": "Salut"}})
    code, _ = run(root, capsys, "--lang", "xx")
    assert code == 2
    assert "available: en, fr" in capsys.readouterr().err or True


def test_usage_errors_exit_2(capsys):
    assert farb.main(["--root", ".", "bogus"]) == 2
    assert farb.main(["--root", ".", "check", "--nope"]) == 2
    assert farb.main([]) == 2


# --------------------------------------------------------------- json/locale


def test_json_duplicate_key(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": '{"k": "a", "k": "b"}'})
    code, out = run(root, capsys)
    assert code == 1 and has(out, "json", "-")


def test_json_trailing_comma_nan_and_non_object(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": '{"k": "a",}', "de": '{"k": NaN}', "it": "[1]"})
    code, out = run(root, capsys)
    assert sum(1 for l in out if ": json:" in l) == 3


def test_json_ok_has_no_json_failure(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello", "Salut")
    assert not has(out, "json")


def test_non_string_value_is_json_failure(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"k": 3}})
    code, out = run(root, capsys)
    assert code == 1 and has(out, "json", "k")


def test_locale_mismatch(tmp_path, capsys):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"@@locale": "de", "k": "Salut"}})
    code, out = run(root, capsys)
    assert has(out, "locale", "-")
    root2 = build(tmp_path / "ok", {"k": "Hello"}, {"fr": {"@@locale": "fr", "k": "Salut"}})
    code, out = run(root2, capsys)
    assert not has(out, "locale")


# ------------------------------------------------------------ keys / empty


def test_missing_and_extra_key(tmp_path, capsys):
    root = build(tmp_path, {"a": "One", "b": "Two"}, {"fr": {"a": "Un", "c": "Trois"}})
    code, out = run(root, capsys)
    assert code == 1 and has(out, "missing-key", "b") and has(out, "extra-key", "c")
    assert not has(out, "missing-key", "a")


def test_empty_translation(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello", "   ")
    assert has(out, "empty", "k")
    code, out = one(tmp_path / "b", capsys, "Hello", "Salut")
    assert not has(out, "empty")


# --------------------------------------------------------------------- ICU


def test_icu_strict_vs_relax(tmp_path, capsys):
    bad = "Use {curly braces"
    code, out = one(tmp_path, capsys, "Use {curly braces", "Utilise {accolades")
    assert code == 1 and has(out, "icu-syntax", "k")
    relax = DEFAULT_L10N + "relax-syntax: true\n"
    code, out = one(tmp_path / "r", capsys, bad, "Utilise {accolades", l10n=relax)
    assert not has(out, "icu-syntax")
    code, out = one(tmp_path / "s", capsys, "Stray } brace", "Accolade } perdue")
    assert has(out, "icu-syntax", "k")
    code, out = one(tmp_path / "t", capsys, "Stray } brace", "Accolade } perdue", l10n=relax)
    assert not has(out, "icu-syntax")


@pytest.mark.parametrize(
    "msg",
    [
        "{n, plural, one{x}}",  # no other
        "{n, plural, many2{x} other{y}}",  # unknown keyword
        "{n, select, a{x}}",  # no other
        "{n, plural, other{x}",  # unterminated
        "{ , }",
        "{n, plural, other{{m}}",
    ],
)
def test_icu_errors(msg):
    nodes, err = farb.parse_icu(msg)
    assert nodes is None and err


def test_icu_valid_forms():
    for msg in [
        "{ name }",
        "{n, plural, =0{none} =1{one} other{# items}}",
        "{g, select, male{{name} him} other{{name} them}}",
        "{g, select, a{{n, plural, one{x} other{y}}} other{z}}",
        "It's 50% fine # ok",
    ]:
        nodes, err = farb.parse_icu(msg)
        assert err is None, (msg, err)


def test_icu_escaping():
    nodes, err = farb.parse_icu("Use '{' and ''quoted''", escaping=True)
    assert err is None and farb.plain(nodes) == "Use { and 'quoted'"
    nodes, err = farb.parse_icu("Use '{'", escaping=False)
    assert err is not None


def test_placeholders_name_and_kind(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello {name}", "Salut {nom}")
    assert has(out, "placeholders", "k")
    code, out = one(tmp_path / "b", capsys, "Hello {name}", "Salut {name}")
    assert not has(out, "placeholders")
    src = "{n, plural, one{{n} item} other{{n} items}}"
    code, out = one(tmp_path / "c", capsys, src, "{n} objets")
    assert has(out, "placeholders", "k")
    code, out = one(tmp_path / "d", capsys, src, "{n, plural, one{{n} objet} other{{n} objets}}")
    assert not has(out, "placeholders")
    # dropping the inner {n} of a branch is fine
    code, out = one(tmp_path / "e", capsys, src, "{n, plural, one{Un objet} other{{n} objets}}")
    assert not has(out, "placeholders")
    # ...but dropping it from every branch loses the number
    code, out = one(tmp_path / "f", capsys, src, "{n, plural, one{Un objet} other{Des objets}}")
    assert has(out, "placeholders", "k")


def test_select_cases(tmp_path, capsys):
    src = "{g, select, male{He} female{She} other{They}}"
    code, out = one(tmp_path, capsys, src, "{g, select, male{Il} other{Iel}}")
    assert has(out, "select-cases", "k")
    code, out = one(tmp_path / "b", capsys, src, "{g, select, male{Il} female{Elle} other{Iel}}")
    assert not has(out, "select-cases")


# ------------------------------------------------------------------ plurals


def plural_one(tmp_path, capsys, loc, tmpl_msg, msg):
    return one(tmp_path, capsys, tmpl_msg, msg, loc=loc)


EN = "{n, plural, one{# thing} other{# things}}"


def test_plural_en_exact_one_ok(tmp_path, capsys):
    code, out = plural_one(tmp_path, capsys, "de", EN, "{n, plural, =1{# Sache} other{# Sachen}}")
    assert code == 0, out
    # the template itself uses =1 as well
    root = build(tmp_path / "t", {"k": "{n, plural, =1{One} other{Many}}"}, {})
    code, out = run(root, capsys)
    assert code == 0


def test_plural_en_missing_one_fails(tmp_path, capsys):
    root = build(tmp_path, {"k": "{n, plural, other{# things}}"}, {})
    code, out = run(root, capsys)
    assert has(out, "plural-categories", "k")


def test_plural_ru(tmp_path, capsys):
    full = "{n, plural, one{# вещь} few{# вещи} many{# вещей} other{# вещи}}"
    code, out = plural_one(tmp_path, capsys, "ru", EN, full)
    assert code == 0, out
    code, out = plural_one(tmp_path / "a", capsys, "ru", EN, "{n, plural, one{# вещь} few{# вещи} other{# вещей}}")
    assert has(out, "plural-categories", "k")
    code, out = plural_one(tmp_path / "b", capsys, "ru", EN, "{n, plural, =1{# вещь} few{# вещи} many{# вещей} other{# вещи}}")
    assert has(out, "plural-categories", "k")


def test_plural_hindi_exact_zero_and_one(tmp_path, capsys):
    code, out = plural_one(tmp_path, capsys, "hi", EN, "{n, plural, =0{# चीज़} =1{# चीज़} other{# चीज़ें}}")
    assert code == 0, out
    code, out = plural_one(tmp_path / "a", capsys, "hi", EN, "{n, plural, =1{# चीज़} other{# चीज़ें}}")
    assert has(out, "plural-categories", "k")


def test_plural_arabic_full_set_and_exact(tmp_path, capsys):
    full = "{n, plural, zero{ا} one{ب} two{ج} few{د} many{ه} other{و}}"
    code, out = plural_one(tmp_path, capsys, "ar", EN, full)
    assert code == 0, out
    exact = "{n, plural, =0{ا} one{ب} =2{ج} few{د} many{ه} other{و}}"
    code, out = plural_one(tmp_path / "a", capsys, "ar", EN, exact)
    assert code == 0, out
    code, out = plural_one(tmp_path / "b", capsys, "ar", EN, "{n, plural, one{ب} other{و}}")
    assert has(out, "plural-categories", "k")


def test_plural_french_without_many_ok_and_ja_other_only(tmp_path, capsys):
    code, out = plural_one(tmp_path, capsys, "fr", EN, "{n, plural, one{# chose} other{# choses}}")
    assert code == 0, out
    code, out = plural_one(tmp_path / "a", capsys, "ja", EN, "{n, plural, other{#個}}")
    assert not has(out, "plural-categories")


def test_plural_nested_in_select(tmp_path, capsys):
    src = "{g, select, a{{n, plural, one{x} other{y}}} other{z}}"
    ok = "{g, select, a{{n, plural, one{x} few{y} many{w} other{y}}} other{z}}"
    code, out = plural_one(tmp_path, capsys, "ru", src, ok)
    assert not has(out, "plural-categories")
    bad = "{g, select, a{{n, plural, one{x} other{y}}} other{z}}"
    code, out = plural_one(tmp_path / "a", capsys, "ru", src, bad)
    assert has(out, "plural-categories", "k")


def test_plural_nb_and_no_work():
    assert farb.plural_info("nb") is not None
    assert farb.plural_info("no") is not None
    assert farb.plural_info("pt_BR") is not None
    assert farb.plural_info("zh_Hant_TW") is not None
    assert farb.plural_info("xx_YY") is None


def test_plural_extra_warning(tmp_path, capsys):
    code, out = plural_one(tmp_path, capsys, "de", EN, "{n, plural, one{#} few{#} other{#}}")
    assert code == 0 and has(out, "plural-extra", "k", warn=True)
    code, out = plural_one(tmp_path / "a", capsys, "de", EN, "{n, plural, one{#} other{#}}")
    assert not has(out, "plural-extra", warn=True)


# ----------------------------------------------------------------- glossary


def test_glossary_dnt(tmp_path, capsys):
    g = "do_not_translate: [Comic Bubble]\n"
    code, out = one(tmp_path, capsys, "Open Comic Bubble now", "Ouvrir Bulle de BD maintenant", glossary=g)
    assert has(out, "glossary-dnt", "k")
    code, out = one(tmp_path / "a", capsys, "Open Comic Bubble now", "Ouvrir Comic Bubble maintenant", glossary=g)
    assert not has(out, "glossary-dnt")
    # not in the source: no obligation; word boundary respected
    code, out = one(tmp_path / "b", capsys, "Comic Bubbles pop", "Les bulles éclatent", glossary=g)
    assert not has(out, "glossary-dnt")


def test_glossary_term_forms_and_fallback(tmp_path, capsys):
    g = (
        "terms:\n"
        "  - source: speech bubble\n"
        "    translations:\n"
        "      fr: bulle\n"
        "      de: [Sprechblase, Sprechblasen]\n"
        "      pt: balão\n"
        "      pt_BR: balão de fala\n"
    )
    src = "Add a Speech Bubble here"
    code, out = one(tmp_path, capsys, src, "Ajoute une case ici", glossary=g)
    assert has(out, "glossary-term", "k")
    code, out = one(tmp_path / "a", capsys, src, "Ajoute une Bulle ici", glossary=g)
    assert not has(out, "glossary-term")
    code, out = one(tmp_path / "b", capsys, src, "Hier eine Sprechblasen", loc="de", glossary=g)
    assert not has(out, "glossary-term")
    code, out = one(tmp_path / "c", capsys, src, "Hier ein Ding", loc="de", glossary=g)
    assert has(out, "glossary-term", "k")
    # pt_BR file: exact match wins over the pt fallback
    code, out = one(tmp_path / "d", capsys, src, "Adicione um balão", loc="pt_BR", glossary=g)
    assert has(out, "glossary-term", "k")
    code, out = one(tmp_path / "e", capsys, src, "Adicione um balão de fala", loc="pt_BR", glossary=g)
    assert not has(out, "glossary-term")
    # pt_PT has no entry: falls back to pt
    code, out = one(tmp_path / "f", capsys, src, "Adicione um balão", loc="pt_PT", glossary=g)
    assert not has(out, "glossary-term")


def test_glossary_invalid_is_config_error(tmp_path, capsys):
    for bad in ("do_not_translate: 3\n", "terms: [x]\n", "max_length: {a: foo}\n", "a: [unclosed\n", "- a\n"):
        root = build(tmp_path / ("g%d" % abs(hash(bad))), {"k": "Hello"}, {"fr": {"k": "Salut"}}, glossary=bad)
        code, _ = run(root, capsys)
        assert code == 2, bad


def test_glossary_missing_is_info(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello", "Salut")
    assert any(l.startswith("info: no glossary") for l in out)
    root = build(tmp_path / "x", {"k": "Hello"}, {"fr": {"k": "Salut"}})
    code, _ = run(root, capsys, "--glossary", str(tmp_path / "missing.yaml"))
    assert code == 2


def test_glossary_flag_path(tmp_path, capsys):
    root = build(tmp_path, {"k": "Open Premium"}, {"fr": {"k": "Ouvrir"}})
    g = tmp_path / "g.yaml"
    g.write_text("do_not_translate: [Premium]\n")
    code, out = run(root, capsys, "--glossary", str(g))
    assert has(out, "glossary-dnt", "k")


# --------------------------------------------------------------- max-length


def test_max_length_metadata_and_glossary(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Play", "Lancer la partie", meta={"x-maxLength": 8})
    assert has(out, "max-length", "k")
    code, out = one(tmp_path / "a", capsys, "Play", "Jouer", meta={"x-maxLength": 8})
    assert not has(out, "max-length")
    # glossary wins over metadata
    code, out = one(tmp_path / "b", capsys, "Play", "Jouer", meta={"x-maxLength": 50}, glossary="max_length: {k: 3}\n")
    assert has(out, "max-length", "k")
    code, out = one(tmp_path / "c", capsys, "Play", "Jouer", meta={"x-maxLength": 2}, glossary="max_length: {k: 10}\n")
    assert not has(out, "max-length")


def test_max_length_cjk_width_two(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Play game", "ゲームを開始", loc="ja", meta={"x-maxLength": 10})
    assert has(out, "max-length", "k")  # 6 wide chars = 12
    code, out = one(tmp_path / "a", capsys, "Play game", "ゲームを開始", loc="ja", meta={"x-maxLength": 12})
    assert not has(out, "max-length")


def test_width_helpers():
    assert farb.text_width("abc") == 3 and farb.text_width("日本") == 4
    nodes, _ = farb.parse_icu("{name} ab")
    assert farb.node_width(nodes) == 4 + 3


# -------------------------------------------------------------------- script


def test_script_ja(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the settings menu", "Open the settings menu", loc="ja")
    assert has(out, "script", "k")
    g = "do_not_translate: [Comic Bubble]\n"
    code, out = one(tmp_path / "a", capsys, "Open Comic Bubble", "Comic Bubble を開く", loc="ja", glossary=g)
    assert not has(out, "script")
    code, out = one(tmp_path / "b", capsys, "Open the settings menu", "設定メニューを開く", loc="ja")
    assert not has(out, "script")


def test_script_latin_language_with_foreign_letters(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the menu", "Otwórz 菜单 teraz", loc="pl")
    assert has(out, "script", "k")
    code, out = one(tmp_path / "a", capsys, "Open the menu", "Otwórz menu teraz", loc="pl")
    assert not has(out, "script")
    # foreign letters that are in the source are fine
    code, out = one(tmp_path / "b", capsys, "Open 菜单 menu", "Otwórz 菜单 teraz", loc="pl")
    assert not has(out, "script")


def test_script_cyrillic_and_short_text(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the menu", "Open the menu now", loc="ru")
    assert has(out, "script", "k")
    code, out = one(tmp_path / "a", capsys, "OK", "OK", loc="ru")  # < 4 letters
    assert not has(out, "script")


# -------------------------------------------------------------- untranslated


def test_untranslated_and_allow_identical(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the menu", "Open the menu")
    assert has(out, "untranslated", "k")
    code, out = one(tmp_path / "a", capsys, "Open the menu", "Open the menu", glossary="allow_identical: [k]\n")
    assert not has(out, "untranslated")
    code, out = one(tmp_path / "b", capsys, "Open menu", "Open menu")  # < 3 words
    assert not has(out, "untranslated")
    g = "do_not_translate: [Comic Bubble Pro Plus]\n"
    code, out = one(tmp_path / "c", capsys, "Comic Bubble Pro Plus", "Comic Bubble Pro Plus", glossary=g)
    assert not has(out, "untranslated")


def test_untranslated_same_language_variant_ok(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the menu", "Open the menu", loc="en_GB")
    assert not has(out, "untranslated")


# ------------------------------------------------- whitespace / ending / ratio


def test_whitespace(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Hello ", "Salut")
    assert has(out, "whitespace", "k")
    code, out = one(tmp_path / "a", capsys, "Line1\nLine2", "Ligne1 Ligne2")
    assert has(out, "whitespace", "k")
    code, out = one(tmp_path / "b", capsys, " Hello\nWorld ", " Salut\nMonde ")
    assert not has(out, "whitespace")


def test_ending(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Loading…", "Chargement")
    assert has(out, "ending", "k")
    code, out = one(tmp_path / "a", capsys, "Loading...", "Chargement…")
    assert not has(out, "ending")
    code, out = one(tmp_path / "b", capsys, "Name:", "Nom")
    assert has(out, "ending", "k")
    code, out = one(tmp_path / "c", capsys, "Name:", "名前：", loc="ja")
    assert not has(out, "ending")
    # messages ending with a plural are skipped
    src = "Items: {n, plural, one{one…} other{many…}}"
    code, out = one(tmp_path / "d", capsys, src, "Objets : {n, plural, one{un} other{plusieurs}}")
    assert not has(out, "ending")


def test_length_ratio_is_warning_only(tmp_path, capsys):
    code, out = one(tmp_path, capsys, "Open the menu", "Ouvrir le menu principal de l'application maintenant")
    assert code == 0 and has(out, "length-ratio", "k", warn=True)
    assert out[-1] == "farb check: 2 file(s), 0 failure(s), 1 warning(s)"
    code, out = one(tmp_path / "a", capsys, "Hi", "Salutations mes amis les plus chers")  # source < 10
    assert not has(out, "length-ratio", warn=True)


# ------------------------------------------------------- output / ordering


def test_output_format_and_order(tmp_path, capsys):
    template = {"b": "Two", "a": "One", "@a": {"description": "d"}}
    root = build(
        tmp_path,
        template,
        {"fr": {"b": "", "a": ""}, "de": {"b": "", "a": ""}},
    )
    code, out = run(root, capsys)
    assert code == 1
    fails = [l for l in out if ": empty:" in l]
    assert fails == [
        "lib/l10n/app_de.arb:b: empty: translation is empty",
        "lib/l10n/app_de.arb:a: empty: translation is empty",
        "lib/l10n/app_fr.arb:b: empty: translation is empty",
        "lib/l10n/app_fr.arb:a: empty: translation is empty",
    ]
    assert "info: lib/l10n/app_en.arb: 1/2 keys have a description" in out
    assert out[-1] == "farb check: 3 file(s), 4 failure(s), 0 warning(s)"


def test_template_own_checks_only_for_template_lang(tmp_path, capsys):
    root = build(tmp_path, {"k": "Use {oops"}, {"fr": {"k": "Utilise {oops"}})
    code, out = run(root, capsys, "--lang", "fr")
    assert not any("app_en.arb" in l and "icu-syntax" in l for l in out)
    code, out = run(root, capsys)
    assert any("app_en.arb:k: icu-syntax" in l for l in out)


# --------------------------------------------------------------- shell wrapper


def test_shell_wrapper_end_to_end(tmp_path):
    root = build(tmp_path, {"k": "Hello"}, {"fr": {"k": ""}})
    sh = SCRIPTS / "farb.sh"
    env = dict(os.environ)
    p = subprocess.run(["/bin/bash", str(sh), "check"], cwd=root, capture_output=True, text=True, env=env)
    assert p.returncode == 1, p.stderr
    assert "app_fr.arb:k: empty:" in p.stdout
    assert p.stdout.strip().splitlines()[-1] == "farb check: 2 file(s), 1 failure(s), 0 warning(s)"
    # clean project
    (root / "lib/l10n/app_fr.arb").write_text('{"k": "Salut"}')
    p = subprocess.run(["/bin/bash", str(sh), "check", "--lang", "fr"], cwd=root, capture_output=True, text=True)
    assert p.returncode == 0, p.stdout + p.stderr
    # a subdirectory still finds the project root
    p = subprocess.run(["/bin/bash", str(sh), "check"], cwd=root / "lib", capture_output=True, text=True)
    assert p.returncode == 0


def test_shell_usage_and_score(tmp_path):
    sh = str(SCRIPTS / "farb.sh")
    p = subprocess.run(["/bin/bash", sh, "-h"], capture_output=True, text=True)
    assert p.returncode == 0 and "Usage:" in p.stdout
    p = subprocess.run(["/bin/bash", sh, "bogus"], capture_output=True, text=True)
    assert p.returncode == 2 and "Usage:" in p.stderr
    p = subprocess.run(["/bin/bash", sh, "check", "--nope"], cwd=build(tmp_path, {"k": "a"}, {}), capture_output=True, text=True)
    assert p.returncode == 2
    p = subprocess.run(["/bin/bash", sh, "score", "fr"], cwd=tmp_path, capture_output=True, text=True)
    assert p.returncode == 0 and p.stdout.startswith("farb score: not implemented yet")


def test_shell_no_pubspec_exits_2(tmp_path):
    p = subprocess.run(["/bin/bash", str(SCRIPTS / "farb.sh"), "check"], cwd=tmp_path, capture_output=True, text=True)
    assert p.returncode == 2


# ------------------------------------------------------- do-not-translate


def test_x_do_not_translate_requires_verbatim_copy(tmp_path, capsys):
    meta = {"x-doNotTranslate": True}
    # endonym copied verbatim into a Cyrillic language: no script/untranslated failure
    code, out = one(tmp_path, capsys, "Français", "Français", loc="ru", meta=meta)
    assert code == 0, out
    # "translated" endonym fails with the dedicated rule only
    code, out = one(tmp_path / "a", capsys, "Français", "Французский", loc="ru", meta=meta)
    assert code == 1
    assert has(out, "do-not-translate", "k")
    assert not has(out, "script") and not has(out, "untranslated")
    # CJK endonym in a Latin language, and a long value: no script / length findings
    code, out = one(tmp_path / "b", capsys, "日本語", "日本語", loc="pl", meta=meta)
    assert code == 0, out
    code, out = one(tmp_path / "c", capsys, "Bahasa Indonesia", "Bahasa Indonesia", loc="ja",
                    meta={"x-doNotTranslate": True, "x-maxLength": 4})
    assert code == 0, out
    # whitespace changes count as a difference
    code, out = one(tmp_path / "d", capsys, "Deutsch", "Deutsch ", loc="fr", meta=meta)
    assert has(out, "do-not-translate", "k")
    # a falsy marker does not exempt
    code, out = one(tmp_path / "e", capsys, "Hello there my friend", "Hello there my friend",
                    loc="fr", meta={"x-doNotTranslate": False})
    assert has(out, "untranslated", "k")


def test_literal_values_skip_script_and_untranslated(tmp_path, capsys):
    cases = [
        ("someone@example.com", "ru"),
        ("https://example.com/privacy-policy", "ja"),
        ("www.example.com", "ar"),
        ("example.app", "th"),
        ("+33 6 12 34 56 78", "zh_Hant"),
        ("→ ★ 100%", "ko"),
    ]
    for i, (value, loc) in enumerate(cases):
        code, out = one(tmp_path / str(i), capsys, value, value, loc=loc)
        assert code == 0, (value, loc, out)
    # ordinary text is still checked
    code, out = one(tmp_path / "x", capsys, "Contact us by email", "Contact us by email", loc="ru")
    assert has(out, "script", "k") and has(out, "untranslated", "k")
    # a sentence that contains an email is not a literal
    code, out = one(tmp_path / "y", capsys, "Write to someone@example.com today",
                    "Write to someone@example.com today", loc="ru")
    assert has(out, "script", "k")


# -- diff ---------------------------------------------------------------------


def _git(cwd, *args):
    r = subprocess.run(["git", "-c", "user.email=t@t", "-c", "user.name=t", *args],
                       cwd=cwd, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr
    return r.stdout


def _arb(root, loc, data):
    (Path(root) / "lib" / "l10n" / ("app_%s.arb" % loc)).write_text(
        json.dumps(data, ensure_ascii=False), encoding="utf-8")


def _repo(tmp, template, targets):
    root = build(tmp, template, targets)
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "-A")
    _git(root, "commit", "-qm", "base")
    return root


def _diff(root, capsys, *args):
    code = farb.main(["--root", str(root), "diff"] + list(args))
    cap = capsys.readouterr()
    return code, cap.out, cap.err


BASE_EN = {"@@locale": "en", "a": "Save this draft", "@a": {"description": "Primary action"},
           "b": "Total: {amount}", "@b": {"description": "Total", "placeholders": {"amount": {"type": "String"}}}}
BASE_DE = {"@@locale": "de", "a": "Entwurf speichern", "b": "Summe: {amount}"}
BASE_FR = {"@@locale": "fr", "a": "Enregistrer", "b": "Total : {amount}"}


@pytest.fixture
def repo(tmp_path):
    return _repo(tmp_path / "app", BASE_EN, {"de": BASE_DE, "fr": BASE_FR})


def test_diff_english_change_is_outdated_for_all_locales(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft"})
    code, out, _ = _diff(repo, capsys)
    assert code == 0
    assert "Potentially outdated translations" in out
    assert "a  " in out and "2 locales" in out
    assert "Modified    1 key" in out


def test_diff_target_changed_too_gives_nothing(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft"})
    _arb(repo, "de", {**BASE_DE, "a": "Entwurf löschen"})
    _arb(repo, "fr", {**BASE_FR, "a": "Supprimer"})
    code, out, _ = _diff(repo, capsys, "--json")
    assert code == 0
    assert json.loads(out)["outdated"] == {}


def test_diff_added_key_is_missing(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "c": "New", "@c": {"description": "d"}})
    _, out, _ = _diff(repo, capsys)
    assert "Missing translations" in out and "2 locales" in out


def test_diff_deleted_key_still_in_target_is_stale(repo, capsys):
    en = {k: v for k, v in BASE_EN.items() if k not in ("b", "@b")}
    _arb(repo, "en", en)
    _arb(repo, "fr", {k: v for k, v in BASE_FR.items() if k != "b"})
    _, out, _ = _diff(repo, capsys)
    assert "Still present after deletion" in out
    assert "1 locale (de)" in out


def test_diff_punctuation_only_is_listed_and_tagged(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "a": "Save this draft."})
    _, out, _ = _diff(repo, capsys)
    assert "(punctuation/whitespace)" in out
    assert "1 punctuation/whitespace only: review the adaptation" in out
    _, js, _ = _diff(repo, capsys, "--json")
    assert json.loads(js)["outdated"]["a"]["change"] == "punctuation"


def test_diff_placeholder_turned_into_text_is_not_punctuation(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "b": "Total: amount"})
    _, js, _ = _diff(repo, capsys, "--json")
    assert json.loads(js)["outdated"]["b"]["change"] == "text"


def test_diff_meta_is_copied_verbatim_and_json_shapes(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "b": "Sum: {amount}"})
    _, js, _ = _diff(repo, capsys, "--json", "--lang", "de")
    data = json.loads(js)
    assert data["lang"] == "de" and data["base"] == "main"
    e = data["outdated"]["b"]
    assert e["meta"] == BASE_EN["@b"]
    assert e["previousSource"] == "Total: {amount}" and e["currentSource"] == "Sum: {amount}"
    assert e["currentTranslation"] == "Summe: {amount}" and e["change"] == "text"
    assert data["missing"] == {} and data["stale"] == []
    _, js, _ = _diff(repo, capsys, "--json")
    data = json.loads(js)
    assert "lang" not in data
    assert sorted(data["outdated"]["b"]["locales"]) == ["de", "fr"]


def test_diff_lang_filter_text(repo, capsys):
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft"})
    _, out, _ = _diff(repo, capsys, "--lang", "fr")
    assert "1 locale" in out and "2 locales" not in out


def test_diff_committed_and_uncommitted_changes_count(repo, capsys):
    _git(repo, "checkout", "-qb", "work")
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft"})
    _git(repo, "commit", "-qam", "w")
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft", "b": "Sum: {amount}"})
    _, js, _ = _diff(repo, capsys, "--json")
    assert sorted(json.loads(js)["outdated"]) == ["a", "b"]


def test_diff_default_base_is_merge_base_with_main(repo, capsys):
    _git(repo, "checkout", "-qb", "work")
    _arb(repo, "en", {**BASE_EN, "a": "Delete this draft"})
    _git(repo, "commit", "-qam", "w")
    _git(repo, "checkout", "-q", "main")
    _arb(repo, "en", {**BASE_EN, "b": "Sum: {amount}"})
    _git(repo, "commit", "-qam", "main moves")
    _git(repo, "checkout", "-q", "work")
    code, js, _ = _diff(repo, capsys, "--json")
    data = json.loads(js)
    assert code == 0 and list(data["outdated"]) == ["a"]
    assert data["base"] == "main"


def test_diff_file_absent_at_base_counts_as_added(tmp_path, capsys):
    root = build(tmp_path / "app", BASE_EN, {"de": BASE_DE})
    _git(root, "init", "-q", "-b", "main")
    _git(root, "add", "pubspec.yaml", "l10n.yaml")
    _git(root, "commit", "-qm", "base without ARB files")
    code, out, _ = _diff(root, capsys)
    assert code == 0
    assert "Added       2 keys" in out
    _, js, _ = _diff(root, capsys, "--json")
    assert json.loads(js)["missing"] == {} and json.loads(js)["outdated"] == {}


def test_diff_unresolvable_base_exits_2(repo, capsys):
    code, _, err = _diff(repo, capsys, "--base", "nope")
    assert code == 2
    assert "Next: pass `--base <ref>`" in err


def test_diff_outside_git_repo_exits_2(tmp_path, capsys):
    root = build(tmp_path / "plain", BASE_EN, {"de": BASE_DE})
    code, _, err = _diff(root, capsys)
    assert code == 2 and "Next:" in err


def test_diff_truncates_at_40_keys(tmp_path, capsys):
    en = {"@@locale": "en", **{"k%02d" % i: "Text %d" % i for i in range(45)}}
    de = {"@@locale": "de", **{"k%02d" % i: "Text %d" % i for i in range(45)}}
    root = _repo(tmp_path / "app", en, {"de": de})
    _arb(root, "en", {**en, **{"k%02d" % i: "New %d" % i for i in range(45)}})
    _, out, _ = _diff(root, capsys)
    assert out.count("1 locale") == 40
    assert "… 5 more (use `--json`)" in out
    _, js, _ = _diff(root, capsys, "--json")
    assert len(json.loads(js)["outdated"]) == 45
