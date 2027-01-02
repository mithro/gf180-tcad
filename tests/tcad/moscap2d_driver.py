# SPDX-License-Identifier: Apache-2.0
"""In-image driver of tests/tcad/test_moscap2d.py: runs one case, writes <case>.json.

Run inside the TCAD image (``python3 /work/src/tests/tcad/moscap2d_driver.py CASE``) by the
sandbox-marked fixture of test_moscap2d.py, one sandbox job per case so that they run in
parallel; the tests assert on the numbers. The 1D references are computed here too, so 2D and
1D are compared within one image. Every 2D case uses the device's committed selected 2D mesh
(results/tcad/meshconv/moscap2d/<device>/selected.json).
"""

import dataclasses
import json
import sys
from pathlib import Path

from gf180tcad.tcad import analytic, meshconv, moscap1d, moscap2d, process, stack

OUT = Path("/work/out")
# A coarse grid of the cv sweep (every 10th point, 0.5 V apart), in the SPICE order.
VG21 = tuple(round(-5 + 0.5 * i, 10) for i in range(21))
# The AC biases: accumulation, depletion, inversion (true sign comes from the polarity).
VG_AC = (-5.0, -2.0, 0.0, 1.0, 2.0, 5.0)
# The uniform (2D = 1D) structure's length (um): the result does not depend on it (Neumann
# sides); 1 um keeps the mesh small.
UNIFORM_L_UM = 1.0


def _pol(proc) -> float:
    return 1.0 if proc.polarity == "n" else -1.0


def _cox(proc) -> float:
    v = proc.values()
    return analytic.f_per_cm2_to_ff_per_um2(analytic.cox_f_per_cm2(v["t_ox_eff_nm"], v["epsrox"]))


def _curve(cv) -> dict:
    return {
        "c_per_area": list(cv.c_per_area_ff_um2),
        "cgg_per_um": list(cv.cgg_ff_per_um),
        "cgx": {k: list(v) for k, v in cv.cgx.items()},
        "meshed_l_um": cv.meshed_l_um,
        "meshed_t_ox_nm": cv.meshed_t_ox_nm,
        "node_count": cv.node_count,
        "rel_error": [p.rel_error for p in cv.points],
        "vg": list(cv.vg),
    }


def case_uniform(device: str) -> dict:
    """The 1D stack extruded (gate over the whole domain, no S/D, Neumann sides) vs 1D."""
    proc = process.load(device)
    vg = tuple(_pol(proc) * v + 0.0 for v in VG21)
    mesh = meshconv.selected_spec(device, 2)
    cv2 = moscap2d.simulate(
        proc, None, vg=vg, with_sd=False, method="qs", mesh=mesh,
        structure=stack.uniform(proc, UNIFORM_L_UM), mesh_file=OUT / "uniform.msh",
    )  # fmt: skip
    cv1 = moscap1d.simulate(proc, vg=vg, mesh=meshconv.selected_spec(device, 1))
    return {"cox": _cox(proc), "c1d": list(cv1.c_per_area_ff_um2), **_curve(cv2)}


def case_nosd(device: str) -> dict:
    """The PDK cell at the meshconv geometry without S/D, at |vg| = 5 V: with and without the
    background dielectric (the gate's fringe path to the silicon outside the gate)."""
    proc = process.load(device)
    g = meshconv.geometry_2d(device)
    mesh = meshconv.selected_spec(device, 2)
    out = {"cox": _cox(proc)}
    for background in (True, False):
        xs = stack.build(proc, stack.cell(device, g), with_sd=False, background=background)
        cv = moscap2d.simulate(
            proc, g, vg=(-5.0, 5.0), with_sd=False, method="qs", mesh=mesh, structure=xs,
            mesh_file=OUT / f"nosd_{background}.msh",
        )  # fmt: skip
        out["background" if background else "neumann"] = _curve(cv)
    return out


