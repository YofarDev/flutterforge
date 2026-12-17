#!/usr/bin/env python3
"""Read-only static audit of a Flutter app's iOS App Store submission readiness.

Usage: uv run python -I ios_audit.py <flutter_app_dir> [--json]

Prints a markdown report (or a JSON list of findings with --json).
Exit code 0 always, except 2 when the directory is not a Flutter app.
Never writes any file. Stdlib only (plistlib, re, pathlib, subprocess for `sips`).
"""
import json
import plistlib
import re
import subprocess
import sys
from pathlib import Path

LEVELS = ["FAIL", "WARN", "INFO", "PASS"]
findings = []


def add(fid, level, title, evidence="", fix=""):
    findings.append({"id": fid, "level": level, "title": title,
                     "evidence": evidence, "fix": fix})


# ---------------------------------------------------------------- helpers
def read(p):
    try:
        return Path(p).read_text(encoding="utf-8", errors="replace")
    except OSError:
        return ""


def line_of(text, pattern, flags=0):
    m = re.search(pattern, text, flags)
    return text.count("\n", 0, m.start()) + 1 if m else None


def rel(app, p):
    try:
        return str(Path(p).relative_to(app))
    except ValueError:
        return str(p)


def parse_pubspec(text):
    info = {"name": "?", "version": "?", "deps": set(), "dev": set()}
    m = re.search(r"^name:\s*(\S+)", text, re.M)
    if m:
        info["name"] = m.group(1).strip("'\"")
    m = re.search(r"^version:\s*(\S+)", text, re.M)
    if m:
        info["version"] = m.group(1).strip("'\"")
    section = None
    for ln in text.splitlines():
        if re.match(r"^\S", ln) and not ln.startswith("#"):
            key = ln.split(":")[0].strip()
            section = key if key in ("dependencies", "dev_dependencies") else None
            continue
        if section:
            m = re.match(r"^  ([A-Za-z0-9_]+):", ln)
            if m:
                (info["deps"] if section == "dependencies" else info["dev"]).add(m.group(1))
    return info


def parse_lock_direct(text):
    out = set()
    for m in re.finditer(r"^  ([A-Za-z0-9_]+):\n((?:    .*\n)+)", text, re.M):
        if 'dependency: "direct main"' in m.group(2):
            out.add(m.group(1))
    return out


def parse_pbx(text):
    """Return list of config dicts for XCBuildConfiguration blocks."""
    cfgs = []
    for m in re.finditer(r"/\* (\w[\w ]*) \*/ = \{\s*isa = XCBuildConfiguration;(.*?)\n\t\t\};",
                         text, re.S):
        body = m.group(2)
        start = m.start(2)
        d = {"name": m.group(1), "settings": {}, "lines": {}}
        for sm in re.finditer(r"^\s*([A-Z_a-z0-9\[\]=\*\"]+) = (.*?);\s*$", body, re.M):
            k, v = sm.group(1), sm.group(2).strip().strip('"')
            d["settings"][k] = v
            d["lines"][k] = text.count("\n", 0, start + sm.start()) + 1
        cfgs.append(d)
    return cfgs


def sips_alpha(png):
    try:
        r = subprocess.run(["sips", "-g", "hasAlpha", str(png)], capture_output=True,
                           text=True, timeout=20)
        m = re.search(r"hasAlpha:\s*(\w+)", r.stdout)
        return m.group(1) if m else None
    except (OSError, subprocess.SubprocessError):
        return None


def is_var(v):
    return isinstance(v, str) and "$(" in v


def locale_lang(code):
    return re.split(r"[-_]", code)[0].lower()


