#!/usr/bin/env python3
"""Build, install and run a perf take on an Android phone or an iPhone, safely.

    uv run perf_run.py --device <serial|udid> --package com.example.app.perf \
        --tag baseline [--define PERF_RIVE=true ...] [--real-package com.example.app]

Run from the Flutter app's root. The platform is picked from the device:
an adb serial is Android, a `xcrun devicectl list devices` id is iOS.

Android, in order:

1. Shows the device's foreground app and screen state (a take attaches to
   the FIRST Flutter VM it finds: another Flutter app in front = wrong data).
2. Builds `flutter build apk --profile` for the take target with every
   define passed as its own argument (never a shell string: zsh does not
   word-split "$D", which silently merges all defines into one value).
   PERF_CAPTURE=true is always added: the app's Gradle file must turn it
   into an applicationIdSuffix (see SKILL.md).
3. Refuses to go on unless the APK's package (aapt) is exactly --package
   and differs from --real-package: a perf build must never replace the
   owner's installed app.
4. Force-stops the perf app (a leftover instance would be attached to
   instead of a fresh one), installs it with `adb install -r` (skipped when
   the same APK is already installed: some phones ask the owner to accept
   every USB install).

iOS, in order (nothing in the Xcode project is edited):

1. Checks the phone is unlocked and lists the user apps running on it.
2. `flutter build ios --profile --config-only` for the take target and
   defines (writes ios/Flutter/Generated.xcconfig), then `xcodebuild` with
   PRODUCT_BUNDLE_IDENTIFIER=--package as a command-line override, so the
   perf app installs beside the real one. --team overrides the signing team
   (when the project's team cannot sign: unaccepted agreement, no cert);
   entitlements are dropped unless --keep-entitlements (a new bundle id on
   another team rarely has the capabilities: Game Center, push, ...).
3. Refuses unless the .app's CFBundleIdentifier is exactly --package and
   differs from --real-package.
4. Installs with `xcrun devicectl device install app`.

Both:

5. Runs `flutter drive --use-application-binary --keep-app-running
   --no-dds`: Flutter (re)installs only that binary, under its own id, and
   keeps it after the run (plain `flutter drive` resolves the id from the
   project: it uninstalls the REAL app when an install fails, and removes
   the app after the run). On iOS the binary is the .app directory (the
   flag's help says IPA; a .app works).
6. Copies build/integration_response_data.json to <out>/<tag>.json, keeps
   the log at <out>/<tag>.log, checks the real app is still installed, and
   prints the report. On iOS it then rewrites Generated.xcconfig for the
   app's normal entry point, so an Xcode build does not ship the take.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent


def sh(cmd: list[str], check: bool = True, capture: bool = True, **kw) -> subprocess.CompletedProcess:
    r = subprocess.run(cmd, capture_output=capture, text=True, **kw)
    if check and r.returncode != 0:
        sys.exit(f"FAILED: {' '.join(cmd)}\n{(r.stdout or '')[-2000:]}{(r.stderr or '')[-2000:]}")
    return r


# ---------------------------------------------------------------- Android

def adb(device: str, *args: str, check: bool = True) -> subprocess.CompletedProcess:
    return sh(["adb", "-s", device, *args], check=check)


def aapt() -> str:
    sdk = Path(os.environ.get("ANDROID_HOME", Path.home() / "Library/Android/sdk"))
    tools = sorted((sdk / "build-tools").glob("*/aapt"))
    if not tools:
        sys.exit("aapt not found under $ANDROID_HOME/build-tools")
    return str(tools[-1])


def apk_package(apk: Path) -> str:
    line = sh([aapt(), "dump", "badging", str(apk)]).stdout.splitlines()[0]
    return line.split("name='")[1].split("'")[0] if "name='" in line else ""


def adb_online() -> list[str]:
    if not shutil.which("adb"):
        return []
    lines = sh(["adb", "devices"], check=False).stdout.splitlines()[1:]
    return [l.split()[0] for l in lines if l.strip().endswith("device")]


def android_installed(device: str, package: str) -> bool:
    out = adb(device, "shell", "pm", "list", "packages", package, check=False).stdout
    return any(l.strip() == f"package:{package}" for l in out.splitlines())


def android_prepare(a, device: str, defines: list[str]) -> Path:
    flavor = ["--flavor", a.flavor] if a.flavor else []
    # flutter copies the APK to flutter-apk/ with the lowercased flavor name.
    apk = Path(f"build/app/outputs/flutter-apk/app-{a.flavor.lower() + '-' if a.flavor else ''}profile.apk")

    top = adb(device, "shell", "dumpsys", "activity", "activities", check=False).stdout
    resumed = next((l.strip() for l in top.splitlines() if "topResumedActivity" in l or "mResumedActivity" in l), "?")
    awake = adb(device, "shell", "dumpsys", "power", check=False).stdout
    wake = next((l.strip() for l in awake.splitlines() if "mWakefulness=" in l), "?")
    print(f"device {device}: {wake}; front: {resumed}")
    if a.package not in resumed and "launcher" not in resumed.lower():
        print("WARNING: another app is in front. If it is a Flutter app, drive may attach to it: close it.")
    if "Asleep" in wake or "Dozing" in wake:
        sys.exit("screen is off: unlock the device and keep it untouched during the take")

    if not a.no_build:
        build = ["flutter", "build", "apk", "--profile", *flavor, f"--target={a.target}", *defines]
        print("build:", " ".join(build), flush=True)
        sh(build, capture=True)

    pkg = apk_package(apk)
    if pkg != a.package:
        sys.exit(f"REFUSED: {apk} is '{pkg}', expected '{a.package}'. Is {a.id_define.split('=')[0]} wired to "
                 "applicationIdSuffix in android/app/build.gradle(.kts)? Nothing was installed.")

    adb(device, "shell", "am", "force-stop", a.package, check=False)
    local = hashlib.sha256(apk.read_bytes()).hexdigest()
    path = adb(device, "shell", "pm", "path", a.package, check=False).stdout.strip().removeprefix("package:")
    remote = adb(device, "shell", "sha256sum", path, check=False).stdout.split(" ")[0].strip() if path else ""
    if remote == local:
        print(f"install {a.package}: same APK already on the device")
    else:
        print(f"install {a.package}: accept the install on the device if it asks", flush=True)
        r = adb(device, "install", "-r", str(apk), check=False)
        if "Success" not in r.stdout:
            sys.exit(f"adb install failed: {(r.stdout + r.stderr).strip()[-400:]}")
    return apk


# ---------------------------------------------------------------- iOS

def devicectl_json(*args: str) -> dict:
    with tempfile.NamedTemporaryFile(suffix=".json", delete=False) as f:
        out = Path(f.name)
    try:
        r = sh(["xcrun", "devicectl", *args, "--json-output", str(out)], check=False)
        if r.returncode != 0 or not out.exists() or out.stat().st_size == 0:
            return {}
        return json.loads(out.read_text())
    finally:
        out.unlink(missing_ok=True)


def ios_devices() -> list[str]:
    if sys.platform != "darwin":
        return []
    d = devicectl_json("list", "devices")
    ids = []
    for dev in d.get("result", {}).get("devices", []):
        hw = dev.get("hardwareProperties", {})
        if hw.get("reality") == "physical" and dev.get("connectionProperties", {}).get("tunnelState") != "unavailable":
            ids += [hw.get("udid", ""), dev.get("identifier", "")]
    return [i for i in ids if i]


def ios_installed(device: str, bundle: str) -> bool:
    d = devicectl_json("device", "info", "apps", "--device", device, "--bundle-id", bundle)
    return any(app.get("bundleIdentifier") == bundle for app in d.get("result", {}).get("apps", []))


def ios_terminate(device: str, bundle: str) -> None:
    apps = devicectl_json("device", "info", "apps", "--device", device, "--bundle-id", bundle)
    urls = [app.get("url", "") for app in apps.get("result", {}).get("apps", [])]
    if not urls or not urls[0]:
        return
    procs = devicectl_json("device", "info", "processes", "--device", device)
    for proc in procs.get("result", {}).get("runningProcesses", []):
        if proc.get("executable", "").startswith(urls[0].rstrip("/") + "/"):
            sh(["xcrun", "devicectl", "device", "process", "terminate", "--device", device,
                "--pid", str(proc.get("processIdentifier"))], check=False)


def ios_xcode_args(a) -> list[str]:
    """Workspace, scheme, configuration and destination shared by build and lookup.

    No custom derived-data path: Xcode's default DerivedData folder for this workspace
    is reused by every build (flutter's included), so the app is never built
    into a second copy inside the checkout.
    """
    scheme = a.flavor or "Runner"
    config = f"Profile-{a.flavor}" if a.flavor else "Profile"
    return ["-workspace", "Runner.xcworkspace", "-scheme", scheme, "-configuration", config,
            "-destination", "generic/platform=iOS"]


def ios_app_path(a) -> Path:
    """Runner.app in Xcode's default DerivedData, as Xcode itself reports it."""
    out = sh(["xcodebuild", *ios_xcode_args(a), "-showBuildSettings", "-json"], cwd="ios").stdout
    for target in json.loads(out):
        settings = target.get("buildSettings", {})
        if settings.get("WRAPPER_NAME", "").endswith(".app"):
            return Path(settings["BUILT_PRODUCTS_DIR"]) / settings["WRAPPER_NAME"]
    sys.exit("xcodebuild -showBuildSettings reported no .app target for Runner")


def ios_prepare(a, device: str, defines: list[str]) -> Path:
    lock = devicectl_json("device", "info", "lockState", "--device", device).get("result", {})
    if lock.get("passcodeRequired"):
        sys.exit("iPhone is locked: unlock it and keep it untouched during the take")
    procs = devicectl_json("device", "info", "processes", "--device", device)
    apps = sorted({Path(p.get("executable", "")).name for p in procs.get("result", {}).get("runningProcesses", [])
                   if "/Bundle/Application/" in p.get("executable", "") and ".appex/" not in p.get("executable", "")})
    print(f"device {device}: unlocked; user apps running: {', '.join(apps) or 'none'}")
    print("  (close other Flutter apps; keep the phone on the charger only if every take is on the charger)")

    if not a.no_build:
        flavor = ["--flavor", a.flavor] if a.flavor else []
        cfg = ["flutter", "build", "ios", "--profile", "--config-only", *flavor, f"--target={a.target}", *defines]
        print("config:", " ".join(cfg), flush=True)
        sh(cfg)
        settings = [f"PRODUCT_BUNDLE_IDENTIFIER={a.package}"]
        if a.team:
            settings.append(f"DEVELOPMENT_TEAM={a.team}")
        if not a.keep_entitlements:
            settings.append("CODE_SIGN_ENTITLEMENTS=")
        log = Path(a.out) / f"{a.tag}.xcodebuild.log"
        xb = ["xcodebuild", *ios_xcode_args(a), "-allowProvisioningUpdates", *settings, "build"]
        print("xcodebuild:", " ".join(xb), flush=True)
        with log.open("w") as f:
            rc = subprocess.run(xb, cwd="ios", stdout=f, stderr=subprocess.STDOUT).returncode
        if rc != 0:
            errs = [l for l in log.read_text(errors="replace").splitlines() if "error:" in l or ": Error:" in l]
            sys.exit("xcodebuild FAILED (log " + str(log) + "):\n  " + "\n  ".join(errs[:8]) +
                     "\nSigning errors: pass --team <id> of a team with a development certificate on this Mac.")

    app = ios_app_path(a)
    if not app.exists():
        sys.exit(f"no app at {app}")
    bundle = sh(["/usr/libexec/PlistBuddy", "-c", "Print :CFBundleIdentifier", str(app / "Info.plist")]).stdout.strip()
    if bundle != a.package:
        sys.exit(f"REFUSED: {app} is '{bundle}', expected '{a.package}'. Nothing was installed.")

    print(f"install {a.package}", flush=True)
    sh(["xcrun", "devicectl", "device", "install", "app", "--device", device, str(app)])
    return app


def ios_restore_config(a) -> None:
    flavor = ["--flavor", a.flavor] if a.flavor else []
    r = sh(["flutter", "build", "ios", "--config-only", *flavor], check=False)
    if r.returncode != 0:
        print("WARNING: could not restore ios/Flutter/Generated.xcconfig: run `flutter build ios --config-only` "
              "before building from Xcode (it still points at the take).")


# ---------------------------------------------------------------- main

def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--device", help="adb serial (Android) or devicectl id/UDID (iPhone)")
    p.add_argument("--package", required=True, help="expected id of the perf build (Android package / iOS bundle id)")
    p.add_argument("--real-package", help="the owner's real app id: must differ, must survive the run")
    p.add_argument("--target", default="integration_test/perf_take_test.dart")
    p.add_argument("--driver", default="test_driver/perf_driver.dart")
    p.add_argument("--define", action="append", default=[], help="K=V, repeatable")
    p.add_argument("--id-define", default="PERF_CAPTURE=true", help="Android: define that switches the app id suffix")
    p.add_argument("--flavor", help="product flavor (Android flavor / iOS scheme with Profile-<flavor> config)")
    p.add_argument("--team", help="iOS: DEVELOPMENT_TEAM override for the perf build")
    p.add_argument("--keep-entitlements", action="store_true", help="iOS: keep CODE_SIGN_ENTITLEMENTS")
    p.add_argument("--power", type=int, metavar="SECONDS",
                   help="iOS: instead of driving, launch the take under Instruments' Power Profiler (+ os_log) "
                        "for SECONDS (the take's length + ~15 s), then print power_report.py")
    p.add_argument("--tag", default="take")
    p.add_argument("--out", default="build/perf")
    p.add_argument("--no-build", action="store_true", help="reuse the last build (still id-checked)")
    a = p.parse_args()

    if not Path("pubspec.yaml").exists():
        sys.exit("run from the Flutter app root")
    if a.real_package and a.real_package == a.package:
        sys.exit("REFUSED: --package equals --real-package")

    android, ios = adb_online(), ios_devices()
    if a.device:
        device = a.device
        if device in android:
            platform = "android"
        elif device in ios:
            platform = "ios"
        else:
            sys.exit(f"device {device} not online; adb: {android}; iOS: {ios}")
    else:
        everything = [(d, "android") for d in android] + [(d, "ios") for d in ios[::2]]
        if len(everything) != 1:
            sys.exit(f"pass --device (adb: {android}; iOS: {ios[::2]})")
        device, platform = everything[0]

    defines = [f"--dart-define={a.id_define}", *[f"--dart-define={d}" for d in a.define]]
    flavor = ["--flavor", a.flavor] if a.flavor else []
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    is_installed = ios_installed if platform == "ios" else android_installed
    real_before = is_installed(device, a.real_package) if a.real_package else None

    if a.power and platform != "ios":
        sys.exit("--power is iOS only (xctrace); on Android use the frame report")
    binary = ios_prepare(a, device, defines) if platform == "ios" else android_prepare(a, device, defines)

    if a.power:
        trace = out / f"{a.tag}.trace"
        shutil.rmtree(trace, ignore_errors=True)
        ios_terminate(device, a.package)  # a leftover take would be foregrounded, not restarted
        rec = ["xcrun", "xctrace", "record", "--template", "Power Profiler", "--instrument", "os_log",
               "--device", device, "--time-limit", f"{a.power}s", "--output", str(trace),
               "--launch", "--", a.package]
        print("power:", " ".join(rec), flush=True)
        r = sh(rec, check=False)
        ios_restore_config(a)
        if not trace.exists():
            sys.exit(f"xctrace produced no trace:\n{(r.stdout + r.stderr)[-1500:]}")
        rc = subprocess.run([sys.executable, str(HERE / "power_report.py"), str(trace)]).returncode
        sys.exit(rc)

    # 5. drive
    resp = Path("build/integration_response_data.json")
    resp.unlink(missing_ok=True)
    started = time.time()
    log = out / f"{a.tag}.log"
    cmd = ["flutter", "drive", "--profile", *flavor, "--no-dds", "-d", device,
           f"--use-application-binary={binary}", "--keep-app-running",
           f"--driver={a.driver}", f"--target={a.target}", *defines]
    print("drive:", " ".join(cmd), flush=True)
    with log.open("w") as f:
        rc = subprocess.run(cmd, stdout=f, stderr=subprocess.STDOUT, text=True).returncode
    text = log.read_text(errors="replace")
    passed = "All tests passed" in text
    print(f"take: {'PASSED' if passed else 'FAILED'} (exit {rc}); log {log}")
    if not passed:
        for line in text.splitlines():
            if "flutter" in line and any(k in line for k in ("Exception", "Error", "fail", "timed out")):
                print("  ", line[:240])
    if platform == "ios":
        ios_restore_config(a)

    # 6. results
    if a.real_package and real_before and not is_installed(device, a.real_package):
        print(f"WARNING: {a.real_package} was installed before the run and is GONE now. Tell the owner.")
    if not resp.exists() or resp.stat().st_size < 10 or resp.stat().st_mtime < started:
        sys.exit("no fresh report data (the take failed before probe.finish(), drive attached to another app, "
                 "or another run in this checkout wrote build/integration_response_data.json)")
    dst = out / f"{a.tag}.json"
    shutil.copy(resp, dst)
    print(f"report: {dst}\n")
    subprocess.run([sys.executable, str(HERE / "perf_report.py"), str(dst)])
    sys.exit(0 if passed else 1)


if __name__ == "__main__":
    main()
