# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: one variant of a calibrated 2D MOS capacitor cell, swept QS over the
whole gate-bias grid, to find what moves its depletion crossing (issue #108).

    python3 experiments/depletion-shift/variant.py DEVICE GID VARIANT OUT_DIR

The committed calibrated 2D cell (``committed``) has the fitted poly length bias δ
(:mod:`gf180tcad.tcad.edgefit`) and the source/drain doping. VARIANT removes either or both:

- ``committed``: the cell as its 2D job builds it;
- ``nobias``: δ = 0, the poly as drawn;
- ``nosd``: no source/drain: stack.build without them draws neither their doping nor their
  contacts;
- ``nosd+nobias``: both.

Every variant is swept as a 2D job sweeps (``moscap2d.simulate`` with ``state_dir``, the mesh a 2D
job uses, the job's gate biases), so a cut-off run resumes. It writes ``OUT_DIR/result.json``.
"""

import json
import sys
import time
from pathlib import Path

from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad import stack as st
from gf180tcad.tcad.__main__ import geometry_of, job_vg, load_params, load_params_2d

#: The variants, each as (with the fitted bias, with the source/drain doping).
VARIANTS = {
    "committed": (True, True),
    "nobias": (False, True),
    "nosd": (True, False),
    "nosd+nobias": (False, False),
}


def run(device: str, gid: str, variant: str, out: Path) -> dict:
    with_bias, with_sd = VARIANTS[variant]
    if with_bias:
        proc, calibration_sha256, edge_fit = load_params_2d(device, "calibrated")
    else:
        proc, calibration_sha256 = load_params(device, "calibrated")
        edge_fit = None
    geometry = geometry_of(device, gid)
    xs = st.build(proc, st.cell(device, geometry), with_sd=with_sd)
    t0 = time.monotonic()
    cv = moscap2d.simulate(proc, None, vg=job_vg(proc), with_sd=with_sd, method="qs",
                           mesh=meshconv.selected_spec(device, 2), structure=xs,
                           mesh_file=out / "mesh.msh", state_dir=out / "state_qs",
                           log=lambda line: print(line, flush=True))  # fmt: skip
    d = moscap2d.to_dict(cv)
    d.update(
        variant=variant,
        gid=gid,
        with_bias=with_bias,
        with_sd=with_sd,
        poly_bias_nm=proc.values()["poly_bias_nm"],
        calibration_sha256=calibration_sha256,
        edge_fit=edge_fit,
        elapsed_s=time.monotonic() - t0,
    )
    return d


if __name__ == "__main__":
    device, gid, variant, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    d = run(device, gid, variant, out)
    (out / "result.json").write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{device} {gid} {variant}: done in {d['elapsed_s']:.0f} s", flush=True)
