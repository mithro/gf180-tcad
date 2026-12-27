# SPDX-License-Identifier: Apache-2.0
"""The source/drain-peak harness of issue #203 (experiments/sd-sensitivity/), without the sandbox:
its cells, peaks and grid; run.py's argument checks, refusal of a changed checkout, sandbox call,
pins and resume; record.py's record and pins."""

import ast
import hashlib
import importlib.util
import json
import subprocess

import pytest

from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import image_ref, process
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

HERE = REPO_ROOT / "experiments" / "sd-sensitivity"


def _load(name: str):
    spec = importlib.util.spec_from_file_location(f"sd_sensitivity_{name}", HERE / f"{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _driver_vg21() -> tuple[float, ...]:
    """The 2D test driver's VG21, read without importing the driver (it needs the TCAD image)."""
    tree = ast.parse((REPO_ROOT / "tests" / "tcad" / "moscap2d_driver.py").read_text("utf-8"))
    node = next(n for n in tree.body if isinstance(n, ast.Assign)
                and [t.id for t in n.targets] == ["VG21"])  # fmt: skip
    return eval(compile(ast.Expression(node.value), "VG21", "eval"))  # a literal comprehension


def test_cells_peaks_and_grid():
    """The cells are calibrated pfet cells, the peaks the process file's and a factor of 2 either
    side, and the grid the 2D test driver's."""
    v = _load("variant")
    cells = {p.name for p in (REPO_ROOT / "results/tcad/moscap2d/pfet_05v0/calibrated").iterdir()}
    assert v.DEVICE == "pfet_05v0" and set(v.GIDS) <= cells
    peak = process.load(v.DEVICE).values()["sd_peak_cm3"]
    assert v.PEAKS == (peak / 2, peak, peak * 2)
    assert v.U_GRID == _driver_vg21()


@pytest.mark.parametrize(("gid", "peaks", "why"), [
    ("w10p0_l0p70", ["1e+20"], "unknown geometry"),
    ("w10p0_l0p50", ["3e+20"], "unknown peak 3e+20"),
    ("w10p0_l0p50", ["1e20"], "unknown peak 1e20"),
    ("w10p0_l0p50", [], "no peak given"),
])  # fmt: skip
def test_bad_arguments_run_nothing(tmp_path, monkeypatch, capsys, gid, peaks, why):
    """A bad geometry or peak returns 2 before git or the sandbox is called."""
    run = _load("run")
    monkeypatch.setattr(run.subprocess, "run", lambda *a, **k: pytest.fail(f"called {a}"))
    assert run.main(tmp_path, gid, peaks) == 2
    assert why in capsys.readouterr().err


def _fake_git(run, monkeypatch, status="", calls=None):
    real = subprocess.run

    def fake(cmd, **kw):
        if cmd[-2:] == ["status", "--porcelain"]:
            return subprocess.CompletedProcess(cmd, 0, status, "")
        if cmd[-2:] == ["rev-parse", "HEAD"]:
            return subprocess.CompletedProcess(cmd, 0, "c0ffee\n", "")
        if calls is not None and str(cmd[0]).endswith("sandbox-run"):
            calls.append(cmd)
            return subprocess.CompletedProcess(cmd, 0)
        return real(cmd, **kw)

    monkeypatch.setattr(run.subprocess, "run", fake)


def test_refuses_a_changed_checkout(tmp_path, monkeypatch, capsys):
    run = _load("run")
    calls = []
    _fake_git(run, monkeypatch, status=" M experiments/sd-sensitivity/run.py\n", calls=calls)
    assert run.main(tmp_path, "w10p0_l0p50", ["1e+20"]) == 2
    assert calls == [] and "uncommitted changes" in capsys.readouterr().err


def test_sandbox_call_pins_and_resume(tmp_path, monkeypatch):
    """Each peak runs variant.py in the 2D results image with a 2D job's memory and CPUs, in
    WORKDIR/GID/PEAK, with its pins written; a finished peak is skipped; a peak begun under
    other pins is not resumed."""
    run = _load("run")
    calls = []
    _fake_git(run, monkeypatch, calls=calls)
    assert run.main(tmp_path, "w10p0_l2p00", ["5e+19", "2e+20"]) == 0
    image = image_ref(job_image(2, None))
    for argv, peak in zip(calls, ("5e+19", "2e+20"), strict=True):
        work = tmp_path / "w10p0_l2p00" / peak
        assert argv[1:] == ["--mem", JOB_MEM_2D, "--cpus", str(JOB_CPUS), "--image", image,
                            "--workdir", str(work.resolve()), "--", "python3",
                            "/work/src/experiments/sd-sensitivity/variant.py", "w10p0_l2p00",
                            peak, "/work/out"]  # fmt: skip
        assert json.loads((work / "pins.json").read_text("utf-8")) == {
            "commit": "c0ffee", "image": image, "gid": "w10p0_l2p00", "peak": peak}  # fmt: skip
    assert (JOB_MEM_2D, JOB_CPUS) == ("16g", 1)
    (tmp_path / "w10p0_l2p00" / "5e+19" / "result.json").write_text("{}", "utf-8")
    calls.clear()
    assert run.main(tmp_path, "w10p0_l2p00", ["5e+19"]) == 0 and calls == []
    pins = tmp_path / "w10p0_l2p00" / "2e+20" / "pins.json"
    pins.write_text(json.dumps({"commit": "other"}), "utf-8")
    assert run.main(tmp_path, "w10p0_l2p00", ["2e+20"]) == 2 and calls == []


def _result(gid, peak, w=10.0):
    return {"gid": gid, "sd_peak_cm3": peak, "vg": [5.0, 0.0, -5.0], "w_um": w,
            "cgg_ff_per_um": [1.0, 0.5, 1.5], "sd_straggle_um": 0.04, "poly_bias_nm": 61.0,
            "calibration_sha256": "cal", "edge_fit": {"delta_nm": 61.0}}  # fmt: skip


def _workdir(tmp_path, gid, commits):
    for peak, commit in zip((5e19, 1e20), commits, strict=True):
        d = tmp_path / gid / repr(peak)
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps(_result(gid, peak)), "utf-8")
        (d / "pins.json").write_text(json.dumps(
            {"commit": commit, "image": "img", "gid": gid, "peak": repr(peak)}), "utf-8")  # fmt: skip