def case_ac(device: str) -> dict:
    """The PDK cell with S/D: 1 MHz AC (Cgg, every Cxg) and QS at the same biases."""
    proc = process.load(device)
    g = meshconv.geometry_2d(device)
    mesh = meshconv.selected_spec(device, 2)
    vg = tuple(_pol(proc) * v + 0.0 for v in VG_AC)
    ac = moscap2d.simulate(
        proc, g, vg=vg, with_sd=True, method="ac", mesh=mesh, freq_hz=1e6,
        mesh_file=OUT / "ac.msh",
    )  # fmt: skip
    qs = moscap2d.simulate(
        proc, g, vg=vg, with_sd=True, method="qs", mesh=mesh, mesh_file=OUT / "qs.msh"
    )
    xs = stack.build(proc, stack.cell(device, g), with_sd=True)
    return {
        "ac": _curve(ac),
        "qs": _curve(qs),
        "contacts": sorted(xs.contacts),
        "non_gate": sorted(c for c in xs.contacts if c != stack.GATE),
        "polarity": proc.polarity,
    }


def case_sd(gid: str) -> dict:
    """The pfet cell ``gid`` at each source/drain peak, run as its record's runs were: through
    ``variant.run`` of experiments/sd-sensitivity (the calibrated values with the fitted poly
    length bias, the committed geometry, the same 21 biases and mesh). Per peak (its ``repr``, the
    record's key) the biases, the Cgg and the straggle."""
    import importlib.util

    path = Path(__file__).resolve().parents[2] / "experiments" / "sd-sensitivity" / "variant.py"
    spec = importlib.util.spec_from_file_location("sd_sensitivity_variant", path)
    variant = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(variant)
    out = {}
    for peak in variant.PEAKS:
        work = OUT / f"sd_{gid}_{peak!r}"
        work.mkdir(parents=True, exist_ok=True)
        d = variant.run(gid, peak, work)
        out[repr(peak)] = {"vg": d["vg"], "cgg_total_ff": d["cgg_total_ff"],
                           "sd_straggle_um": d["sd_straggle_um"]}  # fmt: skip
    return out


def _without(component, layer):
    """A flat copy of ``component`` without the polygons on ``layer``."""
    import gdsfactory as gf

    c = gf.Component()
    for lay in component.layers:
        if tuple(lay) == tuple(layer):
            continue
        for pts in component.get_polygons_points(layers=[lay]).values():
            for p in pts:
                c.add_polygon([tuple(xy) for xy in p], layer=lay)
    return c


# The calibrated 2D cells (results/tcad/moscap2d/<device>/calibrated/<geometry id>).
MOSCAP2D = Path(__file__).resolve().parents[2] / "results" / "tcad" / "moscap2d"
# The edge-sensitivity harness, whose bias<nm> variants widen the gate on their own (issue #189).
VARIANT_PY = Path(__file__).resolve().parents[2] / "experiments" / "edge-sensitivity" / "variant.py"


def _sd(xs, u, depth_um: float = 0.0):
    """The source/drain doping of ``xs`` along the surface at the u positions ``u`` (cm^-3)."""
    import numpy as np

    donors, acceptors = xs.doping[stack.BODY]
    profiles = donors if xs.polarity == "n" else acceptors
    u = np.asarray(u, float)
    return sum(p(u, np.full_like(u, depth_um)) for p in profiles)


