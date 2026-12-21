# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: one variant of a 2D cell on the next finer mesh level (issue #108).

    python3 experiments/depletion-shift/finer.py DEVICE GID VARIANT@finer OUT_DIR

VARIANT is one of variant.py's, split.py's or doping.py's variants, and it is swept as that
script sweeps it, on the mesh-convergence study's level one finer than the selected one
(:func:`finer_spec`) in place of the selected one. Comparing the two shows whether the selected
mesh, chosen for the unchanged profile, also holds for the changed ones. It writes
``OUT_DIR/result.json`` in that script's form, with ``variant`` as ``VARIANT@finer`` and the
level's index under ``mesh_level``. It stops if the sweep's mesh is not the finer level's.
"""

import dataclasses
import json
import sys
from pathlib import Path

import doping
import split
import variant

from gf180tcad.tcad import meshconv

#: The suffix of a variant swept on the finer level.
SUFFIX = "@finer"


def finer_spec(device: str):
    """The 2D study's level one finer than ``device``'s selected one, and its index."""
    selected = meshconv.selected_spec(device, 2)
    specs = [meshconv.START[2].scaled(r, refine_grading=meshconv.REFINE_GRADING[2])
             for r in meshconv.levels(2)]  # fmt: skip
    if selected not in specs:
        raise SystemExit(f"{device}: the selected mesh {selected} is not a level of the study")
    level = specs.index(selected) + 1
    if level == len(specs):
        raise SystemExit(f"{device}: the selected mesh is the study's finest level")
    return specs[level], level


def base(name: str) -> str:
    """The variant ``name`` (``VARIANT@finer``) sweeps on the finer level."""
    if not name.endswith(SUFFIX):
        raise SystemExit(f"{name!r} does not end in {SUFFIX!r}")
    return name.removesuffix(SUFFIX)


def run(device: str, gid: str, name: str, out: Path) -> dict:
    which = base(name)
    spec, level = finer_spec(device)
    module = split if which in split.SPLITS else doping if which in doping.DOPING else variant
    if module is variant and which not in variant.VARIANTS:
        raise SystemExit(f"{which!r} is no variant of variant.py, split.py or doping.py")
    # the scripts read the mesh through meshconv.selected_spec; on this run it is the finer one
    module.meshconv = _Finer(spec)
    try:
        d = module.run(device, gid, which, out)
    finally:
        module.meshconv = meshconv
    if d["mesh"] != dataclasses.asdict(spec):
        raise SystemExit(f"{name}: swept on {d['mesh']}, not the finer level's {spec}")
    d.update(variant=name, mesh_level=level)
    return d


class _Finer:
    """meshconv as the scripts use it, with selected_spec giving the finer level's spec."""

    def __init__(self, spec):
        self.spec = spec

    def selected_spec(self, device: str, dim: int):
        if dim != 2:
            raise ValueError(f"dim must be 2, got {dim!r}")
        return self.spec


if __name__ == "__main__":
    device, gid, name, out = sys.argv[1], sys.argv[2], sys.argv[3], Path(sys.argv[4])
    d = run(device, gid, name, out)
    (out / "result.json").write_text(json.dumps(d, indent=1, sort_keys=True) + "\n", "utf-8")
    print(f"{device} {gid} {name}: done in {d['elapsed_s']:.0f} s", flush=True)
