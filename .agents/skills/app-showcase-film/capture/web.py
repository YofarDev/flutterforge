"""Run a replay-only web harness in a fresh versioned take."""
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / sub) for sub in ("pipeline", "qa")]
import check_take
import filmcfg
import sync
import takes


def record(cfg, tag, run, extra):
    values = {"repo": str(cfg.repo_root), "tag": tag, "run": run or tag, "out": str(cfg.cap / tag)}
    cmd = [s.format(**values) for s in cfg.raw["capture"]["harness"]]
    modes = [a.split("=", 1)[1] if "=" in a else next(iter(cmd[i+1:]), "")
             for i, a in enumerate(cmd) if a == "--mode" or a.startswith("--mode=")]
    if modes != ["replay"]:
        raise SystemExit("use --mode replay in capture.harness")
    subprocess.run(cmd, check=True, cwd=cfg.repo_root)
    sync.main(cfg, tag)
    errors = check_take.check(cfg, tag)
    for error in errors:
        print(error)
    return int(bool(errors))


if __name__ == "__main__":
    cfg, ns = filmcfg.cli(__doc__, ("tag", "opt_run"))
    sys.exit(takes.capture(cfg, ns.tag, ns.opt_run, [], "web-headless", record))