def _poly_bias(proc, g, xs, biased) -> dict:
    """The poly bias (issue #189): the source/drain moves out with the gate's ends; the upper
    bound builds on every calibrated 2D cell; the edge-sensitivity harness's bias<nm> is the same
    cross-section as stack.build's, but for its l_um (the poly's length, not the drawn one)."""
    import importlib.util

    import numpy as np

    from gf180tcad.devices import DEVICES, geometry_id

    bias = biased.gate_u[1] - xs.gate_u[1]
    steps = np.linspace(-0.2, 0.2, 41)
    drain_moved = [list(_sd(biased, biased.gate_u[1] + steps)), list(_sd(xs, xs.gate_u[1] + steps))]
    source_moved = [
        list(_sd(biased, biased.gate_u[0] + steps)),
        list(_sd(xs, xs.gate_u[0] + steps)),
    ]
    name = process.TUNABLES_2D[0]
    hi = proc.params[name].bounds[1]
    by_id = {geometry_id(x): x for x in DEVICES[proc.device].geometries}
    at_bound = {}
    for path in sorted((MOSCAP2D / proc.device / "calibrated").iterdir()):
        top = stack.build(proc.with_values({name: hi}), stack.cell(proc.device, by_id[path.name]),
                          with_sd=True)  # fmt: skip
        at_bound[path.name] = top.poly_l_um
    spec = importlib.util.spec_from_file_location("edge_variant", VARIANT_PY)
    variant = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(variant)
    harness = variant.cross_section(proc, g, bias_um=bias, plugs=False)
    # across both gate ends of the biased cell
    u = np.concatenate([biased.gate_u[0] + steps, biased.gate_u[1] + steps])
    return {
        "bias_um": bias,
        "drain_moved": drain_moved,
        "source_moved": source_moved,
        "line_kept": biased.line == xs.line,
        "at_bound": at_bound,
        "bound_nm": hi,
        "harness": {
            # the two compute the gate ends in a different order, so they agree to rounding
            "gate_u": list(harness.gate_u),
            "biased_gate_u": list(biased.gate_u),
            "sd": [list(_sd(harness, u)), list(_sd(biased, u))],
            "same_rest": dataclasses.replace(harness, l_um=biased.l_um, gate_u=biased.gate_u)
            == biased,
            "l_um": harness.l_um,
        },
    }


def case_dualgate() -> dict:
    """stack.build accepts the cells and refuses them without Dualgate."""
    out = {}
    for device in process.DEVICES:
        proc = process.load(device)
        g = meshconv.geometry_2d(device)
        cell = stack.cell(device, g)
        xs = stack.build(proc, cell, with_sd=True)
        try:
            stack.build(proc, _without(cell, stack.DUALGATE), with_sd=True)
            refused = None
        except stack.DualgateMissing as e:
            refused = str(e)
        biased = stack.build(proc.with_values({"poly_bias_nm": 40.0}), cell, with_sd=True)
        p = proc.params["poly_bias_nm"]
        huge = dataclasses.replace(
            proc, params={**proc.params, "poly_bias_nm": dataclasses.replace(p, value=1e4)}
        )
        try:
            stack.build(huge, cell, with_sd=True)
            reaches = None
        except ValueError as e:
            reaches = str(e)
        out[device] = {
            **_poly_bias(proc, g, xs, biased),
            "l_um": xs.l_um,
            "w_um": xs.w_um,
            "gate_u": list(xs.gate_u),
            "poly_l_um": xs.poly_l_um,
            "length_um": xs.length_um,
            "contacts": sorted(xs.contacts),
            "refused": refused,
            "biased": {"l_um": biased.l_um, "gate_u": list(biased.gate_u),
                       "poly_l_um": biased.poly_l_um, "line": biased.line},
            "reaches": reaches,
        }  # fmt: skip
    return out


CASES = {
    **{f"uniform_{d}": (lambda d=d: case_uniform(d)) for d in process.DEVICES},
    **{f"nosd_{d}": (lambda d=d: case_nosd(d)) for d in process.DEVICES},
    **{f"ac_{d}": (lambda d=d: case_ac(d)) for d in process.DEVICES},
    "sd_pfet_05v0_lmin": lambda: case_sd("w10p0_l0p50"),
    "sd_pfet_05v0_l2": lambda: case_sd("w10p0_l2p00"),
    "dualgate": case_dualgate,
}


def main(case: str) -> None:
    data = CASES[case]()
    (OUT / f"{case}.json").write_text(json.dumps(data, sort_keys=True), encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv[1])
