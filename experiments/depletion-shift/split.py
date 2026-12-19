# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: a calibrated 2D cell at δ = 0 with only one of its source/drain parts, to
separate the doping from the contacts (issue #108).

    python3 experiments/depletion-shift/split.py DEVICE GID SPLIT OUT_DIR

variant.py's ``nobias`` cell (source and drain, poly as drawn) has both parts and its
``nosd+nobias`` cell neither. SPLIT keeps one:

- ``float``: the source/drain doping without their contacts, so the doped regions float;
- ``contacts``: the source/drain contacts without their doping, so they touch the body doping.

Each is swept as variant.py sweeps (``moscap2d.simulate`` with ``state_dir``, the mesh a 2D job
uses, the job's gate biases) and writes ``OUT_DIR/result.json`` in variant.py's form.
"""

import dataclasses
import json
import sys
import time
from pathlib import Path

from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad import stack as st
from gf180tcad.tcad.__main__ import geometry_of, job_vg, load_params

#: The splits, each as (with the source/drain doping, with their contacts).
SPLITS = {"float": (True, False), "contacts": (False, True)}


def cross_section(proc, device: str, gid: str, split: str) -> st.CrossSection:
    """The δ = 0 cell's cross-section with the source and drain (stack.build), less their
    contacts (``float``) or their doping (``contacts``, the doping of the cell without them)."""
    cell = st.cell(device, geometry_of(device, gid))
    xs = st.build(proc, cell, with_sd=True)
    if split == "float":
        drop = {st.SOURCE, st.DRAIN}
        regions = {xs.contacts[c] for c in drop}
        return dataclasses.replace(
            xs,
            contacts={c: r for c, r in xs.contacts.items() if c not in drop},
            levels={r: v for r, v in xs.levels.items() if r not in regions},
        )
    if split == "contacts":
        return dataclasses.replace(xs, doping=st.build(proc, cell, with_sd=False).doping)
    raise SystemExit(f"unknown split {split!r}")


def run(device: str, gid: str, split: str, out: Path) -> dict:
    proc, calibration_sha256 = load_params(device, "calibrated")
    if proc.values()["poly_bias_nm"] != 0.0:
        raise SystemExit(f"{device}: poly_bias_nm is {proc.values()['poly_bias_nm']}, not 0")
    xs = cross_section(proc, device, gid, split)
    t0 = time.monotonic()
    cv = moscap2d.simulate(proc, None, vg=job_vg(proc), with_sd=True, method="qs",
                           mesh=meshconv.selected_spec(device, 2), structure=xs,
                           mesh_file=out / "mesh.msh", state_dir=out / "state_qs",
                           log=lambda line: print(line, flush=True))  # fmt: skip
    d = moscap2d.to_dict(cv)
    sd_doping, sd_contacts = SPLITS[split]
    d.update(
        variant=split,
        gid=gid,
        with_bias=False,
        sd_doping=sd_doping,
        sd_contacts=sd_contacts,
        poly_bias_nm=0.0,
        calibration_sha256=calibration_sha256,
        edge_fit=None,
        elapsed_s=time.monotonic() - t0,
    )
    return d


if __name__ == "__main__":
    device, gid, split, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    d = run(device, gid, split, out)
    (out / "result.json").write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{device} {gid} {split}: done in {d['elapsed_s']:.0f} s", flush=True)