def _head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()  # fmt: skip


def test_record(tmp_path):
    """The record holds each peak's curve as total Cgg (fF), its straggle and its parameters, and
    pins the commit's plugin, scripts, process file and selected mesh by sha256."""
    rec_mod, head = _load("record"), _head()
    _workdir(tmp_path, "w10p0_l0p50", (head, head))
    out = tmp_path / "rec.json"
    assert rec_mod.main(tmp_path, "w10p0_l0p50", out) == 0
    rec = json.loads(out.read_text("utf-8"))
    assert set(rec) == {"device", "gid", "params", "commit", "image", "pins", "peaks"}
    assert (rec["device"], rec["gid"], rec["commit"], rec["image"]) == (
        "pfet_05v0", "w10p0_l0p50", head, "img")  # fmt: skip
    assert set(rec["peaks"]) == {"5e+19", "1e+20"}
    p = rec["peaks"]["5e+19"]
    assert p["cgg_total_ff"] == [10.0, 5.0, 15.0] and p["vg"] == [5.0, 0.0, -5.0]
    assert (p["sd_straggle_um"], p["poly_bias_nm"], p["calibration_sha256"]) == (0.04, 61.0, "cal")
    assert p["edge_fit"] == {"delta_nm": 61.0}
    want = {path: hashlib.sha256(subprocess.run(["git", "show", f"{head}:{path}"], cwd=REPO_ROOT,
            check=True, capture_output=True).stdout).hexdigest()
            for path in (*rec_mod.SCRIPTS, *rec_mod.INPUTS)}  # fmt: skip
    assert rec["pins"]["sha256"] == want
    assert "data/process/pfet_05v0.toml" in want
    prov = json.loads((REPO_ROOT / "results/tcad/moscap2d/provenance.json").read_text("utf-8"))
    assert rec["pins"]["generator_sha256"] == prov["generator_sha256"]
    assert len(rec["pins"]["gplugins_commit"]) == 40


def test_record_refuses_mixed_or_misplaced_runs(tmp_path, capsys):
    rec_mod, head = _load("record"), _head()
    _workdir(tmp_path / "a", "w10p0_l0p50", (head, "0" * 40))
    assert rec_mod.main(tmp_path / "a", "w10p0_l0p50", tmp_path / "a.json") == 1
    assert "different commits" in capsys.readouterr().err
    _workdir(tmp_path / "b", "w10p0_l0p50", (head, head))
    moved = tmp_path / "b" / "w10p0_l0p50" / "5e+19" / "result.json"
    moved.write_text(json.dumps(_result("w10p0_l0p50", 2e20)), "utf-8")
    assert rec_mod.main(tmp_path / "b", "w10p0_l0p50", tmp_path / "b.json") == 1
    assert "another run" in capsys.readouterr().err
    assert not (tmp_path / "a.json").exists() and not (tmp_path / "b.json").exists()
