# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: time the first QS points of one 2D cell in double or extended precision
(issue #78, item 1).

    python3 experiments/precision-timing/job.py DEVICE GID double|extended POINTS OUT_DIR

It runs the cell's QS sweep as a 2D job does (:func:`gf180tcad.tcad.moscap2d.simulate`,
calibrated parameters, source and drain, the mesh a 2D job uses) on the first ``POINTS`` gate
biases, with the plugin's ``sweep_cv`` held to one precision: ``double`` turns off the fallback
to extended precision that a job allows, ``extended`` solves every point in extended precision.
Each point's time is the step between the elapsed times of its progress line and the one
before; the first point is left out, as it starts from the equilibrium solve. It writes
``OUT_DIR/DEVICE-GID-MODE.json`` with each point's seconds and Cgg per area.
"""

import itertools
import json
import sys
import time
from pathlib import Path

import gplugins.devsim as plugin

from gf180tcad.devices import DEVICES, geometry_id
from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad.__main__ import job_vg, load_params_2d

_REAL = plugin.sweep_cv


def run(device: str, gid: str, mode: str, points: int, out: Path) -> dict:
    extended = {"double": False, "extended": True}[mode]

    def held(*args, **kwargs):
        kwargs["extended_precision"] = extended
        kwargs["precision_fallback"] = False
        return _REAL(*args, **kwargs)

    plugin.sweep_cv = held
    proc, calibration_sha256, _ = load_params_2d(device, "calibrated")
    (geometry,) = [g for g in DEVICES[device].geometries if geometry_id(g) == gid]
    vg = job_vg(proc)[:points]
    elapsed: list[float] = []

    def log(line: str) -> None:
        if " bias " in line and " elapsed " in line:
            elapsed.append(float(line.rsplit("elapsed ", 1)[1].split()[0]))

    t0 = time.monotonic()
    res = moscap2d.simulate(proc, geometry, vg=vg, with_sd=True, method="qs",
                            mesh=meshconv.selected_spec(device, 2), mesh_file=out / "mesh.msh",
                            log=log)  # fmt: skip
    return {
        "schema": 1,
        "device": device,
        "geometry": gid,
        "params": "calibrated",
        "calibration_sha256": calibration_sha256,
        "mode": mode,
        "points": points,
        "vg": list(res.vg),
        "c_per_area_ff_um2": list(res.c_per_area_ff_um2),
        "point_seconds": [b - a for a, b in itertools.pairwise(elapsed)],
        "total_seconds": time.monotonic() - t0,
    }


if __name__ == "__main__":
    device, gid, mode, points, out = (
        sys.argv[1],
        sys.argv[2],
        sys.argv[3],
        int(sys.argv[4]),
        Path(sys.argv[5]),
    )
    rec = run(device, gid, mode, points, out)
    (out / f"{device}-{gid}-{mode}.json").write_text(
        json.dumps(rec, indent=1, sort_keys=True) + "\n", "utf-8"
    )
    print(f"{mode}: {len(rec['point_seconds'])} points timed, total {rec['total_seconds']:.0f} s")