# ---------------------------------------------------------------- main
def main():
    args = [a for a in sys.argv[1:] if not a.startswith("--")]
    as_json = "--json" in sys.argv
    if not args:
        print("usage: ios_audit.py <flutter_app_dir> [--json]", file=sys.stderr)
        return 2
    app = Path(args[0]).expanduser().resolve()
    pub_text = read(app / "pubspec.yaml")
    if not pub_text or not re.search(r"^\s+flutter:\s*\n\s+sdk:\s*flutter", pub_text, re.M):
        print(f"error: {app} is not a Flutter app (no pubspec.yaml with flutter sdk dependency)",
              file=sys.stderr)
        return 2

    pub = parse_pubspec(pub_text)
    lock_text = read(app / "pubspec.lock")
    deps = set(pub["deps"]) | parse_lock_direct(lock_text)

    def has(*names):
        return [n for n in names if n in deps]

    # dart sources
    dart = []
    for p in sorted((app / "lib").rglob("*.dart")) if (app / "lib").is_dir() else []:
        if re.search(r"app_localizations.*\.dart$|\.g\.dart$|\.freezed\.dart$|/generated/", str(p)):
            continue  # generated code gives false evidence
        dart.append((rel(app, p), read(p)))

    def grep(pattern, flags=0):
        hits = []
        rx = re.compile(pattern, flags)
        for path, txt in dart:
            for i, ln in enumerate(txt.splitlines(), 1):
                if rx.search(ln):
                    hits.append(f"{path}:{i}")
        return hits

    # version
    m = re.match(r"(\d+\.\d+\.\d+)(?:\+(\d+))?$", pub["version"])
    ver_ok = bool(m)

    # pbxproj
    pbx_path = app / "ios/Runner.xcodeproj/project.pbxproj"
    pbx_text = read(pbx_path)
    pbx_rel = rel(app, pbx_path)
    cfgs = parse_pbx(pbx_text)
    runner_cfgs, test_cfgs, proj_cfgs = [], [], []
    for c in cfgs:
        b = c["settings"].get("PRODUCT_BUNDLE_IDENTIFIER", "")
        if not b:
            proj_cfgs.append(c)
        elif b.endswith("RunnerTests") or ".RunnerTests" in b:
            test_cfgs.append(c)
        else:
            runner_cfgs.append(c)
    app_cfgs = runner_cfgs + proj_cfgs
    bundle_ids = sorted({c["settings"]["PRODUCT_BUNDLE_IDENTIFIER"] for c in runner_cfgs})
    bundle_id = bundle_ids[0] if bundle_ids else "?"
    if bundle_id != "?" and not re.fullmatch(r"[A-Za-z0-9.-]+", bundle_id):
        add("bundle-id-chars", "FAIL", "Bundle id has characters Apple rejects",
            bundle_id,
            "Apple bundle ids allow only A-Z a-z 0-9 - . (no underscore). Pick a new iOS id (Android package can stay); update Xcode, Firebase iOS app, AdMob, RevenueCat")

    # Info.plist
    plist_path = app / "ios/Runner/Info.plist"
    plist_text = read(plist_path)
    plist = {}
    if plist_text:
        try:
            with open(plist_path, "rb") as fh:
                plist = plistlib.load(fh)
        except Exception as e:  # noqa
            add("info-plist", "FAIL", "Info.plist unreadable", str(e), "Fix Info.plist syntax")
    else:
        add("info-plist", "FAIL", "ios/Runner/Info.plist missing", "", "Run `flutter create --platforms=ios .`")
    plist_rel = rel(app, plist_path)

    def pl(key):
        ln = line_of(plist_text, r"<key>" + re.escape(key) + r"</key>")
        return f"{plist_rel}:{ln}" if ln else plist_rel

    # --- header info
    display = plist.get("CFBundleDisplayName") or plist.get("CFBundleName") or "?"
    header = {"app": pub["name"], "display_name": display, "version": pub["version"],
              "bundle_id": bundle_id}

    # 1. version / deployment
    add("version", "INFO" if ver_ok else "WARN", "Version / build parsed",
        f"pubspec.yaml version {pub['version']}" + ("" if ver_ok else " (expected x.y.z+N)"),
        "Use `version: x.y.z+N`; build number must increase on every upload")

    def vers(key):
        out = []
        for c in app_cfgs:
            v = c["settings"].get(key)
            if v:
                out.append((v, c["lines"][key]))
        return out

    targets = vers("IPHONEOS_DEPLOYMENT_TARGET")
    min_target = None
    if targets:
        try:
            min_target = min(float(v) for v, _ in targets)
        except ValueError:
            min_target = None
    if min_target is None:
        add("deploy-target", "INFO", "Deployment target not found in project.pbxproj",
            pbx_rel, "Check ios/Flutter/AppFrameworkInfo.plist / Xcode build settings")
    else:
        ev = f"{pbx_rel}:{targets[0][1]} IPHONEOS_DEPLOYMENT_TARGET = {min_target:g}"
        if min_target < 13:
            add("deploy-target", "FAIL", f"Deployment target iOS {min_target:g} < 13", ev,
                "Raise IPHONEOS_DEPLOYMENT_TARGET to at least 15.0")
        elif min_target < 15:
            add("deploy-target", "WARN", f"Deployment target iOS {min_target:g} < 15", ev,
                "From April 2027 uploads need iOS 27 SDK and min iOS 15: raise to 15.0")
        else:
            add("deploy-target", "PASS", f"Deployment target iOS {min_target:g}", ev, "")
    podfile = read(app / "ios/Podfile")
    if podfile:
        pm = None
        for i, ln in enumerate(podfile.splitlines(), 1):
            mm = re.match(r"^\s*platform\s+:ios,\s*['\"]([\d.]+)['\"]", ln)
            if mm:
                pm = (mm.group(1), i)
                break
        if pm and min_target is not None:
            if float(pm[0]) != min_target:
                add("podfile-platform", "WARN", "Podfile platform differs from Xcode target",
                    f"ios/Podfile:{pm[1]} platform :ios, '{pm[0]}' vs pbxproj {min_target:g}",
                    "Align Podfile `platform :ios` with IPHONEOS_DEPLOYMENT_TARGET")
            else:
                add("podfile-platform", "PASS", "Podfile platform matches Xcode target",
                    f"ios/Podfile:{pm[1]} platform :ios, '{pm[0]}'", "")
        elif not pm:
            add("podfile-platform", "INFO", "Podfile has no active `platform :ios` line",
                "ios/Podfile", "Uncomment `platform :ios, '15.0'` to pin the pod target")
    else:
        add("podfile-platform", "INFO", "No ios/Podfile (Swift Package Manager only?)",
            "ios/Podfile absent", "Nothing to do if all plugins support SwiftPM; otherwise run `flutter build ios`")

    # 2. iPad
    fams = vers("TARGETED_DEVICE_FAMILY")
    ipad = any("2" in re.split(r"[,\s]+", v) for v, _ in fams)
    if ipad:
        add("ipad", "WARN", "iPad supported (TARGETED_DEVICE_FAMILY includes 2)",
            f"{pbx_rel}:{fams[0][1]} TARGETED_DEVICE_FAMILY = {fams[0][0]}",
            "13-inch iPad screenshots required + iPad layout review; set to 1 to ship iPhone-only")
        ori = plist.get("UISupportedInterfaceOrientations~ipad") or plist.get("UISupportedInterfaceOrientations") or []
        need = {"UIInterfaceOrientationPortrait", "UIInterfaceOrientationPortraitUpsideDown",
                "UIInterfaceOrientationLandscapeLeft", "UIInterfaceOrientationLandscapeRight"}
        missing = sorted(need - set(ori))
        if missing and plist.get("UIRequiresFullScreen") is not True:
            add("ipad-orientations", "WARN", "iPad orientations incomplete and no UIRequiresFullScreen",
                f"{pl('UISupportedInterfaceOrientations~ipad')} missing: {', '.join(x.replace('UIInterfaceOrientation','') for x in missing)}",
                "iPad multitasking needs all 4 orientations or UIRequiresFullScreen (upload validation ITMS-90474 historically) - verify with current Xcode")
        else:
            add("ipad-orientations", "PASS", "iPad orientations OK",
                "all 4 orientations or UIRequiresFullScreen", "")
    elif fams:
        add("ipad", "PASS", "iPhone-only", f"TARGETED_DEVICE_FAMILY = {fams[0][0]}", "")

    # 3. encryption
    if "ITSAppUsesNonExemptEncryption" not in plist:
        add("export-compliance", "WARN", "ITSAppUsesNonExemptEncryption missing", plist_rel,
            "Add <key>ITSAppUsesNonExemptEncryption</key><false/> if only OS HTTPS crypto (else export compliance is asked on every upload)")
    else:
        add("export-compliance", "PASS", "ITSAppUsesNonExemptEncryption set",
            f"{pl('ITSAppUsesNonExemptEncryption')} = {plist['ITSAppUsesNonExemptEncryption']}", "")

    # 4. display name
    dn = plist.get("CFBundleDisplayName") or plist.get("CFBundleName")
    if not dn:
        add("display-name", "FAIL", "No CFBundleDisplayName / CFBundleName", plist_rel, "Set CFBundleDisplayName")
    elif is_var(dn):
        add("display-name", "INFO", "Display name is a build-setting reference", f"{pl('CFBundleDisplayName')} = {dn}", "")
    elif len(dn) > 30:
        add("display-name", "WARN", "Display name > 30 chars", f"'{dn}' ({len(dn)})", "Shorten to <= 30 chars")
    elif len(dn) > 12:
        add("display-name", "INFO", "Display name > 12 chars (home screen truncation)", f"'{dn}' ({len(dn)})",
            "Consider a shorter CFBundleDisplayName")
    else:
        add("display-name", "PASS", "Display name OK", f"'{dn}'", "")

    # 5. plugin -> keys
    def need(pkgs, keys, label):
        found = has(*pkgs)
        if not found:
            return
        for k in keys:
            if k not in plist:
                add(f"key-{k}", "FAIL", f"{k} missing ({label})",
                    f"pubspec: {', '.join(found)}; {plist_rel}",
                    f"Add {k} with a specific user-facing reason")

    uses_camera = bool(grep(r"ImageSource\.camera"))
    uses_video = bool(grep(r"pickVideo"))
    if has("image_picker"):
        need(["image_picker"], ["NSPhotoLibraryUsageDescription"], "image_picker")
        if "NSCameraUsageDescription" not in plist:
            lvl = "WARN" if not uses_camera else "FAIL"
            add("key-NSCameraUsageDescription", lvl,
                "NSCameraUsageDescription missing (image_picker)",
                f"pubspec: image_picker; lib uses ImageSource.camera: {uses_camera}",
                "Add NSCameraUsageDescription (image_picker links camera code; reviewers flag it) " if not uses_camera
                else "Add NSCameraUsageDescription")
        if uses_video and "NSMicrophoneUsageDescription" not in plist:
            add("key-NSMicrophoneUsageDescription", "WARN", "NSMicrophoneUsageDescription missing (pickVideo used)",
                grep(r"pickVideo")[0], "Add NSMicrophoneUsageDescription")
    need(["gal", "image_gallery_saver", "image_gallery_saver_plus", "saver_gallery", "photo_manager"],
         ["NSPhotoLibraryAddUsageDescription"], "gallery save plugin")
    need(["camera"], ["NSCameraUsageDescription", "NSMicrophoneUsageDescription"], "camera")
    need(["speech_to_text"], ["NSSpeechRecognitionUsageDescription", "NSMicrophoneUsageDescription"], "speech_to_text")
    need(["record", "flutter_sound"], ["NSMicrophoneUsageDescription"], "audio recording")
    need(["geolocator", "location"], ["NSLocationWhenInUseUsageDescription"], "location")
    need(["flutter_contacts", "contacts_service"], ["NSContactsUsageDescription"], "contacts")
    need(["local_auth"], ["NSFaceIDUsageDescription"], "local_auth")
    if has("permission_handler"):
        add("permission-handler", "INFO", "permission_handler in use",
            "pubspec.yaml", "Podfile must enable only used PERMISSION_* macros (unused ones add unjustified usage keys)")

    # usage-string quality
    generic = re.compile(r"this app needs|we need access|required", re.I)
    dev_region = plist.get("CFBundleDevelopmentRegion", "en")
    en_dev = is_var(dev_region) or str(dev_region).lower().startswith("en")
    nonen = re.compile(r"\b(pour|votre|vos|nous|pouvez|der|die|das|für|ihre|para|usted|per|il tuo|para o)\b", re.I)
    usage = {k: v for k, v in plist.items() if re.match(r"NS\w+UsageDescription$", k) and isinstance(v, str)}
    bad = False
    for k, v in sorted(usage.items()):
        probs = []
        if len(v) < 25:
            probs.append(f"short ({len(v)} chars)")
        if generic.search(v):
            probs.append("generic wording")
        nonascii = sum(1 for ch in v if ord(ch) > 127 and ch.isalpha())
        if en_dev and (nonen.search(v) or nonascii > max(2, len(v) // 8)):
            probs.append("non-English while development region is en")
        if probs:
            bad = True
            add(f"usage-quality-{k}", "WARN", f"{k}: {', '.join(probs)}",
                f"{pl(k)} \"{v[:70]}\"",
                "Rewrite to say specifically what feature uses it and why (>= 25 chars, no 'We need access')")
    if usage and not bad:
        add("usage-quality", "PASS", "Usage description strings look specific", f"{len(usage)} NS*UsageDescription keys", "")
    arb_locales = []
    l10n_yaml = read(app / "l10n.yaml")
    arb_dir = app / "lib/l10n"
    mm = re.search(r"arb-dir:\s*(\S+)", l10n_yaml)
    if mm:
        arb_dir = app / mm.group(1).strip("'\"")
    if arb_dir.is_dir():
        for f in sorted(arb_dir.glob("*.arb")):
            lm = re.search(r'"@@locale"\s*:\s*"([^"]+)"', read(f))
            code = lm.group(1) if lm else (re.search(r"_([a-z]{2,3}(?:_[A-Z][A-Za-z]{1,3})?)\.arb$", f.name) or [None, None])[1]
            if code:
                arb_locales.append(code)
    arb_locales = sorted(set(arb_locales))
    if usage and len(arb_locales) > 1 and not list((app / "ios/Runner").glob("*.lproj/InfoPlist.strings")):
        add("usage-localized", "INFO", "Usage strings not localized",
            f"no ios/Runner/*.lproj/InfoPlist.strings; app has {len(arb_locales)} locales",
            "Add InfoPlist.strings per locale for permission prompts and CFBundleDisplayName")

    # 6. AdMob
    att_pkg = has("app_tracking_transparency")
    if has("google_mobile_ads"):
        gid = plist.get("GADApplicationIdentifier")
        if not gid:
            add("admob-id", "FAIL", "GADApplicationIdentifier missing", plist_rel,
                "Add the real AdMob app id (ca-app-pub-XXXX~YYYY) or the app crashes at launch")
        elif str(gid).startswith("ca-app-pub-3940256099942544"):
            add("admob-id", "FAIL", "Test AdMob app id (Google sample id)",
                f"{pl('GADApplicationIdentifier')} = {gid}",
                "Replace with the production AdMob app id (and test ad unit ids in lib/)")
        else:
            add("admob-id", "PASS", "AdMob app id set (non-test)", f"{pl('GADApplicationIdentifier')} = {gid}", "")
        sk = plist.get("SKAdNetworkItems")
        sk_ids = {d.get("SKAdNetworkIdentifier") for d in sk or [] if isinstance(d, dict)}
        if not sk:
            add("skadnetwork", "WARN", "SKAdNetworkItems missing", plist_rel,
                "Add Google's SKAdNetworkItems list (incl. cstr6suwn9.skadnetwork)")
        elif "cstr6suwn9.skadnetwork" not in sk_ids:
            add("skadnetwork", "WARN", "SKAdNetworkItems lacks cstr6suwn9.skadnetwork",
                f"{pl('SKAdNetworkItems')} ({len(sk_ids)} ids)", "Add cstr6suwn9.skadnetwork (Google)")
        else:
            add("skadnetwork", "PASS", "SKAdNetworkItems includes Google id", f"{len(sk_ids)} ids", "")
        if not att_pkg and "NSUserTrackingUsageDescription" not in plist:
            add("att", "WARN", "AdMob without ATT prompt", "no app_tracking_transparency, no NSUserTrackingUsageDescription",
                "Personalised ads need an ATT prompt (or serve non-personalised only and declare it in App Privacy) - decide")
        ump = grep(r"ConsentInformation")
        add("ump", "INFO", "UMP consent (ConsentInformation) " + ("present" if ump else "absent"),
            ump[0] if ump else "no ConsentInformation in lib/",
            "" if ump else "Add UMP consent if you serve EEA/UK users")
    if att_pkg:
        if "NSUserTrackingUsageDescription" not in plist:
            add("att-key", "FAIL", "NSUserTrackingUsageDescription missing (app_tracking_transparency)", plist_rel,
                "Add NSUserTrackingUsageDescription")
        else:
            add("att-key", "PASS", "NSUserTrackingUsageDescription present", pl("NSUserTrackingUsageDescription"), "")

    # 7. social login / 4.8
    social = has("google_sign_in", "flutter_facebook_auth", "twitter_login")
    if social:
        siwa = has("sign_in_with_apple") or bool(grep(r"AppleAuthProvider"))
        ent = list((app / "ios/Runner").glob("*.entitlements"))
        ent_text = "".join(e.read_text(errors="ignore") for e in ent)
        if siwa and "com.apple.developer.applesignin" not in ent_text:
            add("siwa-entitlement", "FAIL", "Sign in with Apple code without the entitlement",
                "ios/Runner/*.entitlements lacks com.apple.developer.applesignin",
                "Add Runner.entitlements with com.apple.developer.applesignin = [Default], set CODE_SIGN_ENTITLEMENTS")
        own = grep(r"signInWithEmailAndPassword|createUserWithEmailAndPassword")
        if not siwa and not own:
            add("siwa-4.8", "FAIL", "Guideline 4.8: third-party login without Sign in with Apple",
                f"pubspec: {', '.join(social)}; no sign_in_with_apple, no email/password login in lib/",
                "Offer Sign in with Apple (sign_in_with_apple + entitlement) or add own email/password login")
        else:
            add("siwa-4.8", "PASS", "4.8 satisfied",
                "Sign in with Apple present (package or firebase AppleAuthProvider)" if siwa else f"own email login at {own[0]}", "")
    if has("google_sign_in"):
        schemes = []
        for t in plist.get("CFBundleURLTypes", []) or []:
            schemes += t.get("CFBundleURLSchemes", []) or []
        if not any(s.startswith("com.googleusercontent.apps.") for s in schemes) and "GIDClientID" not in plist:
            add("google-url-scheme", "FAIL", "google_sign_in: no reversed client id URL scheme / GIDClientID",
                plist_rel, "Add CFBundleURLTypes scheme com.googleusercontent.apps.<id> (REVERSED_CLIENT_ID) or GIDClientID")
        else:
            add("google-url-scheme", "PASS", "Google sign-in URL scheme / GIDClientID present", pl("CFBundleURLTypes"), "")

    # 8. account deletion
    if has("firebase_auth") or social or has("sign_in_with_apple"):
        d = grep(r"currentUser\??\.delete\(|user\??\.delete\(|deleteAccount|delete_account")
        if not d:
            add("account-deletion", "WARN", "No in-app account deletion found",
                "no currentUser?.delete( / deleteAccount in lib/",
                "5.1.1(v): apps with account creation must offer in-app account deletion")
        else:
            add("account-deletion", "PASS", "Account deletion code present", d[0], "")

    # 9. purchases
    iap = has("purchases_flutter", "in_app_purchase")
    if iap:
        r = grep(r"restorePurchases")
        if not r:
            add("restore", "FAIL", "No restorePurchases call", f"pubspec: {', '.join(iap)}; none in lib/",
                "Add a visible Restore Purchases button (3.1.1)")
        else:
            add("restore", "PASS", "restorePurchases present", r[0], "")
        t = grep(r"terms|eula|apple\.com/legal/internet-services/itunes", re.I)
        if not t:
            add("eula-links", "WARN", "No Terms/EULA link evidence", "no terms/eula in lib/",
                "3.1.2 paywall needs Terms of Use (EULA) + privacy links and price/period text")
        else:
            add("eula-links", "PASS", "Terms/EULA reference present", t[0], "")

    # 10. privacy manifest
    xp = app / "ios/Runner/PrivacyInfo.xcprivacy"
    if not xp.exists():
        add("privacy-manifest", "WARN", "PrivacyInfo.xcprivacy missing", "ios/Runner/PrivacyInfo.xcprivacy absent",
            "Add app privacy manifest (NSPrivacyTracking, collected data types, required-reason APIs used by app code); plugins ship their own")
    else:
        try:
            with open(xp, "rb") as fh:
                xd = plistlib.load(fh)
            add("privacy-manifest", "INFO", "PrivacyInfo.xcprivacy present",
                f"NSPrivacyTracking={xd.get('NSPrivacyTracking')}, "
                f"{len(xd.get('NSPrivacyTrackingDomains') or [])} tracking domains, "
                f"{len(xd.get('NSPrivacyAccessedAPITypes', []))} accessed API types, "
                f"{len(xd.get('NSPrivacyCollectedDataTypes', []))} collected data types", "")
            # Valid combinations: Apple TN3181 (debugging an invalid privacy manifest)
            tracking, domains = xd.get("NSPrivacyTracking"), xd.get("NSPrivacyTrackingDomains")
            if tracking and not domains:
                add("privacy-tracking", "FAIL",
                    "NSPrivacyTracking=true with "
                    + ("no NSPrivacyTrackingDomains key (same risk as an empty list)" if domains is None
                       else "an empty NSPrivacyTrackingDomains (invalid manifest, TN3181)"),
                    "ios/Runner/PrivacyInfo.xcprivacy",
                    "No tracking domain to declare: set NSPrivacyTracking false and remove NSPrivacyTrackingDomains. "
                    "Otherwise list the domains (no path, query or trailing slash); iOS blocks them when the user refuses tracking")
            elif not tracking and domains:
                add("privacy-tracking", "FAIL",
                    "NSPrivacyTracking is not true but NSPrivacyTrackingDomains has entries (invalid manifest, TN3181)",
                    f"ios/Runner/PrivacyInfo.xcprivacy: {len(domains)} domains",
                    "Remove the NSPrivacyTrackingDomains key")
            if has("google_mobile_ads") and "NSUserTrackingUsageDescription" in plist and not tracking:
                add("privacy-tracking-label", "INFO", "AdMob + tracking prompt: the App Privacy label must declare tracking",
                    pl("NSUserTrackingUsageDescription"),
                    "Answer 'used for tracking' in the App Privacy label; the app manifest can keep NSPrivacyTracking false")
        except Exception as e:  # noqa
            add("privacy-manifest", "FAIL", "PrivacyInfo.xcprivacy unreadable", str(e), "Fix plist syntax")
        if "PrivacyInfo.xcprivacy" not in pbx_text:
            add("privacy-bundled", "FAIL", "PrivacyInfo.xcprivacy not referenced in project.pbxproj (not bundled)",
                pbx_rel, "Add the file to the Runner target (Copy Bundle Resources) in Xcode")
        else:
            add("privacy-bundled", "PASS", "PrivacyInfo.xcprivacy referenced in project", pbx_rel, "")
    pp = grep(r"http[^\s'\"]*(privacy|policy)", re.I)
    if not pp:
        add("privacy-policy", "WARN", "No privacy policy URL found in lib/", "no http*privacy* string",
            "Privacy policy must be reachable inside the app (5.1.1) and set in App Store Connect")
    else:
        add("privacy-policy", "PASS", "Privacy policy URL present in app", pp[0], "")

    # 11. firebase
    if has("firebase_core"):
        gsp = app / "ios/Runner/GoogleService-Info.plist"
        fo = app / "lib/firebase_options.dart"
        fo_text = fo.read_text(errors="ignore") if fo.exists() else ""
        fo_ios = "static const FirebaseOptions ios" in fo_text
        fo_ios_throws = bool(re.search(r"case\s+TargetPlatform\.iOS\s*:\s*throw", fo_text))
        if fo_text:
            if fo_ios:
                m_ib = re.search(r"iosBundleId:\s*'([^']+)'", fo_text)
                ib = m_ib.group(1) if m_ib else None
                if ib and ib != bundle_id:
                    add("firebase-options-ios", "FAIL", "firebase_options.dart iosBundleId != Runner bundle id",
                        f"iosBundleId={ib} vs {bundle_id}", "Re-run `flutterfire configure` for the right iOS app")
                else:
                    add("firebase-options-ios", "PASS", "firebase_options.dart has iOS options", "lib/firebase_options.dart", "")
            elif fo_ios_throws:
                add("firebase-options-ios", "FAIL", "firebase_options.dart throws on iOS (startup crash)",
                    "lib/firebase_options.dart: TargetPlatform.iOS → UnsupportedError",
                    "Register the iOS app in Firebase and run `flutterfire configure --platforms=android,ios`")
        if not gsp.exists():
            if fo_ios:
                add("gsp", "INFO", "GoogleService-Info.plist absent (DefaultFirebaseOptions.ios used instead)",
                    "ios/Runner/GoogleService-Info.plist absent",
                    "OK for firebase_core; Google Sign-In / Crashlytics upload may still need it")
            else:
                add("gsp", "FAIL", "GoogleService-Info.plist missing and no iOS FirebaseOptions",
                    "ios/Runner/GoogleService-Info.plist absent",
                    "Register the iOS app in Firebase, run `flutterfire configure`")
        else:
            try:
                with open(gsp, "rb") as fh:
                    g = plistlib.load(fh)
                gb = g.get("BUNDLE_ID")
                if gb != bundle_id:
                    add("gsp-bundle", "FAIL", "GoogleService-Info.plist BUNDLE_ID != Runner bundle id",
                        f"plist BUNDLE_ID={gb} vs {bundle_id}", "Register the right iOS app in Firebase and re-download")
                else:
                    add("gsp-bundle", "PASS", "GoogleService-Info.plist BUNDLE_ID matches", f"{gb}", "")
            except Exception as e:  # noqa
                add("gsp", "FAIL", "GoogleService-Info.plist unreadable", str(e), "Re-download it")
            ref = "GoogleService-Info.plist" in pbx_text
            add("gsp-ref", "INFO", "GoogleService-Info.plist " + ("referenced" if ref else "not referenced") + " in project.pbxproj",
                pbx_rel, "" if ref else "Not bundled unless added to Runner target (or copied by a build script)")

    # 12. app icon
    icon_dir = app / "ios/Runner/Assets.xcassets/AppIcon.appiconset"
    cj = icon_dir / "Contents.json"
    icon_file = None
    if cj.exists():
        try:
            data = json.loads(read(cj))
            for im in data.get("images", []):
                if im.get("size") == "1024x1024" and (im.get("idiom") == "ios-marketing" or icon_file is None) and im.get("filename"):
                    icon_file = icon_dir / im["filename"]
                    if im.get("idiom") == "ios-marketing":
                        break
        except ValueError:
            pass
    if not icon_file or not icon_file.exists():
        add("icon", "FAIL", "No 1024x1024 App Store icon", rel(app, cj),
            "Add a 1024x1024 PNG (ios-marketing) to AppIcon.appiconset")
    else:
        alpha = sips_alpha(icon_file)
        if alpha == "yes":
            add("icon", "FAIL", "App Store icon has alpha channel", rel(app, icon_file),
                "Re-export 1024x1024 PNG without transparency (flatten onto opaque background)")
        elif alpha == "no":
            add("icon", "PASS", "App Store icon 1024x1024 without alpha", rel(app, icon_file), "")
        else:
            add("icon", "INFO", "Icon found but alpha could not be checked (sips unavailable)", rel(app, icon_file),
                "Verify manually that the icon has no alpha")
    ic = [p for p in (app / "ios").rglob("*.icon") if "Pods" not in p.parts] if (app / "ios").is_dir() else []
    if ic:
        add("icon-composer", "INFO", "Icon Composer .icon file present", rel(app, ic[0]), "")

    # 13. launch screen
    ls = app / "ios/Runner/Base.lproj/LaunchScreen.storyboard"
    if not ls.exists():
        add("launch", "FAIL", "LaunchScreen.storyboard missing", rel(app, ls), "Restore ios/Runner/Base.lproj/LaunchScreen.storyboard")
    elif not plist.get("UILaunchStoryboardName"):
        add("launch", "FAIL", "UILaunchStoryboardName not set", plist_rel, "Set UILaunchStoryboardName = LaunchScreen")
    else:
        add("launch", "PASS", "Launch screen storyboard configured", f"{pl('UILaunchStoryboardName')}", "")

    # 14. localizations
    if arb_locales:
        cbl = plist.get("CFBundleLocalizations")
        have = {locale_lang(x) for x in cbl or []}
        miss = [x for x in arb_locales if locale_lang(x) not in have]
        if len(arb_locales) > 1 and (not cbl or miss):
            add("bundle-localizations", "WARN", "CFBundleLocalizations missing/incomplete",
                f"ARB locales: {', '.join(arb_locales)}; " + ("key absent" if not cbl else f"missing {', '.join(miss)}"),
                "App Store/iOS will treat app as English-only; add CFBundleLocalizations with all locales")
        elif len(arb_locales) > 1:
            add("bundle-localizations", "PASS", "CFBundleLocalizations covers ARB locales", ", ".join(arb_locales), "")

    # 15. ATS
    ats = plist.get("NSAppTransportSecurity")
    if isinstance(ats, dict):
        if ats.get("NSAllowsArbitraryLoads") is True:
            add("ats", "WARN", "NSAllowsArbitraryLoads = true", pl("NSAllowsArbitraryLoads"),
                "Needs justification in App Review; scope with NSExceptionDomains instead")
        if ats.get("NSAllowsLocalNetworking") is True:
            add("ats-local", "INFO", "NSAllowsLocalNetworking = true", pl("NSAllowsLocalNetworking"),
                "Fine (Flutter debug tooling); harmless in release")

    # 16. signing
    teams = {}
    for c in runner_cfgs:
        t = c["settings"].get("DEVELOPMENT_TEAM")
        if t:
            teams.setdefault(t, c["lines"]["DEVELOPMENT_TEAM"])
    if not teams:
        add("signing", "INFO", "No DEVELOPMENT_TEAM set", pbx_rel, "Set the team in Xcode Signing & Capabilities")
    else:
        add("signing", "INFO", "DEVELOPMENT_TEAM: " + ", ".join(sorted(teams)),
            f"{pbx_rel}:{next(iter(teams.values()))}", "")
        if len(teams) > 1:
            add("signing-multi", "WARN", "Multiple DEVELOPMENT_TEAM values across Runner configs",
                ", ".join(sorted(teams)), "Use one team for all Runner configurations")

    # 17. packages
    rel_pk = sorted(p for p in deps if re.match(
        r"(google_mobile_ads|google_sign_in|flutter_facebook_auth|twitter_login|firebase_.*|purchases_.*|in_app_purchase|"
        r"image_picker|app_tracking_transparency|sign_in_with_apple|in_app_review|url_launcher|share_plus|"
        r"speech_to_text|permission_handler|camera|gal|record|geolocator|local_auth)$", p))
    add("packages", "INFO", "Relevant packages", ", ".join(rel_pk) or "none", "")

    # ------------------------------------------------------------ output
    findings.sort(key=lambda f: LEVELS.index(f["level"]))
    if as_json:
        print(json.dumps(findings, indent=2, ensure_ascii=False))
        return 0
    counts = {l: sum(1 for f in findings if f["level"] == l) for l in LEVELS}
    esc = lambda s: str(s).replace("|", "\\|").replace("\n", " ")
    print(f"# iOS readiness: {header['app']}")
    print(f"- Display name: {header['display_name']}")
    print(f"- Version: {header['version']}")
    print(f"- Bundle id: {header['bundle_id']}")
    print(f"- Path: {app}\n")
    print("| Level | ID | Finding | Evidence | Fix |")
    print("|---|---|---|---|---|")
    for f in findings:
        print(f"| {f['level']} | {esc(f['id'])} | {esc(f['title'])} | {esc(f['evidence'])} | {esc(f['fix'])} |")
    print(f"\n**Summary:** {counts['FAIL']} FAIL, {counts['WARN']} WARN, {counts['INFO']} INFO, {counts['PASS']} PASS")
    return 0


if __name__ == "__main__":
    sys.exit(main())
