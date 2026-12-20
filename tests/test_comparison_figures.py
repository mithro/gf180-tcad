# SPDX-License-Identifier: Apache-2.0
"""The figures of the comparison pages (gf180tcad.comparison_figures): deterministic light and
dark twins, drawn from the committed files, each embedded as a pair and cited on its page."""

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

import figure_looks as fl
import matplotlib.colors
from test_explained import numeric_literals

from gf180tcad import comparison_figures as cf
from gf180tcad.devices import DEVICES, geometry_id
from gf180tcad.sandbox import REPO_ROOT

PAGES = sorted((REPO_ROOT / "docs" / "comparison").glob("*.md"))
SRC = REPO_ROOT / "src" / "gf180tcad" / "comparison_figures.py"

# Every figure (test_figures_listed_here_are_all_the_figures holds the list complete).
FIGURES = [
    "process-cell",
    "poly-bias",
    "instance-plan",
    "geometries",
    "meshconv",
    "cv-fit",
    "cv-validation",
    "cv-metric",
    "pfet-edge",
    "edge-capacitance",
    "start-stack",
    "cgg-split",
    "centroid",
    "pdk-sweeps",
]

_RENDER = textwrap.dedent(
    """
    import sys
    from gf180tcad import comparison_figures
    sys.stdout.buffer.write(comparison_figures.FIGURES[sys.argv[1]](sys.argv[2]))
    """
)


def test_figures_listed_here_are_all_the_figures():
    assert sorted(FIGURES) == sorted(cf.FIGURES)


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


def test_figure_code_has_no_numeric_literals():
    found = numeric_literals(SRC.read_text(encoding="utf-8"))
    assert not found, f"number literals outside STYLE and UNITS: {found}"


def test_figures_have_dark_twins_and_every_page_embeds_pairs(tmp_path):
    cf.write_all(tmp_path)
    light = sorted(p.name.removesuffix("-light.svg") for p in tmp_path.glob("*-light.svg"))
    dark = sorted(p.name.removesuffix("-dark.svg") for p in tmp_path.glob("*-dark.svg"))
    assert light == dark == sorted(cf.FIGURES)
    for name in light:
        assert (tmp_path / f"{name}-light.svg").read_bytes() != (
            tmp_path / f"{name}-dark.svg"
        ).read_bytes()
    used = set()
    for page in PAGES:
        text = page.read_text(encoding="utf-8")
        for name in re.findall(r"/_generated/comparison/([\w-]+)-light\.svg", text):
            assert f"/_generated/comparison/{name}-dark.svg" in text, (page.name, name)
            assert name in cf.FIGURES, (page.name, name)
            used.add(name)
        assert text.count(":figclass: only-light") == text.count(":figclass: only-dark"), page
    assert used == set(cf.FIGURES), f"drawn but on no page: {sorted(set(cf.FIGURES) - used)}"


def test_instance_plan_reads_the_netlist_template():
    """The source/drain length is the template's AS / W: the xschem symbol's diffusion length,
    _DIFF of the netlist module; W and L are the plan geometry's."""
    from gf180tcad.spice.netlist import _DIFF

    e = cf.instance_extents()
    g = _plan_geometry()
    assert (e["w_um"], e["l_um"]) == (g.w_um, g.l_um)
    assert math.isclose(e["sd_um"], float(_DIFF), rel_tol=1e-12)


def _result(device: str) -> dict:
    path = REPO_ROOT / "results" / "tcad" / "calibration" / f"{device}.result.json"
    return json.loads(path.read_text("utf-8"))


def test_metric_figure_marks_the_calibration_regions():
    """The u_fb, u_t, C_mid and crossings drawn are the ones the calibration recorded."""
    _u, _c, r = cf.metric_regions()
    rec = _result(cf.METRIC_DEVICE)["per_geometry"][cf.METRIC_GEOMETRY]["spice_regions"]
    for key in ("u_fb", "u_t", "c_mid", "u_dep", "u_inv", "c_acc", "c_inv"):
        assert math.isclose(getattr(r, key), rec[key], rel_tol=1e-12), key


def test_pfet_edge_marks_the_recorded_crossings():
    """Each SPICE u_dep is the one its committed record holds: the calibration result file for a
    calibration geometry, the validation file for a held-out one."""
    curves = cf.edge_curves()
    printed = _page_u_dep()
    assert [c["geometry"].l_um for c in curves] == list(printed)
    for c in curves:
        rec = _record("pfet_05v0", geometry_id(c["geometry"]))
        assert math.isclose(c["u_dep"], rec["spice_regions"]["u_dep"], rel_tol=1e-12)
    # Page consistency: the cv-agreement page prints these five values (mismatch analysis).
    assert [round(c["u_dep"], 3) for c in curves] == list(printed.values())


def _page_u_dep() -> dict[float, float]:
    """L (µm) -> the SPICE u_dep (V) that the committed C-V page prints for the pfet, in the
    page's order (mismatch analysis)."""
    page = (REPO_ROOT / "docs/comparison/cv-agreement.md").read_text("utf-8")
    segment = " ".join(page[page.index("it is at u_dep = ") : page.index(", a spread")].split())
    pairs = re.findall(r"−([\d.]+) V for (?:L = |Lmin \()?([\d.]+) µm", segment)
    assert len(pairs) == 5, segment
    return {float(l_um): -float(u) for u, l_um in pairs}


def _plan_geometry():
    (g,) = [g for g in DEVICES[cf.PLAN_DEVICE].geometries if geometry_id(g) == cf.PLAN_GEOMETRY]
    return g


def test_centroid_figure_marks_the_allowance_maximum():
    """The marked point is the largest accumulation X_DC in the window, as the process file's
    allowance computes it, and lies on the drawn curve."""
    for device in DEVICES:
        k = cf.centroid_curves(device)
        cen = k["centroid"]
        u_max = cen.vg_at_max_v * k["polarity"]
        drawn = dict(zip(k["u"].tolist(), k["x_acc_nm"].tolist(), strict=True))
        assert math.isclose(drawn[u_max], cen.x_dc_acc_max_m * 1e9, rel_tol=1e-12)
        window = [x for u, x in drawn.items() if u <= -cen.plateau_v]
        assert math.isclose(max(window), cen.x_dc_acc_max_m * 1e9, rel_tol=1e-12)


def test_meshconv_points_skip_the_finest_level():
    for dim in (1, 2):
        for device in DEVICES:
            report = cf.meshconv_report(dim, device)
            nodes, change = cf.meshconv_points(report)
            assert len(nodes) == len(report["levels"]) - 1 == len(change)
            assert all(c < report["criterion"] for c in change)


def test_pdk_sweeps_are_one_curve_per_body_bias():
    for device in DEVICES:
        new = cf.pdk_sweep_curves(device, cf.SPICE_ROOT)
        old = cf.pdk_sweep_curves(device, cf.OLDER_PDK_ROOT)
        assert len(new) == len(old) == 3
        for (a, b), (c, d) in zip(new, old, strict=True):
            assert a.tolist() == c.tolist() and b.tolist() == d.tolist()


_DOCS_GROUP_ONLY = textwrap.dedent(
    """
    import sys
    for name in ("gdsfactory", "gplugins", "shapely", "gf180mcu", "devsim"):
        sys.modules[name] = None
    from pathlib import Path
    from gf180tcad import comparison_figures
    comparison_figures.write_all(Path(sys.argv[1]))
    print(sorted(p.name for p in Path(sys.argv[1]).iterdir()))
    """
)


