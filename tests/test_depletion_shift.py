# SPDX-License-Identifier: Apache-2.0
"""The depletion-shift record of issue #108 (experiments/depletion-shift/): which variants it
holds, what its runs used, its crossings computed again from its curves, and its ``committed``
variant against the committed calibrated 2D cell."""

import dataclasses
import hashlib
import importlib.util
import json
import math
import subprocess
import sys

import pytest

from gf180tcad import io
from gf180tcad.calibrate import cv as calcv
from gf180tcad.devices import DEVICES
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import calibration, calibration_file, edgefit
from gf180tcad.tcad.__main__ import geometry_of

HERE = REPO_ROOT / "experiments" / "depletion-shift"
ROOT = REPO_ROOT / "results" / "depletion-shift"
#: limitations_figures.DSHIFT_SWEPT, copied so the parametrizations below need no matplotlib at
#: collection (test_swept_cells_are_the_figure_modules checks the copy).
SWEPT = {"pfet05": ("pfet_05v0", "w10p0_l0p50"), "nfet10": ("nfet_05v0", "w10p0_l1p00"),
         "pfet10": ("pfet_05v0", "w10p0_l1p00"), "nfet20": ("nfet_05v0", "w10p0_l2p00"),
         "pfet20": ("pfet_05v0", "w10p0_l2p00"),
         "nfet16": ("nfet_05v0", "w1p6_l0p70")}  # fmt: skip
#: limitations_figures.DSHIFT_FINER_CHECKED, copied as SWEPT is.
FINER_CHECKED = ("pfet05",)
#: The swept cells whose 2D solve is a W10 cell's scaled by width (docs/limitations/moscap2d.md,
#: "W1.6/L0.7 adds no 2D information"): the W10 cell's gid and the tag of its section's figures.
WIDTH_SCALED = {"nfet16": ("w10p0_l0p70", "nfet07")}
#: The calibrated cells with no sweep of their own because their 2D solve is a swept W10 cell's
#: scaled by width: the W10 cell's gid.
COVERED = {("pfet_05v0", "w1p6_l0p70"): "w10p0_l0p70"}
CELLS = [("nfet_05v0", "w10p0_l0p60"), ("pfet_05v0", "w10p0_l0p70"), ("nfet_05v0", "w10p0_l0p70"),
         *SWEPT.values()]  # fmt: skip
#: The variants each cell's record holds.
CELL_VARIANTS = {
    ("nfet_05v0", "w1p6_l0p70"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
    ],
    ("pfet_05v0", "w10p0_l2p00"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
    ],
    ("nfet_05v0", "w10p0_l2p00"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
    ],
    ("pfet_05v0", "w10p0_l1p00"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
    ],
    ("nfet_05v0", "w10p0_l1p00"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
    ],
    ("pfet_05v0", "w10p0_l0p50"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
        "nobias@finer",
        "peak-half@finer",
        "peak-double@finer",
        "depth-shallow@finer",
        "depth-deep@finer",
        "reach-half@finer",
        "reach-double@finer",
        "nosd+nobias@finer",
    ],
    ("nfet_05v0", "w10p0_l0p60"): [
        "committed",
        "nobias",
        "nosd",
        "nosd+nobias",
        "float",
        "contacts",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
        # each swept again on the next finer mesh level (finer.py)
        "nobias@finer",
        "peak-half@finer",
        "peak-double@finer",
        "depth-shallow@finer",
        "depth-deep@finer",
        "reach-half@finer",
        "reach-double@finer",
        "nosd+nobias@finer",
    ],
    ("pfet_05v0", "w10p0_l0p70"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "float",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
        "nobias@finer",
        "peak-half@finer",
        "peak-double@finer",
        "depth-shallow@finer",
        "depth-deep@finer",
        "reach-half@finer",
        "reach-double@finer",
        "nosd+nobias@finer",
    ],
    ("nfet_05v0", "w10p0_l0p70"): [
        "committed",
        "nobias",
        "nosd+nobias",
        "float",
        "peak-half",
        "peak-double",
        "depth-shallow",
        "depth-deep",
        "reach-half",
        "reach-double",
        "nobias@finer",
        "peak-half@finer",
        "peak-double@finer",
        "depth-shallow@finer",
        "depth-deep@finer",
        "reach-half@finer",
        "reach-double@finer",
        "nosd+nobias@finer",
    ],
}


def _module(name: str):
    if name == "finer_path":
        # finer.py imports its sibling scripts by name, as it does in the sandbox
        if str(HERE) not in sys.path:
            sys.path.insert(0, str(HERE))
        name = "finer"
    spec = importlib.util.spec_from_file_location(f"depletion_shift_{name}", HERE / f"{name}.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _record(device: str, gid: str) -> dict:
    return json.loads((ROOT / f"{device}-{gid}.json").read_text("utf-8"))


def _at(commit: str, path: str) -> bytes:
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=REPO_ROOT, check=True,
                          capture_output=True).stdout  # fmt: skip


def _code(source: str) -> str:
    """The AST of ``source`` with every docstring dropped, so only code is compared."""
    import ast

    tree = ast.parse(source)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str)):  # fmt: skip
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def test_code_comparison_ignores_only_docstrings():
    assert _code('"""a"""\nx = 1\n') == _code("x = 1\n")
    assert _code("x = 1\n") != _code("x = 2\n")


def test_records_are_the_listed_cells():
    assert sorted(p.name for p in ROOT.glob("*.json")) == sorted(f"{d}-{g}.json" for d, g in CELLS)


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_record_holds_every_variant(device, gid):
    rec = _record(device, gid)
    assert (rec["device"], rec["gid"]) == (device, gid)
    variants = _module("variant").VARIANTS
    splits = _module("split").SPLITS
    doping = _module("doping").DOPING
    assert tuple(splits) == _module("record").SPLITS == _module("run").SPLITS
    assert tuple(doping) == _module("record").DOPING == _module("run").DOPING
    assert sorted(rec["variants"]) == sorted(CELL_VARIANTS[(device, gid)])
    finer = _module("record").FINER
    base = {n.removesuffix(finer) for n in rec["variants"]}
    assert base <= {*variants, *splits, *doping}
    for name, v in rec["variants"].items():
        assert v["pins"]["variant"] == name
        if name.endswith(finer):
            # the finer level's run of a variant on the selected mesh, of the same parts
            assert v["mesh_level"] == 2 and name.removesuffix(finer) in rec["variants"], name
            # the mesh is the mesh-convergence study's own spec at that level
            study = json.loads((REPO_ROOT / "results/tcad/meshconv/moscap2d" / device
                                / "report.json").read_text("utf-8"))  # fmt: skip
            assert v["mesh"] == study["levels"][v["mesh_level"]]["spec"], name
            same = rec["variants"][name.removesuffix(finer)]
            keys = ("with_bias", "with_sd", "sd_doping", "sd_contacts", "doping_change")
            assert {k: v.get(k) for k in keys} == {k: same.get(k) for k in keys}, name
            assert v["pins"]["script"] == "finer.py", name
            assert v["pins"]["base_script"] == same["pins"]["script"], name
            name = name.removesuffix(finer)
        else:
            assert "mesh_level" not in v, name
        if name in doping:
            prop, factor = doping[name]
            assert (v["doping_change"]["property"], v["doping_change"]["factor"]) == (prop, factor)
            assert v["sd_doping"] and v["sd_contacts"] and not v["with_bias"], name
        elif name in splits:
            assert (v["sd_doping"], v["sd_contacts"]) == splits[name], name
            assert not v["with_bias"] and v["with_sd"], name
        else:
            assert (v["with_bias"], v["with_sd"]) == variants[name], name
            assert v["sd_doping"] == v["sd_contacts"] == v["with_sd"], name


def test_run_picks_each_variants_script():
    run, record = _module("run"), _module("record")
    doping = _module("doping").DOPING
    for name in [*_module("variant").VARIANTS, *_module("split").SPLITS, *doping]:
        assert run.script(name) == record.script(name)
    assert run.script("float") == run.script("contacts") == "split.py"
    assert run.script("nobias") == "variant.py"
    assert {run.script(name) for name in doping} == {"doping.py"}
    for name in ("nobias@finer", "float@finer", "reach-half@finer"):
        assert run.script(name) == record.script(name) == "finer.py"
    assert run.FINER == record.FINER == _module("finer_path").SUFFIX == "@finer"


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_finer_mesh_is_the_studys_next_level(device):
    """finer.py's mesh is the mesh-convergence study's level after the selected one, as the
    study's own report gives it."""
    from gf180tcad.tcad.mesh import MeshSpec

    report = json.loads((REPO_ROOT / "results/tcad/meshconv/moscap2d" / device / "report.json")
                        .read_text("utf-8"))  # fmt: skip
    selected = report["selected"]["level"]
    spec, level = _module("finer_path").finer_spec(device)
    assert level == selected + 1
    assert spec == MeshSpec(**report["levels"][level]["spec"])


