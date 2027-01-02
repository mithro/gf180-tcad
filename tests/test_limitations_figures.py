# SPDX-License-Identifier: Apache-2.0
"""The figures of the limitations pages (gf180tcad.limitations_figures): deterministic light and
dark twins, drawn from the committed files, each embedded as a pair and cited on its page, and
each showing the numbers its page states."""

import ast
import itertools
import json
import math
import os
import re
import subprocess
import sys
import textwrap

import pytest
from optional import importorskip

importorskip("matplotlib", reason="needs the docs dependency group")

import matplotlib.colors
import numpy as np
import test_explained
from figure_looks import hollow as _hollow
from figure_looks import look as _look
from figure_looks import palette as _palette
from figure_looks import palette_of_colour as _palette_of_colour
from figure_looks import scatter_marker as _scatter_marker
from matplotlib.collections import PathCollection, PolyCollection
from matplotlib.figure import Figure
from matplotlib.lines import Line2D
from matplotlib.patches import Rectangle
from test_explained import numeric_literals

from gf180tcad import io, manifest
from gf180tcad import limitations_figures as lf
from gf180tcad.calibrate import cv as calcv
from gf180tcad.calibrate.cv import No2DResult
from gf180tcad.devices import DEVICES, geometry_id
from gf180tcad.explain import figures as ef
from gf180tcad.known import KNOWN_ENGINE_DIFFS
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.spice import xyce
from gf180tcad.tcad import analytic, meshconv, process, stack

PAGES = sorted((REPO_ROOT / "docs" / "limitations").glob("*.md"))
SRC = REPO_ROOT / "src" / "gf180tcad" / "limitations_figures.py"

# Every figure (test_figures_listed_here_are_all_the_figures holds the list complete).
FIGURES = [
    "engine-diff",
    "engine-subthreshold",
    "vertex-grid",
    "c-over-cox",
    "twod-validation",
    "twod-metrics",
    "roundoff",
    "memory-trim",
    "memory-repeats",
    "precision-timing",
    "depletion-shift",
    "depletion-split",
    "depletion-pfet",
    "depletion-nfet07",
    "depletion-doping",
    "depletion-reach",
    "depletion-mesh",
    "depletion-doping-pfet",
    "depletion-doping-nfet07",
    "depletion-pfet05",
    "depletion-doping-pfet05",
    "depletion-reach-pfet05",
    *(
        f"depletion{kind}-{tag}"
        for tag in lf.DSHIFT_SWEPT
        if tag != "pfet05"
        for kind in ("", "-doping", "-reach")
    ),
    *(f"depletion-mesh{kind}-{tag}" for tag in lf.DSHIFT_FINER_CHECKED for kind in ("", "-cgg")),
    "depletion-mesh-cgg",
    "depletion-mesh-pfet",
    "depletion-mesh-cgg-pfet",
    "depletion-mesh-nfet07",
    "depletion-mesh-cgg-nfet07",
    "sd-profile",
    "mesh-grading",
    "meshconv-1d",
    "meshconv-2d",
    "meshconv-2d-fitted",
    "pn-slab",
    "pin-depletion",
    "abrupt-junction",
    "edge-sensitivity",
    "edge-rerun",
    "charon-strip",
    "charon-cv",
    "charon-hard-range",
    "charon-structures",
    "charon-tolerance",
    "charon-doping",
    "charon-checks",
    "charon-newton",
    "charon-traps",
]

_RENDER = textwrap.dedent(
    """
    import sys
    from gf180tcad import limitations_figures
    sys.stdout.buffer.write(limitations_figures.FIGURES[sys.argv[1]](sys.argv[2]))
    """
)


def _lines(fig, gid: str):
    """Every line of ``fig`` whose gid is ``gid``."""
    return [ln for ax in fig.axes for ln in ax.get_lines() if ln.get_gid() == gid]


def test_figures_listed_here_are_all_the_figures():
    assert sorted(FIGURES) == sorted(lf.FIGURES)


@pytest.mark.parametrize("figure", FIGURES)
@pytest.mark.parametrize("palette", ["light", "dark"])
def test_svg_deterministic(figure, palette):
    """Two fresh processes with different hash seeds give the same bytes, with text kept as text,
    no date and no host path."""
    runs = []
    for seed in ("1", "2"):
        env = {**os.environ, "PYTHONHASHSEED": seed}
        r = subprocess.run(
            [sys.executable, "-c", _RENDER, figure, palette],
            env=env, capture_output=True, check=True, timeout=300,
        )  # fmt: skip
        runs.append(r.stdout)
    a, b = runs
    assert a.startswith(b"<?xml") and b"<text" in a and a == b
    assert b"<dc:date>" not in a and str(REPO_ROOT).encode() not in a


def test_figures_have_dark_twins_and_every_page_embeds_pairs(tmp_path):
    lf.write_all(tmp_path)
    light = sorted(p.name.removesuffix("-light.svg") for p in tmp_path.glob("*-light.svg"))
    dark = sorted(p.name.removesuffix("-dark.svg") for p in tmp_path.glob("*-dark.svg"))
    assert light == dark == sorted(lf.FIGURES)
    for name in light:
        assert (tmp_path / f"{name}-light.svg").read_bytes() != (
            tmp_path / f"{name}-dark.svg"
        ).read_bytes()
    used = set()
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for name in re.findall(r"/_generated/limitations/([\w-]+)-light\.svg", text):
            assert f"/_generated/limitations/{name}-dark.svg" in text, (page.name, name)
            assert name in lf.FIGURES, (page.name, name)
            used.add(name)
        assert text.count(":figclass: only-light") == text.count(":figclass: only-dark"), page
    assert used == set(lf.FIGURES), f"drawn but on no page: {sorted(set(lf.FIGURES) - used)}"


# --- the engine cross-check ---------------------------------------------------------------------


def test_engine_diff_figure_draws_the_known_failures():
    """The cases above the threshold are exactly the known ones at every nfet geometry, with the
    page's values, and the drawn markers are the computed engine differences."""
    d = lf.engine_diffs()
    above = {(dev, sweep) for (dev, _gid, sweep), v in d.items() if v > xyce.ENGINE_DIFF_THRESHOLD}
    assert above == set(KNOWN_ENGINE_DIFFS)
    assert sum(v > xyce.ENGINE_DIFF_THRESHOLD for v in d.values()) == 12
    # The stock column of the engine-cross-check page's two tables, W10/L0.6.
    assert round(d[("nfet_05v0", "w10p0_l0p60", "idvg_lin")], 5) == 5.62e-3
    assert round(d[("nfet_05v0", "w10p0_l0p60", "idvg_sat")], 5) == 6.05e-3
    fig = lf.engine_diff_figure("light")
    for device in ("nfet_05v0", "pfet_05v0"):
        for sweep in ("idvg_lin", "idvg_sat", "idvd"):
            (line,) = _lines(fig, f"{device} {sweep}")
            want = [d[(device, geometry_id(g), sweep)] for g in lf._geometries(device)]
            assert np.array_equal(line.get_ydata(), want)


def test_subthreshold_figure_shows_the_constant_offset():
    """In subthreshold (the page's 1 nA to 1 µA span of Vg) Xyce is 0.58 to 0.59 % higher."""
    c = lf.evidence_curves()
    m = (c["vg"] >= 0.28) & (c["vg"] <= 0.56)
    assert np.all((c["rel"][m] > 0.0058) & (c["rel"][m] < 0.0059))
    fig = lf.engine_subthreshold_figure("light")
    (line,) = _lines(fig, "relative difference")
    assert np.array_equal(line.get_ydata(), c["rel"] * 100, equal_nan=True)


# --- the 2D MOS capacitor -----------------------------------------------------------------------


def test_vertex_grid_meshes_15p2_nm_as_15_nm():
    """The moscap2d page: a 15.2 nm oxide on the 1 nm grid is meshed 15.0 nm thick, Cox 1.3 % too
    large; on the fix's grid it is meshed within 1e-4 relative."""
    v = lf.vertex_grid()
    assert v["t_ox_nm"] == 15.2 and math.isclose(v["default_nm"], 15.0)
    assert round(v["default_cox_error"] * 100, 1) == 1.3
    assert abs(v["fix_nm"] / v["t_ox_nm"] - 1) < 1e-4
    assert v["fix_grid_nm"] == stack.POINT_TOLERANCE_UM * 1e3


def test_c_over_cox_figure_draws_the_committed_curves():
    """1D below 1 at ±5 V with the mesh-convergence page's values; the 2D cells above 1 per drawn
    area at Lmin; the Lmin AC points on the QS curve within 1e-5; L = 2 µm QS only, resumed."""
    page_1d = {"nfet_05v0": (0.98099, 0.97302), "pfet_05v0": (0.95135, 0.97915)}
    for device, (at_m5, at_p5) in page_1d.items():
        k = lf.c_over_cox(device)
        pol = DEVICES[device].polarity
        one = dict(zip(np.round(k["one_d"]["u"] * pol, 6), k["one_d"]["ratio"], strict=True))
        assert round(one[-5.0], 5) == at_m5 and round(one[5.0], 5) == at_p5
        assert k["one_d"]["ratio"].max() < 1  # the mesh-convergence page: below 1 at every bias
        lmin, l2 = lf.CCOX_CELLS[device]
        q = dict(zip(np.round(k[lmin]["u"], 6), k[lmin]["ratio"], strict=True))
        assert q[-5.0] > 1 and q[5.0] > 1
        assert len(k[lmin]["u_ac"]) == 21
        for u, r in zip(k[lmin]["u_ac"], k[lmin]["ratio_ac"], strict=True):
            assert abs(r / q[round(u, 6)] - 1) < 1e-5
        assert len(k[l2]["u_ac"]) == 0 and k[l2]["resumed"] == {"qs": 4}
    fig = lf.c_over_cox_figure("light")
    (line,) = _lines(fig, "nfet_05v0 w10p0_l0p60 AC")
    assert np.array_equal(line.get_ydata(), lf.c_over_cox("nfet_05v0")["w10p0_l0p60"]["ratio_ac"])


def test_two_d_metrics_are_the_validation_files():
    """At the fitted poly length bias every compared nfet cell lies above SPICE on the
    accumulation plateau and below it on the inversion plateau, and every 2D depletion crossing
    but the pfet W10/L0.5 one lies below SPICE's (issue #108), as the moscap2d page's figure
    text says; the Disagree cells are the four of the limitations index."""
    rows = lf.two_d_metrics()
    assert len(rows) == 10
    assert all(r["acc"] > 0 > r["inv"] for r in rows if r["device"] == "nfet_05v0")
    above = {(r["device"], geometry_id(r["geometry"])) for r in rows if r["dv_dep_mv"] >= 0}
    assert above == {("pfet_05v0", "w10p0_l0p50")}
    disagree = {
        (r["device"], geometry_id(r["geometry"])) for r in rows if r["verdict"] == "Disagree"
    }
    assert disagree == {
        ("nfet_05v0", "w10p0_l0p60"), ("nfet_05v0", "w10p0_l0p70"), ("nfet_05v0", "w1p6_l0p70"),
        ("pfet_05v0", "w10p0_l2p00"),
    }  # fmt: skip
    for r in rows:
        rec = lf.validation_record(r["device"])["two_d"][geometry_id(r["geometry"])]
        assert r["dv_dep_mv"] == rec["metrics"]["dv_dep_v"] * 1e3
        assert abs(r["acc"]) == rec["metrics"]["plateau_acc_max_rel"] * 100
        assert abs(r["inv"]) == rec["metrics"]["plateau_inv_max_rel"] * 100


def test_two_d_validation_marks_the_recorded_crossings():
    fig = lf.two_d_validation_figure("light")
    for (device, gid), ax in zip(lf.VALIDATION_CELLS, fig.axes, strict=False):
        rec = lf.validation_record(device)["two_d"][gid]
        (dot,) = [ln for ln in ax.get_lines() if ln.get_gid() == "2D u_dep"]
        assert dot.get_xdata()[0] == rec["tcad_crossings"]["u_dep"]
        (ring,) = [ln for ln in ax.get_lines() if ln.get_gid() == "SPICE u_dep"]
        assert ring.get_xdata()[0] == rec["spice_regions"]["u_dep"]
        assert rec["verdict"] == "Disagree"


def test_roundoff_points_are_below_the_criterion():
    """Each accepted solve's update is above what the criterion asks for at its smallest |psi|
    and below the acceptance bound, as the moscap2d page describes (1.6e-16 V, bound 4.2e-15 V)."""
    k = lf.roundoff_points()
    assert len(k["points"]) == 3 and k["rel_tol"] == 1e-10
    for p in k["points"]:
        need = k["rel_tol"] * (p["min_abs_psi"] + lf.TOOLS["devsim_rel_offset_v"])
        assert need < p["abs_error"] < p["roundoff_bound"]
        assert round(p["abs_error"], 17) in (1.6e-16, 1.5e-16)
        assert round(p["roundoff_bound"], 16) == 4.2e-15


def test_sd_profile_straggles_are_the_pages():
    """The figure's straggles for 5e19, 1e20 and 2e20 cm⁻³ are the ones the moscap2d page prints
    (lim_sd_straggle_*, from the source/drain peak records); every vertical profile meets the
    body doping at XJ."""
    k = lf.sd_profiles()
    assert [p["peak"] for p in k["peaks"]] == [5e19, 1e20, 2e20]
    subs = lf.substitutions()
    page = [subs[f"lim_sd_straggle_{key}_nm"] for key in ("lo", "ref", "hi")]
    assert [f"{p['straggle_um'] * 1e3:.1f}" for p in k["peaks"]] == page
    for p in k["peaks"]:
        at_xj = p["peak"] * math.exp(-(k["xj_um"] ** 2) / (2 * p["straggle_um"] ** 2))
        assert math.isclose(at_xj, k["n_body"], rel_tol=1e-12)


# --- mesh convergence ---------------------------------------------------------------------------


def test_mesh_grading_fixed_levels_share_the_bulk_slope():
    """With the grading fixed, every level has the same size beyond a few nm; refined, each level
    is the start size times its scale (the moscap2d page's size_r(d) = r·size(d))."""
    k = lf.grading_curves()
    assert [lv["scale"] for lv in k["levels"]] == list(meshconv.LEVELS_BY_DIM[2])
    d = k["d_nm"]
    far = (d > 50) & (d < 250)
    base = k["levels"][0]["refined"]
    for lv in k["levels"]:
        assert np.allclose(lv["fixed"][far], base[far], rtol=0.05)
        assert np.allclose(lv["refined"], base * lv["scale"], rtol=1e-12)


@pytest.mark.parametrize("dim", [1, 2])
def test_meshconv_figures_draw_the_reports(dim):
    """The largest change of each level is the report's, and the mesh-convergence page's table."""
    page = {
        1: {"nfet_05v0": [3.7e-5, 3.0e-5, 1.5e-5], "pfet_05v0": [3.8e-5, 2.9e-5, 1.4e-5]},
        2: {"nfet_05v0": [0.00256, 0.00092], "pfet_05v0": [0.00170, 0.00076]},
    }[dim]
    k = lf.meshconv_curves(dim)
    for device, want in page.items():
        got = [float(np.max(lv["change"])) for lv in k[device]["levels"]]
        digits = 6 if dim == 1 else 5
        assert [round(g, digits) for g in got] == want
        assert k[device]["selected"] == (0 if dim == 1 else 1)


# --- the plugin history ---------------------------------------------------------------------------


def test_pn_slab_figure_draws_the_records():
    """The junction drop stays at 0.83450 V at every step of both records while anode − cathode
    falls by 0.1 V a step: the plugin-history page's ramp tables."""
    for name in lf.plugin_records():
        steps = lf.pn_slab_steps(name)
        assert [s["bias"] for s in steps] == [0.0, 0.1, 0.2]
        assert {round(s["drop"], 5) for s in steps} == {0.8345}
        amc = [round(s["anode_minus_cathode"], 4) for s in steps]
        assert amc == [0.9587, 0.8587, 0.7587]
    fig = lf.pn_slab_figure("light")
    (line,) = _lines(fig, "v0.8.0 drop")
    assert np.array_equal(line.get_ydata(), [s["drop"] for s in lf.pn_slab_steps("v0.8.0")])


def test_pin_widths_are_the_pages():
    k = lf.pin_widths()
    for pts in k.values():
        assert [(b, round(w, 3)) for b, w in pts] == [(0.0, 0.069), (-1.0, 0.138)]


def test_page_figures_render_in_both_palettes():
    for name in lf.FIGURES:
        for palette in ef.PALETTES:
            assert lf.FIGURES[name](palette).startswith(b"<?xml"), name


# The figures drawn from no results tree: the process files and the meshing and stack code.
NO_ROOT = {"vertex-grid", "sd-profile"}


@pytest.mark.parametrize("name", sorted(set(FIGURES) - NO_ROOT))
def test_figure_data_come_from_the_roots(name, tmp_path):
    """A figure reads the trees it is given: empty trees are a missing-file error (an OSError,
    or calibrate.cv's No2DResult for the 2D cells), never a figure drawn from the committed
    trees."""
    roots = lf.Roots(spice=tmp_path / "spice", older_pdk=tmp_path / "old", tcad=tmp_path / "tcad")
    with pytest.raises((OSError, No2DResult)):
        lf.FIGURES[name]("light", roots)


def test_plugin_root_is_beside_the_spice_tree(tmp_path):
    assert lf.plugin_root() == lf.PLUGIN_ROOT
    roots = lf.Roots(spice=tmp_path / "spice", tcad=tmp_path / "tcad")
    assert lf.plugin_root(roots) == tmp_path / "plugin-history"


def test_validation_files_exist():
    for device in DEVICES:
        assert json.loads((REPO_ROOT / "results" / "tcad" / "validation" / f"{device}.json")
                          .read_text("utf-8"))["two_d"]  # fmt: skip


# --- no number typed into the code: numeric literals and digits in strings -----------------------