def test_figures_draw_without_the_simulators(tmp_path):
    """docgen draws them in the docs build, which has no simulator installed."""
    r = subprocess.run(
        [sys.executable, "-c", _DOCS_GROUP_ONLY, str(tmp_path)],
        capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr[-3000:]
    assert "-dark.svg" in r.stdout and "-light.svg" in r.stdout


# --- the drawn data: each figure's artists (found by their gid) against the committed files ---


def _artist(fig, gid: str, ax=None):
    axes = [ax] if ax is not None else fig.axes
    found = [a for x in axes for a in (*x.get_lines(), *x.patches, *x.collections)
             if a.get_gid() == gid]  # fmt: skip
    assert len(found) == 1, (gid, len(found))
    return found[0]


def _axis(fig, gid: str):
    (ax,) = [a for a in fig.axes if a.get_gid() == gid]
    return ax


def _span(patch) -> tuple[float, float]:
    """The x extent of an axvspan (a Rectangle in data x, axes y)."""
    x0 = float(patch.get_x())
    return min(x0, x0 + patch.get_width()), max(x0, x0 + patch.get_width())


def _csv(*parts) -> dict:
    from gf180tcad import io

    return io.read_csv(REPO_ROOT.joinpath("results", *parts))[0]


def _close(a, b, rel=1e-12):
    import numpy as np

    return np.allclose(np.asarray(a, float), np.asarray(b, float), rtol=rel, atol=0)


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_metric_figure_draws_the_recorded_regions(palette):
    """Every line, marker and span of the metric figure is where the calibration result file
    puts it, and the curve is the committed typical cv.csv."""
    from gf180tcad.calibrate.cv import PLATEAU_OFFSET_V

    fig = cf.cv_metric_figure(palette)
    rec = _result(cf.METRIC_DEVICE)["per_geometry"][cf.METRIC_GEOMETRY]["spice_regions"]
    for name in ("u_fb", "u_t"):
        x = _artist(fig, name).get_xdata()
        assert _close([x[0], x[1]], [rec[name]] * 2), name
    assert _close(_artist(fig, "c_mid").get_ydata(), [rec["c_mid"]] * 2)
    dots = _artist(fig, "crossings")
    assert _close(dots.get_xdata(), [rec["u_dep"], rec["u_inv"]])
    assert _close(dots.get_ydata(), [rec["c_mid"]] * 2)
    cols = _csv("spice", "ngspice", "typical", cf.METRIC_DEVICE, cf.METRIC_GEOMETRY, "cv.csv")
    line = _artist(fig, "typical")
    assert _close(line.get_xdata(), sorted(cols["vg"])) and _close(
        line.get_ydata(), cols["cgg"][cols["vg"].argsort()] * 1e15
    )
    u0, u1 = min(cols["vg"]), max(cols["vg"])
    acc = _span(_artist(fig, "accumulation plateau"))
    inv = _span(_artist(fig, "inversion plateau"))
    assert _close(acc, (u0, rec["u_fb"] - PLATEAU_OFFSET_V))
    assert _close(inv, (rec["u_t"] + PLATEAU_OFFSET_V, u1))
    # the alt text and caption: shaded plateaus, dotted u_fb and u_t, a dashed C_mid crossed at
    # two marked points, the curve solid
    pal = fl.palette(line, "text")
    fl.look(line, "typical", color=pal["text"], ls="-")
    for name in ("u_fb", "u_t"):
        fl.look(_artist(fig, name), name, color=pal["intrinsic"], ls=":")
    fl.look(_artist(fig, "c_mid"), "c_mid", color=pal["highlight"], ls="--")
    fl.look(dots, "crossings", color=pal["highlight"], marker="o", ls="None", filled=True)
    for gid, colour in (("accumulation plateau", "hole"), ("inversion plateau", "electron")):
        got = matplotlib.colors.to_hex(_artist(fig, gid).get_facecolor())
        assert got == matplotlib.colors.to_hex(pal[colour]), (gid, got)
    # the words on the figure: each marker named where it is drawn, in its colour; the caption
    # names the crossings u_dep and u_inv
    (ax,) = fig.axes
    texts = {t.get_text().strip(): t for t in ax.texts}
    want = {"u_fb": (rec["u_fb"], "intrinsic"), "u_t": (rec["u_t"], "intrinsic"),
            "u_dep": (rec["u_dep"], "highlight"), "u_inv": (rec["u_inv"], "highlight"),
            "C_mid": (max(cols["vg"]), "highlight")}  # fmt: skip
    assert sorted(texts) == sorted([*want, "accumulation\nplateau", "inversion\nplateau"])
    for name, (x, colour) in want.items():
        assert _close([texts[name].get_position()[0]], [x]), name
        got = matplotlib.colors.to_hex(texts[name].get_color())
        assert got == matplotlib.colors.to_hex(pal[colour]), (name, got)


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_meshconv_figure_draws_the_reports(palette):
    """Each line is the report's node counts and largest |change| per level, read here
    directly from report.json; the dotted line is the reports' criterion."""
    fig = cf.meshconv_figure(palette)
    for dim in (1, 2):
        for device in DEVICES:
            path = REPO_ROOT / "results/tcad/meshconv" / f"moscap{dim}d" / device / "report.json"
            report = json.loads(path.read_text("utf-8"))
            levels = [lv for lv in report["levels"] if lv["rel_change"] is not None]
            line = _artist(fig, f"{dim}D {device}")
            assert list(line.get_xdata()) == [lv["node_count"] for lv in levels]
            # each device in its carrier colour, 1D solid and 2D dashed, every point marked
            pal = fl.palette(_artist(fig, "criterion"), "text")
            carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
            short = {"nfet_05v0": "nfet", "pfet_05v0": "pfet"}
            fl.look(line, f"{dim}D {device}", label=f"{dim}D {short[device]}",
                    color=pal[carrier[device]], ls="-" if dim == 1 else "--", marker="o")  # fmt: skip
            want = [max(abs(x) for x in lv["rel_change"]) for lv in levels]
            assert _close(line.get_ydata(), want)
            assert _close(_artist(fig, "criterion").get_ydata(), [report["criterion"]] * 2)
            # the caption: the dotted line is the 1 % criterion, labelled with its value
            fl.look(_artist(fig, "criterion"), "criterion", color=pal["text"], ls=":")
            (ax,) = fig.axes
            (text,) = ax.texts
            assert text.get_text() == f"criterion {report['criterion']:.0%}", text.get_text()
    # Every point lies above a labelled decade tick: the axis starts at the decade below the
    # smallest point.
    (ax,) = fig.axes
    lowest = min(y for line in ax.get_lines() for y in line.get_ydata())
    bottom = ax.get_ylim()[0]
    assert bottom <= lowest < bottom * 10
    assert any(math.isclose(t, bottom) for t in ax.get_yticks())


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_centroid_figure_draws_the_allowance(palette):
    """The dots are the largest X_DC of the committed process-data table at the files'
    plateau_v, and each times EPSROX/eps_si, rounded up, is the delta_nm the process file records;
    the windows start at plateau_v and the inversion lines are the table's suprema."""
    import tomllib

    from gf180tcad.tcad import process

    fig = cf.centroid_figure(palette)
    largest = _process_table("X_DC, accumulation plateau edge (polarity·Vg = −2 V) (nm)")
    inv = _process_table("X_DC, inversion supremum (nm)")
    for k, device in enumerate(("nfet_05v0", "pfet_05v0")):
        toml = tomllib.loads((REPO_ROOT / "data/process" / f"{device}.toml").read_text("utf-8"))
        table = toml["centroid_allowance"]
        edge = table["plateau_v"]
        dot = _artist(fig, f"largest {device}")
        y = float(dot.get_ydata()[0])
        assert list(dot.get_xdata()) == [-edge]
        assert round(y, 3) == largest[k]
        epsrox = process.load(device).card_values()["epsrox"]
        assert process.round_up_nm(y * epsrox / process.CONSTANTS.eps_si) == table["delta_nm"]
        assert round(_artist(fig, f"inversion {device}").get_ydata()[0], 3) == inv[k]
        assert _span(_artist(fig, "accumulation window"))[1] == -edge
        assert _span(_artist(fig, "inversion window"))[0] == edge
        # the alt text and caption: each device's rising line with its dot, its inversion
        # supremum dotted, in its carrier colour; the windows shaded
        line = _artist(fig, f"accumulation {device}")
        pal = fl.palette(line, {"nfet_05v0": "electron", "pfet_05v0": "hole"}[device])
        colour = pal[{"nfet_05v0": "electron", "pfet_05v0": "hole"}[device]]
        fl.look(line, device, label={"nfet_05v0": "nfet", "pfet_05v0": "pfet"}[device],
                color=colour, ls="-")  # fmt: skip
        fl.look(dot, device, color=colour, marker="o", ls="None", filled=True)
        fl.look(_artist(fig, f"inversion {device}"), device, color=colour, ls=":")
        for gid in ("accumulation window", "inversion window"):
            got = matplotlib.colors.to_hex(_artist(fig, gid).get_facecolor())
            assert got == matplotlib.colors.to_hex(pal["muted"]), (gid, got)


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_pfet_edge_figure_draws_the_recorded_crossings(palette):
    """Each marker sits at the u_dep of its geometry's committed record (calibration result file
    or validation file), which the page also prints; each solid line is the committed typical
    cv.csv over its value at the grid's first point."""
    fig = cf.pfet_edge_figure(palette)
    wide = [g for g in DEVICES["pfet_05v0"].geometries if g.w_um == 10]
    by_l = {g.l_um: geometry_id(g) for g in wide}
    printed = {by_l[l_um]: u for l_um, u in _page_u_dep().items()}
    for gid, u_dep in printed.items():
        x = _artist(fig, f"u_dep {gid}").get_xdata()[0]
        assert _close([x], [_record("pfet_05v0", gid)["spice_regions"]["u_dep"]])
        assert round(x, 3) == u_dep  # page consistency
        cols = _csv("spice", "ngspice", "typical", "pfet_05v0", gid, "cv.csv")
        order = (-cols["vg"]).argsort()
        c = cols["cgg"][order]
        line = _artist(fig, f"typical {gid}")
        assert _close(line.get_xdata(), -cols["vg"][order]) and _close(line.get_ydata(), c / c[0])
        # the caption: SPICE solid with u_dep marked, the simulated cell dashed, each length in
        # one colour of its own
        colour = line.get_color()
        l_um = next(g.l_um for g in wide if geometry_id(g) == gid)
        fl.look(line, gid, label=f"L = {l_um:g} µm", ls="-")
        fl.look(_artist(fig, f"simulated {gid}"), gid, color=colour, ls="--")
        fl.look(_artist(fig, f"u_dep {gid}"), gid, color=colour, marker="o", ls="None")
    colours = [matplotlib.colors.to_hex(_artist(fig, f"typical {g}").get_color()) for g in printed]
    assert len(set(colours)) == len(colours)
    # each length in the next colour of the series (electron, hole, highlight, highlight_oxide,
    # intrinsic), in the figure's order; every u_dep marker filled
    series = ("electron", "hole", "highlight", "highlight_oxide", "intrinsic")
    pal = fl.palette(_artist(fig, f"typical {next(iter(printed))}"), "electron")
    drawn = [a.get_gid()[len("typical "):] for a in fig.axes[0].get_lines()
             if (a.get_gid() or "").startswith("typical ")]  # fmt: skip
    for gid, key in zip(drawn, series, strict=False):
        got = matplotlib.colors.to_hex(_artist(fig, f"typical {gid}").get_color())
        assert got == matplotlib.colors.to_hex(pal[key]), (gid, got, key)
        fl.look(_artist(fig, f"u_dep {gid}"), gid, filled=True)


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_instance_plan_draws_the_template_extents(palette):
    """Source and drain are W tall and AS / W long (the template's diffusion length), either
    side of a gate L long."""
    from gf180tcad.spice.netlist import _DIFF

    g = _plan_geometry()
    fig = cf.instance_plan_figure(palette)
    for name in ("source", "drain"):
        line = _artist(fig, name)
        xs, ys = line.get_xdata(), line.get_ydata()
        assert math.isclose(max(xs) - min(xs), float(_DIFF), rel_tol=1e-12)
        assert math.isclose(max(ys) - min(ys), g.w_um, rel_tol=1e-12)
    gate = _artist(fig, "gate").get_xdata()
    assert math.isclose(max(gate) - min(gate), g.l_um, rel_tol=1e-12)
    src, drn = _artist(fig, "source").get_xdata(), _artist(fig, "drain").get_xdata()
    assert math.isclose(max(src), min(gate)) and math.isclose(min(drn), max(gate))
    # the caption and alt text: the nfet at W = 1.6 µm, L = 0.7 µm seen from above to scale, a
    # grey gate strip with a dashed source on its left and a dashed drain on its right, the
    # source and drain AS / W = 0.18 µm long, and W, L and the source length marked
    pal = cf.ef.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    assert (g.w_um, g.l_um, float(_DIFF)) == (1.6, 0.7, 0.18)
    (ax,) = fig.axes
    assert ax.get_aspect() == 1.0  # to scale
    assert max(src) <= min(gate) < max(gate) <= min(drn)  # source left, drain right
    for name in ("source", "drain"):
        fl.look(_artist(fig, name), name, color=pal["text"], ls="--")
    fl.look(_artist(fig, "gate"), "gate", color=pal["text"], ls="-")
    # the gate strip filled grey, the source and drain in the nfet's carrier colour
    fills = {}
    for coll in ax.collections:
        (path,) = coll.get_paths()
        xs = path.vertices[:, 0]
        fills[(round(min(xs), 9), round(max(xs), 9))] = hexed(coll.get_facecolor()[0][:3])
    assert fills[(round(min(gate), 9), round(max(gate), 9))] == hexed(pal["muted"])
    for name in ("source", "drain"):
        xs = _artist(fig, name).get_xdata()
        assert fills[(round(min(xs), 9), round(max(xs), 9))] == hexed(pal["electron"]), name
    assert len(fills) == 3
    for coll in ax.collections:  # every fill visible
        assert coll.get_alpha() == cf.ef.STYLE["cell_alpha"] > 0
    # each label beside the part it names
    text = {t.get_text(): t.get_position() for t in ax.texts if t.get_text()}
    s_lo, s_hi, d_hi = min(src), max(src), max(drn)
    g_lo, g_hi = min(gate), max(gate)
    w = g.w_um
    assert text["source\n(AS, PS)"][0] < s_lo and 0 < text["source\n(AS, PS)"][1] < w
    assert text["drain\n(AD, PD)"][0] > d_hi and 0 < text["drain\n(AD, PD)"][1] < w
    assert g_lo <= text["gate"][0] <= g_hi and text["gate"][1] < 0
    assert g_lo <= text["L = 0.7 µm"][0] <= g_hi and text["L = 0.7 µm"][1] > w
    assert text["W = 1.6 µm"][1] == pytest.approx(w / 2)
    assert s_lo < text["0.18 µm"][0] < s_hi and text["0.18 µm"][1] < 0  # under the source
    # the three dimension arrows: two heads, the text colour, spanning W, L and the source
    arrows = [t for t in ax.texts if getattr(t, "arrow_patch", None) is not None]
    spans = set()
    for t in arrows:
        assert hexed(t.arrow_patch.get_edgecolor()[:3]) == hexed(pal["text"])
        assert type(t.arrow_patch.get_arrowstyle()).__name__ == "CurveAB"  # "<->"
        (x0, y0), (x1, y1) = t.xy, t.xyann
        spans.add((round(min(x0, x1), 9), round(max(x0, x1), 9), round(min(y0, y1), 9),
                   round(max(y0, y1), 9)))  # fmt: skip
    assert len(arrows) == 3
    xs_w = [sp for sp in spans if sp[0] == sp[1]]  # the vertical one: W
    (w_span,) = xs_w
    # W runs from 0 to W on the transistor, inside the gate strip, its label just right of it
    assert (w_span[2], w_span[3]) == (0, round(w, 9)) and g_lo < w_span[0] < g_hi
    assert w_span[0] < text["W = 1.6 µm"][0] < g_hi
    horiz = sorted(sp for sp in spans if sp[2] == sp[3])
    assert len(horiz) == 2
    l_span = [sp for sp in horiz if sp[0] == round(g_lo, 9) and sp[1] == round(g_hi, 9)]
    sd_span = [sp for sp in horiz if sp[0] == round(s_lo, 9) and sp[1] == round(s_hi, 9)]
    assert len(l_span) == 1 and len(sd_span) == 1, horiz
    assert l_span[0][1] - l_span[0][0] == pytest.approx(0.7)
    assert sd_span[0][1] - sd_span[0][0] == pytest.approx(0.18)
    assert l_span[0][2] > w and sd_span[0][2] < 0  # L above the transistor, the length below


@pytest.mark.parametrize("figure", ["cv_fit_figure", "cv_validation_figure"])
def test_cv_grid_draws_the_committed_curves(figure):
    """Each panel is one geometry of its role: the typical line and the corner band are the
    committed cv.csv files, read here directly; the dashed line is the fitted 1D curve."""
    from gf180tcad.devices import CORNERS

    role = "calibration" if figure == "cv_fit_figure" else "validation"
    fig = getattr(cf, figure)("light")
    for device, dev in DEVICES.items():
        pol = dev.polarity
        for g in (g for g in dev.geometries if g.role == role):
            gid = geometry_id(g)
            ax = _axis(fig, f"{device} {gid}")
            assert ax.get_title() == f"{device.split('_')[0]} W{g.w_um:g}/L{g.l_um:g}"
            curves = {}
            for corner in CORNERS:
                cols = _csv("spice", "ngspice", corner, device, gid, "cv.csv")
                order = (pol * cols["vg"]).argsort()
                curves[corner] = (pol * cols["vg"][order], cols["cgg"][order] * 1e15)
            u, tt = curves["typical"]
            line = _artist(fig, "typical", ax)
            assert _close(line.get_xdata(), u) and _close(line.get_ydata(), tt)
            band = _artist(fig, "corners", ax).get_paths()[0].vertices
            lo = min(c[1].min() for c in curves.values())
            hi = max(c[1].max() for c in curves.values())
            assert math.isclose(band[:, 1].min(), lo) and math.isclose(band[:, 1].max(), hi)
            sim = _artist(fig, "simulated", ax)
            assert len(sim.get_xdata()) == len(u)
            # the caption: the solid line SPICE typical inside the grey band of its corners,
            # the dashed line the fitted 1D curve
            pal = fl.palette(line, "text")
            fl.look(line, "typical", label="SPICE, typical", color=pal["text"], ls="-")
            fl.look(sim, "simulated", label="simulated, fitted", color=pal["highlight"], ls="--")
            fill = _artist(fig, "corners", ax)
            assert fill.get_label() == "SPICE, all corners"
            got = matplotlib.colors.to_hex(fill.get_facecolor()[0])
            assert got == matplotlib.colors.to_hex(pal["band"]), got


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_cgg_split_draws_the_bookkeeping(palette):
    """The intrinsic part is the committed 1D C per area times (L + XL - 2 DLC)(W + XW - 2 DWC)
    from the process file's card values; the total is SPICE x (1 + the recorded error) at every
    plateau bias; the parts add up; and the C-V page prints the drawn parasitic and total at
    u = -5 V."""
    from gf180tcad.tcad import process

    fig = cf.cgg_split_figure(palette)
    u = _artist(fig, "total").get_xdata().tolist()
    total, intr, par = (
        dict(zip(u, _artist(fig, k).get_ydata().tolist(), strict=True))
        for k in ("total", "intrinsic", "parasitic")
    )
    for x in u:
        assert math.isclose(total[x], intr[x] + par[x], rel_tol=1e-9)
    dev = DEVICES[cf.SPLIT_DEVICE]
    (g,) = [g for g in dev.geometries if geometry_id(g) == cf.SPLIT_GEOMETRY]
    cv = process.load(cf.SPLIT_DEVICE).card_values()
    area_um2 = (
        (g.l_um * 1e-6 + cv["xl"] - 2 * cv["dlc"])
        * (g.w_um * 1e-6 + cv["xw"] - 2 * cv["dwc"])
        * 1e12
    )
    cols = _csv("tcad", "moscap1d", cf.SPLIT_DEVICE, "calibrated", "per_area.csv")
    per_area = dict(
        zip((dev.polarity * cols["vg"]).tolist(), cols["c_per_area"].tolist(), strict=True)
    )
    for x in u:
        assert math.isclose(intr[x], per_area[x] * area_um2, rel_tol=1e-9), x
    tt = _typical(cf.SPLIT_DEVICE, cf.SPLIT_GEOMETRY)
    for x, rel in _residual_curve(_record(cf.SPLIT_DEVICE, cf.SPLIT_GEOMETRY)).items():
        assert math.isclose(total[x], tt[x] * (1 + rel), rel_tol=1e-9), x
    page = (REPO_ROOT / "docs/comparison/cv-agreement.md").read_text("utf-8")
    end = min(u)
    assert f"it is {par[end]:.2f} of {total[end]:.2f} fF" in page
    # the caption and alt text: the nfet at W = 10 µm, L = 0.6 µm; a solid total, a dashed
    # intrinsic part with a deep dip, and a low, flatter dotted overlap, fringe and gate-bulk part
    assert (cf.SPLIT_DEVICE, cf.SPLIT_GEOMETRY) == ("nfet_05v0", "w10p0_l0p60")
    pal = cf.ef.PALETTES[palette]
    (ax,) = fig.axes
    assert ax.get_ylabel() == "Cgg, nfet W10/L0.6 (fF)" and ax.get_xlabel() == "u = Vg (V)"
    looks = {"total": ("text", "-", "total"), "intrinsic": ("highlight", "--", "intrinsic"),
             "parasitic": ("hole", ":", "overlap, fringe, gate-bulk")}  # fmt: skip
    for gid, (colour, ls, label) in looks.items():
        fl.look(_artist(fig, gid), gid, label=label, color=pal[colour], ls=ls)
    assert len(ax.get_lines()) == 3
    # each legend entry's key is drawn like the line its words name
    (legend,) = fig.legends
    keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
    assert [t.get_text() for t, _h in keys] == [v[2] for v in looks.values()]
    for (text, handle), (colour, ls, label) in zip(keys, looks.values(), strict=True):
        fl.look(handle, text.get_text(), label=label, color=pal[colour], ls=ls)
    i_vals, p_vals = list(intr.values()), list(par.values())
    ends = (intr[min(u)], intr[max(u)])
    assert min(i_vals) < min(ends) / 2  # the intrinsic part's deep dip
    assert max(p_vals) < min(total.values())  # the other part low, below the total throughout
    assert max(p_vals) - min(p_vals) < (max(i_vals) - min(i_vals)) / 2  # and flatter


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_geometry_markers_are_the_roles(palette):
    fig = cf.geometries_figure(palette)
    for device, dev in DEVICES.items():
        for role in ("calibration", "validation"):
            line = _artist(fig, f"{device} {role}")
            got = sorted(zip(line.get_xdata(), line.get_ydata(), strict=True))
            want = sorted((g.l_um, g.w_um) for g in dev.geometries if g.role == role)
            assert got == want
    # the alt text: two panels, nfet above pfet, of W against L; filled circles for the
    # calibration geometries, open for the held-out ones, each in its device's carrier colour
    pal = cf.ef.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    fig.canvas.draw()
    top, bottom = fig.axes
    assert top.get_window_extent().y0 > bottom.get_window_extent().y1
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    words = {"calibration": "calibration", "validation": "held out"}
    for ax, (device, short) in zip((top, bottom), (("nfet_05v0", "nfet"), ("pfet_05v0", "pfet")),
                                   strict=True):  # fmt: skip
        assert ax.get_title() == short
        assert ax.get_xscale() == "log"
        assert (ax.get_xlabel(), ax.get_ylabel()) == ("L (µm)", "W (µm)")
        colour = pal[carrier[device]]
        assert len(ax.get_lines()) == 2
        for role, label in words.items():
            line = _artist(fig, f"{device} {role}")
            assert line.axes is ax, (device, role)
            fl.look(line, f"{device} {role}", label=label, marker="o", ls="None",
                    filled=role == "calibration")  # fmt: skip
            # the markers are coloured by their edge and, when filled, their face
            assert hexed(line.get_markeredgecolor()) == hexed(colour), (device, role)
            if role == "calibration":
                assert hexed(line.get_markerfacecolor()) == hexed(colour), (device, role)
        # the panel's legend: each key drawn like the markers its words name
        legend = ax.get_legend()
        keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
        assert [t.get_text() for t, _h in keys] == list(words.values())
        for (text, handle), role in zip(keys, words, strict=True):
            fl.look(handle, text.get_text(), label=text.get_text(), marker="o",
                    filled=role == "calibration")  # fmt: skip
            assert hexed(handle.get_markeredgecolor()) == hexed(colour), text.get_text()


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_pdk_sweeps_draw_both_trees(palette):
    """Each panel draws the committed idvg_lin.csv of each tree, per body bias, read directly."""
    import numpy as np

    fig = cf.pdk_sweeps_figure(palette)
    gid = cf.PDK_GEOMETRY
    for device in DEVICES:
        ax = _axis(fig, device)
        for tree, name in (("spice", "image"), ("spice-pdk-d658698", "d658698")):
            cols = _csv(tree, "ngspice", "typical", device, gid, "idvg_lin.csv")
            for k, vb in enumerate(dict.fromkeys(cols["vb"].tolist())):
                keep = cols["vb"] == vb
                line = _artist(fig, f"{name} {k}", ax)
                assert _close(line.get_xdata(), np.abs(cols["vg"][keep]))
                assert _close(line.get_ydata(), np.abs(cols["id"][keep]) * 1e6)
    # the alt text and caption: two log plots, nfet and pfet side by side, at W = L = 10 µm, one
    # line per body bias in each tree; the image's PDK solid in the device colour, open_pdks
    # d658698 dashed in the text colour on top, each dashed line on its solid line
    assert gid == "w10p0_l10p00"
    pal = cf.ef.PALETTES[palette]
    fig.canvas.draw()
    left, right = _axis(fig, "nfet_05v0"), _axis(fig, "pfet_05v0")
    assert left.get_window_extent().x1 <= right.get_window_extent().x0
    carrier = {"nfet_05v0": "electron", "pfet_05v0": "hole"}
    for device, short in (("nfet_05v0", "nfet"), ("pfet_05v0", "pfet")):
        ax = _axis(fig, device)
        assert ax.get_title() == f"{short} W10/L10"
        assert ax.get_yscale() == "log" and ax.get_xlabel() == "|Vg| (V)"
        n_bias = len(dict.fromkeys(_csv("spice", "ngspice", "typical", device, gid,
                                        "idvg_lin.csv")["vb"].tolist()))  # fmt: skip
        assert n_bias == 3
        assert len(ax.get_lines()) == 2 * n_bias
        for k in range(n_bias):
            solid, dashed = _artist(fig, f"image {k}", ax), _artist(fig, f"d658698 {k}", ax)
            fl.look(solid, f"{device} image {k}", label="PDK of the image" if k == 0 else None,
                    color=pal[carrier[device]], ls="-")  # fmt: skip
            fl.look(dashed, f"{device} d658698 {k}",
                    label="open_pdks d658698" if k == 0 else None, color=pal["text"],
                    ls="--")  # fmt: skip
            assert dashed.get_zorder() > solid.get_zorder()  # on top, so both show
            assert _close(dashed.get_xdata(), solid.get_xdata())
            # lies on it: within 0.1 % at every point, with no absolute floor (atol 0)
            assert _close(dashed.get_ydata(), solid.get_ydata(), rel=1e-3)
    assert _axis(fig, "nfet_05v0").get_ylabel() == "|Id| (µA)"
    (legend,) = fig.legends
    keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
    assert [t.get_text() for t, _h in keys] == ["PDK of the image", "open_pdks d658698"]
    for (text, handle), (colour, ls) in zip(keys, ((pal["electron"], "-"), (pal["text"], "--")),
                                            strict=True):  # fmt: skip
        fl.look(handle, text.get_text(), label=text.get_text(), color=colour, ls=ls)


def test_start_stack_labels_are_the_process_file():
    """The stack's oxide and body labels give the start values of the nfet process file."""
    import tomllib

    toml = tomllib.loads((REPO_ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    texts = [
        t.get_text().replace("\xa0", " ") for t in cf.start_stack_figure("light").axes[0].texts
    ]
    t_ox = toml["param"]["t_ox_eff_nm"]["value"]
    n_ch = toml["param"]["n_ch_cm3"]["value"]
    assert any(f"{t_ox:g} nm" in t for t in texts), texts
    mant, _exp = f"{n_ch:e}".split("e")
    assert any(f"{float(mant):g} × 10" in t and "acceptors" in t for t in texts), texts


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_start_stack_draws_the_three_layers(palette):
    """The alt text: three stacked layers, a muted gate on top, a thin shaded oxide and a tall
    shaded body, each labelled with its material, thickness and doping; the caption: the nfet
    at the start values, gate on top, the oxide and body shaded."""
    import tomllib

    from gf180tcad.explain import model

    pal = cf.ef.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    fig = cf.start_stack_figure(palette)
    (ax,) = fig.axes
    dev = model.device("nfet_05v0", "start", scales=cf.ef.STYLE["scales"])
    # the expected drawing, built here rather than read from the drawing code: the model's
    # layers, the oxide and the body doping at the process file's start values, the oxide
    # drawn at its scale factor, the silicon surface at 0 and depth growing downwards
    toml = tomllib.loads((REPO_ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    gate, oxide, body = dev.layers
    assert [ly.part for ly in dev.layers] == ["gate", "oxide", "body"]
    assert oxide.thickness_um == pytest.approx(toml["param"]["t_ox_eff_nm"]["value"] * 1e-3)
    assert body.doping_cm3 == toml["param"]["n_ch_cm3"]["value"]
    scale = cf.ef.STYLE["scales"]["oxide"]
    assert scale == 5.0 and model.exaggeration(dev.scales).startswith("Oxide thickness ×5")
    t_ox = oxide.thickness_um * scale
    layers = [(gate, -t_ox - gate.thickness_um, -t_ox), (oxide, -t_ox, 0.0),
              (body, 0.0, body.thickness_um)]  # fmt: skip
    # depth grows downwards: the gate is drawn on top
    lo, hi = ax.get_ylim()
    assert lo > hi
    fills = ax.collections
    assert len(fills) == 3
    spans = []
    for fill in fills:
        (path,) = fill.get_paths()
        ys = path.vertices[:, 1]
        spans.append((min(ys), max(ys)))
    assert spans == sorted(spans)  # gate, oxide, body from the top down
    width = cf.ef.STYLE["stack_width"]
    for fill, (lo_y, hi_y), (_layer, a, b) in zip(fills, spans, layers, strict=True):
        assert (lo_y, hi_y) == pytest.approx((a, b))
        (path,) = fill.get_paths()
        xs = path.vertices[:, 0]
        assert (min(xs), max(xs)) == pytest.approx((0, width))  # the stack's full width
    heights = [hi_y - lo_y for lo_y, hi_y in spans]
    assert heights[1] < min(heights[0], heights[2])  # the thinnest layer: a thin oxide
    # the gate muted; the oxide and the (p-type) body shaded, the body in the hole colour
    assert hexed(fills[0].get_facecolor()[0][:3]) == hexed(pal.get("muted_gate", pal["muted"]))
    assert fills[0].get_alpha() == cf.ef.STYLE["band_alpha"]["muted"]
    assert hexed(fills[1].get_facecolor()[0][:3]) == hexed(
        pal.get("highlight_oxide", pal["highlight"])
    )
    assert hexed(fills[2].get_facecolor()[0][:3]) == hexed(pal["hole"])
    for fill in fills[1:]:
        assert fill.get_alpha() == cf.ef.STYLE["band_alpha"]["highlight"]
    assert cf.ef.STYLE["band_alpha"]["highlight"] > cf.ef.STYLE["band_alpha"]["muted"]
    # each layer outlined in the text colour
    assert len(ax.get_lines()) == 3
    for ln, (layer, a, b) in zip(ax.get_lines(), layers, strict=True):
        fl.look(ln, f"{layer.part} outline", color=pal["text"], ls="-")
        assert list(ln.get_xdata()) == pytest.approx([0, width, width, 0, 0]), layer.part
        assert list(ln.get_ydata()) == pytest.approx([a, a, b, b, a]), layer.part
    # each label beside its layer's middle, naming its material, thickness and doping; the
    # shaded layers' labels bold
    texts = sorted(ax.texts, key=lambda t: t.get_position()[1])
    words = [t.get_text().replace("\xa0", " ") for t in texts]
    assert words == [
        "gate: poly-silicon, 0.2 µm\n1 × 10²⁰ cm⁻³ donors",
        "gate oxide: silicon dioxide, 15.2 nm",
        "body: silicon, 1 µm\n1.7 × 10¹⁷ cm⁻³ acceptors",
    ], words
    assert (gate.thickness_um, gate.doping_cm3, body.thickness_um) == (0.2, 1e20, 1.0)
    for t, (_layer, a, b), bold in zip(texts, layers, (False, True, True), strict=True):
        x, y = t.get_position()
        assert y == pytest.approx((a + b) / 2)
        assert width < x < ax.get_xlim()[1]  # beside the stack, inside the axes
        assert (t.get_fontweight() == "bold") == bold, t.get_text()
    assert ax.get_title() == model.exaggeration(dev.scales)


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_process_cell_marks_the_channel_and_the_doping(palette):
    """The arrow points at the body's surface under the gate, and each doped part's label gives
    its type and doping from the cell model; the cell is drawn at the scales of the parts-cell
    figure, so the caption's statement {{ x_fig_parts_cell_scale }} is this figure's."""
    from gf180tcad.explain import figures as ef
    from gf180tcad.explain import model

    c = cf.process_cell_model()
    fig = cf.process_cell_figure(palette)
    (ax,) = fig.axes
    texts = {t.get_gid(): t for t in ax.texts if t.get_gid()}
    arrow = texts["channel"]
    x, y = arrow.xy
    gate = ef.cell_extents(c)["gate"]
    assert gate.x0 < x < gate.x1 and 0 < y < c.xj_um
    assert arrow.get_text() == "channel"
    want = {"source": c.n_sd_cm3, "drain": c.n_sd_cm3, "gate": c.n_gate_cm3, "body": c.n_body_cm3}
    for part, n in want.items():
        text = texts[f"doping {part}"].get_text()
        kind = "p-type" if (part == "body") == (c.polarity == "n") else "n-type"
        assert text.startswith(kind), (part, text)
        assert ef._short(n, "cm⁻³", ef.STYLE["label_digits"]["doping"]) in text, (part, text)
    statement = model.exaggeration(c.scales, c.drawn)
    assert statement == ef.substitutions()["x_fig_parts_cell_scale"]
    assert ax.get_title() == statement


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_process_cell_draws_the_parts_in_place(palette):
    """The alt text: a cross-section of the transistor, the gate on a thin oxide, the source
    left, the drain right, the body below, each with its doping, an arrow marking the channel;
    the caption: the nfet's w10p0_l0p70 cell cut along the gate's length, one process
    description setting each part's doping, the oxide and the contacts, each doped part
    labelled with its type and doping. Each part's extent is built here from the cell model's
    sizes (the oxide at its scale factor, the poly longer than the drawn L by its bias at each
    end, the silicon surface at 0 and depth growing downwards), not read from the drawing
    code."""
    from gf180tcad.explain import figures as ef

    pal = ef.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    c = cf.process_cell_model()
    assert (c.name, c.geometry, c.polarity, c.l_um) == ("nfet_05v0", "w10p0_l0p70", "n", 0.7)
    assert c.scales == {"oxide": 5.0}  # the title's "Oxide thickness ×5"
    fig = cf.process_cell_figure(palette)
    (ax,) = fig.axes
    assert ax.get_title().startswith("Oxide thickness ×5")
    lo, hi = ax.get_ylim()
    assert lo > hi  # depth grows downwards: the gate on top, the body below
    half = c.l_um / 2 + c.poly_bias_um
    t_ox = c.t_ox_um * c.scales["oxide"]
    want = {  # part: (x0, x1, y0, y1, fill colour), in drawing order
        "body": (-half - c.source_um, half + c.drain_um, 0.0, c.body_um, pal["hole"]),
        "source": (-half - c.source_um, -half, 0.0, c.xj_um, pal["electron"]),
        "drain": (half, half + c.drain_um, 0.0, c.xj_um, pal["electron"]),
        "oxide": (-half, half, -t_ox, 0.0, pal["highlight_oxide"]),
        "gate": (-half, half, -t_ox - c.poly_um, -t_ox, pal["electron"]),
    }

    def box_of(artist_xy):
        xs, ys = artist_xy
        return tuple(round(float(v), 9) for v in (min(xs), max(xs), min(ys), max(ys)))

    def key(part):
        return tuple(round(v, 9) for v in want[part][:4])

    # each part filled in its doping colour over an opaque background, in drawing order, then
    # the four contacts in the text colour: on the gate, under the body, on the drain and source
    colls = ax.collections
    assert len(colls) == 2 * len(want) + 4
    for n, part in enumerate(want):
        bg, fill = colls[2 * n], colls[2 * n + 1]
        for co in (bg, fill):
            v = co.get_paths()[0].vertices
            assert box_of((v[:, 0], v[:, 1])) == key(part), part
        assert hexed(bg.get_facecolor()[0][:3]) == hexed(pal["background"]), part
        assert hexed(fill.get_facecolor()[0][:3]) == hexed(want[part][4]), part
        assert fill.get_alpha() == ef.STYLE["cell_alpha"] > 0.5, part
    contacts = [box_of((co.get_paths()[0].vertices[:, 0], co.get_paths()[0].vertices[:, 1]))
                for co in colls[2 * len(want):]]  # fmt: skip
    for co in colls[2 * len(want) :]:
        assert hexed(co.get_facecolor()[0][:3]) == hexed(pal["text"])
    gx0, gx1, gy0, _gy1 = key("gate")
    bx0, bx1, _by0, by1 = key("body")
    assert contacts[0][:2] == (gx0, gx1) and contacts[0][3] == gy0  # on top of the gate
    assert contacts[1][:2] == (bx0, bx1) and contacts[1][2] == by1  # under the body
    for contact, part in zip(contacts[2:], ("drain", "source"), strict=True):
        x0, x1, y0, _y1 = key(part)
        assert x0 < contact[0] < contact[1] < x1 and contact[3] == y0, part  # on the part
    # each part outlined in the text colour
    outlines = {box_of(ln.get_data()) for ln in ax.get_lines()}
    assert outlines == {key(part) for part in want}
    for ln in ax.get_lines():
        fl.look(ln, "outline", color=pal["text"], ls="-")
    # the source left of the gate, the drain right, the oxide thin under the gate
    assert want["source"][1] <= want["gate"][0] and want["gate"][1] <= want["drain"][0]
    assert want["oxide"][3] - want["oxide"][2] < want["gate"][3] - want["gate"][2]
    # each doped part's name and its type and doping drawn inside it (rendered extents), so no
    # label of one doping sits on another; the body's clear of the source and drain
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    inv = ax.transData.inverted()

    def drawn(text):
        b = text.get_window_extent(renderer).transformed(inv)
        return min(b.x0, b.x1), max(b.x0, b.x1), min(b.y0, b.y1), max(b.y0, b.y1)

    def inside(text, part):
        x0, x1, y0, y1 = drawn(text)
        p0, p1, q0, q1 = want[part][:4]
        return p0 <= x0 and x1 <= p1 and q0 <= y0 and y1 <= q1

    by_gid = {t.get_gid(): t for t in ax.texts if t.get_gid()}
    names = {t.get_text(): t for t in ax.texts}
    for part in ("source", "drain", "gate", "body"):
        assert inside(names[part], part), (part, drawn(names[part]))
        assert inside(by_gid[f"doping {part}"], part), (part, drawn(by_gid[f"doping {part}"]))
    for label in (names["body"], by_gid["doping body"]):
        assert drawn(label)[2] > c.xj_um  # below the source and drain
    # the oxide's label beside it, its leader ending on the oxide's right edge at mid-height
    (oxide,) = [t for t in ax.texts if t.get_text() == "gate oxide"]
    assert oxide.xy == pytest.approx((half, -t_ox / 2))
    assert drawn(oxide)[0] > half and drawn(oxide)[3] < 0  # right of the gate, above the surface
    # the "contact" words above the source and drain contacts
    for contact in contacts[2:]:
        (word,) = [t for t in ax.texts if t.get_text() == "contact"
                   and contact[0] <= t.get_position()[0] <= contact[1]]  # fmt: skip
        assert drawn(word)[3] <= contact[2]
    # the arrow: drawn with a head, in the highlight colour, its words in that colour
    arrow = by_gid["channel"]
    assert arrow.arrow_patch is not None
    assert type(arrow.arrow_patch.get_arrowstyle()).__name__ == "CurveB"  # "->"
    assert hexed(arrow.arrow_patch.get_edgecolor()[:3]) == hexed(pal["highlight"])
    assert hexed(arrow.get_color()) == hexed(pal["highlight"])
    assert arrow.xyann[1] > arrow.xy[1] and -half < arrow.xyann[0] < half
    # every word inside the figure
    w, h = fig.bbox.width, fig.bbox.height
    for t in ax.texts:
        b = t.get_window_extent(renderer)
        assert 0 <= b.x0 and b.x1 <= w and 0 <= b.y0 and b.y1 <= h, t.get_text()
    # and no two words drawn over each other (a part's name over its doping, among others):
    # the words' own extents, without an annotation's leader or arrow
    from matplotlib.text import Text

    words = [t for t in ax.texts if t.get_text()]
    boxes = [Text.get_window_extent(t, renderer) for t in words]
    for n, first in enumerate(boxes):
        for m in range(n + 1, len(boxes)):
            assert not first.overlaps(boxes[m]), (words[n].get_text(), words[m].get_text())


def _fill_box(collection) -> tuple[float, float, float, float]:
    """(x0, x1, y0, y1) of a fill_between polygon."""
    xy = collection.get_paths()[0].vertices
    return xy[:, 0].min(), xy[:, 0].max(), xy[:, 1].min(), xy[:, 1].max()


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_poly_bias_figure_draws_the_bias(palette):
    """The drawn gate ends at L / 2 of the committed cell; the bias adds poly and oxide from there
    to L / 2 plus the process file's upper bound of poly_bias_nm, as thick as the meshed poly
    and oxide; the drain starts at the longer gate's end, as deep as the junction."""
    import tomllib

    from gf180tcad.explain import model

    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p70", scales={})
    raw = tomllib.loads((REPO_ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    bias_um = raw["param"]["poly_bias_nm"]["bounds"][1] * 1e-3
    assert cf.poly_bias_um() == pytest.approx(bias_um, rel=1e-12)
    half = c.l_um / 2
    fig = cf.poly_bias_figure(palette)
    gate = _fill_box(_artist(fig, "bias gate"))
    oxide = _fill_box(_artist(fig, "bias oxide"))
    drain = _fill_box(_artist(fig, "drain"))
    assert _close(gate, [half, half + bias_um, -(c.t_ox_um + c.poly_um), -c.t_ox_um])
    assert _close(oxide, [half, half + bias_um, -c.t_ox_um, 0.0])
    assert _close(drain[0], half + bias_um) and _close(drain[2:], [0.0, c.xj_um])
    assert _close(_artist(fig, "drawn end").get_xdata(), [half, half])
    assert _close(_fill_box(_artist(fig, "drawn gate"))[1], half)
    (label,) = [t for t in fig.axes[0].texts if t.get_gid() == "bias label"]
    assert label.get_text() == f"δ = {bias_um * 1e3:g} nm"
    # the alt text: the drawn poly and oxide end at a dashed line; the bias strip is
    # highlighted; the drain beside the channel in the device's carrier colour
    end = _artist(fig, "drawn end")
    pal = fl.palette(end, "text")
    fl.look(end, "drawn end", color=pal["text"], ls="--")
    fl.look(_artist(fig, "surface"), "surface", color=pal["text"], ls="-")
    regions = {"drawn gate": "muted", "drawn oxide": "text", "bias gate": "highlight",
               "bias oxide": "highlight_oxide", "drain": "electron"}  # fmt: skip
    for gid, colour in regions.items():
        got = matplotlib.colors.to_hex(_artist(fig, gid).get_facecolor()[0])
        assert got == matplotlib.colors.to_hex(pal[colour]), (gid, got)
    words = {t.get_text().strip() for t in fig.axes[0].texts}
    assert {"drawn poly", "drawn gate end", "drain", "channel"} <= words, words
    # each word inside the region it names: the drain past the strip's end, the channel and
    # the drawn poly before the drawn end, the drawn-end label at it
    at = {t.get_text().strip(): t.get_position() for t in fig.axes[0].texts}
    assert drain[0] < at["drain"][0] < drain[1], at["drain"]
    assert at["channel"][0] < half and at["drawn poly"][0] < half
    assert _close([at["drawn gate end"][0]], [half])
    assert drain[2] < at["drain"][1] < drain[3] and drain[2] < at["channel"][1] < drain[3]
    assert gate[2] < at["drawn poly"][1] < gate[3]
    page = (REPO_ROOT / "docs/comparison/process-data.md").read_text("utf-8")
    assert page.count(f"strip of poly and oxide {bias_um * 1e3:g} nm wide") == 2


def test_poly_bias_figure_starts_from_the_drawn_gate_of_a_fitted_cell(monkeypatch):
    """Plan Task E3: once the cell is meshed with a fitted poly length bias, the figure still
    starts the bias it draws at the drawn gate end (L / 2), so δ is never drawn twice."""
    import dataclasses

    from gf180tcad.explain import model

    real = model.cell
    monkeypatch.setattr(
        model, "cell", lambda *a, **k: dataclasses.replace(real(*a, **k), poly_bias_um=0.04)
    )
    c = real("nfet_05v0", "calibrated", "w10p0_l0p70", scales={})
    half = c.l_um / 2
    assert cf.poly_bias_cell().gate_um == pytest.approx(c.l_um)
    fig = cf.poly_bias_figure("light")
    assert _close(_artist(fig, "drawn end").get_xdata(), [half, half])
    assert _close(_fill_box(_artist(fig, "bias gate"))[0], half)
    # δ drawn once: the poly and oxide strips are the bias the figure shows (the upper bound,
    # 0.1 µm, the alt text's 100 nm) wide, not that plus the cell's fitted 0.04 µm, and the
    # drain starts at the strip's end
    bias = cf.poly_bias_um()
    assert bias == pytest.approx(0.1)
    for name in ("bias gate", "bias oxide"):
        x0, x1 = _fill_box(_artist(fig, name))[:2]
        assert _close([x0, x1], [half, half + bias]), name
    assert _close(_fill_box(_artist(fig, "drain"))[0], half + bias)
    # and the dimension arrow above it spans the same δ, two-headed in the text colour, with
    # its "δ = 100 nm" label centred over it
    (ax,) = fig.axes
    (arrow,) = [t for t in ax.texts if not t.get_text() and getattr(t, "arrow_patch", None)]
    (x0, y0), (x1, y1) = arrow.xy, arrow.xyann
    assert _close(sorted([x0, x1]), [half, half + bias]) and y0 == y1
    assert type(arrow.arrow_patch.get_arrowstyle()).__name__ == "CurveAB"  # "<->"
    text = cf.ef.PALETTES["light"]["text"]
    assert matplotlib.colors.to_hex(
        arrow.arrow_patch.get_edgecolor()[:3]
    ) == matplotlib.colors.to_hex(text)
    (label,) = [t for t in ax.texts if t.get_text().replace("\xa0", " ") == "δ = 100 nm"]
    assert label.get_position()[0] == pytest.approx(half + bias / 2)


def literal_digits(source: str, allowed: set[str]) -> list[tuple[int, str]]:
    """(line, text) of each string literal inside a function (f-string parts included) that holds
    a digit once the ``allowed`` names are taken out; docstrings and raise messages are skipped.
    A number in a drawn label must come from the data, not be typed into its text."""
    import ast

    tree = ast.parse(source)
    skip = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Raise):
            skip |= set(ast.walk(node))
        if isinstance(node, ast.FormattedValue) and node.format_spec is not None:
            skip |= set(ast.walk(node.format_spec))  # ".0%", ":g": formats, not numbers
        if isinstance(node, ast.FunctionDef) and node.body and isinstance(node.body[0], ast.Expr):
            skip.add(node.body[0].value)
    out = []
    for fn in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
        for node in ast.walk(fn):
            if (
                node in skip
                or not isinstance(node, ast.Constant)
                or not isinstance(node.value, str)
            ):
                continue
            text = node.value
            for name in sorted(allowed, key=len, reverse=True):
                text = text.replace(name, "")
            if re.search(r"\d", text):
                out.append((node.lineno, node.value))
    return out


def _allowed_names() -> set[str]:
    """Names that hold digits but are identifiers, not numbers: the devices, their geometry ids,
    the older PDK's commit, the text encoding, the compact model's name and the 2D cells'
    dimension (the edge-capacitance legend)."""
    gids = {geometry_id(g) for d in DEVICES.values() for g in d.geometries}
    return set(DEVICES) | gids | {"d658698", "utf-8", "BSIM4", "2D"}


def test_drawn_labels_type_no_numbers():
    found = literal_digits(SRC.read_text(encoding="utf-8"), _allowed_names())
    assert not found, f"numbers typed into strings (derive them from the data): {found}"


def test_positive_control_literal_digits():
    src = (
        "def f(ax, g):\n"
        "    ax.set_title('nfet W10/L10')\n"
        "    ax.set_ylabel(f'C(u = {g} V) at -5 V')\n"
        "    ax.text(0, 0, 'nfet_05v0')\n"
        "    raise ValueError('2 things')\n"
        "    ax.text(0, 0, f'{g:.0%}')\n"
    )
    assert [line for line, _ in literal_digits(src, {"nfet_05v0"})] == [2, 3]


# The figures drawn from no results tree: the three explainer-model drawings (the committed TCAD
# tree through gf180tcad.explain.model), the process-file plot and the two drawn from code.
NO_ROOT = {"process-cell", "poly-bias", "start-stack", "centroid", "geometries", "instance-plan"}


@pytest.mark.parametrize("name", sorted(set(FIGURES) - NO_ROOT))
def test_figures_read_the_trees_they_are_given(name, tmp_path):
    """Given empty trees, every figure that reads results fails: none falls back to the
    committed trees behind docgen.generate's back."""
    empty = cf.Roots(spice=tmp_path, older_pdk=tmp_path, tcad=tmp_path)
    with pytest.raises(OSError):
        cf.FIGURES[name]("light", empty)


def test_default_roots_are_the_committed_trees():
    assert cf.DEFAULT_ROOTS == cf.Roots(
        REPO_ROOT / "results/spice", REPO_ROOT / "results/spice-pdk-d658698",
        REPO_ROOT / "results/tcad",
    )  # fmt: skip


@pytest.mark.parametrize("figure", ["cv_fit_figure", "cv_validation_figure"])
def test_cv_grid_ticks_are_text_size(figure):
    """The six panels' tick text is the page's text size (9 px or more at 400 px wide)."""
    from gf180tcad.explain import figures as ef

    fig = getattr(cf, figure)("light")
    for ax in fig.axes:
        for label in (*ax.get_xticklabels(), *ax.get_yticklabels()):
            assert label.get_fontsize() == ef.STYLE["text_pt"]


# --- the drawn data, part 2: the simulated curves, against the committed result files --------


def _residual_curve(rec: dict) -> dict[float, float]:
    """u -> (TCAD - SPICE) / SPICE at each plateau bias of a calibration or validation record."""
    r = rec["residuals"]
    out = {}
    for side in ("acc", "inv"):
        out.update(zip(r[f"plateau_{side}_u"], r[f"plateau_{side}_rel"], strict=True))
    return out


def _record(device: str, gid: str) -> dict:
    """The committed per-geometry record: the calibration result file for a calibration geometry,
    the validation file's 1D entry for a held-out one."""
    per = _result(device)["per_geometry"]
    if gid in per:
        return per[gid]
    path = REPO_ROOT / "results/tcad/validation" / f"{device}.json"
    return json.loads(path.read_text("utf-8"))["one_d"][gid]


def _typical(device: str, gid: str) -> dict[float, float]:
    """u -> SPICE typical Cgg (fF), read from the committed cv.csv."""
    pol = DEVICES[device].polarity
    cols = _csv("spice", "ngspice", "typical", device, gid, "cv.csv")
    return dict(zip((pol * cols["vg"]).tolist(), (cols["cgg"] * 1e15).tolist(), strict=True))


@pytest.mark.parametrize("figure", ["cv_fit_figure", "cv_validation_figure"])
def test_cv_grid_simulated_line_is_the_recorded_fit(figure):
    """At every plateau bias the dashed line is SPICE x (1 + the recorded relative error), and
    its two mid-capacitance crossings are the recorded TCAD crossings."""
    from gf180tcad.calibrate.cv import crossings

    role = "calibration" if figure == "cv_fit_figure" else "validation"
    fig = getattr(cf, figure)("light")
    for device, dev in DEVICES.items():
        for g in (g for g in dev.geometries if g.role == role):
            gid = geometry_id(g)
            rec = _record(device, gid)
            sim = _artist(fig, "simulated", _axis(fig, f"{device} {gid}"))
            drawn = dict(zip(sim.get_xdata().tolist(), sim.get_ydata().tolist(), strict=True))
            tt = _typical(device, gid)
            for u, rel in _residual_curve(rec).items():
                assert math.isclose(drawn[u], tt[u] * (1 + rel), rel_tol=1e-9), (device, gid, u)
            got = crossings(tuple(drawn), tuple(drawn.values()))
            want = (rec["tcad_crossings"]["u_dep"], rec["tcad_crossings"]["u_inv"])
            assert _close(got, want, rel=1e-9), (device, gid)


def test_pfet_edge_simulated_lines_are_the_recorded_fit():
    """Each dashed line is the fitted curve over its value at u = -5 V: 1 there, and at every
    other accumulation-plateau bias the ratio of SPICE x (1 + recorded error) at the two biases;
    its crossing of its own mid level is the recorded TCAD u_dep."""
    from gf180tcad.calibrate.cv import crossings

    fig = cf.pfet_edge_figure("light")
    for g in (g for g in DEVICES["pfet_05v0"].geometries if g.w_um == 10):
        gid = geometry_id(g)
        rec = _record("pfet_05v0", gid)
        line = _artist(fig, f"simulated {gid}")
        drawn = dict(zip(line.get_xdata().tolist(), line.get_ydata().tolist(), strict=True))
        tt, res = _typical("pfet_05v0", gid), _residual_curve(rec)
        u0 = min(drawn)
        assert drawn[u0] == 1.0
        ref = tt[u0] * (1 + res[u0])
        for u, rel in res.items():
            assert math.isclose(drawn[u], tt[u] * (1 + rel) / ref, rel_tol=1e-9), (gid, u)
        u_dep, _ = crossings(tuple(drawn), tuple(drawn.values()))
        assert math.isclose(u_dep, rec["tcad_crossings"]["u_dep"], rel_tol=1e-9), gid


def _process_table(row: str) -> tuple[float, float]:
    """The nfet and pfet values of one row of the charge-centroid table on the committed
    process-data page."""
    page = (REPO_ROOT / "docs/comparison/process-data.md").read_text("utf-8")
    (line,) = [ln for ln in page.splitlines() if ln.startswith(f"| {row} |")]
    cells = [c.strip().strip("*") for c in line.strip("|").split("|")]
    return float(cells[1]), float(cells[2])


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_centroid_curves_are_the_card_formula(palette):
    """Each solid line is X_DC of eqs. 7.3.2-7.3.3 on the committed card values at every drawn u,
    and it passes through the page table's values at the plateau edge and at u = -5 V."""
    from gf180tcad.tcad import process

    fig = cf.centroid_figure(palette)
    edge = _process_table("X_DC, accumulation plateau edge (polarity·Vg = −2 V) (nm)")
    end = _process_table("X_DC, accumulation end (polarity·Vg = −5 V) (nm)")
    for k, device in enumerate(("nfet_05v0", "pfet_05v0")):
        cv = process.load(device).card_values()
        pol = cv["type"]
        line = _artist(fig, f"accumulation {device}")
        u, x = line.get_xdata(), line.get_ydata()
        want = [process.ctm_x_dc_acc_m(pol * v, cv) * 1e9 for v in u]
        assert _close(x, want, rel=1e-12), device
        drawn = dict(zip(u.tolist(), x.tolist(), strict=True))
        assert round(drawn[-2.0], 3) == edge[k] and round(drawn[-5.0], 3) == end[k], device


# --- the edge capacitance (issues #77, #74) -------------------------------------------------------


def _cells(device):
    """``{L: (u, C per width)}`` of the committed calibrated 2D cells at W = 10 um, read
    directly from their cv.csv."""
    import numpy as np

    pol = DEVICES[device].polarity
    out = {}
    for path in sorted(
        (REPO_ROOT / "results/tcad/moscap2d" / device / "calibrated").glob("w10p0_*/cv.csv")
    ):
        cols = _csv(*path.relative_to(REPO_ROOT / "results").parts)
        u = pol * cols["vg"]
        order = np.argsort(u)
        out[float(path.parent.name.split("_l")[1].replace("p", "."))] = (
            u[order],
            cols["cgg_total"][order] / 10.0,
        )
    return out


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_edge_split_is_the_least_squares_line_through_the_cells(device):
    """The 2D line at every bias is the least-squares line through the cells' own cv.csv (an
    independent solve), and the lengths are every W = 10 um cell."""
    import numpy as np

    cells = _cells(device)
    s = cf.edge_split(device)
    assert s["lengths"].tolist() == sorted(cells)
    ls = np.array(sorted(cells))
    a = np.vstack([np.ones_like(ls), ls]).T
    for i, u in enumerate(s["u"]):
        y = np.array([np.interp(u, *cells[length]) for length in ls])
        (edge, area), *_ = np.linalg.lstsq(a, y, rcond=None)
        assert math.isclose(s["two_d"]["edge"][i], edge, abs_tol=1e-9), u
        assert math.isclose(s["two_d"]["area"][i], area, abs_tol=1e-9), u
    # the 2D cells lie on their line to 1e-3 fF/um at every bias
    assert float(np.max(s["two_d"]["rms"])) < 1e-3


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_edge_split_extrinsic_is_linear_in_l(device):
    """The BSIM4 extrinsic terms are exactly a line in L (overlap and fringe per width, plus CGBO
    times L), so their residual is round-off."""
    import numpy as np

    s = cf.edge_split(device)
    assert float(np.max(s["extrinsic"]["rms"])) < 1e-12


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_edge_figure_draws_the_split(palette):
    fig = cf.edge_figure(palette)
    for device in ("nfet_05v0", "pfet_05v0"):
        s = cf.edge_split(device)
        for key in ("edge", "area"):
            for line in ("spice", "two_d"):
                art = _artist(fig, f"{device} {line} {key}")
                assert art.get_xdata().tolist() == s["u"].tolist()
                assert art.get_ydata().tolist() == s[line][key].tolist()
        art = _artist(fig, f"{device} extrinsic edge")
        assert art.get_ydata().tolist() == s["extrinsic"]["edge"].tolist()
    # the alt text and caption: four panels, nfet left and pfet right, the edge capacitance per
    # width on top and the capacitance per area below; SPICE solid, the 2D cells dashed, the
    # BSIM4 extrinsic terms dotted on top only
    import numpy as np

    pal = cf.ef.PALETTES[palette]
    fig.canvas.draw()
    (tl, tr), (bl, br) = (fig.axes[:2], fig.axes[2:])
    assert tl.get_window_extent().x1 <= tr.get_window_extent().x0
    assert tl.get_window_extent().y0 > bl.get_window_extent().y1
    assert (tl.get_title(), tr.get_title()) == ("nfet", "pfet")
    assert (tl.get_ylabel(), bl.get_ylabel()) == ("C_edge (fF/µm)", "C_area (fF/µm²)")
    assert bl.get_xlabel() == br.get_xlabel() == "u (V)"
    looks = {
        "spice": ("SPICE, typical", "text", "-"),
        "two_d": ("2D cells, fitted", "highlight", "--"),
    }
    for device, top, bottom in (("nfet_05v0", tl, bl), ("pfet_05v0", tr, br)):
        for key, ax in (("edge", top), ("area", bottom)):
            for line, (label, colour, ls) in looks.items():
                art = _artist(fig, f"{device} {line} {key}")
                assert art.axes is ax, (device, line, key)
                fl.look(art, f"{device} {line} {key}", label=label, color=pal[colour], ls=ls)
        extr = _artist(fig, f"{device} extrinsic edge")
        assert extr.axes is top and len(bottom.get_lines()) == 2
        fl.look(extr, device, label="BSIM4 extrinsic terms", color=pal["hole"], ls=":")
    (legend,) = fig.legends
    keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
    want = [("SPICE, typical", "text", "-"), ("2D cells, fitted", "highlight", "--"),
            ("BSIM4 extrinsic terms", "hole", ":")]  # fmt: skip
    assert [t.get_text() for t, _h in keys] == [w[0] for w in want]
    for (text, handle), (label, colour, ls) in zip(keys, want, strict=True):
        fl.look(handle, text.get_text(), label=label, color=pal[colour], ls=ls)
    # the alt text's shapes: on top the dashed 2D line above the SPICE line at u = -5 V and
    # below it at +5 V; below, the nfet's lines within a sixth of the SPICE line's range of each
    # other, the pfet's further apart near the dip
    for device in ("nfet_05v0", "pfet_05v0"):
        s = cf.edge_split(device)
        u = np.asarray(s["u"])
        two_d, spice = np.asarray(s["two_d"]["edge"]), np.asarray(s["spice"]["edge"])
        assert (u[0], u[-1]) == (-5.0, 5.0)
        assert two_d[0] > spice[0] and two_d[-1] < spice[-1], device
        a2, a_s = np.asarray(s["two_d"]["area"]), np.asarray(s["spice"]["area"])
        gap = np.max(np.abs(a2 - a_s)) / (a_s.max() - a_s.min())
        assert (gap < 1 / 6) == (device == "nfet_05v0"), (device, gap)
        if device == "pfet_05v0":
            # the SPICE edge line dips below zero near u = -1 V
            assert spice.min() < 0 and abs(u[np.argmin(spice)] + 1) <= 0.5, u[np.argmin(spice)]
            # the SPICE area line's narrow peak: a local maximum above both its flat ends, where
            # the lines part most; and its minimum lower than the 2D line's
            at = u[np.argmax(np.abs(a2 - a_s))]
            near = np.abs(u - at) <= 0.5
            peak = np.argmax(np.where(near, a_s, -np.inf))
            assert a_s[peak] > max(a_s[0], a_s[-1]), (a_s[peak], a_s[0], a_s[-1])
            assert 0 < peak < len(u) - 1 and a_s[peak - 1] < a_s[peak] > a_s[peak + 1]
            assert a_s.min() < a2.min(), (a_s.min(), a2.min())


def _edge_numbers() -> dict:
    """The numbers the C-V page prints from the edge split: the table rows, and per placeholder
    of the section's sentences its printed text (``fill``)."""
    import numpy as np

    from gf180tcad.tcad import process

    out = {"rows": [], "area": [], "gap": [], "check": {}, "rms": {}}
    for device in ("nfet_05v0", "pfet_05v0"):
        s = cf.edge_split(device)
        card = process.load(device).card_values()
        dlc_um = card["dlc"] * 1e6
        for side, u in (("accumulation", -5.0), ("inversion", 5.0)):
            i = int(np.flatnonzero(s["u"] == u)[0])
            e = {k: float(s[k]["edge"][i]) for k in ("spice", "two_d", "extrinsic")}
            a = {k: float(s[k]["area"][i]) for k in ("spice", "two_d")}
            out["rows"].append((device, side, u, e, a))
            out["area"].append(abs(a["two_d"] / a["spice"] - 1) * 100)
            out["gap"].append(e["spice"] - e["two_d"])
            out["check"][device, side] = e["spice"] - (e["extrinsic"] - 2 * dlc_um * a["spice"])
            out["rms"][device, side] = float(s["spice"]["rms"][i])
            if (device, u) == ("nfet_05v0", 5.0):
                out["nfet_total"] = (10 * (e["spice"] + a["spice"] * 0.6),
                                     10 * (e["two_d"] + a["two_d"] * 0.6))  # fmt: skip
                out["nfet_2d_inv"] = e["two_d"]
            if (device, u) == ("pfet_05v0", 5.0):
                long = float(s["lengths"].max())
                out["pfet_parts"] = (10 * (e["spice"] - e["two_d"]),
                                     10 * (a["spice"] - a["two_d"]) * long)  # fmt: skip
    nfet = process.load("nfet_05v0").card_values()
    c = out["check"]
    out["fill"] = {
        "AREA_MAX": f"{max(out['area']):.1f}",
        "EDGE_MIN": f"{min(out['gap']):.2f}".replace("-", "−"),
        "EDGE_MAX": f"{max(out['gap']):.2f}",
        "NFET_SPICE": f"{out['nfet_total'][0]:.2f}",
        "NFET_TWO_D": f"{out['nfet_total'][1]:.2f}",
        "PFET_EDGE": f"{out['pfet_parts'][0]:.2f}",
        "PFET_AREA": f"{out['pfet_parts'][1]:.2f}".replace("-", "−"),
        "NFET_CHECK": f"{max(abs(c['nfet_05v0', k]) for k in ('accumulation', 'inversion')):.4f}",
        "DLC_NM": f"{nfet['dlc'] * 1e9:.0f}",
        "PFET_ACC": f"{c['pfet_05v0', 'accumulation']:.3f}",
        "PFET_INV": f"{c['pfet_05v0', 'inversion']:.3f}",
        "PFET_RMS": f"{max(out['rms']['pfet_05v0', k] for k in ('accumulation', 'inversion')):.4f}",
        "NFET_RMS": f"{max(out['rms']['nfet_05v0', k] for k in ('accumulation', 'inversion')):.4f}",
        "NFET_2D_INV": f"{out['nfet_2d_inv']:.3f}",
        "CF_EDGE": f"{nfet['cf'] * 1e9:.3f}",
    }
    return out


# Each number of the section and the page substitution that prints it
# (gf180tcad.limitations_figures._edge_split_substitutions).
_EDGE_SUBS = {
    "AREA_MAX": "lim_split_area_max",
    "EDGE_MIN": "lim_split_gap_min",
    "EDGE_MAX": "lim_split_gap_max",
    "NFET_SPICE": "lim_split_nfet_spice",
    "NFET_TWO_D": "lim_split_nfet_two_d",
    "PFET_EDGE": "lim_split_pfet_edge",
    "PFET_AREA": "lim_split_pfet_area",
    "NFET_CHECK": "lim_split_nfet_check",
    "DLC_NM": "lim_split_dlc_nm",
    "PFET_ACC": "lim_split_pfet_acc",
    "PFET_INV": "lim_split_pfet_inv",
    "PFET_RMS": "lim_split_pfet_rms",
    "NFET_RMS": "lim_split_nfet_rms",
    "NFET_2D_INV": "lim_split_nfet_2d_inv",
    "CF_EDGE": "lim_split_cf",
}


def test_cv_page_prints_the_edge_split():
    """The edge-capacitance section's tables and sentences are the split's values."""
    n = _edge_numbers()
    page = (REPO_ROOT / "docs/comparison/cv-agreement.md").read_text("utf-8")
    for device, side, u, e, a in n["rows"]:
        d = device.split("_")[0]
        edge = f"| {d} | {side} | {e['spice']:.3f} | {e['two_d']:.3f} | {e['extrinsic']:.3f} |"
        area = f"| {d} | {side} | {a['spice']:.3f} | {a['two_d']:.3f} |"
        assert edge in page, edge
        assert area in page, area
    assert "accumulation at u = −5 V, inversion at u = +5 V" in page
    assert {u for _d, _s, u, _e, _a in n["rows"]} == {-5.0, 5.0}
    from gf180tcad import limitations_figures as lf

    subs = lf.substitutions()
    assert sorted(_EDGE_SUBS) == sorted(n["fill"])
    for key, sub in _EDGE_SUBS.items():
        assert f"{{{{ {sub} }}}}" in page, sub
        assert subs[sub] == n["fill"][key], (key, subs[sub], n["fill"][key])
    # the nfet check holds; the pfet's misses (issue #194), and the per-area part opposes the edge
    assert all(abs(n["check"]["nfet_05v0", k]) < 1e-3 for k in ("accumulation", "inversion"))
    assert all(n["check"]["pfet_05v0", k] > 0.01 for k in ("accumulation", "inversion"))
    assert n["pfet_parts"][0] > 0 > n["pfet_parts"][1]
    # at the fitted poly length bias the 2D edge is above SPICE's at accumulation and below it at
    # inversion, for both devices (the page's "larger at accumulation and smaller at inversion")
    for device, side, _u, e, _a in n["rows"]:
        assert (e["two_d"] > e["spice"]) == (side == "accumulation"), (device, side)


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_edge_split_extrinsic_is_the_card(device):
    """Where the overlap is fully on (u = +5 V: the nfet's n-type and the pfet's p-type overlap
    accumulated), the extrinsic edge is both sides' CGSO + CGSL + CF times WeffCV per drawn W,
    plus CGBO's share of the line's intercept; at u = -5 V it is lower (the overlap depleted).
    Computed from the card directly, so a polarity swap of the curve fails here."""
    import numpy as np

    from gf180tcad.tcad import moscap1d, process

    card = process.load(device).card_values()
    g = cf.edge_geometries(device)[0]
    leff, weff = moscap1d.cv_geometry_um(card, g)
    full = 2 * (card["cgso"] + card["cgsl"] + card["cf"]) * weff / g.w_um * 1e9
    cgbo = card["cgbo"] * (leff - g.l_um) / g.w_um * 1e9
    s = cf.edge_split(device)
    hi = int(np.flatnonzero(s["u"] == 5.0)[0])
    lo = int(np.flatnonzero(s["u"] == -5.0)[0])
    # BSIM4's smooth overlap function is on to 5e-6 at 5 V, not exactly
    assert math.isclose(s["extrinsic"]["edge"][hi], full + cgbo, rel_tol=1e-4)
    assert s["extrinsic"]["edge"][lo] < s["extrinsic"]["edge"][hi]


@pytest.mark.parametrize("device", ["nfet_05v0", "pfet_05v0"])
def test_edge_split_spice_is_the_least_squares_line(device):
    """The SPICE line at the plateaus is the least-squares line through the typical cv.csv files
    read directly; its rms there is pinned (the pfet's is the larger, issue #194)."""
    import numpy as np

    s = cf.edge_split(device)
    pol = DEVICES[device].polarity
    ls = s["lengths"]
    a = np.vstack([np.ones_like(ls), ls]).T
    for u in (-5.0, 5.0):
        i = int(np.flatnonzero(s["u"] == u)[0])
        y = []
        for length in ls:
            gid = f"w10p0_l{length:.2f}".replace(".", "p")
            cols = _csv("spice", "ngspice", "typical", device, gid, "cv.csv")
            (j,) = np.flatnonzero(pol * cols["vg"] == u)
            y.append(cols["cgg"][j] * 1e15 / 10.0)
        (edge, area), *_ = np.linalg.lstsq(a, np.array(y), rcond=None)
        assert math.isclose(s["spice"]["edge"][i], edge, abs_tol=1e-9)
        assert math.isclose(s["spice"]["area"][i], area, abs_tol=1e-9)
        rms = float(np.sqrt(np.mean((np.array(y) - (edge + area * ls)) ** 2)))
        assert math.isclose(s["spice"]["rms"][i], rms, rel_tol=1e-6)
        assert rms < (1e-2 if device == "pfet_05v0" else 1e-3)


def test_edge_split_needs_three_lengths(monkeypatch):
    gs = cf.edge_geometries("nfet_05v0")
    monkeypatch.setattr(cf, "edge_geometries", lambda device, root=None: gs[:2])
    with pytest.raises(ValueError, match="needs 3"):
        cf.edge_split("nfet_05v0")