def test_finer_runs_the_base_variant_on_the_finer_mesh(monkeypatch, tmp_path):
    """finer.py sweeps VARIANT through its own script's run() (variant.py, split.py, doping.py),
    and the mesh that reaches moscap2d.simulate is the finer level's; it names the result
    VARIANT@finer with the level; leaves the scripts' mesh as it was; stops if the sweep's mesh
    is not the finer one; and refuses a name without the suffix or of no script."""
    from gf180tcad.tcad import moscap2d
    from gf180tcad.tcad import stack as st

    finer = _module("finer_path")
    spec, level = finer.finer_spec("nfet_05v0")
    seen = {}

    def simulate(proc, geometry, **kw):
        seen["mesh"] = kw["mesh"]
        return kw["mesh"]

    monkeypatch.setattr(st, "build", lambda proc, cell, **kw: "cross-section")
    monkeypatch.setattr(st, "cell", lambda device, geometry: "cell")
    # split.py edits the built cross-section's contacts or doping: its own builder, stubbed
    monkeypatch.setattr(finer.split, "cross_section", lambda *a: "cross-section")
    monkeypatch.setattr(moscap2d, "simulate", simulate)
    monkeypatch.setattr(moscap2d, "to_dict", lambda mesh: {"mesh": dataclasses.asdict(mesh)})
    ratio0 = st.LATERAL_STRAGGLE_RATIO
    try:
        for name, module in (("nobias", finer.variant), ("committed", finer.variant),
                             ("float", finer.split), ("reach-half", finer.doping)):  # fmt: skip
            seen.clear()
            d = finer.run("nfet_05v0", "w10p0_l0p60", f"{name}@finer", tmp_path)
            assert seen["mesh"] == spec != finer.meshconv.selected_spec("nfet_05v0", 2), name
            assert (d["variant"], d["mesh_level"]) == (f"{name}@finer", level)
            assert module.meshconv is finer.meshconv
            st.LATERAL_STRAGGLE_RATIO = ratio0
        # a sweep that did not get the finer mesh is refused
        monkeypatch.setattr(moscap2d, "to_dict", lambda mesh: {"mesh": {}})
        with pytest.raises(SystemExit, match="not the finer level"):
            finer.run("nfet_05v0", "w10p0_l0p60", "nobias@finer", tmp_path)
    finally:
        st.LATERAL_STRAGGLE_RATIO = ratio0
    with pytest.raises(SystemExit, match="does not end in"):
        finer.run("nfet_05v0", "w10p0_l0p60", "nobias", tmp_path)
    with pytest.raises(SystemExit, match="no variant"):
        finer.run("nfet_05v0", "w10p0_l0p60", "nothing@finer", tmp_path)


def test_finer_refuses_a_mesh_off_the_study_or_at_its_end(monkeypatch):
    """finer_spec stops when the selected mesh is the study's finest level or none of its levels."""
    finer = _module("finer_path")
    specs = [finer.meshconv.START[2].scaled(r, refine_grading=True)
             for r in finer.meshconv.levels(2)]  # fmt: skip
    monkeypatch.setattr(finer.meshconv, "selected_spec", lambda device, dim: specs[-1])
    with pytest.raises(SystemExit, match="finest level"):
        finer.finer_spec("nfet_05v0")
    monkeypatch.setattr(finer.meshconv, "selected_spec",
                        lambda device, dim: specs[0].scaled(3.0))  # fmt: skip
    with pytest.raises(SystemExit, match="not a level"):
        finer.finer_spec("nfet_05v0")


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_doping_variants_change_one_property(device):
    """Each doping variant changes one property of the source/drain profile by its factor and
    keeps the other two, checked on the profile it builds: the peak, the junction depth where
    the Gaussian meets the body doping, and the lateral straggle (µm), which the peak and depth
    variants hold at the reference's by setting the stack's ratio. The process description and
    the stack's constant are left untouched."""
    from gf180tcad.tcad import stack as st
    from gf180tcad.tcad.__main__ import load_params

    doping = _module("doping")
    assert doping.DOPING == {
        "peak-half": ("sd_peak_cm3", 0.5), "peak-double": ("sd_peak_cm3", 2.0),
        "depth-shallow": ("xj_um", 0.75), "depth-deep": ("xj_um", 1.25),
        "reach-half": ("lateral_straggle_um", 0.5),
        "reach-double": ("lateral_straggle_um", 2.0),
    }  # fmt: skip
    proc, _sha = load_params(device, "calibrated")
    base = proc.values()
    ratio0 = st.LATERAL_STRAGGLE_RATIO
    peak0, xj0, body = base["sd_peak_cm3"], base["xj_um"], base["n_ch_cm3"]

    def profile(new, ratio, peak):
        """The built profile's peak, junction depth (where the Gaussian equals the body doping)
        and lateral straggle (µm)."""
        s = st.sd_straggle_um(new, peak)
        xj = s * math.sqrt(2 * math.log(peak / body))  # peak * exp(-xj² / 2s²) = body
        return {"sd_peak_cm3": peak, "xj_um": xj, "lateral_straggle_um": ratio * s}

    lateral0 = profile(proc, ratio0, peak0)["lateral_straggle_um"]
    assert profile(proc, ratio0, peak0)["xj_um"] == pytest.approx(xj0)
    for name, (prop, factor) in doping.DOPING.items():
        new, ratio, peak, value = doping.changed(proc, name)
        want = {"sd_peak_cm3": peak0, "xj_um": xj0, "lateral_straggle_um": lateral0}
        want[prop] *= factor
        assert profile(new, ratio, peak) == pytest.approx(want), name
        assert value == pytest.approx(want[prop]), name
        assert {k: v for k, v in new.values().items() if k != "xj_um"} == {
            k: v for k, v in base.items() if k != "xj_um"}, name  # fmt: skip
        assert isinstance(new.params, type(proc.params)), name  # read-only, as loaded
    assert proc.values() == base and st.LATERAL_STRAGGLE_RATIO == ratio0


def test_doping_run_builds_the_changed_cell(monkeypatch, tmp_path):
    """run() builds the cell from the changed process description, peak and ratio (the ratio in
    force while the cross-section is built), sweeps that cross-section, and adds only keys the
    record knows (record.EXTRA)."""
    from gf180tcad.tcad import stack as st

    doping, record = _module("doping"), _module("record")
    seen = {}

    def build(proc, cell, *, with_sd, sd_peak_cm3=None, **kw):
        seen["build"] = (proc.values()["xj_um"], sd_peak_cm3, st.LATERAL_STRAGGLE_RATIO, with_sd)
        return "cross-section"

    def simulate(proc, geometry, **kw):
        seen["simulate"] = (proc.values()["xj_um"], kw["structure"], kw["with_sd"])
        return "cv"

    monkeypatch.setattr(doping.st, "build", build)
    monkeypatch.setattr(doping.st, "cell", lambda device, geometry: "cell")
    monkeypatch.setattr(doping.moscap2d, "simulate", simulate)
    monkeypatch.setattr(doping.moscap2d, "to_dict", lambda cv: {"cv": cv})
    ratio0 = st.LATERAL_STRAGGLE_RATIO
    try:
        for name in doping.DOPING:
            from gf180tcad.tcad.__main__ import load_params

            proc0, _sha = load_params("nfet_05v0", "calibrated")
            new, ratio, peak, _value = doping.changed(proc0, name)
            d = doping.run("nfet_05v0", "w10p0_l0p60", name, tmp_path)
            assert seen["build"] == (new.values()["xj_um"], peak, ratio, True), name
            assert seen["simulate"] == (new.values()["xj_um"], "cross-section", True), name
            assert set(d) - {"cv"} <= set(record.EXTRA), name
            # the recorded straggles are the built profile's: the vertical one puts the body
            # doping at the junction depth, the lateral one is the ratio in force times it
            ch = d["doping_change"]
            v, body = ch["vertical_straggle_um"], new.values()["n_ch_cm3"]
            assert peak * math.exp(-(new.values()["xj_um"] ** 2) / (2 * v * v)) == pytest.approx(
                body
            )
            assert ch["lateral_straggle_um"] == pytest.approx(ratio * v), name
            assert (ch["property"], ch["factor"]) == doping.DOPING[name], name
            st.LATERAL_STRAGGLE_RATIO = ratio0
    finally:
        st.LATERAL_STRAGGLE_RATIO = ratio0


def test_record_carries_a_doping_change(monkeypatch, tmp_path):
    """record.py takes a doping.py result (whose doping_change the C-V reader must not see)
    and keeps its doping_change in the record."""
    record = _module("record")
    run = tmp_path / "nfet_05v0" / "w10p0_l0p60" / "peak-half"
    run.mkdir(parents=True)
    change = {"property": "sd_peak_cm3", "factor": 0.5, "value": 5e19,
              "vertical_straggle_um": 0.04, "lateral_straggle_um": 0.04}  # fmt: skip
    result = {"variant": "peak-half", "gid": "w10p0_l0p60", "with_bias": False, "with_sd": True,
              "sd_doping": True, "sd_contacts": True, "poly_bias_nm": 0.0, "vg": [0.0],
              "w_um": 10.0, "cgg_ff_per_um": [1.0], "calibration_sha256": "x", "edge_fit": None,
              "elapsed_s": 1.0, "doping_change": change}  # fmt: skip
    (run / "result.json").write_text(json.dumps(result), "utf-8")
    (run / "pins.json").write_text(json.dumps({"commit": "c"}), "utf-8")
    seen = {}

    def crossings(device, gid, result):
        seen["keys"] = {k for k in result if k not in record.EXTRA}  # what the C-V reader sees
        return {}

    monkeypatch.setattr(record, "crossings", crossings)
    monkeypatch.setattr(record, "pins_at", lambda commit, name: {})
    out = tmp_path / "record.json"
    assert record.main(tmp_path, "nfet_05v0", "w10p0_l0p60", out) == 0
    assert "doping_change" not in seen["keys"]
    # and the real reader filters with EXTRA: moscap2d.from_dict sees none of the added keys
    monkeypatch.undo()
    given = {}

    def from_dict(d):
        given.update(d)
        raise LookupError("stop: only the reader's input is checked")

    monkeypatch.setattr(record.moscap2d, "from_dict", from_dict)
    with pytest.raises(LookupError, match="stop"):
        record.crossings("nfet_05v0", "w10p0_l0p60", result)
    assert not set(given) & set(record.EXTRA) and "vg" in given
    assert json.loads(out.read_text("utf-8"))["variants"]["peak-half"]["doping_change"] == change


