# SPDX-License-Identifier: Apache-2.0
"""The perimeter capacitance of a well edge, against the PDK's diode models.

    uv run --locked python experiments/hv-junction/edgecap.py results/hv-junction/edgecap.json

The PDK's diode models split a junction's capacitance into an area part (cj) and a perimeter
part (cjsw). The doping family of hvsite.py was fitted to the area part only, so the perimeter
part is a published value that the family was never set against. It is the only published
quantity of the well edge at low bias, and it depends on what lies beside the well: the
generated P-well of assumption A or the bare substrate of assumption B.

Each case is the plain 20 um termination of hvsite.section(), solved on the silicon under the
trench oxide. No current flows in reverse bias, so the electrons are at the well's potential
V and the holes at the substrate's 0 V, and Poisson's equation alone gives the charge. The
capacitance per length of edge is -q d(integral n)/dV; the same value from the holes is the
check MISMATCH records. The area part is the same solve on the column at the symmetry plane,
and the perimeter part is the rest:

    C_perimeter = C_section - C_area * EDGE

Above a deep N-well lies P silicon that the well's N-well contact ring walls in. Its holes
follow the well, so their charge does not change with the bias. The strip of that P silicon
between the ring and the well edge joins the substrate and is part of the perimeter.

The script runs on the host (numpy and scipy) in about four minutes per case at H = 0.02 um,
one case per process, and is deterministic. Units: cm, V, F/cm.
"""

from __future__ import annotations

import concurrent.futures
import hashlib
import json
import math
import pathlib
import sys

import hvsite
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.special import erfc

HERE = pathlib.Path(__file__).resolve().parent
Q, EPS, VT, NI, UM = 1.602176634e-19, 11.7 * 8.8541878128e-14, 0.025852, 1.0e10, 1e-4
#: The well edge's distance from the symmetry plane in hvsite.section() (um).
EDGE = 8.0
#: Mesh spacing around the edge (um), and the coarser one of the grid check.
H, H_CHECK = 0.02, 0.05
BIAS_V = (0.0, 1.0, 2.0, 3.0, 5.0, 10.0)
#: The perimeter capacitance of the PDK's diode models at 0 V (F/cm), its grading coefficient
#: and its junction potential (V): cjsw (cjp), mjsw and php of diode_nw2ps_06v0 and diode_dw2ps.
MODEL = {
    "nw": {"cjsw": 5.8719e-12, "mjsw": 0.21757, "php": 0.48991},
    "dnw": {"cjsw": 7.2369e-12, "mjsw": 0.19821, "php": 0.37806},
}
#: The corner models scale cjsw by this much each way (cjswa of diode_ff and diode_ss).
MODEL_CORNER = 0.1
_L, _D = {"deep_p_where": "dnw"}, {"deep_p_where": "blanket"}
#: Case name: well kind and process assumption, named as in predict.PROCESSES.
CASES = {
    f"{kind}|{name}": (kind, proc)
    for kind in ("nw", "dnw")
    for name, proc in (
        ("AL", {"pwell": "everywhere", **_L}), ("AD", {"pwell": "everywhere", **_D}),
        ("BL", {"pwell": "drawn", **_L}), ("BD", {"pwell": "drawn", **_D}),
    )
}  # fmt: skip


def grid(lo, hi, fine_lo, fine_hi, h_fine, h_coarse=0.25):
    """Points from lo to hi (um -> cm): h_fine inside the fine span, growing by 15 % outside."""
    pts = list(np.arange(fine_lo, fine_hi + h_fine / 2, h_fine))
    for sign, end in ((-1, lo), (1, hi)):
        x, h, out = (pts[0] if sign < 0 else pts[-1]), h_fine, []
        while (end - x) * sign > 1e-9:
            h = min(h * 1.15, h_coarse)
            x += sign * h
            if (end - x) * sign < h * 0.5:
                x = end
            out.append(x)
        pts = out[::-1] + pts if sign < 0 else pts + out
    return np.array(pts) * UM


def doping(p, x, y):
    """Donors minus acceptors on the tensor grid: structure.net_doping_expr in numpy."""
    xx, yy = np.meshgrid(x, y, indexing="ij")
    n = np.full(xx.shape, -p["sub"])
    for sign, boxes in ((1, p["wells"]), (-1, p.get("pfield", []))):
        for w in boxes:
            s2 = math.sqrt(2) * w["sx"] * UM
            lat = 0.5 * (erfc((xx - w["x1"] * UM) / s2) - erfc((xx - w["x0"] * UM) / s2))
            depth = np.exp(-0.5 * ((yy - w["rp"] * UM) / (w["sy"] * UM)) ** 2)
            n += sign * w["peak"] * depth * lat
    return n