def string_digits(source: str, allowed: set[str]) -> list[tuple[int, str]]:
    """(line, text) of each string literal of the module (f-string parts included) that holds a
    digit once the ``allowed`` names are taken out. Skipped: docstrings, raise messages, format
    specs and the :data:`TABLES` (STYLE, UNITS and TOOLS, where each number has its source). A
    number in a label must come from the data, the code that defines it or TOOLS."""
    tree = ast.parse(source)
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise):
            skip |= set(ast.walk(node))
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            skip |= set(ast.walk(node.format_spec))
        if isinstance(node, ast.Module | ast.FunctionDef | ast.ClassDef) and node.body:
            first = node.body[0]
            if isinstance(first, ast.Expr) and isinstance(first.value, ast.Constant):
                skip.add(first.value)
        targets = getattr(node, "targets", None) or [getattr(node, "target", None)]
        if isinstance(node, ast.Assign | ast.AnnAssign) and any(
            isinstance(t, ast.Name) and t.id in TABLES for t in targets
        ):
            skip |= set(ast.walk(node))
    out = []
    for node in ast.walk(tree):
        if node in skip or not isinstance(node, ast.Constant) or not isinstance(node.value, str):
            continue
        if node.value.isidentifier():
            continue  # a key or a name (n_ch_cm3, slab90, moscap2d), never a label's number
        text = node.value
        for name in sorted(allowed, key=len, reverse=True):
            text = text.replace(name, "")
        if re.search(r"\d", text):
            out.append((node.lineno, node.value))
    return out


TABLES = ("STYLE", "UNITS", "TOOLS")


def _allowed_names() -> set[str]:
    """Names that hold digits but are identifiers, not numbers: the devices and their geometry
    ids, the plugin-history record files, the figures, the Charon C-V runs, the dimensions of the
    model, the model's name and the text encoding."""
    gids = {geometry_id(g) for d in DEVICES.values() for g in d.geometries}
    names = set(DEVICES) | gids | set(lf.PLUGIN_FILES) | set(lf.LATEST_FILES) | set(lf.FIGURES)
    names |= set(lf.CHARON_REF.values()) | set(lf.CHARON_CHECKS)  # record keys of cv.json
    names |= {lf.CHARON_REF_VARIANT, lf.CHARON_TIGHT_STUDY, *lf.CHARON_LOOSE_PAIR}  # record keys
    names |= {n for by in lf.CHARON_B7_PAIRS.values() for name, refs in by.values()
              for n in (name, *refs)}  # fmt: skip
    names |= set(lf.CHARON_TIGHT) | set(lf.CHARON_CHECK_PANELS)
    names |= set(lf.CHARON_STALL_STUDIES)
    return names | {"1D", "2D", "BSIM4", "utf-8"}


def test_figure_code_has_no_numeric_literals(monkeypatch):
    """Numbers only in STYLE, UNITS and TOOLS (the tools' defaults, each with its source)."""
    monkeypatch.setattr(test_explained, "TABLES", TABLES)
    found = numeric_literals(SRC.read_text(encoding="utf-8"))
    assert not found, f"number literals outside STYLE, UNITS and TOOLS: {found}"


def test_figure_strings_type_no_numbers():
    found = string_digits(SRC.read_text(encoding="utf-8"), _allowed_names())
    assert not found, f"numbers typed into strings (derive them from the data): {found}"


def test_positive_control_string_digits():
    src = (
        '"""Module docstring at 25 C."""\n'
        'TOOLS = {"version": "4.6.1"}\n'
        'NAMES = {"a": "2D, calibrated at 25 C"}\n'
        "def f(ax, g):\n"
        '    """At 1 MHz."""\n'
        "    ax.plot([], label='ngspice (BSIM4 4.5)')\n"
        "    ax.set_xlabel(f'Vg (V), Vds = {g:g} V, Vbs = 0')\n"
        "    ax.text(0, 0, 'nfet_05v0 2D')\n"
        "    ax.plot([], g['n_ch_cm3'])\n"
        "    ax.text(0, 0, f'{g:.0e}')\n"
        "    raise ValueError('2 things')\n"
    )
    found = sorted(line for line, _ in string_digits(src, {"nfet_05v0", "2D"}))
    assert found == [3, 6, 7]


# --- the drawn data: every artist of every figure against the committed files ------------------
#
# Each check_<figure> draws nothing itself: it reads the committed files here, independently of
# gf180tcad.limitations_figures, and compares every line, scatter, fill and bar of the figure (found
# by its gid) with them. Drawn.done() fails on an artist no check compared, so a new curve cannot
# go untested, and test_every_drawn_artist_is_checked doubles each artist in turn and requires
# the check to fail.

DEV = ("nfet_05v0", "pfet_05v0")
SWEEPS = ("idvg_lin", "idvg_sat", "idvd")


def _csv(*parts) -> dict:
    return io.read_csv(REPO_ROOT.joinpath("results", *parts))[0]


def _json(*parts) -> dict:
    return json.loads(REPO_ROOT.joinpath("results", *parts).read_text("utf-8"))


def _close(a, b, rel=1e-12) -> bool:
    a, b = np.asarray(a, float), np.asarray(b, float)
    return a.shape == b.shape and np.allclose(a, b, rtol=rel, atol=0, equal_nan=True)


def _by_falling_w_l(device: str):
    return sorted(DEVICES[device].geometries, key=lambda g: (-g.w_um, -g.l_um))


def _artists(fig) -> list:
    """Every drawn artist of ``fig``: the lines, collections and patches of its axes."""
    return [a for ax in fig.axes for a in (*ax.get_lines(), *ax.collections, *ax.patches)]


class Drawn:
    """The artists of a figure by gid, remembering which ones a check has compared."""

    def __init__(self, fig):
        self.fig, self.seen = fig, set()

    def __call__(self, gid: str, ax=None):
        axes = [ax] if ax is not None else self.fig.axes
        found = [a for x in axes for a in (*x.get_lines(), *x.collections, *x.patches)
                 if a.get_gid() == gid]  # fmt: skip
        assert len(found) == 1, (gid, len(found))
        self.seen.add(id(found[0]))
        return found[0]

    def line(self, gid: str, x, y, ax=None, **look):
        """A line's points and, when given, its legend label, colour, line style, marker and
        whether the marker is filled (keywords of :func:`_look`)."""
        ln = self(gid, ax)
        assert _close(ln.get_xdata(), x), (gid, "x")
        assert _close(ln.get_ydata(), y), (gid, "y")
        _look(ln, gid, **look)

    def hline(self, gid: str, y, ax=None, *, label=None, color=None, ls=None):
        ln = self(gid, ax)
        assert _close(ln.get_ydata(), [y, y]), gid
        _look(ln, gid, label=label, color=color, ls=ls)

    def vline(self, gid: str, x, ax=None, **look):
        ln = self(gid, ax)
        assert _close(ln.get_xdata(), [x, x]), gid
        _look(ln, gid, **look)

    def points(self, gid: str, x, y, ax=None, *, color=None):
        """A scatter's points and, when given, their colour."""
        sc = self(gid, ax)
        off = sc.get_offsets()
        assert _close(off[:, 0], x) and _close(off[:, 1], y), gid
        if color is not None:
            want = matplotlib.colors.to_hex(color)
            assert {matplotlib.colors.to_hex(c) for c in sc.get_facecolor()} == {want}, gid

    def hspan(self, gid: str, lo, hi, ax=None):
        r = self(gid, ax)
        assert _close([r.get_y(), r.get_y() + r.get_height()], [lo, hi]), gid

    def fill(self, gid: str, x, lo, hi, ax=None):
        """A fill_between of lo to hi over x: its outline is exactly those points."""
        got = np.unique(np.asarray(self(gid, ax).get_paths()[0].vertices, float), axis=0)
        x = np.asarray(x, float)
        want = np.unique(np.concatenate([np.column_stack([x, np.broadcast_to(lo, x.shape)]),
                                         np.column_stack([x, np.broadcast_to(hi, x.shape)])]),
                         axis=0)  # fmt: skip
        assert got.shape == want.shape and _close(got, want), gid

    def done(self):
        missing = [a.get_gid() for a in _artists(self.fig) if id(a) not in self.seen]
        assert not missing, f"drawn but compared with no file: {missing}"


def check_engine_diff(fig):
    forced = json.loads(
        (REPO_ROOT / "data" / "spice" / "engine-forced-bsim46.json").read_text("utf-8")
    )
    d = Drawn(fig)
    pal = _palette(d("threshold", fig.axes[0]), "text")
    looks = {"idvg_lin": ("o", "electron"), "idvg_sat": ("s", "hole"), "idvd": ("^", "highlight")}
    assert sorted(looks) == sorted(SWEEPS)
    for ax, device in zip(fig.axes, DEV, strict=True):
        gs = _by_falling_w_l(device)
        assert [t.get_text() for t in ax.get_xticklabels()] == [lf._label(g) for g in gs]
        ticks = ax.get_xticks()
        for sweep in SWEEPS:
            want = [
                xyce.engine_diff(
                    _csv("spice", "ngspice", "typical", device, geometry_id(g), f"{sweep}.csv"),
                    _csv("spice", "xyce", "typical", device, geometry_id(g), f"{sweep}.csv"),
                )
                for g in gs
            ]
            ln = d(f"{device} {sweep}", ax)
            assert _close(ln.get_ydata(), want), sweep
            marker, colour = looks[sweep]
            _look(ln, f"{device} {sweep}", label=sweep, marker=marker, color=pal[colour],
                  ls="None", filled=True)  # fmt: skip
            # Each marker sits beside its geometry's tick, within half a tick spacing.
            assert np.all(np.abs(ln.get_xdata() - ticks) < 1 / 2), sweep
            if device == forced["device"]:  # the card forced to 4.6 (#161), hollow, same x
                at46 = d(f"{device} {sweep} at 4.6", ax)
                want46 = [forced["cases"][geometry_id(g)][sweep]["forced_4p6"] for g in gs]
                assert np.array_equal(at46.get_ydata(), want46), sweep
                assert np.allclose(at46.get_xdata() - ln.get_xdata(),
                                   lf.STYLE["forced_offset"], rtol=0, atol=1e-12), sweep  # fmt: skip
                assert at46.get_markerfacecolor() == "none", sweep
                _look(at46, f"{device} {sweep} at 4.6", marker=marker, color=pal[colour],
                      ls="None", filled=False, label=f"{sweep}, card at 4.6")  # fmt: skip
        d.hline("threshold", xyce.ENGINE_DIFF_THRESHOLD, ax, color=pal["text"], ls="--",
                label=f"threshold {xyce.ENGINE_DIFF_THRESHOLD * 100:g} %")  # fmt: skip
    d.done()


def check_engine_subthreshold(fig):
    d = Drawn(fig)
    top, bottom = fig.axes
    a = _csv("spice", "ngspice", "typical", "nfet_05v0", "w10p0_l0p60", "idvg_sat.csv")
    b = _csv("spice", "xyce", "typical", "nfet_05v0", "w10p0_l0p60", "idvg_sat.csv")
    keep = a["vb"] == 0
    vg, x, y = a["vg"][keep], a["id"][keep], b["id"][keep]
    pal = _palette(d("floor", top), "text")
    d.line("ngspice", vg, np.abs(x), top, color=pal["electron"], ls="-",
           label=f"ngspice (BSIM4 {lf.TOOLS['ngspice_nfet_bsim4']})")  # fmt: skip
    d.line("xyce", vg, np.abs(y), top, color=pal["hole"], ls="--",
           label=f"Xyce (BSIM4 {lf.TOOLS['xyce_nfet_bsim4']})")  # fmt: skip
    d.hline("floor", xyce.ENGINE_DIFF_FLOOR, top, color=pal["text"], ls=":")
    den = np.maximum(np.abs(x), np.abs(y))
    rel = [(q - p) / m if m > xyce.ENGINE_DIFF_FLOOR else np.nan for p, q, m in zip(x, y, den)]
    d.line("relative difference", vg, np.asarray(rel) * 100, bottom, color=pal["highlight"],
           ls="-")  # fmt: skip
    d.hline("threshold +1", xyce.ENGINE_DIFF_THRESHOLD * 100, bottom, color=pal["text"], ls="--")
    d.hline("threshold -1", -xyce.ENGINE_DIFF_THRESHOLD * 100, bottom, color=pal["text"],
            ls="--")  # fmt: skip
    (vd,) = set(a["vd"][keep])
    assert bottom.get_xlabel() == f"Vg (V), Vds = {vd:g} V, Vbs = 0 V"
    d.done()


def check_vertex_grid(fig):
    d = Drawn(fig)
    t = process.load("nfet_05v0").values()["t_ox_eff_nm"]
    (ax,) = fig.axes
    half = lf.STYLE["box_width"] / 2
    grids = {"default": lf.TOOLS["meshwell_point_tolerance_um"] * 1e3,
             "fix": stack.POINT_TOLERANCE_UM * 1e3}  # fmt: skip
    pal = _palette(d("drawn default", ax), "text")
    for x0, (key, grid) in enumerate(grids.items()):
        d.fill(f"meshed {key}", [x0 - half, x0 + half], 0, round(t / grid) * grid, ax)
        fill = matplotlib.colors.to_hex(d(f"meshed {key}", ax).get_facecolor()[0])
        assert fill == matplotlib.colors.to_hex(pal["highlight_oxide"]), (key, fill)
        # the caption: the drawn thickness is the dashed line
        d.line(f"drawn {key}", [x0 - half, x0 + half], [t, t], ax, color=pal["text"], ls="--")
    lo, hi = lf.STYLE["grid_span_nm"]
    g = grids["default"]
    for n in range(math.ceil(lo / g), math.floor(hi / g) + 1):
        # the alt text: grey grid lines
        d.line(f"grid line {n * g:g}", [-half, half], [n * g] * 2, ax, color=pal["muted"], ls="-")
    d.done()


def _cox_ff_um2(device: str) -> float:
    s = _json("tcad", "moscap1d", device, "start", "per_area.meta.json")["stack"]
    return analytic.f_per_cm2_to_ff_per_um2(analytic.cox_f_per_cm2(s["t_ox_nm"], s["eps_ox"]))


def check_c_over_cox(fig):
    d = Drawn(fig)
    pal = _palette(d(f"{DEV[0]} 1D", fig.axes[0]), "text")
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    for ax, device in zip(fig.axes, DEV, strict=True):
        pol, cox = DEVICES[device].polarity, _cox_ff_um2(device)
        one = _csv("tcad", "moscap1d", device, "start", "per_area.csv")
        # the caption: the 1D stack solid, Lmin dashed with its AC points, L = 2 um dotted
        d.line(f"{device} 1D", pol * one["vg"], one["c_per_area"] / cox, ax, label="1D stack",
               color=pal["text"], ls="-")  # fmt: skip
        lmin, l2 = lf.CCOX_CELLS[device]
        for gid, ls, colour in ((lmin, "--", pal[carrier[device]]), (l2, ":", pal["highlight"])):
            meta = _json("tcad", "moscap2d", device, "start", gid, "cv.meta.json")
            l_um = meta["l_um"]
            qs = _csv("tcad", "moscap2d", device, "start", gid, "cv.csv")
            d.line(f"{device} {gid} QS", pol * qs["vg"], qs["cgg_per_um"] / l_um / cox, ax,
                   label=f"2D L = {l_um:g} µm, QS", color=colour, ls=ls)  # fmt: skip
            cgx = REPO_ROOT / "results/tcad/moscap2d" / device / "start" / gid / "cgx.csv"
            if cgx.is_file():
                ac = _csv("tcad", "moscap2d", device, "start", gid, "cgx.csv")
                mhz = meta["ac_freq_hz"] / 1e6
                d.line(f"{device} {gid} AC", pol * ac["vg"], ac["cgg_per_um"] / l_um / cox, ax,
                       color=colour, marker="o", ls="None",
                       label=f"2D L = {l_um:g} µm, {mhz:g} MHz AC")  # fmt: skip
        d.hline("C = Cox", 1, ax, color=pal["muted"], ls="-")
    d.done()


def check_two_d_validation(fig):
    from gf180tcad.devices import CORNERS

    d = Drawn(fig)
    for ax, (device, gid) in zip(fig.axes, lf.VALIDATION_CELLS, strict=True):
        pol = DEVICES[device].polarity
        curves = []
        for corner in CORNERS:
            cols = _csv("spice", "ngspice", corner, device, gid, "cv.csv")
            order = np.argsort(pol * cols["vg"], kind="stable")
            curves.append((corner, (pol * cols["vg"])[order], cols["cgg"][order] * 1e15))
        (u,) = {tuple(c[1]) for c in curves}
        stack_ = np.array([c[2] for c in curves])
        d.fill("corners", u, stack_.min(axis=0), stack_.max(axis=0), ax)
        pal = _palette(d("typical", ax), "text")
        # the caption: SPICE TT black (the text colour) in the grey band of its corners, the 2D
        # cell dashed, C_mid dotted, SPICE's crossing a ring and the 2D cell's a dot
        band = d("corners", ax)
        assert band.get_label() == "SPICE, all corners"
        got = matplotlib.colors.to_hex(band.get_facecolor()[0])
        assert got == matplotlib.colors.to_hex(pal["band"]), got
        d.line("typical", u, {c[0]: c[2] for c in curves}["typical"], ax, label="SPICE, typical",
               color=pal["text"], ls="-")  # fmt: skip
        cal = _csv("tcad", "moscap2d", device, "calibrated", gid, "cv.csv")
        order = np.argsort(pol * cal["vg"], kind="stable")
        d.line("2D", (pol * cal["vg"])[order], cal["cgg_total"][order], ax, label="2D, calibrated",
               color=pal["highlight"], ls="--")  # fmt: skip
        rec = _json("tcad", "validation", f"{device}.json")["two_d"][gid]
        c_mid = rec["spice_regions"]["c_mid"]
        d.hline("c_mid", c_mid, ax, color=pal["muted"], ls=":")
        d.line("SPICE u_dep", [rec["spice_regions"]["u_dep"]], [c_mid], ax, color=pal["text"],
               marker="o", filled=False, ls="None")  # fmt: skip
        d.line("2D u_dep", [rec["tcad_crossings"]["u_dep"]], [c_mid], ax, color=pal["highlight"],
               marker="o", filled=True, ls="None")  # fmt: skip
        # the caption: the crossings "labelled with their shift"
        (text,) = ax.texts
        assert text.get_text() == f"{rec['metrics']['dv_dep_v'] * 1e3:+.0f} mV ", text.get_text()
        got = matplotlib.colors.to_hex(text.get_color())
        assert got == matplotlib.colors.to_hex(pal["highlight"]), got
    d.done()


def _metric_rows() -> list[tuple[str, dict]]:
    rows = []
    for device in DEV:
        two_d = _json("tcad", "validation", f"{device}.json")["two_d"]
        for g in _by_falling_w_l(device):
            rec = two_d.get(geometry_id(g))
            if rec is not None and rec["status"] == "compared":
                rows.append((device, rec))
    return rows