def test_page_keys_name_the_right_variants():
    """Each key of the page's substitutions names a variant with the parts the key says."""
    from gf180tcad import limitations_figures as lf

    rec = _record(*lf.DSHIFT_CELL)["variants"]
    parts = {k: (rec[n]["with_bias"], rec[n]["sd_doping"], rec[n]["sd_contacts"])
             for k, n in {**lf.DSHIFT_VARIANTS, **lf.DSHIFT_SPLITS}.items()}  # fmt: skip
    assert parts == {
        "committed": (True, True, True), "nobias": (False, True, True),
        "nosd": (True, False, False), "bare": (False, False, False),
        "both": (False, True, True), "float": (False, True, False),
        "contacts": (False, False, True),
    }  # fmt: skip
    prec = _record(*lf.DSHIFT_PFET_CELL)["variants"]
    pparts = {k: (prec[n]["with_bias"], prec[n]["sd_doping"], prec[n]["sd_contacts"])
              for k, n in lf.DSHIFT_PFET.items()}  # fmt: skip
    assert pparts == {
        "committed": (True, True, True), "nobias": (False, True, True),
        "float": (False, True, False), "bare": (False, False, False),
    }  # fmt: skip
    # the doping changes: both source/drain parts at the drawn poly length, one property each
    dparts = {k: (rec[n]["with_bias"], rec[n]["sd_doping"], rec[n]["sd_contacts"],
                  rec[n]["doping_change"]["property"], rec[n]["doping_change"]["factor"])
              for k, (n, _label, _colour) in lf.DSHIFT_DOPING.items()}  # fmt: skip
    assert dparts == {
        "peak_half": (False, True, True, "sd_peak_cm3", 0.5),
        "peak_double": (False, True, True, "sd_peak_cm3", 2.0),
        "depth_shallow": (False, True, True, "xj_um", 0.75),
        "depth_deep": (False, True, True, "xj_um", 1.25),
        "reach_half": (False, True, True, "lateral_straggle_um", 0.5),
        "reach_double": (False, True, True, "lateral_straggle_um", 2.0),
    }  # fmt: skip
    nrec = _record(*lf.DSHIFT_NFET07_CELL)["variants"]
    nparts = {k: (nrec[n]["with_bias"], nrec[n]["sd_doping"], nrec[n]["sd_contacts"])
              for k, n in lf.DSHIFT_NFET07.items()}  # fmt: skip
    assert nparts == {
        "committed": (True, True, True), "nobias": (False, True, True),
        "float": (False, True, False), "bare": (False, False, False),
    }  # fmt: skip


def _ceil2(x: float) -> str:
    """``x`` rounded up to two decimals: an "at most" bound is never below what it bounds."""
    return f"{math.ceil(round(x * 100, 9)) / 100:.2f}"


def test_page_numbers_are_the_records():
    """Every depletion-shift substitution is the record's value as printed: each variant's
    shifts (mV) and least Cgg (fF), the differences of crossings, SPICE's least Cgg, the fitted
    bias and the crossing tolerance. A key the test does not compute fails."""
    from gf180tcad import limitations_figures as lf

    device, gid = lf.DSHIFT_CELL
    rec = _record(device, gid)["variants"]
    subs = {k: v for k, v in lf._dshift_substitutions(lf.DEFAULT_ROOTS).items()
            if k.startswith("lim_dshift_")}  # fmt: skip
    digits, c_digits = lf.STYLE["dshift_digits"], lf.STYLE["dshift_c_digits"]
    names = {**lf.DSHIFT_VARIANTS, "float": "float", "contacts": "contacts"}
    want = {}
    for key, name in names.items():
        v = rec[name]
        want[f"lim_dshift_{key}_dep_mv"] = f"{v['dv_dep_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_{key}_inv_mv"] = f"{v['dv_inv_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_{key}_c_min"] = f"{min(v['cgg_total_ff']):.{c_digits}f}"
    dep = {n: v["u_dep_v"] * 1e3 for n, v in rec.items()}
    for key, (a, b) in {
        "sd": ("committed", "nosd"), "sd_nobias": ("nobias", "nosd+nobias"),
        "bias": ("committed", "nobias"), "bias_nosd": ("nosd", "nosd+nobias"),
        "doping_float": ("float", "nosd+nobias"), "contacts_doped": ("nobias", "float"),
        "contacts_undoped": ("contacts", "nosd+nobias"),
    }.items():  # fmt: skip
        want[f"lim_dshift_{key}_mv"] = f"{dep[a] - dep[b]:+.{digits}f}"
    for key, name in {"peak_half": "peak-half", "peak_double": "peak-double",
                      "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
                      "reach_half": "reach-half", "reach_double": "reach-double"}.items():  # fmt: skip
        want[f"lim_dshift_doping_{key}_dep_mv"] = f"{rec[name]['dv_dep_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_doping_{key}_move_mv"] = f"{dep[name] - dep['nobias']:+.{digits}f}"
    for key, name in (("nobias", "nobias"), ("reach_half", "reach-half"),
                      ("reach_double", "reach-double")):  # fmt: skip
        c = rec[name]["cgg_total_ff"]
        want[f"lim_dshift_dip_{key}_ff"] = f"{c[0] - min(c):.{c_digits}f}"
    want["lim_dshift_doping_bare_move_mv"] = f"{dep['nosd+nobias'] - dep['nobias']:+.{digits}f}"
    # the finer mesh: each move's change, the largest, the reference's crossing, the largest
    # relative Cgg difference
    finer = {"peak_half": "peak-half", "peak_double": "peak-double",
             "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
             "reach_half": "reach-half", "reach_double": "reach-double", "bare": "nosd+nobias"}  # fmt: skip
    change = {k: (dep[n + "@finer"] - dep["nobias@finer"]) - (dep[n] - dep["nobias"])
              for k, n in finer.items()}  # fmt: skip
    want["lim_dshift_finer_max_mv"] = _ceil2(max(abs(d) for d in change.values()))
    want["lim_dshift_finer_nobias_mv"] = f"{dep['nobias@finer'] - dep['nobias']:+.{digits}f}"
    # measured as the mesh-convergence study does: a level against the next finer one
    rel = max(abs(a / b - 1) for n in ("nobias", *finer.values())
              for a, b in zip(rec[n]["cgg_total_ff"], rec[n + "@finer"]["cgg_total_ff"]))  # fmt: skip
    want["lim_dshift_finer_c_pct"] = _ceil2(rel * 100)
    want["lim_dshift_finer_criterion_pct"] = "1"
    target = calcv.load_target(device, geometry_of(device, gid))
    want["lim_dshift_spice_c_min"] = f"{min(target.tt.cgg_ff):.{c_digits}f}"
    want["lim_dshift_bias_nm"] = f"{rec['committed']['poly_bias_nm']:g}"
    want["lim_dshift_tol_mv"] = f"{calcv.DV_TOL_V * 1e3:g}"
    device, gid = lf.DSHIFT_PFET_CELL
    prec = _record(device, gid)["variants"]
    for key, name in lf.DSHIFT_PFET.items():
        v = prec[name]
        want[f"lim_dshift_pfet_{key}_dep_mv"] = f"{v['dv_dep_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_pfet_{key}_inv_mv"] = f"{v['dv_inv_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_pfet_{key}_c_min"] = f"{min(v['cgg_total_ff']):.{c_digits}f}"
    pdep = {n: v["u_dep_v"] * 1e3 for n, v in prec.items()}
    for key, (a, b) in {"sd_nobias": ("nobias", "nosd+nobias"), "bias": ("committed", "nobias"),
                        "contacts_doped": ("nobias", "float"),
                        "doping_float": ("float", "nosd+nobias")}.items():  # fmt: skip
        want[f"lim_dshift_pfet_{key}_mv"] = f"{pdep[a] - pdep[b]:+.{digits}f}"
    for key, name in {"peak_half": "peak-half", "peak_double": "peak-double",
                      "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
                      "reach_half": "reach-half", "reach_double": "reach-double"}.items():  # fmt: skip
        want[f"lim_dshift_pfet_doping_{key}_dep_mv"] = f"{prec[name]['dv_dep_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_pfet_doping_{key}_move_mv"] = f"{pdep[name] - pdep['nobias']:+.{digits}f}"
    pfiner = {"peak_half": "peak-half", "peak_double": "peak-double",
              "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
              "reach_half": "reach-half", "reach_double": "reach-double", "bare": "nosd+nobias"}  # fmt: skip
    pchange = [(pdep[n + "@finer"] - pdep["nobias@finer"]) - (pdep[n] - pdep["nobias"])
               for n in pfiner.values()]  # fmt: skip
    want["lim_dshift_pfet_finer_max_mv"] = _ceil2(max(abs(d) for d in pchange))
    want["lim_dshift_pfet_finer_nobias_mv"] = f"{pdep['nobias@finer'] - pdep['nobias']:+.{digits}f}"
    prel = max(abs(a / b - 1) for n in ("nobias", *pfiner.values())
               for a, b in zip(prec[n]["cgg_total_ff"], prec[n + "@finer"]["cgg_total_ff"]))  # fmt: skip
    want["lim_dshift_pfet_finer_c_pct"] = _ceil2(prel * 100)
    want["lim_dshift_pfet_doping_bare_move_mv"] = (
        f"{pdep['nosd+nobias'] - pdep['nobias']:+.{digits}f}"
    )
    target = calcv.load_target(device, geometry_of(device, gid))
    want["lim_dshift_pfet_spice_c_min"] = f"{min(target.tt.cgg_ff):.{c_digits}f}"
    want["lim_dshift_pfet_bias_nm"] = f"{prec['committed']['poly_bias_nm']:g}"
    device, gid = lf.DSHIFT_NFET07_CELL
    nrec = _record(device, gid)["variants"]
    for key, name in lf.DSHIFT_NFET07.items():
        v = nrec[name]
        want[f"lim_dshift_nfet07_{key}_dep_mv"] = f"{v['dv_dep_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_nfet07_{key}_inv_mv"] = f"{v['dv_inv_v'] * 1e3:+.{digits}f}"
        want[f"lim_dshift_nfet07_{key}_c_min"] = f"{min(v['cgg_total_ff']):.{c_digits}f}"
    ndep = {n: v["u_dep_v"] * 1e3 for n, v in nrec.items()}
    for key, (a, b) in {"sd_nobias": ("nobias", "nosd+nobias"), "bias": ("committed", "nobias"),
                        "contacts_doped": ("nobias", "float"),
                        "doping_float": ("float", "nosd+nobias")}.items():  # fmt: skip
        want[f"lim_dshift_nfet07_{key}_mv"] = f"{ndep[a] - ndep[b]:+.{digits}f}"
    for key, name in {"peak_half": "peak-half", "peak_double": "peak-double",
                      "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
                      "reach_half": "reach-half", "reach_double": "reach-double"}.items():  # fmt: skip
        want[f"lim_dshift_nfet07_doping_{key}_dep_mv"] = (
            f"{nrec[name]['dv_dep_v'] * 1e3:+.{digits}f}"
        )
        want[f"lim_dshift_nfet07_doping_{key}_move_mv"] = (
            f"{ndep[name] - ndep['nobias']:+.{digits}f}"
        )
    nfiner = {"peak_half": "peak-half", "peak_double": "peak-double",
              "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
              "reach_half": "reach-half", "reach_double": "reach-double", "bare": "nosd+nobias"}  # fmt: skip
    nchange = [(ndep[n + "@finer"] - ndep["nobias@finer"]) - (ndep[n] - ndep["nobias"])
               for n in nfiner.values()]  # fmt: skip
    want["lim_dshift_nfet07_finer_max_mv"] = _ceil2(max(abs(d) for d in nchange))
    want["lim_dshift_nfet07_finer_nobias_mv"] = (
        f"{ndep['nobias@finer'] - ndep['nobias']:+.{digits}f}"
    )
    nrel = max(abs(a / b - 1) for n in ("nobias", *nfiner.values())
               for a, b in zip(nrec[n]["cgg_total_ff"], nrec[n + "@finer"]["cgg_total_ff"]))  # fmt: skip
    want["lim_dshift_nfet07_finer_c_pct"] = _ceil2(nrel * 100)
    want["lim_dshift_nfet07_doping_bare_move_mv"] = (
        f"{ndep['nosd+nobias'] - ndep['nobias']:+.{digits}f}"
    )
    target = calcv.load_target(device, geometry_of(device, gid))
    want["lim_dshift_nfet07_spice_c_min"] = f"{min(target.tt.cgg_ff):.{c_digits}f}"
    want["lim_dshift_nfet07_bias_nm"] = f"{nrec['committed']['poly_bias_nm']:g}"
    # the cells of DSHIFT_SWEPT, each under its tag
    for tag, (device, gid) in lf.DSHIFT_SWEPT.items():
        qrec = _record(device, gid)["variants"]
        names = {"committed": "committed", "nobias": "nobias", "bare": "nosd+nobias"}
        for key, name in names.items():
            v = qrec[name]
            want[f"lim_dshift_{tag}_{key}_dep_mv"] = _sgn(v["dv_dep_v"] * 1e3, digits)
            want[f"lim_dshift_{tag}_{key}_inv_mv"] = _sgn(v["dv_inv_v"] * 1e3, digits)
            want[f"lim_dshift_{tag}_{key}_c_min"] = f"{min(v['cgg_total_ff']):.{c_digits}f}"
        qdep = {n: v["u_dep_v"] * 1e3 for n, v in qrec.items()}
        want[f"lim_dshift_{tag}_sd_nobias_mv"] = _sgn(qdep["nobias"] - qdep["nosd+nobias"], digits)
        want[f"lim_dshift_{tag}_bias_mv"] = _sgn(qdep["committed"] - qdep["nobias"], digits)
        for key, name in {"peak_half": "peak-half", "peak_double": "peak-double",
                          "depth_shallow": "depth-shallow", "depth_deep": "depth-deep",
                          "reach_half": "reach-half", "reach_double": "reach-double"}.items():  # fmt: skip
            want[f"lim_dshift_{tag}_doping_{key}_dep_mv"] = _sgn(
                qrec[name]["dv_dep_v"] * 1e3, digits
            )
            want[f"lim_dshift_{tag}_doping_{key}_move_mv"] = _sgn(
                qdep[name] - qdep["nobias"], digits
            )
        want[f"lim_dshift_{tag}_doping_bare_move_mv"] = _sgn(
            qdep["nosd+nobias"] - qdep["nobias"], digits
        )
        target = calcv.load_target(device, geometry_of(device, gid))
        want[f"lim_dshift_{tag}_spice_c_min"] = f"{min(target.tt.cgg_ff):.{c_digits}f}"
        want[f"lim_dshift_{tag}_bias_nm"] = f"{qrec['committed']['poly_bias_nm']:g}"
        sign = 1 if device.startswith("nfet") else -1  # u = polarity * Vg
        for key, name in (("nobias", "nobias"), ("reach_half", "reach-half"),
                          ("reach_double", "reach-double")):  # fmt: skip
            c, vg = qrec[name]["cgg_total_ff"], qrec[name]["vg"]
            k = min(range(len(c)), key=c.__getitem__)
            want[f"lim_dshift_{tag}_dip_{key}_ff"] = f"{c[0] - c[k]:.{c_digits}f}"
            want[f"lim_dshift_{tag}_dip_{key}_u_v"] = _sgn(sign * vg[k], 2)  # 0.05 V grid
        if tag in FINER_CHECKED:  # its finer-mesh check, as the nfet W10/L0.7 cell's above
            fin = [n for n in qrec if not n.endswith("@finer") and n + "@finer" in qrec]
            change = [(qdep[n + "@finer"] - qdep["nobias@finer"]) - (qdep[n] - qdep["nobias"])
                      for n in fin if n != "nobias"]  # fmt: skip
            want[f"lim_dshift_{tag}_finer_max_mv"] = _ceil2(max(abs(d) for d in change))
            want[f"lim_dshift_{tag}_finer_nobias_mv"] = _sgn(
                qdep["nobias@finer"] - qdep["nobias"], digits
            )
            rel = max(abs(a / b - 1) for n in fin for a, b in
                      zip(qrec[n]["cgg_total_ff"], qrec[n + "@finer"]["cgg_total_ff"]))  # fmt: skip
            want[f"lim_dshift_{tag}_finer_c_pct"] = _ceil2(rel * 100)
    assert subs == want


