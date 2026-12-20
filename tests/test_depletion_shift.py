# SPDX-License-Identifier: Apache-2.0
"""The depletion-shift record of issue #108 (experiments/depletion-shift/): which variants it
holds, what its runs used, its crossings computed again from its curves, and its ``committed``
variant against the committed calibrated 2D cell."""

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
CELLS = [("nfet_05v0", "w10p0_l0p60"), ("pfet_05v0", "w10p0_l0p70"), ("nfet_05v0", "w10p0_l0p70")]
#: The variants each cell's record holds.
CELL_VARIANTS = {
    ("nfet_05v0", "w10p0_l0p60"): [
        "committed",
        "nobias",
        "nosd",
        "nosd+nobias",
        "float",
        "contacts",
    ],
    ("pfet_05v0", "w10p0_l0p70"): ["committed", "nobias", "nosd+nobias", "float"],
    ("nfet_05v0", "w10p0_l0p70"): ["committed", "nobias", "nosd+nobias", "float"],
}


def _module(name: str):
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
    assert set(rec["variants"]) <= {*variants, *splits, *doping}
    for name, v in rec["variants"].items():
        assert v["pins"]["variant"] == name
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


def test_doping_variants_change_one_property():
    """Each doping variant changes one property of the source/drain profile by its factor and
    keeps the other two: the peak (stack.build's override), the junction depth (a copy of the
    process description, the file untouched) or the lateral straggle ratio (the stack
    module's constant); the vertical straggle follows the peak and the depth."""
    from gf180tcad.tcad import stack as st
    from gf180tcad.tcad.__main__ import load_params

    doping = _module("doping")
    assert doping.DOPING == {
        "peak-half": ("sd_peak_cm3", 0.5), "peak-double": ("sd_peak_cm3", 2.0),
        "depth-shallow": ("xj_um", 0.75), "depth-deep": ("xj_um", 1.25),
        "reach-half": ("lateral_straggle_ratio", 0.5),
        "reach-double": ("lateral_straggle_ratio", 2.0),
    }  # fmt: skip
    proc, _sha = load_params("nfet_05v0", "calibrated")
    base = proc.values()
    ratio0 = st.LATERAL_STRAGGLE_RATIO
    for name, (prop, factor) in doping.DOPING.items():
        new, ratio, peak, value = doping.changed(proc, name)
        got = {"sd_peak_cm3": peak, "xj_um": new.values()["xj_um"],
               "lateral_straggle_ratio": ratio}  # fmt: skip
        want = {"sd_peak_cm3": base["sd_peak_cm3"], "xj_um": base["xj_um"],
                "lateral_straggle_ratio": ratio0}  # fmt: skip
        want[prop] *= factor
        assert got == pytest.approx(want), name
        assert value == pytest.approx(want[prop]), name
        # everything else in the process description is unchanged
        rest = {k: v for k, v in new.values().items() if k != "xj_um"}
        assert rest == {k: v for k, v in base.items() if k != "xj_um"}, name
        assert st.sd_straggle_um(new, peak) == pytest.approx(
            want["xj_um"] / math.sqrt(2 * math.log(want["sd_peak_cm3"] / base["n_ch_cm3"]))
        ), name
    assert proc.values() == base and st.LATERAL_STRAGGLE_RATIO == ratio0  # nothing changed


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
    nrec = _record(*lf.DSHIFT_NFET07_CELL)["variants"]
    nparts = {k: (nrec[n]["with_bias"], nrec[n]["sd_doping"], nrec[n]["sd_contacts"])
              for k, n in lf.DSHIFT_NFET07.items()}  # fmt: skip
    assert nparts == {
        "committed": (True, True, True), "nobias": (False, True, True),
        "float": (False, True, False), "bare": (False, False, False),
    }  # fmt: skip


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
    target = calcv.load_target(device, geometry_of(device, gid))
    want["lim_dshift_nfet07_spice_c_min"] = f"{min(target.tt.cgg_ff):.{c_digits}f}"
    want["lim_dshift_nfet07_bias_nm"] = f"{nrec['committed']['poly_bias_nm']:g}"
    assert subs == want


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
