#!/usr/bin/env python3
"""The App Store purchases of an app, compared with what its listing says, and their review screenshots.

Usage (from the app root; `asc` logged in):
  uv run python -I store_products.py check APP_ID [--also FILE ...]
  uv run python -I store_products.py shots APP_ID --dir DIR [--apply]

check  Reads the live products and reports each line of metadata/version/*/<locale>.json (and of --also files:
       support page, landing page) that names a billing period no subscription has ("weekly" when only monthly
       and yearly are sold). Read every line: the words are matched, not understood ("new looks every week").
       Exit 1 when there is something to read.
shots  One App Review screenshot per product, from DIR/**/NN_<product id>.png. Dry run without --apply. A
       product that already has a screenshot is left alone. Exit 1 when one is missing or an upload failed.

--products FILE reads {"iap": <asc iap list JSON>, "subscriptions": <asc subscriptions list JSON>} instead of
calling asc. Exit 2: usage, or asc failed.
"""
import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

# Billing words by period. Latin and Cyrillic words match from a word start, other scripts anywhere.
PERIODS = {
    "ONE_WEEK": ("week", "hebdomadaire", "semaine", "wöchentlich", "woche", "semanal", "semana", "settiman", "wekelijks",
                 "vecka", "veckovis", "ugentlig", "ukentlig", "uke", "viikko", "viiko", "tydzień", "tygodni", "haftalık",
                 "недел", "тижн", "щотижн", "mingguan", "minggu", "hàng tuần", "tuần", "εβδομαδ", "týden", "týdně",
                 "týžd", "heti", "săptămân", "tjedn", "setman", "أسبوع", "שבוע", "साप्ताहिक", "हफ़्ते", "रายสัปดาห์",
                 "สัปดาห์", "週", "周", "주간", "매주"),
    "ONE_MONTH": ("month", "mensuel", "mois", "monat", "mensual", "mensal", "mensil", "maandelijks", "månad", "månedlig",
                  "kuukau", "kuukausi", "miesi", "aylık", "ежемесяч", "месяц", "щомісяч", "місяч", "bulanan",
                  "hàng tháng", "μηνια", "měsíč", "mesačn", "havi", "lunar", "mjeseč", "شهري", "חודש", "मासिक",
                  "รายเดือน", "毎月", "月額", "月間", "每月", "月度", "包月", "월간", "매월"),
    "ONE_YEAR": ("year", "annual", "annuel", "jährlich", "jahr", "anual", "jaarlijks", "årlig", "årsvis",
                 "vuosi", "vuotui", "roczn", "yıllık", "ежегодн", "годов", "щорічн", "річн", "tahunan", "hàng năm",
                 "ετήσι", "ročn", "éves", "godišnj", "سنوي", "שנתי", "वार्षिक", "รายปี", "年額",
                 "年間", "每年", "年度", "包年", "연간", "매년"),
}
NAMES = {"ONE_WEEK": "weekly", "ONE_MONTH": "monthly", "ONE_YEAR": "yearly"}


class AscError(Exception):
    pass


def asc(*args):
    try:
        res = subprocess.run(["asc", *args], capture_output=True, text=True)
    except OSError as exc:
        raise AscError(f"asc: {exc.strerror}")
    if res.returncode:
        raise AscError(f"asc {' '.join(args[:3])}: {(res.stderr or res.stdout).strip().splitlines()[-1:]}")
    return json.loads(res.stdout or "{}")


def products(app, path=None):
    """[{id, product, period}], period None for a one-time purchase."""
    if path:
        raw = json.loads(Path(path).read_text(encoding="utf-8"))
    else:
        raw = {"iap": asc("iap", "list", "--app", app, "--paginate", "--output", "json"),
               "subscriptions": asc("subscriptions", "list", "--app", app, "--paginate", "--output", "json")}
    out = []
    for kind in ("subscriptions", "iap"):
        for d in (raw.get(kind) or {}).get("data") or []:
            a = d["attributes"]
            out.append({"id": d["id"], "product": a["productId"], "kind": kind,
                        "period": a.get("subscriptionPeriod") if kind == "subscriptions" else None})
    return out


def pattern(words):
    latin = [w for w in words if re.match(r"[a-zà-ÿœĀ-ɏͰ-ϿЀ-ӿ]", w)]
    other = [w for w in words if w not in latin]
    return re.compile(r"(?<!\w)(?:%s)|%s" % ("|".join(map(re.escape, latin)), "|".join(map(re.escape, other))), re.I)