def _sgn(x: float, digits: int) -> str:
    """x with its sign to ``digits`` decimals, unsigned when it rounds to zero (the page's rule
    since the review of #363)."""
    return f"{x:+.{digits}f}" if round(x, digits) else f"{abs(x):.{digits}f}"


def test_swept_cells_are_the_figure_modules():
    """SWEPT is limitations_figures.DSHIFT_SWEPT."""
    from gf180tcad import limitations_figures as lf

    assert lf.DSHIFT_SWEPT == SWEPT
    assert lf.DSHIFT_FINER_CHECKED == FINER_CHECKED


@pytest.mark.parametrize(("table", "prefix"), [("tab-moscap2d-doping-shifts", "lim_dshift_doping"),
                                               ("tab-moscap2d-pfet-doping-shifts",
                                                "lim_dshift_pfet_doping"),
                                               ("tab-moscap2d-nfet07-doping-shifts",
                                                "lim_dshift_nfet07_doping"),
                                               *((f"tab-moscap2d-{tag}-doping-shifts",
                                                  f"lim_dshift_{tag}_doping")
                                                 for tag in SWEPT)])  # fmt: skip
def test_doping_tables_put_each_change_in_its_row(table, prefix):
    """Each row of the page's doping tables names its change and factor, and holds that
    change's own depletion shift and move, in that order."""
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    block = page[page.index(f":name: {table}") :]
    block = block[: block.index("~~~")]
    rows = {"Peak ×0.5": "peak_half", "Peak ×2": "peak_double", "Depth ×0.75": "depth_shallow",
            "Depth ×1.25": "depth_deep", "Reach ×0.5": "reach_half", "Reach ×2": "reach_double"}  # fmt: skip
    found = [line for line in block.splitlines() if line.startswith("| ") and "{{" in line]
    assert len(found) == len(rows)
    for line, (label, key) in zip(found, rows.items(), strict=True):
        cells = [c.strip() for c in line.strip("|").split("|")]
        assert cells == [label, f"{{{{ {prefix}_{key}_dep_mv }}}}",
                         f"{{{{ {prefix}_{key}_move_mv }}}}"], line  # fmt: skip


@pytest.mark.parametrize(("device", "gid"), [("nfet_05v0", "w10p0_l0p60"),
                                             ("pfet_05v0", "w10p0_l0p70"),
                                             ("nfet_05v0", "w10p0_l0p70"),
                                             *SWEPT.values()])  # fmt: skip