class Solver:
    """Poisson's equation on a tensor grid, with no flux through any side."""

    def __init__(self, x, y, net, floating):
        dx, dy = np.diff(x), np.diff(y)
        cx, cy = np.zeros(len(x)), np.zeros(len(y))
        cx[:-1] += dx / 2
        cx[1:] += dx / 2
        cy[:-1] += dy / 2
        cy[1:] += dy / 2
        self.vol, self.net, self.floating = np.outer(cx, cy).ravel(), net.ravel(), floating.ravel()
        idx = np.arange(net.size).reshape(net.shape)
        g = np.concatenate([(EPS * cy[None, :] / dx[:, None]).ravel(),
                            (EPS * cx[:, None] / dy[None, :]).ravel()])  # fmt: skip
        i = np.concatenate([idx[:-1, :].ravel(), idx[:, :-1].ravel()])
        j = np.concatenate([idx[1:, :].ravel(), idx[:, 1:].ravel()])
        lap = sp.coo_matrix((np.tile(g, 2), (np.concatenate([i, j]), np.concatenate([j, i]))),
                            shape=(net.size, net.size))  # fmt: skip
        self.lap = (lap - sp.diags(np.asarray(lap.sum(axis=1)).ravel())).tocsc()
        self.psi = self.v = None

    def carriers(self, psi, v):
        n = NI * np.exp(np.clip((psi - v) / VT, -200, 200))
        p = NI * np.exp(np.clip((np.where(self.floating, v, 0.0) - psi) / VT, -200, 200))
        return n, p

    def solve(self, v, tol=1e-9):
        """Electron and hole charge per length (C/cm) at the reverse bias v."""
        net, moves = self.net, (self.net > 0) | self.floating
        if self.psi is None:  # charge-neutral start
            level = np.where(net > 0, 1.0, -1.0) * VT * np.log(np.maximum(np.abs(net), 1) / NI)
            psi = level + np.where(moves, v, 0.0)
        else:  # the N silicon and the walled-in P silicon move with the well
            psi = self.psi + np.where(moves, v - self.v, 0.0)
        for _ in range(200):
            n, p = self.carriers(psi, v)
            f = self.lap @ psi + Q * (p - n + net) * self.vol
            d = spl.spsolve((self.lap - sp.diags(Q * (p + n) / VT * self.vol)).tocsc(), -f)
            big = float(np.max(np.abs(d)))
            psi += np.sign(d) * VT * np.log1p(np.abs(d) / VT) if big > 2 * VT else d
            if big < tol:
                break
        else:
            raise RuntimeError(f"no convergence at {v} V (last step {big:.2e} V)")
        self.psi, self.v = psi, v
        n, p = self.carriers(psi, v)
        return -Q * float(np.sum(n * self.vol)), Q * float(np.sum(p * self.vol))


def capacitance(x, y, net, floating, volts=BIAS_V, dv=0.02):
    """C per length (F/cm) at each bias from the electrons, and the same from the holes."""
    s = Solver(x, y, net, floating)
    cn, cp = [], []
    for v in volts:
        (qn0, qp0), (qn1, qp1) = s.solve(v - dv), s.solve(v + dv)
        cn.append((qn1 - qn0) / (2 * dv))
        cp.append(-(qp1 - qp0) / (2 * dv))
    return np.array(cn), np.array(cp)


def section(kind, process, h):
    """The grid, net doping and walled-in P silicon of one case's section."""
    p = hvsite.section({"kind": kind, "term": 20.0}, {**hvsite.DEFAULT_PROCESS, **process})
    for box in p["wells"] + p["pfield"]:
        if box["peak"] >= 1e19:  # the contact implants lie above the trench oxide's floor
            box["peak"] = 0.0
    deep = 6.5 if kind == "dnw" or process["deep_p_where"] == "blanket" else 4.5
    x = grid(0.0, EDGE + 9.0, EDGE - 2.5, EDGE + 4.0, h)
    y = grid(hvsite.STI, 14.0, hvsite.STI, deep, h)
    xx, yy = np.meshgrid(x, y, indexing="ij")
    floating = np.zeros(xx.shape, bool)
    if kind == "dnw":  # above the deep N-well's peak, inside its N-well contact ring
        ring = (p["contacts"]["well"][0] - 0.3) * UM
        floating = (xx < ring) & (yy < hvsite.DEFAULT_PROCESS["dnw"][0]["rp"] * UM)
    return x, y, doping(p, x, y), floating


def area(kind, process, h=H):
    """The area capacitance at each bias (F/cm^2): the column at the symmetry plane."""
    _, y, net, floating = section(kind, process, h)
    c, _ = capacitance(np.array([0.0, UM]), y, np.repeat(net[:1], 2, axis=0),
                       np.repeat(floating[:1], 2, axis=0))  # fmt: skip
    return c / UM


def case(name, h=H):
    kind, process = CASES[name]
    x, y, net, floating = section(kind, process, h)
    cn, cp = capacitance(x, y, net, floating)
    ca = area(kind, process, h)
    m = MODEL[kind]
    model = m["cjsw"] / (1.0 + np.array(BIAS_V) / m["php"]) ** m["mjsw"]
    per = cn - ca * EDGE * UM
    return {
        "nodes": int(net.size),
        "mismatch": float(np.max(np.abs(cn - cp) / cn)),
        "area_f_cm2": [float(c) for c in ca],
        "perimeter_f_cm": [float(c) for c in per],
        "model_f_cm": [float(c) for c in model],
        "over_model": [float(c) for c in per / model],
    }


def pins() -> dict:
    return {
        f: hashlib.sha256((HERE / f).read_bytes()).hexdigest() for f in ("edgecap.py", "hvsite.py")
    }


if __name__ == "__main__":
    jobs = [(name, h) for h in (H, H_CHECK) for name in CASES]
    with concurrent.futures.ProcessPoolExecutor(max_workers=len(jobs)) as pool:
        got = list(pool.map(case, *zip(*jobs, strict=True)))
    doc = {"schema": 1, "model": MODEL, "model_corner": MODEL_CORNER, "pins": pins(),
           "edge_um": EDGE, "bias_v": list(BIAS_V), "h_um": H, "h_check_um": H_CHECK,
           "cases": dict(zip(CASES, got[: len(CASES)], strict=True)),
           "check": dict(zip(CASES, got[len(CASES) :], strict=True))}  # fmt: skip
    pathlib.Path(sys.argv[1]).write_text(json.dumps(doc, indent=1) + "\n")
    for name, row in doc["cases"].items():
        print(name, " ".join(f"{r:.3f}" for r in row["over_model"]))
