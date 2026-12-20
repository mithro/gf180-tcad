# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: a calibrated 2D cell at δ = 0 with its source/drain doping changed in one
property, to find which part of the doping carries the depletion shift (issue #108).

    python3 experiments/depletion-shift/doping.py DEVICE GID VARIANT OUT_DIR

variant.py's ``nobias`` cell (source and drain, poly as drawn) is the reference: the
Gaussian profile of the process file, peak ``sd_peak_cm3`` at the surface, falling to the body
doping at the junction depth ``xj_um``, with a lateral straggle of
:data:`gf180tcad.tcad.stack.LATERAL_STRAGGLE_RATIO` times the vertical one under the poly edge.
Each VARIANT changes one of those three and keeps the other two:

- ``peak-half`` and ``peak-double``: the peak times 1/2 or 2 (the junction depth kept, so the
  vertical straggle follows);
- ``depth-shallow`` and ``depth-deep``: the junction depth times 3/4 or 5/4 (the peak kept);
- ``reach-half`` and ``reach-double``: the lateral straggle ratio times 1/2 or 2, how far the
  doping reaches under the gate (the vertical profile kept).

Each is swept as variant.py sweeps (``moscap2d.simulate`` with ``state_dir``, the mesh a 2D job
uses, the job's gate biases) and writes ``OUT_DIR/result.json`` in variant.py's form, with the
changed property and its value under ``doping_change``.
"""

import dataclasses
import json
import sys
import time
from pathlib import Path

from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad import stack as st
from gf180tcad.tcad.__main__ import geometry_of, job_vg, load_params

#: The variants: the property each changes and the factor on its process-file value.
DOPING = {
    "peak-half": ("sd_peak_cm3", 0.5),
    "peak-double": ("sd_peak_cm3", 2.0),
    "depth-shallow": ("xj_um", 0.75),
    "depth-deep": ("xj_um", 1.25),
    "reach-half": ("lateral_straggle_ratio", 0.5),
    "reach-double": ("lateral_straggle_ratio", 2.0),
}


def changed(proc, variant: str):
    """The process description and the lateral straggle ratio of ``variant``, and the changed
    property's value: the peak as ``stack.build``'s override, the junction depth in a copy of
    the process description (it is a fixed parameter, which ``with_values`` refuses), the
    ratio as the stack module's constant."""
    name, factor = DOPING[variant]
    ratio = st.LATERAL_STRAGGLE_RATIO
    peak = proc.values()["sd_peak_cm3"]
    if name == "sd_peak_cm3":
        peak *= factor
        return proc, ratio, peak, peak
    if name == "xj_um":
        p = proc.params["xj_um"]
        params = {**proc.params, "xj_um": dataclasses.replace(p, value=p.value * factor)}
        return dataclasses.replace(proc, params=params), ratio, peak, p.value * factor
    ratio *= factor
    return proc, ratio, peak, ratio


def run(device: str, gid: str, variant: str, out: Path) -> dict:
    proc, calibration_sha256 = load_params(device, "calibrated")
    if proc.values()["poly_bias_nm"] != 0.0:
        raise SystemExit(f"{device}: poly_bias_nm is {proc.values()['poly_bias_nm']}, not 0")
    proc, ratio, peak, value = changed(proc, variant)
    st.LATERAL_STRAGGLE_RATIO = ratio  # read by stack's doping at build time
    xs = st.build(proc, st.cell(device, geometry_of(device, gid)), with_sd=True, sd_peak_cm3=peak)
    t0 = time.monotonic()
    cv = moscap2d.simulate(proc, None, vg=job_vg(proc), with_sd=True, method="qs",
                           mesh=meshconv.selected_spec(device, 2), structure=xs,
                           mesh_file=out / "mesh.msh", state_dir=out / "state_qs",
                           log=lambda line: print(line, flush=True))  # fmt: skip
    d = moscap2d.to_dict(cv)
    name, factor = DOPING[variant]
    d.update(
        variant=variant,
        gid=gid,
        with_bias=False,
        sd_doping=True,
        sd_contacts=True,
        doping_change={"property": name, "factor": factor, "value": value},
        poly_bias_nm=0.0,
        calibration_sha256=calibration_sha256,
        edge_fit=None,
        elapsed_s=time.monotonic() - t0,
    )
    return d


if __name__ == "__main__":
    device, gid, variant, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    d = run(device, gid, variant, out)
    (out / "result.json").write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{device} {gid} {variant}: done in {d['elapsed_s']:.0f} s", flush=True)
