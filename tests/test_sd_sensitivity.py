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
    calls, checked = [], []
    _fake_git(run, monkeypatch, calls=calls)
    # tmp_path may lie inside the checkout (pytest --basetemp=tmp/...), which the real check
    # refuses; here it records what it was asked, and the next test runs the real one
    monkeypatch.setattr(run.sandbox, "check_workdir", checked.append)
    assert run.main(tmp_path, "w10p0_l2p00", ["5e+19", "2e+20"]) == 0
    assert checked == [(tmp_path / "w10p0_l2p00" / p).resolve() for p in ("5e+19", "2e+20")]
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
    same = {"commit": "c0ffee", "image": "other-image", "gid": "w10p0_l2p00", "peak": "2e+20"}
    pins.write_text(json.dumps(same), "utf-8")  # only the image differs
    assert run.main(tmp_path, "w10p0_l2p00", ["2e+20"]) == 2 and calls == []


def test_workdir_inside_the_checkout_is_refused_first(monkeypatch, capsys):
    """A work directory tools/sandbox-run would refuse is refused before pins.json is written."""
    import shutil

    run = _load("run")
    calls = []
    _fake_git(run, monkeypatch, calls=calls)
    work = REPO_ROOT / "tmp" / "sd-sensitivity-test-inside"
    shutil.rmtree(work, ignore_errors=True)
    try:
        assert run.main(work, "w10p0_l0p50", ["1e+20"]) == 2
        assert calls == [] and not work.exists()
        assert "1e+20" in capsys.readouterr().err
    finally:  # a regressed check must not leave files that fail every later run
        shutil.rmtree(work, ignore_errors=True)


def _result(gid, peak, w=10.0):
    return {"gid": gid, "sd_peak_cm3": peak, "vg": [5.0, 0.0, -5.0], "w_um": w,
            "cgg_ff_per_um": [1.0, 0.5, 1.5], "sd_straggle_um": 0.04, "poly_bias_nm": 61.0,
            "calibration_sha256": "cal", "edge_fit": {"delta_nm": 61.0}}  # fmt: skip


def _workdir(tmp_path, gid, commits, images=("img",) * 3):
    for peak, commit, image in zip((5e19, 1e20, 2e20), commits, images, strict=True):
        d = tmp_path / gid / repr(peak)
        d.mkdir(parents=True)
        (d / "result.json").write_text(json.dumps(_result(gid, peak)), "utf-8")
        (d / "pins.json").write_text(json.dumps(
            {"commit": commit, "image": image, "gid": gid, "peak": repr(peak)}), "utf-8")  # fmt: skip


def _head() -> str:
    return subprocess.run(["git", "rev-parse", "HEAD"], cwd=REPO_ROOT, check=True,
                          capture_output=True, text=True).stdout.strip()  # fmt: skip


def test_record(tmp_path):
    """The record holds each peak's curve as total Cgg (fF), its straggle and its parameters, and
    pins the commit's plugin, scripts, process file and selected mesh by sha256."""
    rec_mod, head = _load("record"), _head()
    _workdir(tmp_path, "w10p0_l0p50", (head,) * 3)
    out = tmp_path / "rec.json"
    assert rec_mod.main(tmp_path, "w10p0_l0p50", out) == 0
    rec = json.loads(out.read_text("utf-8"))
    assert set(rec) == {"device", "gid", "params", "commit", "image", "pins", "peaks"}
    assert (rec["device"], rec["gid"], rec["commit"], rec["image"]) == (
        "pfet_05v0", "w10p0_l0p50", head, "img")  # fmt: skip
    assert set(rec["peaks"]) == {"5e+19", "1e+20", "2e+20"}
    p = rec["peaks"]["5e+19"]
    assert p["cgg_total_ff"] == [10.0, 5.0, 15.0] and p["vg"] == [5.0, 0.0, -5.0]
    assert (p["sd_straggle_um"], p["poly_bias_nm"], p["calibration_sha256"]) == (0.04, 61.0, "cal")
    assert p["edge_fit"] == {"delta_nm": 61.0}
    want = {path: hashlib.sha256(subprocess.run(["git", "show", f"{head}:{path}"], cwd=REPO_ROOT,
            check=True, capture_output=True).stdout).hexdigest()
            for path in (*rec_mod.SCRIPTS, *rec_mod.INPUTS)}  # fmt: skip
    assert rec["pins"]["sha256"] == want
    assert set(want) == {"experiments/sd-sensitivity/variant.py", "experiments/sd-sensitivity/run.py",
                         "data/process/pfet_05v0.toml",
                         "results/tcad/meshconv/moscap2d/pfet_05v0/selected.json"}  # fmt: skip
    prov = json.loads((REPO_ROOT / "results/tcad/moscap2d/provenance.json").read_text("utf-8"))
    assert rec["pins"]["generator_sha256"] == prov["generator_sha256"]
    assert len(rec["pins"]["gplugins_commit"]) == 40