def check_two_d_metrics(fig):
    """The caption: each cell in its device's carrier colour (nfet blue, pfet orange); the
    plateaus as circles (accumulation) and squares (inversion); the tolerances shaded."""
    d = Drawn(fig)
    top, bottom = fig.axes
    rows = _metric_rows()
    x = np.arange(len(rows))
    pal = _palette(d("zero dv_dep", top), "text")
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    edges = [matplotlib.colors.to_hex(pal[carrier[dev]]) for dev, _r in rows]

    def edge(sc):
        return [matplotlib.colors.to_hex(c) for c in sc.get_edgecolor()]

    for gid, ax in (("tolerance", top), ("plateau tolerance", bottom)):
        got = matplotlib.colors.to_hex(d(gid, ax).get_facecolor())
        assert got == matplotlib.colors.to_hex(pal["band"]), (gid, got)
    (tol,) = {r["verdicts"]["dv_dep"]["tolerance_v"] for _d, r in rows}
    d.hspan("tolerance", -tol * 1e3, tol * 1e3, top)
    d.points("dv_dep", x, [r["metrics"]["dv_dep_v"] * 1e3 for _d, r in rows], top)
    assert _hollow(d("dv_dep", top)) == [
        r["verdicts"]["dv_dep"]["verdict"] == "Same process" for _d, r in rows
    ]
    assert edge(d("dv_dep", top)) == edges
    assert _scatter_marker(d("dv_dep", top)) == "o"
    d.hline("zero dv_dep", 0, top, color=pal["text"], ls="-")
    (ptol,) = {r["verdicts"][f"plateau_{p}"]["tolerance"] for _d, r in rows for p in ("acc", "inv")}
    d.hspan("plateau tolerance", -ptol * 100, ptol * 100, bottom)
    for part in ("acc", "inv"):
        want = [max(r["residuals"][f"plateau_{part}_rel"], key=abs) * 100 for _d, r in rows]
        assert [abs(w) for w in want] == pytest.approx(
            [r["metrics"][f"plateau_{part}_max_rel"] * 100 for _d, r in rows], rel=1e-12
        )
        d.points(f"plateau {part}", x, want, bottom)
        assert _hollow(d(f"plateau {part}", bottom)) == [
            r["verdicts"][f"plateau_{part}"]["verdict"] == "Same process" for _d, r in rows
        ]
        sc = d(f"plateau {part}", bottom)
        assert edge(sc) == edges, part
        assert _scatter_marker(sc) == {"acc": "o", "inv": "s"}[part], part
        assert sc.get_label() == {"acc": "accumulation", "inv": "inversion"}[part]
    d.hline("zero plateau", 0, bottom, color=pal["text"], ls="-")
    # the legend's key: a filled marker is Agree or Disagree, a hollow one Same process
    (legend,) = fig.legends
    keys = {t.get_text(): h for t, h in zip(legend.get_texts(), legend.legend_handles, strict=True)}
    assert keys["Agree or Disagree"].get_markerfacecolor() != "none"
    assert keys["Same process"].get_markerfacecolor() == "none"
    d.done()


def check_roundoff(fig):
    d = Drawn(fig)
    (ax,) = fig.axes
    rep = _json("tcad", "meshconv", "moscap2d", "nfet_05v0", "report.json")
    pts = [p for lv in rep["levels"] for p in lv["roundoff_accepted"]]
    crit = d("criterion", ax)
    psi = np.asarray(crit.get_xdata(), float)
    offset = lf.TOOLS["devsim_rel_offset_v"]
    assert _close(crit.get_ydata(), rep["settings"]["rel_tol"] * (psi + offset))
    pal = _palette(crit, "text")
    # the caption: the criterion solid, the accepted solves dots, the bound dashed
    _look(crit, "criterion", label="update the criterion asks for", ls="-")
    (bound,) = {p["roundoff_bound"] for p in pts}
    (max_psi,) = {p["max_abs_psi"] for p in pts}
    k = round(bound / (sys.float_info.epsilon * max_psi))
    d.hline("roundoff bound", bound, ax, color=pal["muted"], ls="--",
            label=f"acceptance bound, {k}·eps·max|psi|")  # fmt: skip
    d.line("accepted", [p["min_abs_psi"] for p in pts], [p["abs_error"] for p in pts], ax,
           label="accepted solves (update, smallest |psi|)", color=pal["highlight"], marker="o",
           ls="None")  # fmt: skip
    d.done()


def check_memory_trim(fig):
    """The trimmed rerun's record (issue #233): the resident memory and the trim-freed memory at
    each QS point, in GiB, and the container limit."""
    d = Drawn(fig)
    (ax,) = fig.axes
    rec = _json("memory-trim", "nfet_05v0-w10p0_l2p00.json")
    gib = lf.STYLE["mib_per_gib"]
    x = [p["point"] for p in rec["points"]]
    assert x == list(range(1, len(x) + 1))
    pal = _palette(d("limit", ax), "text")
    d.line("rss", x, [p["rss_mib"] / gib for p in rec["points"]], ax,
           label="resident memory after the trim", color=pal["highlight"], ls="-")  # fmt: skip
    d.line("trim freed", x, [p["trim_freed_mib"] / gib for p in rec["points"]], ax,
           label="freed by the trim", color=pal["muted"], ls="-")  # fmt: skip
    for n, name in enumerate(UNTRIMMED):
        raw = _json("memory-trim", name)
        # one legend entry for all the untrimmed processes: the others are hidden from the
        # legend (matplotlib's leading underscore)
        label = "resident memory without the trim (one line per process)" if n == 0 else None
        d.line(f"rss untrimmed {n}", [p["point"] for p in raw["points"]],
               [p["rss_mib"] / gib for p in raw["points"]], ax, color=pal["hole"], ls="-",
               label=label)  # fmt: skip
        if n:
            assert d(f"rss untrimmed {n}", ax).get_label().startswith("_"), n
    d.hline("limit", rec["limit_mib"] / gib, ax, label="container memory limit",
            color=pal["text"], ls="--")  # fmt: skip
    d.done()


def test_memory_trim_record_holds_the_rerun():
    """The record is the uninterrupted rerun of the committed calibrated nfet L = 2 um cell: as
    many points as the committed cell's curve, no restart, the committed cell's mesh, and the
    capacitances within the solver's relative tolerance (issue #233), re-derived from the job's
    committed curve. The difference is above zero: the committed cell was resumed, and a resumed
    sweep is not byte-identical to an uninterrupted one."""
    from gf180tcad.tcad import moscap1d

    rec = _json("memory-trim", "nfet_05v0-w10p0_l2p00.json")
    cell = REPO_ROOT / "results" / "tcad" / "moscap2d" / "nfet_05v0" / "calibrated" / "w10p0_l2p00"
    meta = json.loads((cell / "cv.meta.json").read_text("utf-8"))
    rows = [ln for ln in (cell / "cv.csv").read_text("utf-8").splitlines()
            if ln and not ln.startswith("#")][1:]  # fmt: skip
    assert len(rec["points"]) == len(rows)
    assert rec["resumed"] == {"qs": 0}
    assert rec["mesh_sha256"] == meta["mesh_sha256"] and rec["node_count"] == meta["node_count"]
    assert 0 < rec["largest_relative_difference"] < moscap1d.REL_TOL
    a, _ = io.read_csv(cell / "cv.csv")
    b, _ = io.read_csv(REPO_ROOT / "results" / "memory-trim" / "nfet_05v0-w10p0_l2p00.cv.csv")
    assert list(a["vg"]) == list(b["vg"])
    worst = max(abs(x - y) / max(abs(x), abs(y))
                for k in ("c_per_area", "cgg_per_um", "cgg_total")
                for x, y in zip(a[k], b[k], strict=True) if x != y)  # fmt: skip
    assert worst == rec["largest_relative_difference"]
    results = REPO_ROOT / "results"
    assert manifest.verify_files(results / "memory-trim", results / "MANIFEST.sha256",
                                 "memory-trim/") == []  # fmt: skip
    assert max(p["rss_mib"] for p in rec["points"]) < rec["limit_mib"]


# The untrimmed sweep's records (issue #281), in point order: the first run, then each segment
# resumed from the saved state in a fresh process.
UNTRIMMED = (
    "nfet_05v0-w10p0_l2p00-untrimmed.json",
    "nfet_05v0-w10p0_l2p00-untrimmed-from98.json",
    "nfet_05v0-w10p0_l2p00-untrimmed-from172.json",
)


def test_untrimmed_segments_cover_the_sweep():
    """The segments join point after point from 1 to the sweep's last; every segment built the
    committed cell's mesh and counts the same sweep; each but the last was stopped at the limit (exit
    137, its last reading within 1 GiB of it); the last finished (exit 0); the figure code reads
    the same records in the same order."""
    meta = _json("tcad", "moscap2d", "nfet_05v0", "calibrated", "w10p0_l2p00", "cv.meta.json")
    segs = [_json("memory-trim", n) for n in UNTRIMMED]
    assert [s["first_point"] for s in lf.memory_untrimmed_segments()] == [
        s["first_point"] for s in segs
    ]
    assert segs[0]["first_point"] == 1
    for prev, seg in itertools.pairwise(segs):
        assert seg["first_point"] == prev["points"][-1]["point"] + 1
    for seg in segs:
        assert seg["node_count"] == meta["node_count"]
        pts = [p["point"] for p in seg["points"]]
        assert pts == list(range(seg["first_point"], seg["first_point"] + len(pts)))
        assert seg["last_bias"]["point"] == pts[-1]
        assert seg["last_bias"]["of"] == segs[0]["last_bias"]["of"]
    for seg in segs[:-1]:
        assert seg["exit_status"] == 137 and seg["last_bias"]["point"] < seg["last_bias"]["of"]
        assert seg["limit_mib"] - seg["points"][-1]["rss_mib"] < lf.STYLE["mib_per_gib"]
    assert segs[-1]["exit_status"] == 0
    assert segs[-1]["last_bias"]["point"] == segs[-1]["last_bias"]["of"]


def test_untrimmed_record_ran_to_the_limit():
    """The untrimmed run (issue #261) built the committed cell's mesh, logged every point from
    1 with no trim, grew every point on average, and was stopped by the sandbox at its limit
    (exit 137) with its last reading within 1 GiB of it, before the sweep's last point."""
    raw = _json("memory-trim", "nfet_05v0-w10p0_l2p00-untrimmed.json")
    meta = _json("tcad", "moscap2d", "nfet_05v0", "calibrated", "w10p0_l2p00", "cv.meta.json")
    assert raw["node_count"] == meta["node_count"]
    assert [p["point"] for p in raw["points"]] == list(range(1, len(raw["points"]) + 1))
    assert raw["exit_status"] == 137
    assert raw["last_bias"]["point"] == len(raw["points"]) < raw["last_bias"]["of"]
    assert raw["limit_mib"] - raw["points"][-1]["rss_mib"] < lf.STYLE["mib_per_gib"]
    assert lf.memory_growth(raw) > 0


REPEATS = {
    "on": "nfet_05v0-w10p0_l2p00-repeat-thp-on.json",
    "off": "nfet_05v0-w10p0_l2p00-repeat-thp-off.json",
}


def check_memory_repeats(fig):
    """The first points of the first untrimmed run and of the two repeats, in GiB, and the
    container limit."""
    d = Drawn(fig)
    (ax,) = fig.axes
    gib = lf.STYLE["mib_per_gib"]
    reps = {k: _json("memory-trim", n) for k, n in REPEATS.items()}
    last = reps["on"]["points"][-1]["point"]
    reps["same"] = {"points": _json("memory-trim", UNTRIMMED[0])["points"][:last]}
    pal = _palette(d("limit", ax), "text")
    looks = {"same": ("December run, huge pages on", pal["hole"]),
             "on": ("repeat, huge pages on", pal["highlight"]),
             "off": ("repeat, huge pages off", pal["muted"])}  # fmt: skip
    for k, rec in reps.items():
        label, colour = looks[k]
        d.line(f"rss {k}", [p["point"] for p in rec["points"]],
               [p["rss_mib"] / gib for p in rec["points"]], ax, label=label, color=colour,
               ls="-")  # fmt: skip
    d.hline("limit", reps["on"]["limit_mib"] / gib, ax, label="container memory limit",
            color=pal["text"], ls="--")  # fmt: skip
    d.done()


def test_the_repeats_ran_the_same_points_with_one_switch_apart():
    """Both repeats (issue #281) ran at one commit, built the committed cell's mesh, logged points
    1 to 45 untrimmed and stopped there by --stop-after (exit 0); only the second turned huge
    pages off. The first run's first points are what the figure compares them with."""
    meta = _json("tcad", "moscap2d", "nfet_05v0", "calibrated", "w10p0_l2p00", "cv.meta.json")
    on, off = (_json("memory-trim", REPEATS[k]) for k in ("on", "off"))
    assert on["commit"] == off["commit"]
    for rec in (on, off):
        assert rec["node_count"] == meta["node_count"] and rec["exit_status"] == 0
        assert [p["point"] for p in rec["points"]] == list(range(1, 46))
        assert rec["command"].endswith("--stop-after 45")
    assert "--no-thp" in off["command"] and "--no-thp" not in on["command"]
    assert len(lf.memory_repeats()["same"]["points"]) == 45


def _code_without_docstrings(source: str) -> str:
    """The AST of ``source`` with every docstring dropped, so only code is compared."""
    import ast

    tree = ast.parse(source)
    for node in ast.walk(tree):
        body = getattr(node, "body", None)
        if (isinstance(body, list) and body and isinstance(body[0], ast.Expr)
                and isinstance(body[0].value, ast.Constant) and isinstance(body[0].value.value, str)):  # fmt: skip
            node.body = body[1:] or [ast.Pass()]
    return ast.dump(tree)


def _module_constants(source: str) -> dict:
    """The literal module-level assignments of ``source`` (a tuple target unpacked)."""
    import ast

    out = {}
    for node in ast.parse(source).body:
        if isinstance(node, ast.Assign):
            for target in node.targets:
                try:
                    value = ast.literal_eval(node.value)
                except ValueError:
                    continue
                if isinstance(target, ast.Name):
                    out[target.id] = value
                elif isinstance(target, ast.Tuple):
                    out.update(zip((t.id for t in target.elts), value, strict=True))
    return out


def test_the_code_comparison_ignores_only_docstrings():
    assert _code_without_docstrings('"""a"""\nx = 1\n') == _code_without_docstrings("x = 1\n")
    assert _code_without_docstrings("x = 1\n") != _code_without_docstrings("x = 2\n")


def check_precision_timing(fig):
    """Each timing run's seconds per timed point against the point."""
    d = Drawn(fig)
    (ax,) = fig.axes
    # the caption: solid, each precision's first run; dashed, its second; double precision in
    # the highlight colour, extended in the muted one
    pal = _palette(d("seconds double 1", ax), "highlight")
    for rec in lf.precision_timing():
        first = len(rec["vg"]) - len(rec["point_seconds"]) + 1
        mode, run = rec["mode"], rec["run"]
        d.line(f"seconds {mode} {run}", list(range(first, len(rec["vg"]) + 1)),
               rec["point_seconds"], ax, label=f"{mode} precision, run {run}",
               color=pal["highlight" if mode == "double" else "muted"],
               ls="-" if run == 1 else "--", marker="o")  # fmt: skip
    d.done()


def _check_dshift(fig, variants, looks, cell=None, window=None):
    """SPICE TT and each of ``variants``' Cgg against u inside the shown range, each depletion
    crossing and its midpoint level (SPICE's from the validation's calcv.regions). Each curve,
    line and dot is coloured by whether its variant has the source/drain doping (the record's
    ``sd_doping``: the palette's highlight, else muted; SPICE in the text colour), and ``looks``
    gives each key's legend label and line style."""
    d = Drawn(fig)
    (ax,) = fig.axes
    cell = cell or lf.DSHIFT_CELL
    device, gid = cell
    pol = DEVICES[device].polarity
    lo, hi = window or lf.STYLE["dshift_u_v"]

    def by_u(vg, c):
        return [list(t) for t in zip(*sorted(zip((pol * x for x in vg), c)))]

    def shown(u, c):
        pts = [(x, y) for x, y in zip(u, c, strict=True) if lo <= x <= hi]
        return [x for x, _ in pts], [y for _, y in pts]

    # the palette is the one whose text colour SPICE's curve has
    pal = _palette(d("cgg spice", ax), "text")
    target = calcv.load_target(device, lf._geometry(device, gid))
    rec = lf.depletion_shift(cell=cell)["variants"]
    u, c = by_u(target.tt.vg, target.tt.cgg_ff)
    d.line("cgg spice", *shown(u, c), ax, label="SPICE TT", color=pal["text"], ls=":")
    d.vline("crossing spice", rec["committed"]["spice_u_dep_v"], ax, color=pal["text"], ls=":")
    d.points("midpoint spice", [rec["committed"]["spice_u_dep_v"]], [calcv.regions(u, c).c_mid], ax,
             color=pal["text"])  # fmt: skip
    assert sorted(looks) == sorted(variants)
    for key, name in variants.items():
        v = rec[name]
        colour = pal["highlight"] if v["sd_doping"] else pal["muted"]
        label, ls = looks[key]
        u, c = by_u(v["vg"], v["cgg_total_ff"])
        d.line(f"cgg {key}", *shown(u, c), ax, label=label, color=colour, ls=ls)
        d.vline(f"crossing {key}", v["u_dep_v"], ax, color=colour, ls=ls)
        # the midpoint level as the figure defines it: (least Cgg + Cgg at u = -5 V) / 2
        d.points(f"midpoint {key}", [v["u_dep_v"]], [(min(c) + c[0]) / 2], ax, color=colour)
    d.done()


def check_depletion_shift(fig):
    """Solid: with the fitted poly length bias; dashed: without."""
    _check_dshift(fig, lf.DSHIFT_VARIANTS, {
        "committed": ("committed cell", "-"), "nobias": ("no poly bias", "--"),
        "nosd": ("no source/drain", "-"), "bare": ("neither", "--"),
    })  # fmt: skip


def check_depletion_split(fig):
    """Solid: with the source/drain contacts; dashed: without."""
    _check_dshift(fig, lf.DSHIFT_SPLITS, {
        "both": ("doping and contacts", "-"), "float": ("doping only", "--"),
        "contacts": ("contacts only", "-"), "bare": ("neither", "--"),
    })  # fmt: skip


