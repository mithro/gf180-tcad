# SPDX-License-Identifier: Apache-2.0
"""Inside the sandbox: mesh the W 10 / L 10 um cell and count its nodes and unknowns, without
solving (issues #78, #58).

    python3 experiments/long-cell-unknowns/job.py DEVICE OUT_DIR [default|selected]

``default`` meshes at ``MeshSpec.DEFAULT_2D`` (the 2D mesh-convergence study's start), ``selected``
at the spec a 2D job meshes at (``meshconv.selected_spec(device, 2)``).

It builds the cell as a 2D job does (:func:`gf180tcad.tcad.moscap2d.build_device`, calibrated
parameters, source and drain included) and stops where the plugin would set up the physics
(``DDComponent.from_device``). There it counts each region's nodes; DEVSIM keeps a region's own
copy of an interface node. The plugin's ``setup_physics`` solves the potential on every silicon
and oxide region, then adds electrons and holes on the silicon regions, so the Poisson stage has
one unknown per node of those regions, and drift-diffusion two more per silicon node (the
contacts' circuit unknowns aside). It writes ``OUT_DIR/DEVICE.json`` (default) or
``OUT_DIR/DEVICE-selected.json``.
"""

import dataclasses
import json
import sys
from pathlib import Path

import devsim
from gplugins.devsim.backends import devsim as backend

from gf180tcad.devices import DEVICES
from gf180tcad.tcad import meshconv, moscap2d
from gf180tcad.tcad import stack as stack_mod
from gf180tcad.tcad.__main__ import load_params_2d
from gf180tcad.tcad.mesh import MeshSpec

#: The cell: W = 10 um, L = 10 um.
W_UM, L_UM = 10.0, 10.0


class _Counted(Exception):
    """Raised once the regions are counted, so nothing is solved."""


#: The meshes the job can count at: the name the record gives, and the spec, by device.
MESHES = {
    "default": ("MeshSpec.DEFAULT_2D", lambda device: MeshSpec.DEFAULT_2D),
    "selected": (
        "meshconv.selected_spec(device, 2)",
        lambda device: meshconv.selected_spec(device, 2),
    ),
}


def count(device: str, out: Path, mesh: str = "default") -> dict:
    proc, calibration_sha256, edge_fit = load_params_2d(device, "calibrated")
    (geometry,) = [g for g in DEVICES[device].geometries if (g.w_um, g.l_um) == (W_UM, L_UM)]
    xs = stack_mod.build(proc, stack_mod.cell(device, geometry), with_sd=True)
    regions: dict[str, dict] = {}
    name, spec_of = MESHES[mesh]
    spec = spec_of(device)

    def counting(cls, *, device, region_classes, **kwargs):
        for region in devsim.get_region_list(device=device):
            nodes = len(devsim.get_node_model_values(device=device, region=region, name="x"))
            regions[region] = {"class": region_classes.get(region), "nodes": nodes}
        regions["_distinct_nodes"] = {"class": None, "nodes": moscap2d._node_count(device)}
        raise _Counted

    backend.DDComponent.from_device = classmethod(counting)
    try:
        moscap2d.build_device(xs, spec, mesh_file=out / "mesh.msh")
    except _Counted:
        pass
    distinct = regions.pop("_distinct_nodes")["nodes"]
    with_eq = [r for r in regions.values() if r["class"] in ("silicon", "oxide")]
    silicon = [r for r in regions.values() if r["class"] == "silicon"]
    poisson = sum(r["nodes"] for r in with_eq)
    return {
        "schema": 1,
        "device": device,
        "params": "calibrated",
        "geometry": {"w_um": W_UM, "l_um": L_UM},
        "with_sd": True,
        "mesh": name,
        "mesh_spec": dataclasses.asdict(spec),
        "calibration_sha256": calibration_sha256,
        "edge_fit": edge_fit is not None,
        "node_count": distinct,
        "regions": regions,
        "poisson_unknowns": poisson,
        "drift_diffusion_unknowns": poisson + 2 * sum(r["nodes"] for r in silicon),
    }


if __name__ == "__main__":
    device, out = sys.argv[1], Path(sys.argv[2])
    mesh = sys.argv[3] if len(sys.argv) > 3 else "default"
    rec = count(device, out, mesh)
    name = f"{device}.json" if mesh == "default" else f"{device}-{mesh}.json"
    (out / name).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", "utf-8")
    print(
        f"{device}: {rec['node_count']} nodes, {rec['poisson_unknowns']} Poisson and "
        f"{rec['drift_diffusion_unknowns']} drift-diffusion unknowns"
    )