def _refused(rec_mod, tmp_path, name, why, capsys):
    out = tmp_path / f"{name}.json"
    assert rec_mod.main(tmp_path / name, "w10p0_l0p50", out) == 1
    assert why in capsys.readouterr().err
    assert not out.exists()


def test_record_refuses_mixed_misplaced_partial_or_unfitted_runs(tmp_path, capsys):
    rec_mod, head, gid = _load("record"), _head(), "w10p0_l0p50"
    _workdir(tmp_path / "commits", gid, (head, head, "0" * 40))
    _refused(rec_mod, tmp_path, "commits", "different commits or images", capsys)
    _workdir(tmp_path / "images", gid, (head,) * 3, images=("img", "img", "other"))
    _refused(rec_mod, tmp_path, "images", "different commits or images", capsys)
    _workdir(tmp_path / "result", gid, (head,) * 3)
    (tmp_path / "result" / gid / "5e+19" / "result.json").write_text(
        json.dumps(_result(gid, 2e20)), "utf-8")  # fmt: skip
    _refused(rec_mod, tmp_path, "result", "another run", capsys)
    _workdir(tmp_path / "pins", gid, (head,) * 3)
    pins = tmp_path / "pins" / gid / "5e+19" / "pins.json"
    pins.write_text(json.dumps({"commit": head, "image": "img", "gid": gid, "peak": "2e+20"}),
                    "utf-8")  # fmt: skip
    _refused(rec_mod, tmp_path, "pins", "another run", capsys)
    _workdir(tmp_path / "partial", gid, (head,) * 3)
    for f in (tmp_path / "partial" / gid / "2e+20").iterdir():
        f.unlink()
    _refused(rec_mod, tmp_path, "partial", "a record needs", capsys)
    _workdir(tmp_path / "unfitted", gid, (head,) * 3)
    r = _result(gid, 1e20) | {"edge_fit": None}
    (tmp_path / "unfitted" / gid / "1e+20" / "result.json").write_text(json.dumps(r), "utf-8")
    _refused(rec_mod, tmp_path, "unfitted", "without the fitted poly length bias", capsys)


def test_variant_builds_the_committed_cell_at_one_peak(tmp_path, monkeypatch):
    """variant.run asks for the calibrated values with the fitted bias, builds the cell of the
    geometry with both source/drain parts at the given peak, and sweeps it QS with the source and
    drain on the selected 2D mesh, over polarity times U_GRID, resuming from its state."""
    from types import SimpleNamespace

    from gf180tcad.tcad import meshconv

    v = _load("variant")
    seen = {}
    proc = SimpleNamespace(polarity="p", values=lambda: {"poly_bias_nm": 61.0})
    monkeypatch.setattr(v, "load_params_2d",
                        lambda dev, params: seen.setdefault("params", (dev, params))
                        and (proc, "cal", {"delta_nm": 61.0}))  # fmt: skip
    monkeypatch.setattr(v, "geometry_of", lambda dev, gid: ("geom", dev, gid))
    monkeypatch.setattr(v.st, "cell", lambda dev, g: ("cell", dev, g))

    xs = SimpleNamespace(sd_straggle_um=0.04)

    def build(p, cell, **kw):
        seen["build"] = (p, cell, kw)
        return xs

    monkeypatch.setattr(v.st, "build", build)

    def simulate(p, geometry, **kw):
        seen["simulate"] = (p, geometry, kw)
        return "cv"

    monkeypatch.setattr(v.moscap2d, "simulate", simulate)
    monkeypatch.setattr(v.moscap2d, "to_dict", lambda cv: {"cv": cv})
    d = v.run("w10p0_l2p00", 2e20, tmp_path)
    assert seen["params"] == ("pfet_05v0", "calibrated")
    p, cell, kw = seen["build"]
    assert p is proc and cell == ("cell", "pfet_05v0", ("geom", "pfet_05v0", "w10p0_l2p00"))
    assert kw == {"with_sd": True, "sd_peak_cm3": 2e20}
    p, geometry, kw = seen["simulate"]
    assert p is proc and geometry is None
    assert kw["structure"] is xs  # the cross-section built at the peak, not one at 1e20
    assert kw["vg"] == tuple(-u + 0.0 for u in v.U_GRID)  # the pfet: Vg = -u
    assert (kw["with_sd"], kw["method"]) == (True, "qs")
    assert kw["mesh"] == meshconv.selected_spec("pfet_05v0", 2)
    assert kw["state_dir"] == tmp_path / "state_qs"
    assert (d["gid"], d["sd_peak_cm3"], d["sd_straggle_um"], d["poly_bias_nm"]) == (
        "w10p0_l2p00", 2e20, 0.04, 61.0)  # fmt: skip
    assert (d["calibration_sha256"], d["edge_fit"]) == ("cal", {"delta_nm": 61.0})


def test_grid_is_on_the_2d_jobs_grid():
    """Every bias of U_GRID is a bias of the committed 2D cells' sweep (CV_VG), so the 1e20 run
    can be compared with the committed cell at each of them."""
    assert set(_load("variant").U_GRID) <= set(process.CV_VG)
