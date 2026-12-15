import json
import subprocess

import compare


def film(tmp_path, name, secs=4.0):
    out = tmp_path / f"{name}.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s=320x180:r=60:d={secs}",
                    "-f", "lavfi", "-i", f"sine=f=440:d={secs}:sample_rate=48000",
                    "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac", "-shortest", str(out)], check=True)
    return out


def side(tmp_path, name, edl=None, sections=None, offsets=None):
    d = tmp_path / name
    (d / "clips").mkdir(parents=True)
    (d / "edl.json").write_text(json.dumps(edl or {"sections": [{"id": "a", "dur": 240}], "regions": [], "hits": []}))
    (d / "sections.json").write_text(json.dumps(sections or [{"id": "a", "bars": 2}]))
    for tag, off in (offsets or {"t": 10.0}).items():
        (d / "clips" / f"{tag}.json").write_text(json.dumps({"offset": off}))
    return d


def run(m, n, mf, nf):
    return compare.compare(mf, nf, master_edl=m / "edl.json", new_edl=n / "edl.json",
                           master_sections=m / "sections.json", new_sections=n / "sections.json",
                           master_sync=m / "clips", new_sync=n / "clips")


def test_compare_identical(tmp_path):
    f = film(tmp_path, "a")
    m = side(tmp_path, "m")
    assert run(m, m, f, f) == []


def test_compare_duration_off(tmp_path):
    m = side(tmp_path, "m")
    errs = run(m, m, film(tmp_path, "a", 4.0), film(tmp_path, "b", 4.0 + 2 / 60))
    assert any("duration" in e for e in errs)


def test_compare_edl_diff(tmp_path):
    f = film(tmp_path, "a")
    m = side(tmp_path, "m")
    n = side(tmp_path, "n", edl={"sections": [{"id": "a", "dur": 300}], "regions": [], "hits": []})
    assert any("edl" in e for e in run(m, n, f, f))


def test_compare_sync_offset(tmp_path):
    f = film(tmp_path, "a")
    m = side(tmp_path, "m")
    n = side(tmp_path, "n", offsets={"t": 10.05})
    assert any("offset" in e for e in run(m, n, f, f))


def test_compare_picture_differs(tmp_path):
    m = side(tmp_path, "m")
    a = film(tmp_path, "a")
    b = tmp_path / "b.mp4"
    subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", str(a), "-vf", "negate", "-c:a", "copy", str(b)], check=True)
    assert any("PSNR" in e for e in run(m, m, a, b))
