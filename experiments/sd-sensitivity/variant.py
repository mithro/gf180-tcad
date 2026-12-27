# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: the pfet's committed calibrated 2D cell at one source/drain peak, swept
QS (issue #203, plan 2026-11-16-2d-edge-poly-bias Task E3c).

    python3 experiments/sd-sensitivity/variant.py GID PEAK OUT_DIR

The cell is built as its 2D job builds it: the calibrated values with the fitted poly length bias
(:func:`gf180tcad.tcad.__main__.load_params_2d`), both source/drain parts, the mesh a 2D job uses.
Only the source/drain peak differs: ``stack.build`` gets ``sd_peak_cm3=PEAK``, which also sets the
vertical straggle so the junction stays at the process file's depth. It sweeps the 21 gate biases
of :data:`U_GRID` (u = polarity * Vg from -5 to +5 V in 0.5 V steps, from accumulation), the grid
of the 2D test driver's source/drain cases, and resumes from its saved points. It writes
``OUT_DIR/result.json``.
"""

import json
import sys
import time
from pathlib import Path

from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad import stack as st
from gf180tcad.tcad.__main__ import geometry_of, load_params_2d

#: The device: the source/drain peak is load-bearing for the pfet (issue #203).
DEVICE = "pfet_05v0"
#: The cells, by geometry id: the shortest calibrated gate and L = 2 um.
GIDS = ("w10p0_l0p50", "w10p0_l2p00")
#: The source/drain peaks (cm^-3): the process file's 1e20 and a factor of 2 either side.
PEAKS = (5e19, 1e20, 2e20)
#: The gate biases as u = polarity * Vg (V), from accumulation.
U_GRID = tuple(round(-5 + 0.5 * i, 10) for i in range(21))


def run(gid: str, peak: float, out: Path) -> dict:
    proc, calibration_sha256, edge_fit = load_params_2d(DEVICE, "calibrated")
    pol = 1.0 if proc.polarity == "n" else -1.0
    xs = st.build(proc, st.cell(DEVICE, geometry_of(DEVICE, gid)), with_sd=True,
                  sd_peak_cm3=peak)  # fmt: skip
    t0 = time.monotonic()
    cv = moscap2d.simulate(proc, None, vg=tuple(pol * u + 0.0 for u in U_GRID), with_sd=True,
                           method="qs", mesh=meshconv.selected_spec(DEVICE, 2), structure=xs,
                           mesh_file=out / "mesh.msh", state_dir=out / "state_qs",
                           log=lambda line: print(line, flush=True))  # fmt: skip
    d = moscap2d.to_dict(cv)
    d.update(
        gid=gid,
        sd_peak_cm3=peak,
        sd_straggle_um=xs.sd_straggle_um,
        poly_bias_nm=proc.values()["poly_bias_nm"],
        calibration_sha256=calibration_sha256,
        edge_fit=edge_fit,
        elapsed_s=time.monotonic() - t0,
    )
    return d


if __name__ == "__main__":
    gid, peak, out = sys.argv[1], float(sys.argv[2]), Path(sys.argv[3])
    d = run(gid, peak, out)
    (out / "result.json").write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{DEVICE} {gid} {peak!r}: done in {d['elapsed_s']:.0f} s", flush=True)
