# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: time the first QS points of one 2D cell in double or extended precision
(issue #78, item 1).

    python3 experiments/precision-timing/job.py DEVICE GID double|extended POINTS IMAGE OUT_DIR

It runs the cell's QS sweep through the same path a 2D job takes
(:func:`gf180tcad.tcad.moscap2d.simulate` with ``state_dir``: each point its own ``sweep_cv``
call, its state saved and the heap trimmed after it), with calibrated parameters, source and
drain, at the mesh a 2D job uses, on the first ``POINTS`` gate biases. The plugin's ``sweep_cv``
is held to one precision: ``double`` also turns off the fallback to extended precision that a job
allows; ``extended`` solves every point in extended precision. The equilibrium solve that builds
the device is in extended precision in both.

Each point's time is the step between the elapsed times of its progress line and the one
before; the first point is left out, as its line also counts meshing and the equilibrium solve.
It writes ``OUT_DIR/record.json`` with the raw elapsed times, ``meshed_seconds`` (the time to
the job's ``meshed`` line, which comes after meshing and the equilibrium solve), each point's
seconds and Cgg per area, the image and the CPU.
"""

import itertools
import json
import platform
import sys
import time
from pathlib import Path

import gplugins.devsim as plugin

from gf180tcad.devices import DEVICES, geometry_id
from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad.__main__ import job_vg, load_params_2d

_REAL = plugin.sweep_cv


def _cpu_model() -> str:
    for line in Path("/proc/cpuinfo").read_text("utf-8").splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "model name":
            return value.strip()
    return platform.processor()


def run(device: str, gid: str, mode: str, points: int, image: str, out: Path) -> dict:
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
    meshed: list[float] = []

    def log(line: str) -> None:
        if " bias " in line and " elapsed " in line:
            elapsed.append(float(line.rsplit("elapsed ", 1)[1].split()[0]))
        elif "meshed:" in line:
            meshed.append(float(line.rsplit(", ", 1)[1].split()[0]))

    t0 = time.monotonic()
    res = moscap2d.simulate(proc, geometry, vg=vg, with_sd=True, method="qs",
                            mesh=meshconv.selected_spec(device, 2), mesh_file=out / "mesh.msh",
                            state_dir=out / "state_qs", log=log)  # fmt: skip
    return {
        "schema": 2,
        "device": device,
        "geometry": gid,
        "params": "calibrated",
        "calibration_sha256": calibration_sha256,
        "mode": mode,
        "points": points,
        "path": "simulate with state_dir (as a 2D job)",
        "image": image,
        "cpu_model": _cpu_model(),
        "vg": list(res.vg),
        "c_per_area_ff_um2": list(res.c_per_area_ff_um2),
        "meshed_seconds": meshed[0] if meshed else None,
        "elapsed_seconds": elapsed,
        "point_seconds": [b - a for a, b in itertools.pairwise(elapsed)],
        "total_seconds": time.monotonic() - t0,
    }


if __name__ == "__main__":
    device, gid, mode, points, image, out = sys.argv[1:7]
    rec = run(device, gid, mode, int(points), image, Path(out))
    Path(out, "record.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{mode}: {len(rec['point_seconds'])} points timed, total {rec['total_seconds']:.0f} s")