def texts(root, also):
    """(label, line) of every listing line, plus the extra files."""
    for f in sorted(root.glob("metadata/version/*/*.json")):
        for key, value in json.loads(f.read_text(encoding="utf-8")).items():
            for line in str(value).splitlines():
                yield f"{f.stem} {key}", line
    for name in also:
        for n, line in enumerate((root / name).read_text(encoding="utf-8").splitlines(), 1):
            yield f"{name}:{n}", line


def cmd_check(items, root, also):
    sold = {p["period"] for p in items if p["period"]}
    print("SOLD " + ", ".join(f"{p['product']}" + (f" ({p['period'].lower()})" if p["period"] else "") for p in items))
    unsold = {NAMES[k]: pattern(w) for k, w in PERIODS.items() if k not in sold}
    hits = n = 0
    for label, line in texts(root, also):
        n += 1
        for name, rx in unsold.items():
            m = rx.search(line)
            if m:
                hits += 1
                start = max(0, m.start() - 50)
                print(f"READ {label}: {name} is not sold: ...{line[start:m.end() + 50].strip()}...")
    if not n:
        print("ERR no listing text under metadata/version/")
        return 2
    print(f"PRODUCTS {'read' if hits else 'ok'} lines={n} to_read={hits}")
    return 1 if hits else 0


def has_shot(p):
    cmd = (["iap", "review-screenshots", "view", "--iap-id", p["id"]] if p["kind"] == "iap" else
           ["subscriptions", "review", "app-store-screenshot", "view", "--subscription-id", p["id"]])
    try:
        # a purchase without one answers {"data": {"type": "", "id": ""}}, a subscription "not found"
        data = asc(*cmd, "--output", "json").get("data") or {}
        state = ((data.get("attributes") or {}).get("assetDeliveryState") or {}).get("state", "COMPLETE")
        return state if data.get("id") else None
    except AscError as exc:
        if re.search(r"not.?found|no .*screenshot|404", str(exc), re.I):
            return None
        raise


def cmd_shots(items, folder, apply):
    files = {}
    for f in sorted(Path(folder).rglob("*.png")):
        m = re.match(r"(?:\d+_)?(.+)\.png$", f.name)
        files.setdefault(m.group(1), f)
    bad = sent = 0
    for p in items:
        f = files.get(p["product"])
        state = has_shot(p)
        if state == "COMPLETE":
            print(f"OK   {p['product']}: has a review screenshot")
        elif state:  # Apple can leave one in UPLOAD_COMPLETE for good
            bad += 1
            print(f"WAIT {p['product']}: its screenshot is {state}. Still so after 10 minutes: delete it, send it again")
        elif not f:
            bad += 1
            print(f"MISS {p['product']}: no NN_{p['product']}.png in {folder}")
        elif not apply:
            print(f"TODO {p['product']}: {f}")
        else:
            cmd = (["iap", "review-screenshots", "create", "--iap-id", p["id"]] if p["kind"] == "iap" else
                   ["subscriptions", "review", "screenshots", "create", "--subscription-id", p["id"]])
            try:
                asc(*cmd, "--file", str(f), "--output", "json")
                sent += 1
                print(f"SENT {p['product']}: {f}")
            except AscError as exc:
                bad += 1
                print(f"ERR  {p['product']}: {exc}")
    print(f"SHOTS {'fail' if bad else 'ok'} products={len(items)} sent={sent} failed={bad}" + ("" if apply else " (dry run)"))
    return 1 if bad else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("cmd", choices=("check", "shots"))
    ap.add_argument("app", help="App Store Connect app id")
    ap.add_argument("--root", default=".")
    ap.add_argument("--products")
    ap.add_argument("--also", nargs="*", default=[], help="other public texts, relative to the app root")
    ap.add_argument("--dir")
    ap.add_argument("--apply", action="store_true")
    args = ap.parse_args(argv)
    try:
        items = products(args.app, args.products)
        if not items:
            print("PRODUCTS none: no purchase in App Store Connect")
            return 0
        if args.cmd == "check":
            return cmd_check(items, Path(args.root), args.also)
        if not args.dir:
            ap.error("shots needs --dir")
        return cmd_shots(items, args.dir, args.apply)
    except (AscError, OSError, json.JSONDecodeError) as exc:
        print(f"ERR {exc}")
        return 2


if __name__ == "__main__":
    sys.exit(main())