def check_depletion_pfet(fig):
    """Solid: the committed cell; dashed: at the drawn poly length; dotted: the doping only."""
    _check_dshift(fig, lf.DSHIFT_PFET, {
        "committed": ("committed cell", "-"), "nobias": ("no poly bias", "--"),
        "float": ("no bias, doping only", ":"), "bare": ("no bias, no source/drain", "--"),
    }, lf.DSHIFT_PFET_CELL)  # fmt: skip


def check_depletion_pfet05(fig):
    """Solid: the committed pfet W10/L0.5 cell; dashed: at the drawn poly length; muted: no
    source/drain."""
    _check_dshift(fig, lf.DSHIFT_PFET05, {
        "committed": ("committed cell", "-"), "nobias": ("no poly bias", "--"),
        "bare": ("no bias, no source/drain", "--"),
    }, lf.DSHIFT_PFET05_CELL)  # fmt: skip


def check_depletion_doping_pfet05(fig):
    """As check_depletion_doping, for the pfet W10/L0.5 cell."""
    _check_depletion_doping(fig, ("pfet_05v0", "w10p0_l0p50"))


def check_depletion_nfet07(fig):
    """Solid: the committed cell; dashed: at the drawn poly length; dotted: the doping only."""
    _check_dshift(fig, lf.DSHIFT_NFET07, {
        "committed": ("committed cell", "-"), "nobias": ("no poly bias", "--"),
        "float": ("no bias, doping only", ":"), "bare": ("no bias, no source/drain", "--"),
    }, lf.DSHIFT_NFET07_CELL)  # fmt: skip


def _check_depletion_doping(fig, cell):
    """One bar per doping change, then the source/drain removed, in that order from the top: how
    far each moves ``cell``'s depletion crossing from the cell at the drawn poly length with its
    source/drain unchanged, read here from the record; coloured by the property changed, the
    removal muted; each value written at its bar's end; a zero line."""
    d = Drawn(fig)
    (ax,) = fig.axes
    rec = lf.depletion_shift(cell=cell)["variants"]
    base = rec["nobias"]["u_dep_v"]
    rows = [("peak-half", "peak ×0.5", "highlight"), ("peak-double", "peak ×2", "highlight"),
            ("depth-shallow", "junction depth ×0.75", "hole"),
            ("depth-deep", "junction depth ×1.25", "hole"),
            ("reach-half", "reach under the gate ×0.5", "electron"),
            ("reach-double", "reach under the gate ×2", "electron"),
            ("nosd+nobias", "no source/drain", "muted")]  # fmt: skip
    bars = [b for b in ax.patches if b.get_gid() is not None]
    assert [b.get_gid() for b in bars] == [label for _n, label, _c in rows]
    heights = [b.get_height() for b in bars]
    assert _close(heights, [heights[-1]] * len(bars))
    pal = _palette(bars[0], "highlight")
    words = {round(t.get_position()[1]): t for t in ax.texts}
    for i, (bar, (name, label, colour)) in enumerate(zip(bars, rows, strict=True)):
        d(label, ax)
        move = (rec[name]["u_dep_v"] - base) * 1e3
        assert _close([bar.get_x(), bar.get_width(), bar.get_y() + bar.get_height() / 2],
                      [0.0, move, i]), label  # fmt: skip
        assert matplotlib.colors.to_hex(bar.get_facecolor()) == matplotlib.colors.to_hex(
            pal[colour]
        )
        text = words[i]
        # a move that rounds to zero is written unsigned; its bar's side carries the sign
        want = f"{move:+.1f}" if round(move, 1) else f"{abs(move):.1f}"
        assert text.get_text() == f"{want} mV", (label, text.get_text())
        # at the bar's end, on its outer side
        assert (text.get_position()[0] - move) * (1 if move >= 0 else -1) > 0, label
        assert matplotlib.colors.to_hex(text.get_color()) == matplotlib.colors.to_hex(pal["text"])
    assert [t.get_text() for t in ax.get_yticklabels()] == [label for _n, label, _c in rows]
    assert ax.get_ylim()[0] > ax.get_ylim()[1]  # the first row on top
    d.vline("zero", 0.0, ax, color=pal["text"], ls="-")
    assert ax.get_xlabel() == "move of the depletion crossing (mV)"
    lo, hi = ax.get_xlim()
    assert lo < min(b.get_width() for b in bars) and max(b.get_width() for b in bars) < hi
    assert len(ax.texts) == len(rows)
    # every value written inside the plot
    fig.canvas.draw()
    box = ax.get_window_extent()
    for text in ax.texts:
        t = text.get_window_extent()
        assert box.x0 <= t.x0 and t.x1 <= box.x1, text.get_text()
    d.done()


def check_depletion_doping(fig):
    """The doping figure of the nfet W10/L0.6 cell (_check_depletion_doping)."""
    _check_depletion_doping(fig, ("nfet_05v0", "w10p0_l0p60"))


def check_depletion_doping_nfet07(fig):
    """As check_depletion_doping, for the nfet W10/L0.7 cell."""
    _check_depletion_doping(fig, ("nfet_05v0", "w10p0_l0p70"))


def check_depletion_doping_pfet(fig):
    """As check_depletion_doping, for the pfet W10/L0.7 cell."""
    _check_depletion_doping(fig, ("pfet_05v0", "w10p0_l0p70"))


def check_depletion_mesh(fig):
    """The finer-mesh bars of the nfet W10/L0.6 cell (_depletion_mesh)."""
    _depletion_mesh(fig, ("nfet_05v0", "w10p0_l0p60"))


def check_depletion_mesh_nfet07(fig):
    """The finer-mesh bars of the nfet W10/L0.7 cell (_depletion_mesh)."""
    _depletion_mesh(fig, ("nfet_05v0", "w10p0_l0p70"))


def check_depletion_mesh_pfet(fig):
    """The finer-mesh bars of the pfet W10/L0.7 cell (_depletion_mesh)."""
    _depletion_mesh(fig, ("pfet_05v0", "w10p0_l0p70"))


def _depletion_mesh(fig, cell):
    """On top, the unchanged cell's own depletion crossing; then one bar per changed profile, in
    the doping figure's order with the source/drain removed last, of how far its move of the
    crossing changes; each the finer mesh level less the selected one, read here from the
    record's finer runs; coloured as in the doping figure, the unchanged cell in the text
    colour; each value written at its bar's end, inside the plot; a zero line."""
    d = Drawn(fig)
    (ax,) = fig.axes
    rec = lf.depletion_shift(cell=cell)["variants"]
    rows = _FINER_ROWS
    bars = [b for b in ax.patches if b.get_gid() is not None]
    assert [b.get_gid() for b in bars] == [label for _n, label, _c in rows]
    heights = [b.get_height() for b in bars]
    assert _close(heights, [heights[-1]] * len(bars))
    pal = _palette(bars[1], "highlight")
    words = {round(t.get_position()[1]): t for t in ax.texts}

    def move(name, suffix=""):
        return rec[name + suffix]["u_dep_v"] - rec["nobias" + suffix]["u_dep_v"]

    for i, (bar, (name, label, colour)) in enumerate(zip(bars, rows, strict=True)):
        d(label, ax)
        if name == "nobias":
            change = (rec["nobias@finer"]["u_dep_v"] - rec["nobias"]["u_dep_v"]) * 1e3
        else:
            change = (move(name, "@finer") - move(name)) * 1e3
        assert _close([bar.get_x(), bar.get_width(), bar.get_y() + bar.get_height() / 2],
                      [0.0, change, i]), label  # fmt: skip
        assert matplotlib.colors.to_hex(bar.get_facecolor()) == matplotlib.colors.to_hex(
            pal[colour]
        )
        text = words[i]
        # a change that rounds to zero is written unsigned; any other carries its sign
        want = f"{abs(change):.1f} mV" if round(change, 1) == 0 else f"{change:+.1f} mV"
        assert text.get_text() == want, (label, text.get_text())
        assert (text.get_position()[0] - change) * (1 if change >= 0 else -1) > 0, label
        assert matplotlib.colors.to_hex(text.get_color()) == matplotlib.colors.to_hex(pal["text"])
    assert [t.get_text() for t in ax.get_yticklabels()] == [label for _n, label, _c in rows]
    assert ax.get_ylim()[0] > ax.get_ylim()[1]
    d.vline("zero", 0.0, ax, color=pal["text"], ls="-")
    assert ax.get_xlabel() == "change on the finer mesh (mV)"
    # the x tick labels do not run into each other
    fig.canvas.draw()
    ticks = sorted((t.get_window_extent() for t in ax.get_xticklabels() if t.get_text()),
                   key=lambda b: b.x0)  # fmt: skip
    assert all(a.x1 <= b.x0 for a, b in itertools.pairwise(ticks)), [
        t.get_text() for t in ax.get_xticklabels()
    ]
    # and fall on round steps: the spacing is 1, 2, 2.5 or 5 times a power of ten
    lo, hi = ax.get_xlim()
    shown = [t for t in ax.get_xticks() if lo <= t <= hi]
    step = shown[1] - shown[0]
    mantissa = step / 10 ** math.floor(math.log10(step))
    assert any(math.isclose(mantissa, m) for m in (1, 2, 2.5, 5)), shown
    assert len(ax.texts) == len(rows)
    fig.canvas.draw()
    box = ax.get_window_extent()
    for text in ax.texts:
        t = text.get_window_extent()
        assert box.x0 <= t.x0 and t.x1 <= box.x1, text.get_text()
    d.done()


#: The finer-mesh figures' rows: (record variant, label, colour key).
_FINER_ROWS = [("nobias", "unchanged cell", "text"),
               ("peak-half", "peak ×0.5", "highlight"), ("peak-double", "peak ×2", "highlight"),
               ("depth-shallow", "junction depth ×0.75", "hole"),
               ("depth-deep", "junction depth ×1.25", "hole"),
               ("reach-half", "reach under the gate ×0.5", "electron"),
               ("reach-double", "reach under the gate ×2", "electron"),
               ("nosd+nobias", "no source/drain", "muted")]  # fmt: skip


def check_depletion_mesh_cgg(fig):
    """The finer-mesh Cgg differences of the nfet W10/L0.6 cell (_depletion_mesh_cgg)."""
    _depletion_mesh_cgg(fig, ("nfet_05v0", "w10p0_l0p60"))


def check_depletion_mesh_cgg_nfet07(fig):
    """The finer-mesh Cgg differences of the nfet W10/L0.7 cell (_depletion_mesh_cgg)."""
    _depletion_mesh_cgg(fig, ("nfet_05v0", "w10p0_l0p70"))


def check_depletion_mesh_cgg_pfet(fig):
    """The finer-mesh Cgg differences of the pfet W10/L0.7 cell (_depletion_mesh_cgg)."""
    _depletion_mesh_cgg(fig, ("pfet_05v0", "w10p0_l0p70"))


def _depletion_mesh_cgg(fig, cell):
    """One line per finer run, |C_selected / C_finer - 1| (%) against u = polarity × Vg on a log
    axis, read here from the record; coloured as its bar, dashed for a factor below 1, the
    unchanged cell drawn last; the study's 1 % criterion as a dashed line, above every curve; a
    legend of the runs in the bar figure's order."""
    d = Drawn(fig)
    (ax,) = fig.axes
    rec = lf.depletion_shift(cell=cell)["variants"]
    pol = DEVICES[cell[0]].polarity
    pal = _palette(d("rel peak-half", ax), "highlight")
    top = 0.0
    for name, label, colour in _FINER_ROWS:
        u, r = zip(*sorted((pol * vg, abs(a / b - 1) * 100) for vg, a, b in zip(
            rec[name]["vg"], rec[name]["cgg_total_ff"], rec[name + "@finer"]["cgg_total_ff"],
            strict=True)))  # fmt: skip
        top = max(top, max(r))
        factor = rec[name].get("doping_change", {}).get("factor", 1)
        d.line(f"rel {name}", u, r, ax, label=label, color=pal[colour],
               ls="--" if factor < 1 else "-")  # fmt: skip
    d.hline("criterion", 1.0, ax, color=pal["text"], ls="--")
    assert ax.get_yscale() == "log"
    assert ax.get_ylim()[0] == lf.STYLE["dshift_rel_floor_pct"] and top < 1.0 < ax.get_ylim()[1]
    # the floor is below every curve whose difference keeps its sign (one that changes sign
    # passes through zero)
    for name, _label, _colour in _FINER_ROWS:
        signed = [a / b - 1 for a, b in zip(rec[name]["cgg_total_ff"],
                                             rec[name + "@finer"]["cgg_total_ff"], strict=True)]  # fmt: skip
        if all(x > 0 for x in signed) or all(x < 0 for x in signed):
            assert ax.get_ylim()[0] < min(abs(x) for x in signed) * 100, name
    # the legend sits clear of the axes, so it hides no curve and not the criterion line; below
    # the x label and the tick labels, so it hides neither; and inside the figure, so no entry
    # is cut off
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    legend = ax.get_legend().get_window_extent()
    assert legend.y1 <= ax.get_window_extent().y0
    assert legend.y1 <= ax.xaxis.label.get_window_extent(renderer).y0
    assert all(legend.y1 <= t.get_window_extent(renderer).y0
               for t in ax.get_xticklabels() if t.get_text())  # fmt: skip
    box = fig.bbox
    assert box.x0 <= legend.x0 and legend.x1 <= box.x1 and box.y0 <= legend.y0
    # the unchanged cell drawn last, on top of every other curve
    rel = [ln for ln in ax.lines if (ln.get_gid() or "").startswith("rel ")]
    assert rel[-1].get_gid() == "rel nobias"
    assert [t.get_text() for t in ax.get_legend().get_texts()] == [lb for _n, lb, _c in _FINER_ROWS]
    assert ax.get_xlabel() == "u = polarity × Vg (V)"
    assert ax.get_ylabel() == "Cgg difference (%)"
    d.done()


def check_depletion_reach_pfet05(fig):
    """As check_depletion_reach, for the pfet W10/L0.5 cell."""
    _check_dshift(fig, lf.DSHIFT_REACH, {
        "nobias": ("reach as committed", "-"), "reach_half": ("reach ×0.5", "--"),
        "reach_double": ("reach ×2", ":"), "bare": ("no source/drain", "--"),
    }, lf.DSHIFT_PFET05_CELL, lf.STYLE["dshift_u_wide_v"])  # fmt: skip


def _swept_draws() -> dict:
    """The draw function and check of each figure of each cell of lf.DSHIFT_SWEPT but the pfet
    W10/L0.5 cell, which has its own: the variants, the doping bars, the reach curves; and the
    finer-mesh bars and Cgg differences of each cell of lf.DSHIFT_FINER_CHECKED."""
    import functools

    out = {}
    for tag, cell in lf.DSHIFT_SWEPT.items():
        if tag in lf.DSHIFT_FINER_CHECKED:
            out[f"depletion-mesh-{tag}"] = (
                functools.partial(lf.depletion_mesh_figure, cell=cell),
                functools.partial(_depletion_mesh, cell=cell),
            )
            out[f"depletion-mesh-cgg-{tag}"] = (
                functools.partial(lf.depletion_mesh_cgg_figure, cell=cell),
                functools.partial(_depletion_mesh_cgg, cell=cell),
            )
        if tag == "pfet05":
            continue
        window = lf.DSHIFT_REACH_WINDOW.get(tag)
        out[f"depletion-{tag}"] = (
            functools.partial(lf.depletion_cell_figure, cell=cell),
            functools.partial(_check_dshift, variants=lf.DSHIFT_CELL_VARIANTS, looks={
                "committed": ("committed cell", "-"), "nobias": ("no poly bias", "--"),
                "bare": ("no bias, no source/drain", "--")}, cell=cell),
        )  # fmt: skip
        out[f"depletion-doping-{tag}"] = (
            functools.partial(lf.depletion_doping_figure, cell=cell),
            functools.partial(_check_depletion_doping, cell=cell),
        )
        out[f"depletion-reach-{tag}"] = (
            functools.partial(lf.depletion_reach_figure, cell=cell, window=window),
            functools.partial(_check_dshift, variants=lf.DSHIFT_REACH, looks={
                "nobias": ("reach as committed", "-"), "reach_half": ("reach ×0.5", "--"),
                "reach_double": ("reach ×2", ":"), "bare": ("no source/drain", "--")},
                cell=cell, window=window),
        )  # fmt: skip
    return out


def check_depletion_reach(fig):
    """Solid: the reach as committed; dashed: half the reach; dotted: twice; muted dashed: no
    source/drain."""
    _check_dshift(fig, lf.DSHIFT_REACH, {
        "nobias": ("reach as committed", "-"), "reach_half": ("reach ×0.5", "--"),
        "reach_double": ("reach ×2", ":"), "bare": ("no source/drain", "--"),
    })  # fmt: skip


def check_sd_profile(fig):
    d = Drawn(fig)
    top, bottom = fig.axes
    # at the calibrated values, the source/drain peak records' (results/sd-sensitivity)
    from gf180tcad.tcad import calibration, calibration_file

    proc = process.load("pfet_05v0")
    proc = proc.with_values(calibration.read(calibration_file("pfet_05v0"), "pfet_05v0"))
    v = proc.values()
    pal = _palette(d("XJ", top), "text")
    colours = []
    for f in lf.STYLE["sd_factors"]:
        peak = v["sd_peak_cm3"] * f
        s = stack.sd_straggle_um(proc, peak)
        lat = stack.LATERAL_STRAGGLE_RATIO * s
        vert = d(f"vertical {peak:.0e}", top)
        y_um = np.asarray(vert.get_xdata(), float) / 1e3
        assert _close(vert.get_ydata(), peak * np.exp(-(y_um**2) / (2 * s**2)))
        # the legend names each peak and its straggle, computed here from the process
        _look(vert, f"vertical {peak:.0e}", ls="-",
              label=f"peak {peak:.0e} cm⁻³, s = {s * 1e3:.1f} nm")  # fmt: skip
        surf = d(f"surface {peak:.0e}", bottom)
        x_um = np.asarray(surf.get_xdata(), float) / 1e3
        want = [peak * (1 - math.erf(x / (math.sqrt(2) * lat))) / 2 for x in x_um]
        assert _close(surf.get_ydata(), want)
        # one colour per peak, the same in both panels
        _look(surf, f"surface {peak:.0e}", color=vert.get_color(), ls="-")
        colours.append(matplotlib.colors.to_hex(vert.get_color()))
    assert len(set(colours)) == len(colours)
    for ax in (top, bottom):
        d.hline("body doping", v["n_ch_cm3"], ax, color=pal["muted"], ls="--")  # the caption
    d.vline("XJ", v["xj_um"] * 1e3, top, color=pal["text"], ls=":")
    d.vline("gate edge", 0, bottom, color=pal["text"], ls=":")
    d.done()