def test_every_cell_is_most_sensitive_to_the_reach(device, gid):
    """The page's reading of each cell's doping changes: of the three properties, the reach under
    the gate moves the depletion crossing most, by half or double, and the reach moves follow the
    reach in order (half moves the crossing up, double down)."""
    rec = _record(device, gid)["variants"]
    base = rec["nobias"]["u_dep_v"]
    move = {n: rec[n]["u_dep_v"] - base for n in rec}
    others = ("peak-half", "peak-double", "depth-shallow", "depth-deep")
    assert min(abs(move["reach-half"]), abs(move["reach-double"])) > max(
        abs(move[n]) for n in others
    )
    assert move["reach-half"] > 0 > move["reach-double"]
    tag = next((t for t, c in SWEPT.items() if c == (device, gid)), None)
    if tag is not None:  # the swept cells' sections say it in one form, bound to their keys
        import re

        page = " ".join((REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8").split())
        assert re.search(r"Of the three properties, the crossing is most sensitive to the reach under "
                         r"the gate\. Halving the reach moves it by \{\{ lim_dshift_" + tag
                         + r"_doping_reach_half_move_mv \}\} mV", page), tag  # fmt: skip


def _sentences_with(page: str, key: str) -> list[str]:
    """The sentences of ``page`` (whitespace joined) that hold the substitution ``key``."""
    import re

    text = " ".join(page.split())
    # a sentence ends at a full stop before a capital or a role, or at a figure or table fence
    parts = re.split(r"(?<=\.) (?=[A-Z{])|\s*(?:```|~~~)\S*\s*", text)
    return [x for x in parts if f"{{{{ {key} }}}}" in x]


def _sentences_holding(page: str, phrase: str) -> list[str]:
    """The sentences of ``page`` (whitespace joined, split as ``_sentences_with`` does) that
    hold the plain text ``phrase``."""
    import re

    text = " ".join(page.split())
    parts = re.split(r"(?<=\.) (?=[A-Z{])|\s*(?:```|~~~)\S*\s*", text)
    return [x for x in parts if phrase in x]


@pytest.mark.parametrize("tag", list(SWEPT))
def test_swept_sentences_bind_their_keys(tag):
    """In each swept cell's section, each dip value sits in the sentence naming its reach, and
    the inversion shifts and least Cgg are listed in the order the sentence names."""
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    words = {"reach_half": "half the reach", "nobias": "reach as committed",
             "reach_double": "twice the reach"}  # fmt: skip
    for key, phrase in words.items():
        for which in ("ff", "u_v"):
            found = _sentences_with(page, f"lim_dshift_{tag}_dip_{key}_{which}")
            assert found, (tag, key, which)
            for sentence in found:
                pos = sentence.index(f"{{{{ lim_dshift_{tag}_dip_{key}_{which} }}}}")
                # the nearest reach phrase before the value names this value's reach
                before = {p: sentence.rfind(p, 0, pos) for p in words.values()}
                assert max(before.values()) >= 0, (tag, key, "no reach named", sentence)
                assert max(before, key=before.get) == phrase, (tag, key, sentence)
    for kind in ("inv_mv", "c_min"):
        (sentence,) = [x for x in _sentences_with(page, f"lim_dshift_{tag}_committed_{kind}")]
        order = [sentence.index(f"{{{{ lim_dshift_{tag}_{v}_{kind} }}}}")
                 for v in ("committed", "nobias", "bare")]  # fmt: skip
        assert order == sorted(order), (tag, kind, sentence)
    assert "in the order committed, drawn poly length and neither" in " ".join(
        _sentences_with(page, f"lim_dshift_{tag}_bare_inv_mv")
    )
    # the opening, the drawn-length and the bias sentences, the depth moves in order
    starts = {"committed_dep_mv": "The {term}", "nobias_dep_mv": "At the drawn poly length the cell",
              "bias_mv": "With the source and drain, the bias moves it by",
              "sd_nobias_mv": "There the source and drain move its crossing by",
              "bare_dep_mv": "Without the source, the drain and the bias",
              "doping_bare_move_mv": "Removing the source and drain moves it by"}  # fmt: skip
    # SPICE's least Cgg and the fitted bias, each after the words that name it
    (sentence,) = _sentences_with(page, f"lim_dshift_{tag}_spice_c_min")
    assert f"SPICE's is {{{{ lim_dshift_{tag}_spice_c_min }}}} fF" in sentence, (tag, sentence)
    assert f"the fitted poly bias is {{{{ lim_dshift_{tag}_bias_nm }}}} nm" in sentence, (
        tag,
        sentence,
    )
    for key, start in starts.items():
        (sentence,) = _sentences_with(page, f"lim_dshift_{tag}_{key}")
        assert sentence.startswith(start), (tag, key, sentence)
    # the peak moves in order, half then double
    (sentence,) = [x for x in _sentences_with(page, f"lim_dshift_{tag}_doping_peak_half_move_mv")
                   if x.startswith("The peak changes")]  # fmt: skip
    assert sentence.index(f"lim_dshift_{tag}_doping_peak_half_move_mv") < sentence.index(
        f"lim_dshift_{tag}_doping_peak_double_move_mv"), (tag, sentence)  # fmt: skip
    # the reading's sentence (the table row holds the key too)
    (sentence,) = [x for x in _sentences_with(page, f"lim_dshift_{tag}_doping_depth_shallow_move_mv")
                   if x.startswith("The depth changes")]  # fmt: skip
    assert sentence.index(f"lim_dshift_{tag}_doping_depth_shallow_move_mv") < sentence.index(
        f"lim_dshift_{tag}_doping_depth_deep_move_mv"), (tag, sentence)  # fmt: skip
    if tag in FINER_CHECKED:  # the finer-mesh check: each value in the sentence that names it
        phrases = {"finer_nobias_mv": "The unchanged cell's own crossing moves by",
                   "finer_max_mv": "Each move changes by at most",
                   "finer_c_pct": "It is at most"}  # fmt: skip
        for key, phrase in phrases.items():
            (sentence,) = _sentences_with(page, f"lim_dshift_{tag}_{key}")
            assert sentence.startswith(phrase), (tag, key, sentence)
        (sentence,) = _sentences_with(page, f"lim_dshift_{tag}_finer_c_pct")
        assert "under the study's criterion of {{ lim_dshift_finer_criterion_pct }} %" in sentence


@pytest.mark.parametrize("tag", list(SWEPT))
def test_swept_section_names_its_cell(tag):
    """Each swept cell's section names its own cell: the opening sentence's device and geometry
    and its verdict key, the alt texts' cell, and the device of the mesh statement."""
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    device, gid = SWEPT[tag]
    g = geometry_of(device, gid)
    name, kind = f"W{g.w_um:g}/L{g.l_um:.1f}", device[:4]
    (opening,) = _sentences_with(page, f"lim_dshift_{tag}_committed_dep_mv")
    assert opening.startswith(f"The {{term}}`{device}` {name} cell's depletion crossing lies"), (
        opening
    )
    verdict = _sentences_with(page, f"lim_v2d_{kind}_{gid}_dv_dep_verdict")
    assert any(f"lim_dshift_{tag}_committed_dep_mv" in x for x in verdict), (tag, verdict)
    for figure in (f"depletion-{tag}", f"depletion-doping-{tag}"):
        for pal in ("light", "dark"):
            assert f" the {kind} {name} cell" in _alt(page, figure, pal), (tag, figure, pal)
    # the mesh statement after the section's reach figure names the device
    text = " ".join(page.split())
    after = text[text.index(f"/_generated/limitations/depletion-reach-{tag}-dark.svg") :]
    assert (
        after.split("```", 1)[1].strip().startswith(f"These runs use the {kind}'s selected mesh.")
    ), tag
    # "No run on a finer mesh checks this cell's changes." exactly when it has no finer-mesh check;
    # a width-scaled cell's statement names its W10 cell's check instead
    statement = after.split("```", 1)[1].strip().split(". ", 2)[1]
    no_finer = statement.startswith("No run on a finer mesh checks this cell's changes")
    assert no_finer == (tag not in FINER_CHECKED and tag not in WIDTH_SCALED), (tag, statement)
    if tag in WIDTH_SCALED:
        base_gid, base_tag = WIDTH_SCALED[tag]
        b = geometry_of(device, base_gid)
        base = f"W{b.w_um:g}/L{b.l_um:.1f}"
        want = (
            f"It is the {base} mesh, and the {kind} {base} cell's finer-mesh check covers every "
            f"run but the committed one ({{numref}}`fig-moscap2d-dmesh-{base_tag}`)"
        )
        assert statement.startswith(want), (tag, statement)
        # which is what the W10 cell's record holds on the finer level
        wide = json.loads((ROOT / f"{device}-{base_gid}.json").read_text())["variants"]
        narrow = json.loads((ROOT / f"{device}-{gid}.json").read_text())["variants"]
        finer = {n.removesuffix("@finer") for n in wide if n.endswith("@finer")}
        assert finer == set(narrow) - {"committed"}, (finer, set(narrow))


@pytest.mark.parametrize("tag", list(WIDTH_SCALED))
def test_width_scaled_cell_is_its_w10_cell_scaled(tag):
    """A width-scaled cell's record is its W10 cell's scaled by width: every run crosses where the
    W10 cell's run does and has its Cgg per width, from the same calibration and bias; and the
    section's opening says so and points at the W10 cell's doping figure."""
    device, gid = SWEPT[tag]
    base_gid, base_tag = WIDTH_SCALED[tag]
    narrow = json.loads((ROOT / f"{device}-{gid}.json").read_text())["variants"]
    wide = json.loads((ROOT / f"{device}-{base_gid}.json").read_text())["variants"]
    w, w0 = geometry_of(device, gid).w_um, geometry_of(device, base_gid).w_um
    assert set(narrow) <= set(wide), set(narrow) - set(wide)
    for name, run in narrow.items():
        ref = wide[name]
        assert abs(run["u_dep_v"] - ref["u_dep_v"]) < 1e-9, name
        assert run["calibration_sha256"] == ref["calibration_sha256"], name
        assert run["poly_bias_nm"] == ref["poly_bias_nm"], name
        assert len(run["cgg_total_ff"]) == len(ref["cgg_total_ff"]), name
        for c, c0 in zip(run["cgg_total_ff"], ref["cgg_total_ff"]):
            assert abs(c / w - c0 / w0) <= 1e-12 * abs(c0 / w0), name
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    b = geometry_of(device, base_gid)
    base = f"W{b.w_um:g}/L{b.l_um:.1f}"
    (solve,) = _sentences_holding(page, f"Its 2D solve is the {base} cell's, scaled by width")
    assert "{ref}`moscap2d-calibrated`" in solve, solve
    (moves,) = _sentences_holding(
        page,
        f"each doping change moves it as far as {{numref}}`fig-moscap2d-ddoping-{base_tag}` shows",
    )
    assert moves.startswith("Each of its runs crosses where that cell's run does"), moves
    # "Only the SPICE target differs.": the two records' SPICE crossings differ, nothing else does
    assert all(run["spice_u_dep_v"] != wide[n]["spice_u_dep_v"] for n, run in narrow.items())
    text = " ".join(page.split())
    end = text.index(" ".join(moves.split())) + len(" ".join(moves.split()))
    assert text[end:].startswith(" Only the SPICE target differs."), text[end : end + 60]
    # and the paragraph that holds the solve sentence ends there
    paras = [" ".join(p.split()) for p in page.split("\n\n")]
    (para,) = [p for p in paras if f"Its 2D solve is the {base} cell's, scaled by width" in p]
    assert para.endswith(f"{moves} Only the SPICE target differs."), para
    # the paragraph sits between the opening and the section's first figure
    opening = _sentences_with(page, f"lim_dshift_{tag}_committed_dep_mv")[0]
    i, j = text.index(" ".join(opening.split())), text.index(" ".join(solve.split()))
    first_figure = text.index(f"/_generated/limitations/depletion-{tag}-light.svg")
    assert i < j < end < first_figure, tag


def test_depth_changes_are_the_smaller_factors():
    """Every record's depth changes scale xj by 0.75 and 1.25, closer to 1 than the peak and
    reach changes' 0.5 and 2; and each section's sentence on them names those factors."""
    import math

    factors = {}
    for path in sorted(ROOT.glob("*.json")):
        for name, run in json.loads(path.read_text())["variants"].items():
            change = run.get("doping_change")
            if change:
                factors.setdefault(path.stem, {})[name] = (change["property"], change["factor"])
    assert factors
    for stem, runs in factors.items():
        assert runs["depth-shallow"] == ("xj_um", 0.75) and runs["depth-deep"] == ("xj_um", 1.25), (
            stem
        )
        depth = max(abs(math.log(runs[n][1])) for n in ("depth-shallow", "depth-deep"))
        other = min(abs(math.log(runs[n][1])) for n in runs if not n.startswith("depth"))
        assert depth < other, stem
    page = " ".join((REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8").split())
    assert page.count("by the smaller factors 0.75 and 1.25") == len(factors)
    assert page.count("by the smaller factors") == len(factors)


def test_unswept_list_is_the_cells_without_a_record():
    """The page's paragraph on the calibrated 2D cells not swept is exactly the one the records
    give: it names the cells with no depletion-shift record and not in COVERED, by device, in the
    order L then W, leaves out a device with none, and is absent when there are none. Each cell in
    COVERED has no record, its W10 cell has one, and the page says that cell's sweep covers it."""
    page = " ".join((REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8").split())
    tree = REPO_ROOT / "results" / "tcad" / "moscap2d"
    for (device, gid), base_gid in COVERED.items():
        assert not (ROOT / f"{device}-{gid}.json").exists(), gid
        assert (ROOT / f"{device}-{base_gid}.json").exists(), base_gid
        g, b = geometry_of(device, gid), geometry_of(device, base_gid)
        kind = device[:4]
        want = (
            f"The {{term}}`{device}` W{g.w_um:g}/L{g.l_um:.1f} cell has no sweep of its own. "
            f"Its 2D solve is the {kind} W{b.w_um:g}/L{b.l_um:.1f} cell's, scaled by width "
            "({ref}`moscap2d-calibrated`), so that cell's sweep covers it."
        )
        assert page.count(want) == 1, want
    sentences, total = [], 0
    for device in ("nfet_05v0", "pfet_05v0"):
        cells = sorted(p.name for p in (tree / device / "calibrated").iterdir())
        left = [g for g in cells
                if not (ROOT / f"{device}-{g}.json").exists() and (device, g) not in COVERED]  # fmt: skip
        if not left:
            continue
        total += len(left)
        geoms = [geometry_of(device, g) for g in left]
        named = [f"W = {g.w_um:g} µm" if g.w_um != 10 else f"L = {g.l_um:g} µm"
                 for g in sorted(geoms, key=lambda g: (g.w_um != 10, g.l_um))]  # fmt: skip
        at = named[0] if len(named) == 1 else ", ".join(named[:-1]) + " and " + named[-1]
        verb = "it is" if len(left) == 1 else "they are"
        sentences.append(f"For the {device[:4]} {verb} at {at}.")
    opening = "The other calibrated 2D cell"
    if not total:
        assert opening not in page and "not swept (issue #108)" not in page
        return
    head = f"{opening} is not swept" if total == 1 else f"{opening}s are not swept"
    want = " ".join([f"{head} (issue #108).", *sentences])
    para = page[page.index(opening) :].split(" (moscap2d-l10)")[0]
    assert para == want, (para, want)


@pytest.mark.parametrize("tag", list(SWEPT))
def test_swept_variants_alt_text_names_the_drawn_styles(tag):
    """Each swept cell's variants figure alt text names the line styles the figure check pins
    (tests/test_limitations_figures.py: committed solid, drawn length dashed, no source/drain
    muted dashed; SPICE dotted)."""
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    for pal in ("light", "dark"):
        alt = _alt(page, f"depletion-{tag}", pal)
        assert (
            "SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length "
            "is dashed, and the cell without a source and drain muted dashed."
        ) in alt, alt


# The names the bar figures' alt texts give the doping changes, and their record names.
_BAR_WORDS = {"peak ×0.5": "peak-half", "peak ×2": "peak-double",
              "junction depth ×0.75": "depth-shallow", "junction depth ×1.25": "depth-deep",
              "half the reach": "reach-half", "twice the reach": "reach-double",
              "no source and drain": "nosd+nobias"}  # fmt: skip


def _bars_listed(alt, side, words):
    """The runs (record names) an alt text lists as its bars on ``side`` ("Bars to the right show
    A, B and C."; a ``side`` starting "too " reads "Bars too short to see ... show"), each named
    once and nothing else in that list."""
    import re

    where = side if side.startswith("too ") else f"to the {side}"
    text = re.search(rf"Bars {where} show (.+?)\.(?:\s|$)", alt).group(1)
    found = {w for w in words if w in text}
    assert all(text.count(w) == 1 for w in found), (side, text)
    rest = text
    for w in found:
        rest = rest.replace(w, "")
    assert re.fullmatch(r"[ ,]*(?:and[ ,]*)*", rest.replace(", and", ",")), (side, text)
    return {words[w] for w in found}


def _alt(page, figure, pal):
    """The alt text of ``figure``'s ``pal`` SVG on ``page``."""
    block = page[page.index(f"/_generated/limitations/{figure}-{pal}.svg") :]
    return block[block.index(":alt: ") :].split("\n", 1)[0]


def _caption(page, figure, pal):
    """The caption of ``figure``'s ``pal`` SVG on ``page``, on one line: the text after the
    directive's options, up to its closing fence. The blank line that ends the options must come
    before that fence, so a figure without a caption fails rather than reading past it."""
    block = page[page.index(f"/_generated/limitations/{figure}-{pal}.svg") :]
    assert block.index("\n\n") < block.index("```"), (figure, pal)
    return " ".join(block.split("\n\n", 1)[1].split("```", 1)[0].split())


#: The cell each depletion-shift figure on the page shows, by the figure's SVG stem: the three
#: cells studied before the swept-cells table by hand, the swept cells from SWEPT and FINER_CHECKED.
FIGURE_CELLS = {
    **dict.fromkeys(["depletion-shift", "depletion-split", "depletion-doping", "depletion-reach",
                     "depletion-mesh", "depletion-mesh-cgg"], ("nfet_05v0", "w10p0_l0p60")),
    **dict.fromkeys(["depletion-pfet", "depletion-doping-pfet", "depletion-mesh-pfet",
                     "depletion-mesh-cgg-pfet"], ("pfet_05v0", "w10p0_l0p70")),
    **dict.fromkeys(["depletion-nfet07", "depletion-doping-nfet07", "depletion-mesh-nfet07",
                     "depletion-mesh-cgg-nfet07"], ("nfet_05v0", "w10p0_l0p70")),
    **{f"depletion{kind}-{tag}": cell for tag, cell in SWEPT.items()
       for kind in ("", "-doping", "-reach")},
    **{f"depletion{kind}-{tag}": SWEPT[tag] for tag in FINER_CHECKED
       for kind in ("-mesh", "-mesh-cgg")},
}  # fmt: skip


def test_figure_cells_are_the_depletion_figures_on_the_page():
    """FIGURE_CELLS holds exactly the depletion-shift figures the page shows, so a new figure
    without an entry, or an entry without a figure, fails."""
    import re

    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    shown = set(re.findall(r"/_generated/limitations/(depletion[a-z0-9-]*)-light\.svg", page))
    assert shown == set(FIGURE_CELLS), shown ^ set(FIGURE_CELLS)


@pytest.mark.parametrize("pal", ["light", "dark"])
@pytest.mark.parametrize(("figure", "device", "gid"),
                         [(f, *c) for f, c in FIGURE_CELLS.items()])  # fmt: skip
def test_depletion_caption_names_its_cell(figure, device, gid, pal):
    """Each depletion-shift figure's caption names its own cell, as "the {term}`<device>` <W/L>
    cell", and no other (#375)."""
    import re

    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    g = geometry_of(device, gid)
    caption = _caption(page, figure, pal)
    named = re.findall(r"\{term\}`([a-z0-9_]+)` (W[0-9.]+/L[0-9.]+) cell", caption)
    assert named and set(named) == {(device, f"W{g.w_um:g}/L{g.l_um:.1f}")}, (figure, named)


@pytest.mark.parametrize("pal", ["light", "dark"])
@pytest.mark.parametrize(("figure", "device", "gid"), [
    ("depletion-doping", "nfet_05v0", "w10p0_l0p60"),
    ("depletion-doping-pfet", "pfet_05v0", "w10p0_l0p70"),
    ("depletion-doping-nfet07", "nfet_05v0", "w10p0_l0p70"),
    *((f"depletion-doping-{tag}", *cell) for tag, cell in SWEPT.items()),
])  # fmt: skip
def test_doping_bar_alt_text_holds(figure, device, gid, pal):
    """Each doping figure's alt text lists every change once, on the side its move from the cell
    at the drawn poly length has on the record; lists as too short to see exactly the bars
    narrower than STYLE doping_visible_frac of the drawn axes' width; and names the longest bar."""
    import re

    from gf180tcad import limitations_figures as lf

    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    alt = _alt(page, figure, pal)
    rec = _record(device, gid)["variants"]
    move = {n: rec[n]["u_dep_v"] - rec["nobias"]["u_dep_v"] for n in _BAR_WORDS.values()}
    right, left = _bars_listed(alt, "right", _BAR_WORDS), _bars_listed(alt, "left", _BAR_WORDS)
    assert right | left == set(move) and not right & left, alt
    assert right == {n for n, d in move.items() if d > 0}, alt
    lo, hi = lf.depletion_doping_figure(pal, lf.DEFAULT_ROOTS, (device, gid)).axes[0].get_xlim()
    mv = lf.UNITS["mv_per_v"]
    short = {
        n for n, d in move.items() if abs(d) * mv / (hi - lo) < lf.STYLE["doping_visible_frac"]
    }
    said = re.search(r"Bars too short to see at this scale show (.+?)\.(?:\s|$)", alt)
    assert (
        set() if said is None else _bars_listed(alt, "too short to see at this scale", _BAR_WORDS)
    ) == short, alt
    longest = max(move, key=lambda n: abs(move[n]))
    name = next(w for w, n in _BAR_WORDS.items() if n == longest)
    assert f"{name[0].upper()}{name[1:]} is the longest" in alt, alt
    # the bar count, and the one muted bar is the no source and drain bar
    import matplotlib.colors as mc

    from gf180tcad.explain import figures as ef

    assert alt.startswith(":alt: " + {len(_BAR_WORDS): "Seven"}[len(move)] + " horizontal bars "), (
        alt
    )
    muted = ("and that bar is muted." if longest == "nosd+nobias"
             else "and the no source and drain bar is muted.")  # fmt: skip
    assert muted in alt, alt
    bars = [
        b
        for b in lf.depletion_doping_figure(pal, lf.DEFAULT_ROOTS, (device, gid)).axes[0].patches
        if b.get_width()
    ]
    muted = [
        b for b in bars if mc.to_hex(b.get_facecolor()) == mc.to_hex(ef.PALETTES[pal]["muted"])
    ]
    assert len(muted) == 1, [mc.to_hex(b.get_facecolor()) for b in bars]
    assert math.isclose(muted[0].get_width(), move["nosd+nobias"] * mv)


@pytest.mark.parametrize("pal", ["light", "dark"])
@pytest.mark.parametrize("tag", list(SWEPT))
def test_reach_alt_text_holds(tag, pal):
    """Each swept cell's reach figure alt text on the record: half the reach dips deeper than
    the reach as committed, its least Cgg between that one's and the cell's without a source and
    drain; twice the reach has its least Cgg and its crossing at the u values the text states."""
    import re

    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    alt = _alt(page, f"depletion-reach-{tag}", pal)
    device, gid = SWEPT[tag]
    rec = _record(device, gid)["variants"]
    sign = 1 if device.startswith("nfet") else -1  # u = polarity * Vg
    assert sign * rec["nobias"]["vg"][0] == -5.0  # index 0 is u = -5 V
    c = {n: rec[n]["cgg_total_ff"] for n in ("nobias", "reach-half", "reach-double", "nosd+nobias")}
    assert "Half the reach dips deeper than the committed reach, towards the curve without" in alt
    assert c["reach-half"][0] - min(c["reach-half"]) > c["nobias"][0] - min(c["nobias"])
    assert min(c["nosd+nobias"]) < min(c["reach-half"]) < min(c["nobias"])
    m = re.search(r"least Cgg near u = ([+−]?[0-9.]+) V and crosses near u = (−?[0-9.]+) V", alt)
    at_text, cross = m.group(1), float(m.group(2).replace("−", "-"))
    vg = rec["reach-double"]["vg"]
    k = c["reach-double"].index(min(c["reach-double"]))
    # the least Cgg's u as the page's dip values write it: two decimals, the 0.05 V grid's step
    assert at_text.replace("−", "-") == _sgn(sign * vg[k], 2), (at_text, sign * vg[k])
    assert round(rec["reach-double"]["u_dep_v"], 1) == cross


def test_doping_changes_say_what_the_page_says():
    """The page's reading of the nfet W10/L0.6 cell's doping changes, on the record: of the three
    properties the reach under the gate moves the depletion crossing most; the moves follow the
    reach in order (half, as committed, twice); with half the reach the least Cgg lies between
    the unchanged cell's and the cell's without a source and drain; with twice the reach the dip
    (Cgg at u = -5 V less the least Cgg) is shallower, not gone."""
    rec = _record("nfet_05v0", "w10p0_l0p60")["variants"]
    base = rec["nobias"]["u_dep_v"]
    move = {n: rec[n]["u_dep_v"] - base for n in rec}
    others = ("peak-half", "peak-double", "depth-shallow", "depth-deep")
    assert abs(move["reach-half"]) > max(abs(move[n]) for n in others)
    assert move["reach-half"] > 0 > move["reach-double"]  # in the order of the reach
    least = {n: min(rec[n]["cgg_total_ff"]) for n in ("nobias", "reach-half", "nosd+nobias")}
    assert least["nosd+nobias"] < least["reach-half"] < least["nobias"]
    assert rec["nobias"]["vg"][0] == -5.0
    dip = {
        n: rec[n]["cgg_total_ff"][0] - min(rec[n]["cgg_total_ff"])
        for n in ("nobias", "reach-double")
    }
    assert 0 < dip["reach-double"] < dip["nobias"]


@pytest.mark.parametrize(("figure", "device", "gid"), [
    ("depletion-mesh-cgg", "nfet_05v0", "w10p0_l0p60"),
    ("depletion-mesh-cgg-pfet", "pfet_05v0", "w10p0_l0p70"),
    ("depletion-mesh-cgg-nfet07", "nfet_05v0", "w10p0_l0p70"),
    *((f"depletion-mesh-cgg-{t}", *SWEPT[t]) for t in FINER_CHECKED)])  # fmt: skip
def test_finer_mesh_alt_text_numbers_hold(figure, device, gid):
    """The finer-mesh Cgg figures' alt texts state a bound on every curve ("All are below X
    percent") and, where given, a floor on the twice-the-reach curve ("stays above Y
    percent"); both hold on the record, |C_selected / C_finer - 1| in percent."""
    import re

    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    block = page[page.index(f"/_generated/limitations/{figure}-light.svg") :]
    alt = block[block.index(":alt: ") :].split("\n", 1)[0]
    rec = _record(device, gid)["variants"]

    def rel(name):
        return [abs(a / b - 1) * 100 for a, b in zip(rec[name]["cgg_total_ff"],
                                                     rec[name + "@finer"]["cgg_total_ff"])]  # fmt: skip

    names = ["nobias", "peak-half", "peak-double", "depth-shallow", "depth-deep", "reach-half",
             "reach-double", "nosd+nobias"]  # fmt: skip
    below = float(re.search(r"All are below ([0-9.]+) percent", alt).group(1))
    assert max(max(rel(n)) for n in names) < below, alt
    assert alt.startswith(f":alt: {({8: 'Eight'})[len(names)]} curves on a log axis"), alt
    from gf180tcad import limitations_figures as lf

    crit = lf.substitutions()["lim_dshift_finer_criterion_pct"]
    assert f"under a dashed line at the {crit} percent criterion" in alt, alt
    above = re.search(r"twice the reach stays above ([0-9.]+) percent", alt)
    if above:
        assert min(rel("reach-double")) > float(above.group(1)), alt


@pytest.mark.parametrize(("figure", "device", "gid"), [
    ("depletion-mesh", "nfet_05v0", "w10p0_l0p60"),
    ("depletion-mesh-pfet", "pfet_05v0", "w10p0_l0p70"),
    ("depletion-mesh-nfet07", "nfet_05v0", "w10p0_l0p70"),
    *((f"depletion-mesh-{t}", *SWEPT[t]) for t in FINER_CHECKED)])  # fmt: skip
def test_finer_mesh_bar_alt_text_sides_hold(figure, device, gid):
    """Each finer-mesh bar figure's alt text names which bars point right and which left; the
    two lists hold every run exactly once, each on the side its change, finer less selected,
    has on the record."""
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    words = {"the unchanged cell's crossing": "nobias", **_BAR_WORDS}

    def listed(alt, side):
        return _bars_listed(alt, side, words)

    for pal in ("light", "dark"):
        block = page[page.index(f"/_generated/limitations/{figure}-{pal}.svg") :]
        alt = block[block.index(":alt: ") :].split("\n", 1)[0]
        rec = _record(device, gid)["variants"]
        own = rec["nobias@finer"]["u_dep_v"] - rec["nobias"]["u_dep_v"]
        change = {n: (rec[n + "@finer"]["u_dep_v"] - rec["nobias@finer"]["u_dep_v"])
                  - (rec[n]["u_dep_v"] - rec["nobias"]["u_dep_v"])
                  for n in words.values() if n != "nobias"}  # fmt: skip
        change["nobias"] = own
        right, left = listed(alt, "right"), listed(alt, "left")
        assert right | left == set(words.values()) and not right & left, alt
        assert right == {n for n, d in change.items() if d > 0}, (pal, alt)
        # "each under N millivolt(s)": every bar, the unchanged cell's included, is under N mV
        import re

        bound = re.search(r"^:alt: (\w+) horizontal bars around a zero line, each under "
                          r"(one millivolt|two millivolts|three millivolts)\.", alt)  # fmt: skip
        assert bound, alt
        assert bound.group(1) == {8: "Eight"}[len(change)], alt  # one bar per run
        n = {"one": 1, "two": 2, "three": 3}[bound.group(2).split()[0]]
        top = max(abs(d) for d in change.values()) * 1e3
        assert n == math.floor(top) + 1, (pal, alt, top)  # the smallest whole bound
        # "Hairline bars are shown by their values": some bar is narrower than the doping
        # figures' visible width, a fraction of the drawn x range
        from gf180tcad import limitations_figures as lf

        lo, hi = lf.depletion_mesh_figure(pal, lf.DEFAULT_ROOTS, (device, gid)).axes[0].get_xlim()
        frac = lf.STYLE["doping_visible_frac"]
        hairline = any(abs(d) * 1e3 / (hi - lo) < frac for d in change.values())
        # the sentence is there exactly when such a bar is
        assert ("Hairline bars are shown by their values." in alt) == hairline, (pal, alt)


@pytest.mark.parametrize(("device", "gid"), [("nfet_05v0", "w10p0_l0p60"),
                                             ("pfet_05v0", "w10p0_l0p70"),
                                             ("nfet_05v0", "w10p0_l0p70"),
                                             *(SWEPT[t] for t in FINER_CHECKED)])  # fmt: skip
def test_finer_mesh_holds_for_the_changed_profiles(device, gid):
    """The page's reading of the finer runs: on the next finer level of the mesh-convergence
    study every C-V curve of the cell (the reference and each changed profile) changes by less
    than that study's criterion, and every move keeps its sign."""
    from gf180tcad.tcad import meshconv

    rec = _record(device, gid)["variants"]
    finer = [n for n in rec if n.endswith("@finer")]
    assert len(finer) == 8
    for name in finer:
        base = name.removesuffix("@finer")
        rel = max(abs(a / b - 1) for a, b in zip(rec[base]["cgg_total_ff"],
                                                  rec[name]["cgg_total_ff"], strict=True))  # fmt: skip
        assert rel < meshconv.CRITERION, name
        if base != "nobias":
            m1 = rec[base]["u_dep_v"] - rec["nobias"]["u_dep_v"]
            m2 = rec[name]["u_dep_v"] - rec["nobias@finer"]["u_dep_v"]
            assert m1 * m2 > 0, name


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_record_pins_what_the_runs_used(device, gid):
    """Each run's commit is on this branch's history, and at it the image, the plugin commit,
    variant.py and the 2D writer's generator_sha256 are the record's. The calibration and the
    poly length bias fit are today's: a new calibration or fit makes the record stale."""
    record = _module("record")
    fit = edgefit.read(device)
    for name, v in _record(device, gid)["variants"].items():
        commit = v["pins"]["commit"]
        subprocess.run(["git", "merge-base", "--is-ancestor", commit, "HEAD"], cwd=REPO_ROOT,
                       check=True)  # fmt: skip
        assert v["pins"]["image"] == _at(commit, "docker/TCAD_IMAGE").decode("utf-8").strip()
        pins = record.pins_at(commit, name)
        assert {k: v["pins"][k] for k in pins} == pins, name
        assert v["calibration_sha256"] == calibration.sha256_file(calibration_file(device))
        if v["with_bias"]:
            assert v["edge_fit"] == {"poly_bias_nm": fit["poly_bias_nm"],
                                     "sha256": edgefit.sha256(device)}  # fmt: skip
            assert v["poly_bias_nm"] == fit["poly_bias_nm"]
        else:
            assert v["edge_fit"] is None and v["poly_bias_nm"] == 0.0, name


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_record_is_what_todays_code_computes(device, gid):
    """What the runs depend on is unchanged since each run's commit: the TCAD code, the devices,
    the plugin pin and the image by ``git diff``, and the run's script's code (variant.py or
    split.py, its docstrings aside)."""
    for name, v in _record(device, gid)["variants"].items():
        script = f"experiments/depletion-shift/{v['pins']['script']}"
        now = _code((REPO_ROOT / script).read_text("utf-8"))
        commit = v["pins"]["commit"]
        changed = subprocess.run(["git", "diff", "--name-only", commit, "HEAD", "--",
                                  "src/gf180tcad/tcad", "src/gf180tcad/devices.py",
                                  "third_party/gplugins", "docker/TCAD_IMAGE"],
                                 cwd=REPO_ROOT, capture_output=True, text=True,
                                 check=True).stdout  # fmt: skip
        assert changed == "", (name, changed)
        assert _code(_at(commit, script).decode("utf-8")) == now, name


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_bias_raises_the_accumulation_cgg(device, gid):
    """At equal source/drain, the variant with the poly bias (a longer gate) has the larger Cgg at
    u = -5 V, so two variants' curves relabelled across the bias fail."""
    rec = _record(device, gid)["variants"]
    pairs = [(a, b) for a, b in (("committed", "nobias"), ("nosd", "nosd+nobias"))
             if a in rec and b in rec]  # fmt: skip
    assert pairs
    for with_bias, without in pairs:
        assert rec[with_bias]["cgg_total_ff"][0] > rec[without]["cgg_total_ff"][0]
    for v in rec.values():
        assert DEVICES[device].polarity * v["vg"][0] == -5.0


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_source_and_drain_raise_the_least_cgg(device, gid):
    """At equal bias, the variant with the source/drain doping has the larger least Cgg, so two
    variants' curves relabelled across the doping fail."""
    rec = _record(device, gid)["variants"]
    pairs = [(a, b) for a, b in (("committed", "nosd"), ("nobias", "nosd+nobias"),
                                 ("float", "contacts"), ("float", "nosd+nobias"))
             if a in rec and b in rec]  # fmt: skip
    assert pairs
    for with_sd, without in pairs:
        assert min(rec[with_sd]["cgg_total_ff"]) > min(rec[without]["cgg_total_ff"])


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_crossings_come_from_the_curves(device, gid):
    """The validation's comparison of each recorded curve gives the recorded crossings."""
    target = calcv.load_target(device, geometry_of(device, gid))
    polarity = DEVICES[device].polarity
    for name, v in _record(device, gid)["variants"].items():
        assert v["points"] == len(v["vg"]) == len(v["cgg_total_ff"]) == len(target.tt.vg)
        comp, _ = calcv.compare(target, v["vg"], v["cgg_total_ff"], polarity)
        assert comp["metrics"]["dv_dep_v"] == v["dv_dep_v"], name
        assert comp["metrics"]["dv_inv_v"] == v["dv_inv_v"], name
        assert comp["tcad_crossings"]["u_dep"] == v["u_dep_v"], name
        assert comp["spice_regions"]["u_dep"] == v["spice_u_dep_v"], name


@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_committed_variant_is_the_committed_cell(device, gid):
    """The ``committed`` variant reproduces the committed calibrated 2D cell's Cgg, so the
    other variants differ from the cell only by what they remove. At nfet W10/L0.6, 143 of its
    201 points are bit-identical to the cell's cv.csv and the rest within 9.1e-9 relative; at
    pfet W10/L0.7 all 201 are. So the bound is 1e-8 (the other variants differ from it by 1.4e-5
    or more); its depletion crossing shift is the validation's within 1e-9 V."""
    v = _record(device, gid)["variants"]["committed"]
    cols, _ = io.read_csv(
        REPO_ROOT / "results" / "tcad" / "moscap2d" / device / "calibrated" / gid / "cv.csv"
    )
    assert list(cols["vg"]) == v["vg"]
    for vg, got, want in zip(v["vg"], v["cgg_total_ff"], cols["cgg_total"], strict=True):
        assert math.isclose(got, want, rel_tol=1e-8), (vg, got, want)
    validation = json.loads(
        (REPO_ROOT / "results" / "tcad" / "validation" / f"{device}.json").read_text("utf-8")
    )
    assert math.isclose(v["dv_dep_v"], validation["two_d"][gid]["metrics"]["dv_dep_v"],
                        rel_tol=0, abs_tol=1e-9)  # fmt: skip


@pytest.mark.sandbox
@pytest.mark.parametrize(("device", "gid"), CELLS)
def test_rerun_reproduces_the_record(device, gid, tmp_path):
    """A rerun of the ``nosd+nobias`` variant in the sandbox, on today's code, gives the
    record's curve exactly (under two hours, one 16 GiB job). It is the evidence of every
    restamp that the record is still what today's code computes."""
    work = tmp_path / "work"
    r = subprocess.run([sys.executable, str(HERE / "run.py"), str(work), device, gid,
                        "nosd+nobias"], cwd=REPO_ROOT, check=False)  # fmt: skip
    assert r.returncode == 0
    got = json.loads((work / device / gid / "nosd+nobias" / "result.json").read_bytes())
    want = _record(device, gid)["variants"]["nosd+nobias"]
    assert got["vg"] == want["vg"]
    assert [c * got["w_um"] for c in got["cgg_ff_per_um"]] == want["cgg_total_ff"]


def test_record_pins_and_keeps_a_finer_run(monkeypatch, tmp_path):
    """record.py pins a finer.py run with finer.py and the script it ran the variant with, and
    keeps the run's mesh level, which the C-V reader does not see."""
    record = _module("record")
    pins = record.pins_at("HEAD", "nobias@finer")
    sha = {n: hashlib.sha256(_at("HEAD", f"experiments/depletion-shift/{n}")).hexdigest()
           for n in ("finer.py", "variant.py")}  # fmt: skip
    assert (pins["script"], pins["script_sha256"]) == ("finer.py", sha["finer.py"])
    assert (pins["base_script"], pins["base_script_sha256"]) == ("variant.py", sha["variant.py"])
    assert "base_script" not in record.pins_at("HEAD", "nobias")
    run = tmp_path / "nfet_05v0" / "w10p0_l0p60" / "nobias@finer"
    run.mkdir(parents=True)
    result = {"variant": "nobias@finer", "gid": "w10p0_l0p60", "with_bias": False,
              "with_sd": True, "poly_bias_nm": 0.0, "vg": [0.0], "w_um": 10.0,
              "cgg_ff_per_um": [1.0], "calibration_sha256": "x", "edge_fit": None,
              "elapsed_s": 1.0, "mesh_level": 2, "mesh": {"h": 1.0}}  # fmt: skip
    (run / "result.json").write_text(json.dumps(result), "utf-8")
    (run / "pins.json").write_text(json.dumps({"commit": "c"}), "utf-8")
    seen = {}

    def crossings(device, gid, result):
        seen["keys"] = {k for k in result if k not in record.EXTRA}
        return {}

    monkeypatch.setattr(record, "crossings", crossings)
    monkeypatch.setattr(record, "pins_at", lambda commit, name: {})
    out = tmp_path / "record.json"
    assert record.main(tmp_path, "nfet_05v0", "w10p0_l0p60", out) == 0
    assert "mesh_level" not in seen["keys"]
    kept = json.loads(out.read_text("utf-8"))["variants"]["nobias@finer"]
    assert (kept["mesh_level"], kept["mesh"]) == (2, {"h": 1.0})
