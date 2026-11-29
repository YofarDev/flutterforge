#!/usr/bin/env python3
"""Per-phase CPU / power report from an iOS Instruments trace of a perf take.

    uv run power_report.py build/perf/power_high.trace [--process Runner]
    uv run power_report.py a.trace b.trace            # compare two takes

The trace comes from `perf_run.py --power` (xctrace `Power Profiler`
template + the `os_log` instrument, the take launched without the driver).
Phases are cut at the probe's `PERF_MARK <phase>` log lines, so the table
lines up with the frame report of a driven take of the same build.

Columns per phase:
  s        seconds in the phase
  cpu%     mean CPU of the app process (100 = one core busy)
  cpuImp   mean CPU power impact (Instruments' unitless 0..~20 scale)
  gpuImp   mean GPU power impact
  dispImp  mean display power impact (brightness dominated: keep it fixed)
plus the device's thermal states over the take.
"""

from __future__ import annotations

import argparse
import subprocess
import sys
import xml.etree.ElementTree as ET
from bisect import bisect_right
from pathlib import Path


def export(trace: Path, schema: str) -> ET.Element | None:
    xp = f'/trace-toc/run[@number="1"]/data/table[@schema="{schema}"]'
    r = subprocess.run(["xcrun", "xctrace", "export", "--input", str(trace), "--xpath", xp],
                       capture_output=True, text=True)
    if r.returncode != 0 or "<row" not in r.stdout:
        return None
    return ET.fromstring(r.stdout)


def rows(root: ET.Element | None) -> list[dict[str, ET.Element]]:
    """Rows as {mnemonic: element}, with xctrace's id/ref de-duplication resolved."""
    if root is None:
        return []
    by_id: dict[str, ET.Element] = {}
    for el in root.iter():
        if "id" in el.attrib:
            by_id[el.attrib["id"]] = el
    cols = [c.findtext("mnemonic") for c in root.iter("col")]
    out = []
    for row in root.iter("row"):
        cells = [by_id.get(c.attrib["ref"], c) if "ref" in c.attrib else c for c in row]
        out.append(dict(zip(cols, cells)))
    return out


def num(el: ET.Element | None) -> float:
    if el is None or el.text is None:
        return 0.0
    try:
        return float(el.text)
    except ValueError:
        return 0.0


def fmt(el: ET.Element | None) -> str:
    return "" if el is None else el.attrib.get("fmt", el.text or "")


def pid_of(row: dict[str, ET.Element]) -> str:
    proc = row.get("process")
    if proc is None:
        return ""
    pid = proc.find("pid")
    return (pid.text or "") if pid is not None else ""


def analyse(trace: Path, process: str) -> dict:
    marks: list[tuple[float, str]] = []
    pid = ""
    for r in rows(export(trace, "os-log")):
        msg = fmt(r.get("message"))
        if "PERF_MARK " in msg and process in fmt(r.get("process")) + " " + msg:
            pid = pid or pid_of(r)
            phase = msg.split("PERF_MARK ", 1)[1].strip()
            t = num(r.get("time")) / 1e9
            if not marks or marks[-1][1] != phase:
                marks.append((t, phase))
    if not marks:
        sys.exit(f"{trace}: no PERF_MARK lines (was the os_log instrument recorded? does the probe log marks?)")
    starts = [t for t, _ in marks]

    def phase_at(t: float) -> str | None:
        i = bisect_right(starts, t) - 1
        if i < 0 or marks[i][1] == "_finish":
            return None
        return marks[i][1]

    stats: dict[str, dict[str, float]] = {}
    for _, p in marks:
        if p != "_finish":
            stats.setdefault(p, {"cpu": 0, "n": 0, "cpuImp": 0, "gpuImp": 0, "dispImp": 0, "w": 0})

    for r in rows(export(trace, "ProcessCPUUsage")):
        if pid_of(r) != pid:
            continue
        p = phase_at(num(r.get("start")) / 1e9)
        if p:
            stats[p]["cpu"] += num(r.get("cpu-usage"))
            stats[p]["n"] += 1

    for r in rows(export(trace, "ProcessSubsystemPowerImpact")):
        if pid_of(r) != pid:
            continue
        start, dur = num(r.get("start")) / 1e9, num(r.get("duration")) / 1e9
        p = phase_at(start + dur / 2)
        if p and dur > 0:
            s = stats[p]
            s["cpuImp"] += num(r.get("cpu-impact")) * dur
            s["gpuImp"] += num(r.get("gpu-impact")) * dur
            s["dispImp"] += num(r.get("display-impact")) * dur
            s["w"] += dur

    ends = starts[1:] + [starts[-1]]
    secs: dict[str, float] = {}
    for (t, p), e in zip(marks, ends):
        if p != "_finish":
            secs[p] = secs.get(p, 0) + (e - t)

    thermal = sorted({fmt(r.get("thermal-state")) or fmt(r.get("state"))
                      for r in rows(export(trace, "device-thermal-state-intervals"))} - {""})
    table = {}
    for p, s in stats.items():
        w = s["w"] or 1
        table[p] = {
            "s": secs.get(p, 0),
            "cpu%": s["cpu"] / s["n"] if s["n"] else 0,
            "cpuImp": s["cpuImp"] / w,
            "gpuImp": s["gpuImp"] / w,
            "dispImp": s["dispImp"] / w,
        }
    total_w = sum(stats[p]["w"] for p in stats) or 1
    total_n = sum(stats[p]["n"] for p in stats) or 1
    table["ALL"] = {
        "s": sum(secs.values()),
        "cpu%": sum(stats[p]["cpu"] for p in stats) / total_n,
        "cpuImp": sum(stats[p]["cpuImp"] for p in stats) / total_w,
        "gpuImp": sum(stats[p]["gpuImp"] for p in stats) / total_w,
        "dispImp": sum(stats[p]["dispImp"] for p in stats) / total_w,
    }
    return {"table": table, "thermal": thermal, "finished": marks[-1][1] == "_finish"}


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("traces", nargs="+", type=Path)
    ap.add_argument("--process", default="", help="substring of the process shown in the trace, when several log marks")
    a = ap.parse_args()
    res = [(t.stem, analyse(t, a.process)) for t in a.traces]
    cols = ["s", "cpu%", "cpuImp", "gpuImp", "dispImp"]
    phases: list[str] = []
    for _, r in res:
        phases += [p for p in r["table"] if p not in phases and p != "ALL"]
    phases.append("ALL")
    print("== power per phase (" + ", ".join(cols) + ")")
    for name, r in res:
        print(f"  {name}: thermal {', '.join(r['thermal']) or '?'}"
              f"{'' if r['finished'] else '  WARNING: no _finish mark (take did not end in the trace window)'}")
    print(f"{'phase':<22}" + "".join(f"{name[:30]:>34}" for name, _ in res))
    for p in phases:
        line = f"{p:<22}"
        for _, r in res:
            v = r["table"].get(p)
            line += ("".join(f"{v[c]:>6.1f}" + ("" if i == len(cols) - 1 else " ") for i, c in enumerate(cols))
                     if v else " " * 34).rjust(34)
        print(line)


if __name__ == "__main__":
    main()