#: The colour key of each mesh level in the mesh figures: level 0, 1, 2.
LEVEL_COLOURS = ("electron", "hole", "highlight")


def check_mesh_grading(fig):
    """Each level's mesh size against distance, the grading refined (solid) and held fixed
    (dashed, the caption), both in the level's colour."""
    d = Drawn(fig)
    (ax,) = fig.axes
    pal = _palette(d("level 0 refined", ax), LEVEL_COLOURS[0])
    rep = _json("tcad", "meshconv", "moscap2d", "nfet_05v0", "report.json")
    st = rep["start"]
    for i, lv in enumerate(rep["levels"]):
        r, sp = lv["scale"], lv["spec"]
        ref = d(f"level {i} refined", ax)
        dist = np.asarray(ref.get_xdata(), float)
        want = np.minimum(sp["h_si_surface_nm"] + (sp["grading"] - 1) * dist, sp["h_si_bulk_nm"])
        assert _close(ref.get_ydata(), want), i
        colour = pal[LEVEL_COLOURS[i]]
        _look(ref, f"level {i} refined", label=f"level {i}, grading refined", color=colour,
              ls="-")  # fmt: skip
        fixed = np.minimum(st["h_si_surface_nm"] * r + (st["grading"] - 1) * dist,
                           st["h_si_bulk_nm"] * r)  # fmt: skip
        d.line(f"level {i} fixed", dist, fixed, ax, label=f"level {i}, grading fixed",
               color=colour, ls="--")  # fmt: skip
    d.done()


def _check_meshconv(fig, dim: int):
    """Per device each level's change to the next level (solid, in the level's colour) and the
    dashed criterion; in 2D also each level's difference from 1D (circles) and its criterion."""
    d = Drawn(fig)
    cols = 2 if dim == 2 else 1
    pal = _palette(d("criterion", fig.axes[0]), "text")
    for row, device in enumerate(DEV):
        rep = _json("tcad", "meshconv", f"moscap{dim}d", device, "report.json")
        pol = DEVICES[device].polarity
        ax = fig.axes[row * cols]
        u = pol * np.asarray(rep["vg"])
        for i, lv in enumerate(rep["levels"]):
            if lv["rel_change"] is not None:
                d.line(f"{device} level {i}", u, np.abs(lv["rel_change"]), ax,
                       label=f"level {i}", color=pal[LEVEL_COLOURS[i]], ls="-")  # fmt: skip
        d.hline("criterion", rep["criterion"], ax, color=pal["text"], ls="--")
        if dim == 2:
            ax2 = fig.axes[row * cols + 1]
            for i, lv in enumerate(rep["levels"]):
                cur = lv.get("agreement_1d_curve")
                if cur:
                    d.line(f"{device} agreement {i}", pol * np.asarray(cur["vg"]),
                           np.abs(cur["rel"]), ax2, label=f"level {i}",
                           color=pal[LEVEL_COLOURS[i]], marker="o", ls="-")  # fmt: skip
            crit = rep["selected"]["criteria"]["agreement_1d"]["max"]
            d.hline("agreement criterion", crit, ax2, color=pal["text"], ls="--")
    d.done()


def check_meshconv_1d(fig):
    _check_meshconv(fig, 1)


def check_meshconv_2d(fig):
    _check_meshconv(fig, 2)


def check_meshconv_2d_fitted(fig):
    """Per device: the fitted-bias record's levels 0 and 1 change against the next finer level,
    the committed study's selected level dashed beside them, and the record's criterion."""
    d = Drawn(fig)
    pal = _palette(d(f"{DEV[0]} criterion", fig.axes[0]), "text")
    for row, device in enumerate(DEV):
        ax, ax2 = fig.axes[2 * row], fig.axes[2 * row + 1]
        rec = _json("meshconv-fitted", f"{device}.json")
        pol = DEVICES[device].polarity
        rep = rec["report"]
        # the caption: the fitted-bias levels solid, the start study's selected level dashed
        for i, lv in enumerate(rep["levels"]):
            if lv["rel_change"] is not None:
                d.line(f"{device} fitted level {i}", pol * np.asarray(rep["vg"]),
                       np.abs(lv["rel_change"]), ax, label=f"level {i}, fitted bias",
                       color=pal[LEVEL_COLOURS[i]], ls="-")  # fmt: skip
        start = _json("tcad", "meshconv", "moscap2d", device, "report.json")
        sel = start["selected"]["level"]
        d.line(f"{device} start level {sel}", pol * np.asarray(start["vg"]),
               np.abs(start["levels"][sel]["rel_change"]), ax,
               label=f"level {sel}, start values, drawn poly", color=pal[LEVEL_COLOURS[sel]],
               ls="--")  # fmt: skip
        d.hline(f"{device} criterion", rec["check"]["criterion"], ax, color=pal["text"], ls="--")
        for i, lv in enumerate(rep["levels"]):
            cur = lv["agreement_1d_curve"]
            d.line(f"{device} agreement {i}", pol * np.asarray(cur["vg"]), np.abs(cur["rel"]), ax2,
                   label=f"level {i}, against 1D", color=pal[LEVEL_COLOURS[i]], marker="o",
                   ls="-")  # fmt: skip
        d.hline(f"{device} agreement criterion", rec["check"]["agreement_criterion"], ax2,
                color=pal["text"], ls="--")  # fmt: skip
    d.done()


def _plugin() -> dict[str, dict]:
    out = {}
    for file in ("v0.8.0.json", "v0.8.0-mesh0p5.json"):
        rec = _json("plugin-history", file)
        name = rec["gplugins_tag"] + ("" if rec["mesh_scale"] == 1 else f" × {rec['mesh_scale']:g}")
        out[name] = rec
    return out


def check_pn_slab(fig):
    d = Drawn(fig)
    top, bottom = fig.axes
    recs = _plugin()
    w = lf.STYLE["bar_width"]
    slots = []
    # the caption: the contact potential circles and the junction drop squares, solid at full
    # mesh and dashed at half; the rib and slab bars, hatched at half mesh
    assert [r["mesh_scale"] for r in recs.values()] == [1, 0.5]
    first = next(iter(recs))
    pal = _palette(d(f"{first} anode-cathode", top), "electron")
    region_colour = {"core": "hole", "slab90": "electron"}
    for (name, rec), ls, hatch in zip(recs.items(), ("-", "--"), (None, "//"), strict=True):
        dd = rec["ddcomponent"]
        steps = [{"v": 0.0, **dd["equilibrium"]}, *dd["bias"]]
        b = [s["v"] for s in steps]
        d.line(f"{name} anode-cathode", b, [s["anode_minus_cathode_v"] for s in steps], top,
               label=f"anode − cathode, {name}", color=pal["electron"], ls=ls, marker="o")  # fmt: skip
        d.line(f"{name} drop", b, [s["junction"]["drop_v"] for s in steps], top,
               label=f"junction drop, {name}", color=pal["hole"], ls=ls, marker="s")  # fmt: skip
        for region in ("core", "slab90"):
            for s in steps:
                bar = d(f"{name} {region} {s['v']:g}", bottom)
                lo, hi = s["potential_range_by_region"][region]
                assert _close([bar.get_y(), bar.get_height(), bar.get_width()], [lo, hi - lo, w])
                slots.append(round((bar.get_x() + w / 2 - s["v"]) / w, 9))
                got = matplotlib.colors.to_hex(bar.get_facecolor())
                assert got == matplotlib.colors.to_hex(pal[region_colour[region]]), (name, region)
                assert (bar.get_hatch() or None) == hatch, (name, region, bar.get_hatch())
    # Each record and region has its own slot beside the bias, the same at every step.
    assert len(set(slots)) == len(recs) * 2
    # The latest-stack records (#162): the measured drop of the connected rib, each mesh.
    for file in ("latest.json", "latest-mesh0p5.json"):
        rec = json.loads((REPO_ROOT / "results" / "plugin-history" / file).read_text("utf-8"))
        slab = rec["pn_slab"]
        scale = rec["mesh_scale"]
        name = rec["gplugins_tag"] + ("" if scale == 1 else f" × {scale:g}")
        drops = [s["junction"]["drop_v"] for s in (slab["equilibrium"], *slab["bias"])]
        # the caption: grey triangles, dotted at full mesh, dash-dotted at half
        d.line(f"{name} drop", slab["bias_v"], drops, top, color=pal["muted"], marker="^",
               ls=":" if scale == 1 else "-.",
               label=f"junction drop, {name} (connected rib)")  # fmt: skip
    # the figure legend: one patch per region and record, its colour and hatch as its bars
    (legend,) = fig.legends
    keys = {t.get_text(): h for t, h in zip(legend.get_texts(), legend.legend_handles, strict=True)}
    want = {}
    for name, hatch in zip(recs, (None, "//"), strict=True):
        want[f"rib (core), {name}"] = ("hole", hatch)
        want[f"slab (slab90), {name}"] = ("electron", hatch)
    assert sorted(keys) == sorted(want)
    for label, (colour, hatch) in want.items():
        got = matplotlib.colors.to_hex(keys[label].get_facecolor())
        assert got == matplotlib.colors.to_hex(pal[colour]), (label, got)
        assert (keys[label].get_hatch() or None) == hatch, (label, keys[label].get_hatch())
    d.done()


def check_pin_depletion(fig):
    """The caption: the full PN mesh solid, the half mesh dashed."""
    d = Drawn(fig)
    (ax,) = fig.axes
    looks = [("electron", "-", "o"), ("hole", "--", "s")]
    first = next(iter(_plugin()))
    pal = _palette(d(first, ax), "electron")
    recs = _plugin()
    assert [r["mesh_scale"] for r in recs.values()] == [1, 0.5]  # full mesh first, then half
    for (name, rec), (colour, ls, marker) in zip(recs.items(), looks, strict=True):
        pts = rec["pin"]["bias"]
        d.line(name, [p["v"] for p in pts], [p["depletion_width_um"] for p in pts], ax,
               label=name, color=pal[colour], ls=ls, marker=marker)  # fmt: skip
    d.done()


def check_abrupt_junction(fig):
    """One bar per width, in order from the top: the two v0.8.0 records' equilibrium depletion
    widths, then the record's depletion-approximation span and full width, read here from the
    files directly; each bar starts at 0, sits on its row and has the common bar height."""
    d = Drawn(fig)
    (ax,) = fig.axes
    rec = _json("plugin-history", "abrupt-junction.json")
    want = [r["ddcomponent"]["equilibrium"]["depletion_width_um"] for r in _plugin().values()]
    want += [rec["inner_width_um"], rec["width_um"]]
    bars = [b for b in ax.patches if b.get_gid() is not None]
    assert len(bars) == len(want)
    heights = [b.get_height() for b in bars]
    assert _close(heights, [heights[-1]] * len(bars))  # one bar height for every row
    for i, (bar, width) in enumerate(zip(bars, want, strict=True)):
        d(bar.get_gid(), ax)
        assert _close([bar.get_x(), bar.get_width(), bar.get_y() + bar.get_height() / 2],
                      [0.0, width, i]), bar.get_gid()  # fmt: skip
    # each row's colour and label: the records in electron and hole, the approximation's span in
    # highlight and its full width in muted; each bar's value written at its end
    pal = _palette(bars[0], "electron")
    colours = ["electron", "hole", "highlight", "muted"]
    for bar, colour in zip(bars, colours, strict=True):
        got = matplotlib.colors.to_hex(bar.get_facecolor())
        assert got == matplotlib.colors.to_hex(pal[colour]), (bar.get_gid(), got, colour)
    pct = f"{rec['fraction'] * 100:g} %"
    ticks = [t.get_text() for t in ax.get_yticklabels()]
    assert [b.get_gid() for b in bars] == ticks
    words = {1: "full mesh", 0.5: "mesh × 0.5"}
    assert ticks[:2] == [f"{r['gplugins_tag']} {words[r['mesh_scale']]}, recorded"
                         for r in _plugin().values()]  # fmt: skip
    assert ticks[2:] == [f"approximation, n and p < {pct} |N|", "approximation, $x_n + x_p$"]
    digits = lf.STYLE["width_digits"]
    assert [t.get_text() for t in ax.texts] == [f"{w:.{digits}g}" for w in want]
    for t in ax.texts:
        got = matplotlib.colors.to_hex(t.get_color())
        assert got == matplotlib.colors.to_hex(pal["text"]), (t.get_text(), got)
    d.done()


def check_edge_sensitivity(fig):
    """Per cell: each family's points are the record's gains, the target is SPICE minus 2D, the
    fit sits on the equal-gain line at slope × δ, and that line spans the largest value."""
    d = Drawn(fig)
    # each family's legend label, marker and colour key; the alt text names the circles (a
    # longer poly), the triangle (contact plugs) and the squares (an extension)
    families = {
        "plugs+bias": ("contact plugs and a longer poly", "D", "hole"),
        "ldd": ("a longer poly over an extension", "s", "intrinsic"),
        "bias": ("a longer poly", "o", "electron"),
        "plugs": ("contact plugs", "^", "highlight"),
    }  # fmt: skip
    assert sorted(families) == sorted(p for p, *_ in lf._EDGE_FAMILIES)
    pal = None
    for ax, (device, gid) in zip(fig.axes, lf.EDGE_CELLS, strict=True):
        pal = pal or _palette(d(f"{device} target", ax), "text")
        gains = lf.edge_gains(device, gid)
        fit = lf.edge_fit(device, gid)
        for prefix, (label, marker, colour) in families.items():
            names = [n for n in gains if lf._edge_family(n) == prefix]
            if names:
                d.line(f"{device} {prefix}", [gains[n][0] for n in names],
                       [gains[n][1] for n in names], ax, label=label, marker=marker,
                       color=pal[colour], ls="None", filled=True)  # fmt: skip
            else:
                assert not _lines(fig, f"{device} {prefix}")
        # the caption: the star is the target, the open ring the fitted bias
        d.line(f"{device} target", [fit["targets"][0]], [fit["targets"][1]], ax,
               label="target: SPICE minus 2D", marker="*", color=pal["text"], ls="None")  # fmt: skip
        g = fit["slope"] * fit["delta_nm"]
        d.line(f"{device} fit", [g], [g], ax, label="fitted poly length bias", marker="o",
               filled=False, color=pal["text"], ls="None")  # fmt: skip
        top = lf.STYLE["edge_headroom"] * max([*fit["targets"], *np.ravel(list(gains.values()))])
        d.line(f"{device} equal", [0, top], [0, top], ax, label="equal gain", color=pal["band"],
               ls="-")  # fmt: skip
    d.done()


def check_edge_rerun(fig):
    """Per device: each rerun W = 10 µm cell's gain is its committed cv.csv per unit width minus
    the fit file's frozen δ = 0 row at each plateau, the line is the fit's slope × δ, and each
    plateau's band is slope × δ ± (1 % of the cell's Cgg + the record's quadratic bound at δ)."""
    d = Drawn(fig)
    for ax, (device, gid) in zip(fig.axes, lf.EDGE_CELLS, strict=True):
        fit = _json("tcad", "edgefit", f"{device}.json")
        pol = DEVICES[device].polarity
        rec = _json("edge-sensitivity", f"{device}-{gid}.json")["variants"]

        def at(v, pol=pol):
            by_u = {pol * vg: c for vg, c in zip(v["vg"], v["cgg_ff_per_um"], strict=True)}
            return [by_u[-5.0], by_u[5.0]]

        delta, slope = fit["poly_bias_nm"], fit["slope_ff_per_um_per_nm"]
        nonlin = 0.0
        for b, c30, c60 in zip(at(rec["base"]), at(rec["bias30"]), at(rec["bias60"]), strict=True):
            quad = ((c60 - b) - 2 * (c30 - b)) / (2 * 30.0**2)
            lin = ((c30 - b) - quad * 30.0**2) / 30.0
            nonlin = max(nonlin, abs(lin * delta + quad * delta**2 - slope * delta))
        want = slope * delta
        pal = _palette(d(f"{device} want", ax), "text")
        d.hline(f"{device} want", want, ax, label="slope × δ", color=pal["text"], ls="-")
        lengths, gains, tols = [], [[], []], [[], []]
        for row in fit["cells"]:
            cols = io.read_csv(REPO_ROOT / "results" / "tcad" / "moscap2d" / device
                               / "calibrated" / row["gid"] / "cv.csv")[0]  # fmt: skip
            u = pol * np.asarray(cols["vg"])
            lengths.append(row["l_um"])
            for i, x in enumerate((-5.0, 5.0)):
                c = float(np.asarray(cols["cgg_total"])[u == x][0]) / row["w_um"]
                gains[i].append(c - row["two_d"][i])
                tols[i].append(meshconv.CRITERION * c + nonlin)
        # the caption: circles at u = −5 V, squares at +5 V; each band in its plateau's colour
        sides = (("u = \u22125 V", "electron", "o"), ("u = +5 V", "hole", "s"))
        for i, (side, colour, marker) in enumerate(sides):
            d.line(f"{device} gain {i}", lengths, gains[i], ax, label=f"gain at {side}",
                   color=pal[colour], marker=marker, ls="None")  # fmt: skip
            tol = np.array(tols[i])
            d.fill(f"{device} tol {i}", lengths, want - tol, want + tol, ax)
            band = d(f"{device} tol {i}", ax)
            assert band.get_label() == f"tolerance at {side}", band.get_label()
            got = matplotlib.colors.to_hex(band.get_facecolor()[0])
            assert got == matplotlib.colors.to_hex(pal[colour]), (device, i, got)
    d.done()


def _charon(name: str) -> dict:
    return _json("charon-experiments", f"{name}.json")


def check_charon_strip(fig):
    run = _charon("cv")["runs"]["cv-nfet-tau15-1e-10"]
    x = np.asarray(run["x_um"]) * 1e3
    bn = run["boundary_nodes"]
    lo, hi = lf.STYLE["strip_span_nm"]
    d = Drawn(fig)
    layer_colour = {"gate_poly": "electron", "oxide": "highlight_oxide", "body": "hole"}
    assert sorted(layer_colour) == sorted(run["layers"])
    pal = _palette(d("nodes gate_poly"), "electron")
    for i, layer in enumerate(run["layers"]):
        xs = x[bn[i] : bn[i + 1] + 1] - x[bn[1]]
        keep = xs[(xs >= lo) & (xs <= hi)]
        ln = d(f"nodes {layer}")
        assert _close(ln.get_xdata(), np.repeat(keep, 3)), layer
        want_y = np.tile([0.0, run["strip_width_um"], np.nan], len(keep))
        assert _close(ln.get_ydata(), want_y), layer
        r = d(f"block {layer}")
        assert _close([r.get_x(), r.get_x() + r.get_width()],
                      [max(xs[0], lo), min(xs[-1], hi)]), layer  # fmt: skip
        assert _close([r.get_y(), r.get_height()], [0, 1]), layer
        # the caption: the shading marks each element block; its nodes in the same colour
        colour = matplotlib.colors.to_hex(pal[layer_colour[layer]])
        assert matplotlib.colors.to_hex(r.get_facecolor()) == colour, layer
        assert r.get_label() == f"block {layer}", r.get_label()
        _look(ln, f"nodes {layer}", color=colour, ls="-")
    d.done()


def check_charon_cv(fig):
    runs = _charon("cv")["runs"]
    d = Drawn(fig)
    refs = {"nfet_05v0": "cv-nfet-tau15-1e-10", "pfet_05v0": "cv-pfet-tau15-1e-10"}
    pal = _palette(d("tolerance"), "text")
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    short = {"nfet_05v0": "nfet", "pfet_05v0": "pfet"}
    for device, name in refs.items():
        r = runs[name]
        u = DEVICES[device].polarity * np.asarray(r["vg"])
        c, dv = np.asarray(r["c_ff_um2"]), np.asarray(r["c_devsim"])
        colour = pal[carrier[device]]
        # the caption: Charon points on DEVSIM lines, in the device's colour
        d.line(f"{device} DEVSIM", u, dv, label=f"{short[device]} DEVSIM", color=colour, ls="-")
        d.line(f"{device} Charon", u, c, label=f"{short[device]} Charon", color=colour,
               marker="o", filled=False, ls="None")  # fmt: skip
        d.line(f"{device} against DEVSIM", u, np.abs(c / dv - 1), color=colour, ls="-",
               label=f"{short[device]}: Charon against DEVSIM")  # fmt: skip
        assert np.all(np.abs(c / dv - 1) < meshconv.CRITERION), device
    colours = []
    for name, (device, what, colour) in lf.CHARON_CHECKS.items():
        r, ref = runs[name], runs[refs[device]]
        vg = [v for v in r["vg"] if v in ref["vg"]]
        rel = [abs(r["c_ff_um2"][r["vg"].index(v)] / ref["c_ff_um2"][ref["vg"].index(v)] - 1)
               for v in vg]  # fmt: skip
        tau, tol = lf._setting(r, "CX_TAU"), lf._setting(r, "CX_REL")
        # the description names the one setting this run changes from its reference
        changed = {
            key for key in ("CX_TAU", "CX_REL") if lf._setting(r, key) != lf._setting(ref, key)
        }
        assert changed == ({"CX_REL"} if "WRMS" in what else {"CX_TAU"}), (name, what, changed)
        d.line(name, DEVICES[device].polarity * np.asarray(vg), rel, color=pal[colour], ls="-",
               label=f"{short[device]}: {what} (tau {tau} s, WRMS {tol}) against the reference")  # fmt: skip
        colours.append(colour)
    assert len(set(colours)) == len(colours)  # one colour per check
    # the caption: the dashed line is the 1 % tolerance
    d.hline(
        "tolerance", meshconv.CRITERION, color=pal["text"], ls="--", label="comparison tolerance"
    )
    d.done()


def check_charon_hard_range(fig):
    variants = _charon("hard-range")["variants"]
    names = list(variants)
    d = Drawn(fig)
    groups = {
        "reached the sweep end": [n for n in names if variants[n]["sweep_converged"]],
        "failed after its last converged bias": [n for n in names if not variants[n]["sweep_converged"]
                    and variants[n]["equilibrium_converged"]],
        "equilibrium failed": [n for n in names if not variants[n]["equilibrium_converged"]],
    }  # fmt: skip
    # the caption: filled where the sweep reached its end, hollow where it failed after a
    # converged bias, crosses where the equilibrium itself failed
    looks = {"reached the sweep end": ("o", False), "failed after its last converged bias": ("o", True),
             "equilibrium failed": ("x", None)}  # fmt: skip
    # the palette from the crosses, drawn in the text colour, not from the circles checked here
    pal = _palette_of_colour(d("equilibrium failed").get_facecolor()[0], "text")
    for gid, picked in groups.items():
        xs = [variants[n]["last_converged_v"] if variants[n]["equilibrium_converged"] else 0.0
              for n in picked]  # fmt: skip
        d.points(gid, xs, [names.index(n) for n in picked])
        sc = d(gid)
        marker, hollow = looks[gid]
        if not picked:
            continue
        assert _scatter_marker(sc) == marker, gid
        assert sc.get_label() == gid
        if hollow is not None:
            assert _hollow(sc) == [hollow] * len(picked), gid
            assert {matplotlib.colors.to_hex(c) for c in sc.get_edgecolor()} == {
                matplotlib.colors.to_hex(pal["highlight"])}, gid  # fmt: skip
            if not hollow:  # the filled circles' face
                assert {matplotlib.colors.to_hex(c) for c in sc.get_facecolor()} == {
                    matplotlib.colors.to_hex(pal["highlight"])}, gid  # fmt: skip
    (ax,) = fig.axes
    assert [t.get_text() for t in ax.get_yticklabels()] == names
    d.done()


def check_charon_structures(fig):
    hb = _charon("harmonic-balance")
    tri3 = _charon("probes")["tri3"]
    w = _charon("cv")["runs"]["cv-nfet-tau15-1e-10"]["strip_width_um"]
    top, mid, bottom = fig.axes
    d = Drawn(fig)

    # each block in its layer's colour (poly electron, oxide highlight_oxide, body hole); the
    # gate-side contacts in highlight and the far contacts in the text colour
    pal = _palette(d("plate contact bottom", top), "text")
    block = {"gate_poly": "electron", "oxide": "highlight_oxide", "body": "hole"}
    contact = {"gate": "highlight", "body_contact": "text", "top": "highlight", "bottom": "text"}

    def pairs(gid, x, ax, colour):
        d.line(gid, np.repeat(x, 3), np.tile([0.0, w, np.nan], len(x)), ax, color=pal[colour],
               ls="-")  # fmt: skip

    x = np.asarray(hb["parallel_plate"]["x_um"]) * 1e3
    pairs("plate oxide nodes", x, top, "highlight_oxide")
    d.vline("plate contact top", x[0], top, color=pal[contact["top"]], ls="-")
    d.vline("plate contact bottom", x[-1], top, color=pal[contact["bottom"]], ls="-")
    mg = hb["metal_gate"]
    x = np.asarray(mg["x_um"]) * 1e3
    n = mg["oxide_nodes"]
    pairs("metal oxide nodes", x[:n], mid, "highlight_oxide")
    pairs("metal body nodes", x[n - 1 :], mid, "hole")
    d.vline("metal contact gate", x[0], mid, color=pal[contact["gate"]], ls="-")
    d.vline("metal contact body_contact", x[-1], mid, color=pal[contact["body_contact"]], ls="-")
    xy = np.asarray(tri3["mesh2d_xy_um"])
    tris = []
    for name, blk in tri3["mesh2d_triangles"].items():
        ln = d(f"mesh {name}", bottom)
        got = np.column_stack([ln.get_xdata(), ln.get_ydata()]).reshape(-1, 3, 2)
        assert np.all(np.isnan(got[:, 2])), name
        got_edges = {frozenset(map(tuple, seg)) for seg in got[:, :2].tolist()}
        want = {frozenset((tuple(xy[t[i]].tolist()), tuple(xy[t[(i + 1) % 3]].tolist())))
                for t in blk for i in range(3)}  # fmt: skip
        assert got_edges == want, name
        _look(ln, f"mesh {name}", label=f"block {name}", color=pal[block[name]], ls="-")
    # the element ids run through the blocks in b1.py's order (its regions= list, read from the
    # source here), not the record's sorted keys
    src = (REPO_ROOT / "experiments" / "charon-backend" / "b1.py").read_text("utf-8")
    (regions,) = [ast.literal_eval(k.value) for node in ast.walk(ast.parse(src))
                  if isinstance(node, ast.Call) for k in node.keywords if k.arg == "regions"]  # fmt: skip
    assert tuple(regions) == lf.CHARON_B1_BLOCKS
    tris = [t for name in regions for t in tri3["mesh2d_triangles"][name]]
    ys = {name: [xy[n][1] for t in tri3["mesh2d_triangles"][name] for n in t]
          for name in regions}  # fmt: skip
    for name, ss in tri3["mesh2d_side_sets"].items():
        segs = [(xy[tris[e - 1][s - 1]], xy[tris[e - 1][s % 3]])
                for e, s in zip(ss["elements"], ss["sides"], strict=True)]  # fmt: skip
        want = np.array([[a, b, (np.nan, np.nan)] for a, b in segs]).reshape(-1, 2)
        d.line(f"side {name}", want[:, 0], want[:, 1], bottom, label=f"contact {name}",
               color=pal[contact[name]], ls="-")  # fmt: skip
        # physically: the gate's sides on top of the poly, the body contact's under the body
        side_y = [y for a, b in segs for y in (a[1], b[1])]
        if name == "gate":
            assert min(side_y) == max(ys["gate_poly"]), (name, min(side_y))
        else:
            assert max(side_y) == min(ys["body"]), (name, max(side_y))
    d.done()


def _check_log_with_zeros(d, gid, x, rel, floor, ax):
    """A relative change drawn on a log axis: the line breaks at exact zeros, which are markers
    at ``floor`` (gid + " zeros"), and every nonzero point is visible: the line marks each of
    its points, so a point between two zeros is drawn though no segment reaches it."""
    x, rel = np.asarray(x, float), np.asarray(rel, float)
    d.line(gid, x, np.where(rel == 0, np.nan, rel), ax)
    ln = d(gid, ax)
    marked = ln.get_marker() not in (None, "", "None", " ") and ln.get_markersize() > 0
    if marked:
        assert ln.get_markevery() is None, gid  # every point
    else:  # no dots: every nonzero point must sit on a segment, next to a nonzero neighbour
        nonzero = rel != 0
        left = np.r_[False, nonzero[:-1]]
        right = np.r_[nonzero[1:], False]
        assert np.all(~nonzero | left | right), gid
    zero = rel == 0
    if zero.any():
        d.points(f"{gid} zeros", x[zero], np.full(int(zero.sum()), floor), ax)
        # the captions' "triangles at the floor"
        assert _scatter_marker(d(f"{gid} zeros", ax)) == "v", gid
    else:
        assert not [a for a in ax.collections if a.get_gid() == f"{gid} zeros"], gid


def _check_zero_handle(fig, pal) -> None:
    """The figure legend's entry for the exact zeros: a text-coloured downward triangle."""
    (legend,) = fig.legends
    keys = {t.get_text(): h for t, h in zip(legend.get_texts(), legend.legend_handles, strict=True)}
    zero = keys["exactly zero (identical)"]
    assert zero.get_marker() == "v", zero.get_marker()
    assert matplotlib.colors.to_hex(zero.get_color()) == matplotlib.colors.to_hex(pal["text"])


def check_charon_tolerance(fig):
    runs = _charon("cv")["runs"]
    studies = _charon("hard-range")["step_studies"]
    top, bottom = fig.axes
    d = Drawn(fig)
    pairs = {}
    for device, by_params in lf.CHARON_B7_PAIRS.items():
        for params, (name, refs) in by_params.items():
            r = runs[name]
            us, rels = [], []
            for ref in refs:
                b = runs[ref]
                vg = [v for v in r["vg"] if v in b["vg"]]
                us += [DEVICES[device].polarity * v for v in vg] + [np.nan]
                rels += [abs(r["c_ff_um2"][r["vg"].index(v)] / b["c_ff_um2"][b["vg"].index(v)]
                             - 1) for v in vg] + [np.nan]  # fmt: skip
            pairs[device, params] = (us[:-1], rels[:-1])
    rel_all = np.asarray([v for _, r in pairs.values() for v in r], float)
    floor = np.nanmin(rel_all[rel_all > 0]) / lf.STYLE["zero_floor_factor"]
    assert np.sum(rel_all == 0) > 0  # the records have exact zeros: they must be drawn
    colours = {("nfet_05v0", "calibrated"): "electron", ("nfet_05v0", "start"): "highlight",
               ("pfet_05v0", "calibrated"): "hole", ("pfet_05v0", "start"): "highlight_oxide"}  # fmt: skip
    pal = _palette(d("tolerance pair nfet_05v0 calibrated", top), "electron")
    for (device, params), (us, rels) in pairs.items():
        gid = f"tolerance pair {device} {params}"
        _check_log_with_zeros(d, gid, us, rels, floor, top)
        # each pair in its own colour, its exact zeros in the same colour
        _look(d(gid, top), gid, label=f"{device} {params}", color=pal[colours[device, params]])
        if _lines(fig, f"{gid} zeros") or any(
            c.get_gid() == f"{gid} zeros" for c in top.collections
        ):
            zeros = d(f"{gid} zeros", top)
            assert {matplotlib.colors.to_hex(c) for c in zeros.get_facecolor()} == {
                matplotlib.colors.to_hex(pal[colours[device, params]])}, gid  # fmt: skip
    assert len(set(colours.values())) == len(colours)
    _check_zero_handle(fig, pal)
    default = runs[lf.CHARON_B7_PAIRS["pfet_05v0"]["start"][0]]
    names = [*lf.CHARON_STALL_STUDIES, "default"]
    stopped = {n: studies[n]["failed"] is not None for n in lf.CHARON_STALL_STUDIES}
    stopped["default"] = False
    on_ramp = {n: bool(studies[n]["failed"]) and studies[n]["failed"]["deck"].startswith("ramp")
               for n in lf.CHARON_STALL_STUDIES}  # fmt: skip
    on_ramp["default"] = False
    assert any(on_ramp.values())  # the 1e-11 study failed before its sweep began
    groups = {
        "reached the grid end": [n for n in names if not stopped[n]],
        "failed in the sweep": [n for n in names if stopped[n] and not on_ramp[n]],
        "ramp from equilibrium failed,\nsweep never started": [n for n in names if on_ramp[n]],
    }
    # the caption: filled at the grid end, hollow where it stopped in the sweep, crosses where
    # the ramp from equilibrium failed; all in highlight
    looks = {"reached the grid end": ("o", False), "failed in the sweep": ("o", True),
             "ramp from equilibrium failed,\nsweep never started": ("x", None)}  # fmt: skip
    highlight = matplotlib.colors.to_hex(pal["highlight"])
    for gid, picked in groups.items():
        xs = [studies[n]["failed"]["last_converged_v"] if stopped[n] else default["vg"][-1]
              for n in picked]  # fmt: skip
        d.points(gid, xs, [names.index(n) for n in picked], bottom)
        if not picked:
            continue
        sc = d(gid, bottom)
        marker, hollow = looks[gid]
        assert _scatter_marker(sc) == marker, gid
        assert sc.get_label() == gid
        if hollow is None:  # a cross has no edge: its colour is its face
            assert {matplotlib.colors.to_hex(c) for c in sc.get_facecolor()} == {highlight}, gid
            continue
        assert _hollow(sc) == [hollow] * len(picked), gid
        assert {matplotlib.colors.to_hex(c) for c in sc.get_edgecolor()} == {highlight}, gid
        if not hollow:
            assert {matplotlib.colors.to_hex(c) for c in sc.get_facecolor()} == {highlight}, gid
    d.done()


def check_charon_doping(fig):
    d = Drawn(fig)
    axes = dict(zip(DEVICES, fig.axes, strict=True))
    # one palette for the figure, from the nfet start description; each line is then checked
    # against it, so a line from the other palette fails
    pal = _palette(d("nfet_05v0_start description", axes["nfet_05v0"]), "highlight")
    for tag, rec in _charon("probes")["doping"].items():
        device = tag.rsplit("_", 1)[0]
        semi = np.asarray(rec["semiconductor_nodes"])
        gap = np.nonzero(np.diff(semi) > 1)[0] + 1  # no line across the oxide
        assert len(gap) == 1, tag

        def broken(key, semi=semi, gap=gap, rec=rec):
            return np.insert(np.asarray(rec[key], float)[semi], gap, np.nan)

        x = broken("x_um")
        params = tag.rsplit("_", 1)[1]
        colour = {"start": "highlight", "calibrated": "electron"}[params]
        d.line(f"{tag} description", x, np.abs(broken("description_cm3")), axes[device],
               label=f"description, {params}", color=pal[colour], ls="-")  # fmt: skip
        d.line(f"{tag} charon", x, np.abs(broken("doping_cm3")), axes[device],
               label=f"Charon nodes, {params}", marker="o", filled=False, ls="None")  # fmt: skip
        mec = d(f"{tag} charon", axes[device]).get_markeredgecolor()
        assert matplotlib.colors.to_hex(mec) == matplotlib.colors.to_hex(pal[colour]), tag
        assert rec["max_rel_doping"] == 0.0, tag
    d.done()


def check_charon_checks(fig):
    probes, hard, runs = _charon("probes"), _charon("hard-range"), _charon("cv")["runs"]
    b3, b2, b6, b7 = fig.axes
    d = Drawn(fig)
    pal = _palette(d("nlp diverged 0", b2), "text")
    solvers = {n: r for n, r in probes["solvers"].items() if isinstance(r, dict) and "sweep_v" in r}
    for i, (name, rec) in enumerate(solvers.items()):
        lo, hi = rec["sweep_v"]
        end = rec["last_converged_v"] if rec["failed_at"] else hi
        d.line(f"solver {name}", [lo, end], [i, i], b3, color=pal["highlight"], ls="-")
    assert [t.get_text() for t in b3.get_yticklabels()] == list(solvers)
    ok = [p for p in hard["nlp"]["points"] if p["ok"]]
    bad = [p for p in hard["nlp"]["points"] if not p["ok"]]
    # the caption: the nonlinear-Poisson C as circles, DEVSIM's C as squares, a dotted line
    # where Newton diverged
    d.points("nlp converged", [p["vg"] for p in ok], [p["c_nlp"] for p in ok], b2,
             color=pal["highlight"])  # fmt: skip
    conv = d("nlp converged", b2)
    assert _scatter_marker(conv) == "o" and not any(_hollow(conv))
    assert conv.get_label() == "nonlinear Poisson C"
    d.points("nlp devsim", [p["vg"] for p in ok], [p["c_devsim"] for p in ok], b2)
    dev = d("nlp devsim", b2)
    assert _scatter_marker(dev) == "s" and all(_hollow(dev))
    assert {matplotlib.colors.to_hex(c) for c in dev.get_edgecolor()} == {
        matplotlib.colors.to_hex(pal["electron"])}  # fmt: skip
    assert dev.get_label() == "DEVSIM C at the same bias"
    for i, p in enumerate(bad):  # a diverged point carries no value: a line at its bias only
        assert p["nan_residual"], p["vg"]
        d.vline(f"nlp diverged {i}", p["vg"], b2, color=pal["text"], ls=":",
                label="Newton diverged, no C" if i == 0 else None)  # fmt: skip
        label = d(f"nlp diverged {i}", b2).get_label()
        assert (label == "Newton diverged, no C") if i == 0 else label.startswith("_"), label
    keys = ("oxide_flux_spread", "poly_vs_gate", "body_vs_gate")
    allv = np.asarray([v for name in lf.CHARON_REF.values() for key in keys for s in "AB"
                       for v in runs[name][f"{key}_per_state_{s}"]], float)  # fmt: skip
    assert np.sum(allv == 0) > 0  # an exact zero in the records: drawn at the floor
    b6_floor = np.min(allv[allv > 0]) / lf.STYLE["zero_floor_factor"]
    # each check in its own colour; nfet solid, pfet dashed; one legend entry per check
    looks = {"oxide_flux_spread": ("highlight", "oxide-flux spread"),
             "poly_vs_gate": ("electron", "poly charge mismatch"),
             "body_vs_gate": ("hole", "body charge mismatch")}  # fmt: skip
    device_ls = {"nfet_05v0": "-", "pfet_05v0": "--"}
    first = next(iter(lf.CHARON_REF))
    for device, name in lf.CHARON_REF.items():
        r = runs[name]
        u = DEVICES[device].polarity * np.asarray(r["vg"])
        for key in keys:
            colour, label = looks[key]
            for s in "AB":
                gid = f"charge check {device} {key} {s}"
                _check_log_with_zeros(d, gid, u, r[f"{key}_per_state_{s}"], b6_floor, b6)
                ln = d(gid, b6)
                first_line = (device, s) == (first, "A")
                _look(ln, gid, label=label if first_line else None, color=pal[colour],
                      ls=device_ls[device])  # fmt: skip
                if (device, s) == (first, "A"):
                    assert ln.get_label() == label, (gid, ln.get_label())
                else:
                    assert ln.get_label().startswith("_"), (gid, ln.get_label())
    # the panel legend names each device's line style and the exact zeros
    keys6 = {t.get_text(): h for t, h in
             zip(b6.get_legend().get_texts(), b6.get_legend().legend_handles, strict=True)}  # fmt: skip
    text = matplotlib.colors.to_hex(pal["text"])
    for device, ls in device_ls.items():
        assert keys6[device].get_linestyle() == ls, device
        assert matplotlib.colors.to_hex(keys6[device].get_color()) == text, device
    assert keys6["exactly zero (identical)"].get_marker() == "v"
    assert matplotlib.colors.to_hex(keys6["exactly zero (identical)"].get_color()) == text
    loose, ref = (runs[n] for n in lf.CHARON_LOOSE_PAIR)
    vg = [v for v in loose["vg"] if v in ref["vg"]]
    rel = [abs(loose["c_ff_um2"][loose["vg"].index(v)] / ref["c_ff_um2"][ref["vg"].index(v)] - 1)
           for v in vg]  # fmt: skip
    rel = np.asarray(rel, float)
    floor = np.min(rel[rel > 0]) / lf.STYLE["zero_floor_factor"]
    _check_log_with_zeros(d, "tolerance looser", np.asarray(vg) - loose["dv_fb_v"], rel, floor, b7)
    _look(d("tolerance looser", b7), "tolerance looser", color=pal["highlight"],
          label="a hundred times looser\n(nfet, project lifetimes)")  # fmt: skip
    # the caption: a dashed line where the ten times tighter study failed on its ramp
    for n in lf.CHARON_TIGHT:
        d.vline(f"tighter {n}", hard["step_studies"][n]["failed"]["last_converged_v"], b7,
                color=pal["hole"], ls="--", label="ten times tighter:\nlast converged on its ramp")  # fmt: skip
    keys7 = {t.get_text(): h for t, h in
             zip(b7.get_legend().get_texts(), b7.get_legend().legend_handles, strict=True)}  # fmt: skip
    zero7 = keys7["exactly zero (identical)"]
    assert zero7.get_marker() == "v"
    assert matplotlib.colors.to_hex(zero7.get_color()) == matplotlib.colors.to_hex(pal["highlight"])
    d.done()


def check_charon_newton(fig):
    """Issue #223: per stalled case, the failed solve (the repeat at its sweep's tolerance): its
    WRMS norm and condition number of J per iteration; per case row the smallest WRMS norm and
    floor_x, and for both repeats the last residual over its round-off scale and the condition
    number of D^-1 J, from hard-range.json; the limit lines at NOX's tolerance and 1/eps."""
    newton = _charon("hard-range")["newton"]
    wr_it, zoom, cond_it, wr, res, cond = fig.axes
    d = Drawn(fig)
    stalled = {n: r for n, r in newton.items() if r["stalled"]}
    rows = np.arange(len(stalled))

    def own(r):
        return r["solves"][f"{r['search_rel']:g}"]

    def other(r):
        (t,) = [t for t in r["solves"] if t != f"{r['search_rel']:g}"]
        return r["solves"][t]

    pal = _palette(d("wrms limit", wr_it), "text")
    # the caption: colour gives the device, dashes the project's lifetime, each solve its own
    # (hollow) marker
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    short = {"nfet_05v0": "nfet", "pfet_05v0": "pfet"}

    def row_name(r):
        """The caption's "device, lifetime, sweep tolerance and failed bias", from the record."""
        tau = f"τ {r['tau']} s" if r["tau"] else "project τ"
        where = "equilibrium" if r["deck"] == "eq" else f"{r['failed_at_v']:g} V"
        return (
            f"{short[r['device']]}, {tau}, {r['search_rel']:g}, {where.replace('-', chr(0x2212))}"
        )

    markers = []
    for name, r in stalled.items():
        sv = own(r)["iterations"]
        assert not own(r)["converged"], name
        x = [it["iteration"] for it in sv]
        look = {"color": pal[carrier[r["device"]]], "ls": "-" if r["tau"] else "--",
                "filled": False}  # fmt: skip
        # the wrms curve's legend label is its row's name
        d.line(f"wrms {name}", x, [it["wrms"] for it in sv], wr_it, label=row_name(r), **look)
        d.line(f"cond {name}", x, [it["cond1"] for it in sv], cond_it, **look)  # no legend entry
        marker = d(f"wrms {name}", wr_it).get_marker()
        assert d(f"cond {name}", cond_it).get_marker() == marker, name
        markers.append(marker)
        if min(it["wrms"] for it in sv) < lf.STYLE["newton_inset_top"]:  # the inset's plateaus
            w = lf.STYLE["newton_cycle_window"]
            d.line(f"plateau {name}", x[-w:], [it["wrms"] for it in sv][-w:], zoom, marker=marker,
                   **look)  # fmt: skip
        else:
            assert not [ln for ln in zoom.get_lines() if ln.get_gid() == f"plateau {name}"]
    assert len(set(markers)) == len(markers)  # each solve has its own marker
    # each curve's legend label is its row's name in every row panel: the caption's "device,
    # lifetime, sweep tolerance and failed bias", built here from the record
    labels = [d(f"wrms {name}", wr_it).get_label() for name in stalled]
    for label, r in zip(labels, stalled.values(), strict=True):
        assert label == row_name(r), (label, row_name(r))
    for ax in (wr, res, cond):
        assert [t.get_text() for t in ax.get_yticklabels()] == labels
    d.hline("wrms limit", 1.0, wr_it, color=pal["text"], ls=":", label="the WRMS test's limit")
    # the rows: the failed solve's smallest WRMS filled, its floor_x a hollow square; in the
    # residual and condition panels filled is the failed solve, hollow the other repeat
    d.points("smallest wrms failed", [min(it["wrms"] for it in own(r)["iterations"])
                                      for r in stalled.values()], rows, wr)  # fmt: skip
    d.points("floor_x failed", [own(r)["last"]["floor_x"] for r in stalled.values()], rows, wr)
    hi = matplotlib.colors.to_hex(pal["highlight"])

    def row_look(gid, ax, marker, hollow):
        sc = d(gid, ax)
        assert _scatter_marker(sc) == marker, gid
        assert _hollow(sc) == [hollow] * len(rows), gid
        colours = sc.get_edgecolor() if hollow else sc.get_facecolor()
        assert {matplotlib.colors.to_hex(c) for c in colours} == {hi}, gid

    row_look("smallest wrms failed", wr, "o", False)
    row_look("floor_x failed", wr, "s", True)
    d.vline("wrms limit rows", 1.0, wr, color=pal["text"], ls=":")
    for which, pick in (("failed", own), ("other", other)):
        d.points(f"residual ratio {which}",
                 [pick(r)["iterations"][-1]["f_2"] / pick(r)["last"]["f_roundoff_2"]
                  for r in stalled.values()], rows, res)  # fmt: skip
        d.points(f"condition row scaled {which}",
                 [pick(r)["iterations"][-1]["cond1_row_scaled"] for r in stalled.values()], rows,
                 cond)  # fmt: skip
        row_look(f"residual ratio {which}", res, "D", which == "other")
        row_look(f"condition row scaled {which}", cond, "^", which == "other")
    d.vline("inverse eps", 1 / np.finfo(float).eps, cond, color=pal["text"], ls="-.",
            label="inverse of eps")  # fmt: skip
    d.done()


def check_charon_traps(fig):
    """Issue #224: the misnamed doping block's nodal doping, poly and body interior nodes, against
    the description's value of each block."""
    rec = _charon("probes")["deck_traps"]["doping_block_misnamed"]["doping"]
    bn = _charon("cv")["runs"]["cv-nfet-tau15-1e-10"]["boundary_nodes"]
    x, dop = np.asarray(rec["x_um"]), np.asarray(rec["doping_cm3"])
    poly, body = fig.axes
    d = Drawn(fig)
    for ax, block, sl, want in ((poly, "gate_poly", slice(0, bn[1]), rec["poly_description_cm3"]),
                                (body, "body", slice(bn[2] + 1, len(x)),
                                 rec["body_description_cm3"])):  # fmt: skip
        # the caption: "Line: the description. Circles: Charon's nodal Doping"
        d.line(f"{block} description", x[sl], np.full(len(x[sl]), want), ax,
               label="description", ls="-")  # fmt: skip
        d.line(f"{block} charon", x[sl], dop[sl], ax, label="Charon nodes", marker="o",
               filled=False, ls="None")  # fmt: skip
    # the palette from the poly description, then every line and circle against it
    pal = _palette(d("gate_poly description", poly), "highlight")
    for ax, block in ((poly, "gate_poly"), (body, "body")):
        desc, nodes = d(f"{block} description", ax), d(f"{block} charon", ax)
        assert matplotlib.colors.to_hex(desc.get_color()) == matplotlib.colors.to_hex(
            pal["highlight"]), block  # fmt: skip
        assert matplotlib.colors.to_hex(nodes.get_markeredgecolor()) == matplotlib.colors.to_hex(
            pal["electron"]), block  # fmt: skip
    assert np.all(dop[bn[2] + 1 :] == 0.0)  # the page: the body is undoped
    d.done()


CHECKS = {
    "engine-diff": (lf.engine_diff_figure, check_engine_diff),
    "engine-subthreshold": (lf.engine_subthreshold_figure, check_engine_subthreshold),
    "vertex-grid": (lf.vertex_grid_figure, check_vertex_grid),
    "c-over-cox": (lf.c_over_cox_figure, check_c_over_cox),
    "twod-validation": (lf.two_d_validation_figure, check_two_d_validation),
    "twod-metrics": (lf.two_d_metrics_figure, check_two_d_metrics),
    "roundoff": (lf.roundoff_figure, check_roundoff),
    "memory-trim": (lf.memory_trim_figure, check_memory_trim),
    "memory-repeats": (lf.memory_repeats_figure, check_memory_repeats),
    "precision-timing": (lf.precision_timing_figure, check_precision_timing),
    "depletion-shift": (lf.depletion_shift_figure, check_depletion_shift),
    "depletion-split": (lf.depletion_split_figure, check_depletion_split),
    "depletion-pfet": (lf.depletion_pfet_figure, check_depletion_pfet),
    "depletion-nfet07": (lf.depletion_nfet07_figure, check_depletion_nfet07),
    "depletion-doping": (lf.depletion_doping_figure, check_depletion_doping),
    "depletion-reach": (lf.depletion_reach_figure, check_depletion_reach),
    "depletion-mesh": (lf.depletion_mesh_figure, check_depletion_mesh),
    "depletion-doping-pfet": (lf.depletion_doping_pfet_figure, check_depletion_doping_pfet),
    "depletion-doping-nfet07": (lf.depletion_doping_nfet07_figure, check_depletion_doping_nfet07),
    "depletion-pfet05": (lf.depletion_pfet05_figure, check_depletion_pfet05),
    "depletion-doping-pfet05": (lf.depletion_doping_pfet05_figure, check_depletion_doping_pfet05),
    "depletion-reach-pfet05": (lf.depletion_reach_pfet05_figure, check_depletion_reach_pfet05),
    **_swept_draws(),
    "depletion-mesh-cgg": (lf.depletion_mesh_cgg_figure, check_depletion_mesh_cgg),
    "depletion-mesh-pfet": (lf.depletion_mesh_pfet_figure, check_depletion_mesh_pfet),
    "depletion-mesh-cgg-pfet": (lf.depletion_mesh_cgg_pfet_figure, check_depletion_mesh_cgg_pfet),
    "depletion-mesh-nfet07": (lf.depletion_mesh_nfet07_figure, check_depletion_mesh_nfet07),
    "depletion-mesh-cgg-nfet07": (
        lf.depletion_mesh_cgg_nfet07_figure,
        check_depletion_mesh_cgg_nfet07,
    ),
    "sd-profile": (lf.sd_profile_figure, check_sd_profile),
    "mesh-grading": (lf.mesh_grading_figure, check_mesh_grading),
    "meshconv-1d": (lf.meshconv_1d_figure, check_meshconv_1d),
    "meshconv-2d": (lf.meshconv_2d_figure, check_meshconv_2d),
    "meshconv-2d-fitted": (lf.meshconv_2d_fitted_figure, check_meshconv_2d_fitted),
    "pn-slab": (lf.pn_slab_figure, check_pn_slab),
    "pin-depletion": (lf.pin_depletion_figure, check_pin_depletion),
    "abrupt-junction": (lf.abrupt_junction_figure, check_abrupt_junction),
    "edge-sensitivity": (lf.edge_sensitivity_figure, check_edge_sensitivity),
    "edge-rerun": (lf.edge_rerun_figure, check_edge_rerun),
    "charon-strip": (lf.charon_strip_figure, check_charon_strip),
    "charon-cv": (lf.charon_cv_figure, check_charon_cv),
    "charon-hard-range": (lf.charon_hard_range_figure, check_charon_hard_range),
    "charon-structures": (lf.charon_structures_figure, check_charon_structures),
    "charon-tolerance": (lf.charon_tolerance_figure, check_charon_tolerance),
    "charon-doping": (lf.charon_doping_figure, check_charon_doping),
    "charon-checks": (lf.charon_checks_figure, check_charon_checks),
    "charon-newton": (lf.charon_newton_figure, check_charon_newton),
    "charon-traps": (lf.charon_traps_figure, check_charon_traps),
}


def test_every_figure_has_a_drawn_data_check():
    assert sorted(CHECKS) == sorted(lf.FIGURES)


@pytest.mark.parametrize("palette", ["light", "dark"])
@pytest.mark.parametrize("figure", FIGURES)
def test_drawn_data_are_the_committed_files(figure, palette):
    draw, check = CHECKS[figure]
    check(draw(palette))


def _is_vertical(line) -> bool:
    """An axvline: x in data, y spanning the axes."""
    return line.get_transform() == line.axes.get_xaxis_transform()


def mutate(artist):
    """Double what ``artist`` draws (its y, or x for a vertical line; add 1 where that is 0, so
    the change is never nothing). Returns the function that undoes it."""

    def changed(v):
        v = np.asarray(v, float)
        return np.where(v == 0, v + 1, v * 2)

    if isinstance(artist, Line2D):
        if _is_vertical(artist):
            old = artist.get_xdata()
            artist.set_xdata(changed(old))
            return lambda: artist.set_xdata(old)
        old = artist.get_ydata()
        artist.set_ydata(changed(old))
        return lambda: artist.set_ydata(old)
    if isinstance(artist, Rectangle):
        y, h = artist.get_y(), artist.get_height()
        artist.set_y(float(changed(y)))
        artist.set_height(float(changed(h)))
        return lambda: (artist.set_y(y), artist.set_height(h))
    if isinstance(artist, PathCollection):
        old = artist.get_offsets().copy()
        new = old.copy()
        new[:, 1] = changed(old[:, 1])
        artist.set_offsets(new)
        return lambda: artist.set_offsets(old)
    if isinstance(artist, PolyCollection):
        path = artist.get_paths()[0]
        old = path.vertices.copy()
        path.vertices[:, 1] = changed(old[:, 1])
        return lambda: path.vertices.__setitem__(slice(None), old)
    raise TypeError(f"no mutation for {type(artist).__name__} {artist.get_gid()}")


def mutation_results(figure: str) -> list[tuple[str, bool]]:
    """``(gid, caught)`` for each drawn artist of ``figure`` doubled in turn and checked."""
    draw, check = CHECKS[figure]
    fig = draw("light")
    check(fig)
    out = []
    for artist in _artists(fig):
        undo = mutate(artist)
        try:
            check(fig)
            caught = False
        except AssertionError:
            caught = True
        undo()
        out.append((str(artist.get_gid()), caught))
    check(fig)
    return out


@pytest.mark.parametrize("figure", FIGURES)
def test_every_drawn_artist_is_checked(figure):
    """Doubling any one line, scatter, fill or bar of the figure makes its check fail."""
    results = mutation_results(figure)
    assert results and all(caught for _gid, caught in results), [
        gid for gid, caught in results if not caught
    ]


def test_positive_control_mutate_changes_zero_lines():
    fig = Figure()
    ax = fig.subplots()
    line = ax.axhline(0, gid="zero")
    undo = mutate(line)
    assert list(line.get_ydata()) == [1, 1]
    undo()
    assert list(line.get_ydata()) == [0, 0]
    edge = ax.axvline(0, gid="edge")
    mutate(edge)
    assert list(edge.get_xdata()) == [1, 1]


# --- the numbers the pages print by substitution -------------------------------------------------


def test_page_numbers_are_the_committed_files():
    """The moscap2d page's round-off and C/Cox numbers (issue #159): substituted from the report
    and the start cell's cv.csv, read here directly, and no longer typed on the page."""
    subs = lf.substitutions()
    rep = _json("tcad", "meshconv", "moscap2d", "nfet_05v0", "report.json")
    (p,) = rep["levels"][lf.ROUNDOFF_LEVEL]["roundoff_accepted"]
    assert subs["lim_roundoff_min_psi"] == "2.1e-7" and float(
        subs["lim_roundoff_min_psi"]
    ) == float(f"{p['min_abs_psi']:.1e}")
    assert subs["lim_roundoff_region"] == p["region"] == "oxide"
    assert float(subs["lim_roundoff_update"]) == float(f"{p['abs_error']:.1e}")
    assert float(subs["lim_roundoff_bound"]) == float(f"{p['roundoff_bound']:.1e}")
    qs = _csv("tcad", "moscap2d", "nfet_05v0", "start", "w10p0_l0p60", "cv.csv")
    l_um = _json("tcad", "moscap2d", "nfet_05v0", "start", "w10p0_l0p60", "cv.meta.json")["l_um"]
    ratio = qs["cgg_per_um"] / l_um / _cox_ff_um2("nfet_05v0")
    assert subs["lim_ccox_acc"] == f"{ratio[np.argmin(qs['vg'])]:.3f}" == "1.068"
    assert subs["lim_ccox_inv"] == f"{ratio[np.argmax(qs['vg'])]:.3f}" == "1.087"
    page = (REPO_ROOT / "docs/limitations/moscap2d.md").read_text("utf-8")
    # the Charon page's numbers: tests/test_charon_experiments.py::test_page_numbers_are_the_records;
    # the plugin-history page's: test_abrupt_junction_numbers_are_the_record; the mesh-convergence
    # page's: tests/test_meshconv_fitted.py::test_page_prints_the_records
    # and the C-V page's: tests/test_two_d_validation_numbers.py and
    # tests/test_comparison_figures.py::test_cv_page_prints_the_edge_split
    skip = ("lim_charon_", "lim_abrupt_", "lim_mcfit_", "lim_v2d_", "lim_split_", "lim_cell_")
    # the process-data page's source/drain bounds: tests/test_sd_sensitivity.py
    # ::test_sd_numbers_are_the_records
    elsewhere = {"lim_sd_lmin_max_pct", "lim_sd_l2_max_pct"}
    for key in (k for k in subs if not k.startswith(skip) and k not in elsewhere):
        assert f"{{{{ {key} }}}}" in page, key
    for old in ("2.7e-8", "1.071", "1.090"):
        assert old not in page, old


def test_docs_conf_registers_the_substitutions():
    conf = (REPO_ROOT / "docs/conf.py").read_text("utf-8")
    assert "limitations_figures" in conf and ".substitutions()" in conf


def test_forced_record_stock_is_the_figures_filled_markers():
    """The record's stock values are the engine differences of the committed results, which the
    figure draws as the filled nfet markers (review of #179)."""
    record = json.loads(
        (REPO_ROOT / "data" / "spice" / "engine-forced-bsim46.json").read_text("utf-8")
    )
    d = lf.engine_diffs()
    for gid, sweeps in record["cases"].items():
        for sweep, v in sweeps.items():
            assert v["stock"] == pytest.approx(d[(record["device"], gid, sweep)], rel=1e-12), (
                gid,
                sweep,
            )


def _shown(text: str, value: float) -> bool:
    """Whether ``text`` (as the page writes a number, such as 5.62e-3 or 3.9e-5) is ``value``
    rounded to the significant digits the page shows."""
    mantissa = text.split("e")[0].replace(".", "").lstrip("0")
    return float(text) == float(f"{value:.{max(len(mantissa), 1) - 1}e}")


def test_engine_page_forced_values_are_the_record():
    """Issue #161: the engine-cross-check page's stock and forced-4.6 values are those of
    data/spice/engine-forced-bsim46.json, rounded as the page shows them."""
    record = json.loads(
        (REPO_ROOT / "data" / "spice" / "engine-forced-bsim46.json").read_text("utf-8")
    )
    cases = record["cases"]
    page = (REPO_ROOT / "docs" / "limitations" / "engine-cross-check.md").read_text("utf-8")
    nfet = DEVICES[record["device"]]
    by_wl = {(f"{g.w_um:g}", f"{g.l_um:g}"): geometry_id(g) for g in nfet.geometries}
    rows = 0
    for sweep in ("idvg_lin", "idvg_sat"):
        table = page.split(f":name: tab-engine-{sweep.replace('_', '-')}", 1)[1].split("~~~", 1)[0]
        for line in [ln for ln in table.splitlines() if ln.startswith("|")][2:]:
            w, l, stock, at46 = (c.strip() for c in line.strip("|").split("|"))
            got = cases[by_wl[(w, l)]][sweep]
            assert _shown(stock, got["stock"]), (sweep, w, l, stock, got)
            assert _shown(at46, got["forced_4p6"]), (sweep, w, l, at46, got)
            rows += 1
    assert rows == 2 * len(nfet.geometries)
    # the bisection table at W = 10 um, L = 0.6 um: the stock (4.5) and forced (4.6) values
    l06 = cases[geometry_id(nfet.geometries[0])]
    assert "At W = 10 µm, L = 0.6 µm the record" in page
    assert (nfet.geometries[0].w_um, nfet.geometries[0].l_um) == (10, 0.6)
    table = page.split("| Sweep | ngspice 4.5 (PDK as published) | ngspice 4.6 |", 1)[1]
    table = [ln for ln in table.split("~~~", 1)[0].strip().splitlines()[1:] if ln.strip()]
    assert len(table) == 3
    for line in table:
        sweep, stock, at46 = (c.strip().strip("`") for c in line.strip().strip("|").split("|"))
        assert _shown(stock, l06[sweep]["stock"]), (sweep, stock)
        assert _shown(at46, l06[sweep]["forced_4p6"]), (sweep, at46)
    remaining = re.search(r"At Vds = 5 V the remaining (\S+) is", page)
    assert remaining and _shown(remaining[1], l06["idvg_sat"]["forced_4p6"])
    # the summary: the forced values' range of each sweep
    m = re.search(r"every nfet geometry agrees:\n\n- `idvg_lin` (\S+) to (\S+);\n- `idvg_sat` (\S+) to "
                  r"(\S+);\n- `idvd` (\S+) to (\S+)\.", page)  # fmt: skip
    assert m, "summary sentence"
    for k, sweep in enumerate(("idvg_lin", "idvg_sat", "idvd")):
        vals = [cases[gid][sweep]["forced_4p6"] for gid in cases]
        assert _shown(m[2 * k + 1].rstrip(","), min(vals)), (sweep, m[2 * k + 1])
        assert _shown(m[2 * k + 2].rstrip(","), max(vals)), (sweep, m[2 * k + 2])


def test_abrupt_junction_numbers_are_the_record():
    """The plugin-history page's ideal abrupt-junction numbers (issue #80): substituted from the
    record and the v0.8.0 records, read here directly, and used on the page."""
    subs = lf.substitutions()
    rec = _json("plugin-history", "abrupt-junction.json")
    full, half = _plugin().values()
    assert float(subs["lim_abrupt_inner"]) == float(f"{rec['inner_width_um']:.4g}")
    assert float(subs["lim_abrupt_w"]) == float(f"{rec['width_um']:.4g}")
    assert float(subs["lim_abrupt_xn"]) == float(f"{rec['x_n_um']:.4g}")
    assert float(subs["lim_abrupt_vbi"]) == float(f"{rec['v_bi_v']:.6g}")
    assert float(subs["lim_abrupt_na"]) == rec["doping"]["n_a_cm3"]
    assert float(subs["lim_abrupt_k"]) == rec["constants"]["k_j_per_k"]
    w = half["ddcomponent"]["equilibrium"]["depletion_width_um"]
    assert float(subs["lim_abrupt_measured"]) == float(f"{w:.4g}")
    assert float(subs["lim_abrupt_delta"]) == float(f"{w - rec['inner_width_um']:.2g}")
    assert subs["lim_abrupt_full_nodes"] == str(
        full["ddcomponent"]["equilibrium"]["depleted_nodes"]
    )
    eq = half["ddcomponent"]["equilibrium"]
    assert subs["lim_abrupt_half_nodes"] == str(eq["depleted_nodes"])
    spacing = eq["depletion_width_um"] / (eq["depleted_nodes"] - 1)
    assert float(subs["lim_abrupt_spacing"]) == float(f"{spacing:.2g}")
    drop = full["ddcomponent"]["equilibrium"]["junction"]["drop_v"]
    assert subs["lim_abrupt_drop"] == f"{drop:.5f}"
    page = (lf.REPO_ROOT / "docs" / "limitations" / "plugin-history.md").read_text(encoding="utf-8")
    used = set(re.findall(r"\{\{ (lim_abrupt_\w+) \}\}", page))
    assert used == {k for k in subs if k.startswith("lim_abrupt_")}
    # the drop is substituted, never typed (review of #227)
    assert "stays at {{ lim_abrupt_drop }} V" in page
    assert not re.search(r"stays at \d", page)


def test_the_long_cell_counts_follow_from_their_regions():
    """The L = 10 um cell's committed counts (experiments/long-cell-unknowns, #78): Poisson has
    one unknown per node of every silicon and oxide region, drift-diffusion two more per silicon
    node; each record is of the committed calibration; the page's substitutions are its numbers."""
    from gf180tcad.tcad.__main__ import load_params

    subs = lf.substitutions()
    recs = lf.long_cell_unknowns()
    assert {m for _, m in recs} == {"default", "selected"}
    for (device, mesh), rec in recs.items():
        regions = rec["regions"].values()
        silicon = sum(r["nodes"] for r in regions if r["class"] == "silicon")
        poisson = sum(r["nodes"] for r in regions if r["class"] in ("silicon", "oxide"))
        assert rec["poisson_unknowns"] == poisson
        assert rec["drift_diffusion_unknowns"] == poisson + 2 * silicon
        assert rec["geometry"] == {"w_um": 10.0, "l_um": 10.0} and rec["with_sd"] is True
        assert rec["device"] == device and len(rec["commit"]) == 40
        assert rec["calibration_sha256"] == load_params(device, "calibrated")[1]
        short = {"nfet_05v0": "nfet", "pfet_05v0": "pfet"}[device]
        key = f"lim_long_{short}_{mesh}"
        assert subs[f"{key}_dd"] == f"{rec['drift_diffusion_unknowns']:,}"
        assert subs[f"{key}_poisson"] == f"{rec['poisson_unknowns']:,}"
        assert subs[f"{key}_nodes"] == f"{rec['node_count']:,}"
    for device in ("nfet_05v0", "pfet_05v0"):
        assert recs[device, "selected"]["node_count"] > recs[device, "default"]["node_count"]


def test_each_long_cell_record_is_at_the_mesh_its_name_says():
    """Review of #293: a record's mesh name and spec are its file's, and the selected records
    are at the mesh the 2D jobs use now (a new mesh-convergence selection makes them stale)."""
    import dataclasses

    from gf180tcad.tcad import meshconv
    from gf180tcad.tcad.mesh import MeshSpec

    for (device, mesh), rec in lf.long_cell_unknowns().items():
        if mesh == "selected":
            assert rec["mesh"] == "meshconv.selected_spec(device, 2)"
            assert rec["mesh_spec"] == dataclasses.asdict(meshconv.selected_spec(device, 2))
        else:
            assert rec["mesh"] == "MeshSpec.DEFAULT_2D"
            assert rec.get("mesh_spec", dataclasses.asdict(MeshSpec.DEFAULT_2D)) == (
                dataclasses.asdict(MeshSpec.DEFAULT_2D)
            )


def test_the_precision_timing_compares_the_same_points():
    """#78 item 1: every run timed the same cell's same QS points through the job path at one
    commit, an ancestor whose experiment code is unchanged now; each precision ran as often;
    the page's substitutions are the pooled medians and the largest Cgg difference."""
    import statistics
    import subprocess

    recs = lf.precision_timing()
    commit = {r["commit"] for r in recs}
    assert len(commit) == 1
    (commit,) = commit
    git = ["git", "-C", str(REPO_ROOT)]
    ancestor = subprocess.run([*git, "merge-base", "--is-ancestor", commit, "HEAD"], check=False)
    assert ancestor.returncode == 0
    # what the measurement depends on is unchanged since the records' commit
    changed = subprocess.run([*git, "diff", "--name-only", commit, "HEAD", "--",
                              "src/gf180tcad/tcad", "src/gf180tcad/devices.py",
                              "third_party/gplugins"],
                             capture_output=True, text=True, check=True).stdout  # fmt: skip
    assert changed == "", changed
    # job.py's code (its docstrings aside) is the code that ran
    job = "experiments/precision-timing/job.py"
    then = subprocess.run([*git, "show", f"{commit}:{job}"], capture_output=True, text=True,
                          check=True).stdout  # fmt: skip
    assert _code_without_docstrings(then) == _code_without_docstrings(
        (REPO_ROOT / job).read_text("utf-8")
    )
    # run.py's cell, points and runs are the records'
    consts = _module_constants(
        (REPO_ROOT / "experiments/precision-timing/run.py").read_text("utf-8")
    )
    modes = sorted({r["mode"] for r in recs})
    assert modes == ["double", "extended"]
    assert sorted((r["mode"], r["run"]) for r in recs) == [
        (m, n) for m in modes for n in range(1, len(recs) // len(modes) + 1)
    ]
    assert {(r["device"], r["geometry"], r["points"]) for r in recs} == {
        (consts["DEVICE"], consts["GID"], consts["POINTS"])
    }
    assert sorted((r["mode"], r["run"]) for r in recs) == sorted(consts["RUNS"])
    for key in ("device", "geometry", "params", "calibration_sha256", "points", "vg", "path",
                "image", "cpu_model"):  # fmt: skip
        assert len({json.dumps(r[key]) for r in recs}) == 1, key
    # the image the 2D results run in, at the records' commit and now
    image_now = (REPO_ROOT / "docker" / "TCAD_IMAGE").read_text("utf-8").split()[0]
    image_then = subprocess.run([*git, "show", f"{commit}:docker/TCAD_IMAGE"], capture_output=True,
                                text=True, check=True).stdout.split()[0]  # fmt: skip
    assert recs[0]["image"] == image_then == image_now
    # the runs of one precision agree with each other, and extended is the slower: a relabelled
    # record fails here, not only on the manifest
    medians = {(r["mode"], r["run"]): statistics.median(r["point_seconds"]) for r in recs}
    for mode in modes:
        runs = [v for (m, _), v in medians.items() if m == mode]
        assert max(runs) / min(runs) < 1 + lf.STYLE["timing_run_spread"], (mode, runs)
    assert min(v for (m, _), v in medians.items() if m == "extended") > max(
        v for (m, _), v in medians.items() if m == "double"
    )
    assert all(r["points"] == len(r["vg"]) for r in recs) and recs[0]["points"] > 2
    for rec in recs:
        assert rec["path"] == "simulate with state_dir (as a 2D job)"
        assert len(rec["vg"]) == rec["points"] == len(rec["elapsed_seconds"])
        assert rec["point_seconds"] == [b - a for a, b in zip(rec["elapsed_seconds"],
                                                              rec["elapsed_seconds"][1:])]  # fmt: skip
    subs = lf.substitutions()
    digits = lf.STYLE["timing_digits"]
    for mode in modes:
        pooled = [s for r in recs if r["mode"] == mode for s in r["point_seconds"]]
        assert subs[f"lim_prec_{mode}_s"] == f"{statistics.median(pooled):.{digits}f}"
    base = recs[0]["c_per_area_ff_um2"]
    diff = max(abs(a - b) / abs(b) for r in recs for a, b in zip(r["c_per_area_ff_um2"], base))
    assert subs["lim_prec_diff"] == lf._sci(diff)


def test_swept_figures_draw_their_cell():
    """The docs build draws each swept cell's figures from lf.FIGURES: each registered variants,
    doping and reach figure of a cell of lf.DSHIFT_SWEPT is bound to that cell (and the reach
    figure to its window), so no figure falls back to the default cell."""
    figures = lf._swept_figures()
    for tag, cell in lf.DSHIFT_SWEPT.items():
        if tag == "pfet05":
            continue
        for kind in ("", "-doping", "-reach"):
            assert figures[f"depletion{kind}-{tag}"].keywords["cell"] == cell, (tag, kind)
            # what the docs build draws: the registered SVG names the function and the cell
            doc = lf.FIGURES[f"depletion{kind}-{tag}"].__doc__
            want = {"": "depletion_cell_figure", "-doping": "depletion_doping_figure",
                    "-reach": "depletion_reach_figure"}[kind]  # fmt: skip
            assert f":func:`{want}` with ``cell={cell!r}" in doc, doc
        reach = figures[f"depletion-reach-{tag}"]
        assert reach.keywords["window"] == lf.DSHIFT_REACH_WINDOW.get(tag)
    for tag in lf.DSHIFT_FINER_CHECKED:
        cell = lf.DSHIFT_SWEPT[tag]
        for kind, want in (("", "depletion_mesh_figure"), ("-cgg", "depletion_mesh_cgg_figure")):
            doc = lf.FIGURES[f"depletion-mesh{kind}-{tag}"].__doc__
            assert f":func:`{want}` with ``cell={cell!r}" in doc, doc
