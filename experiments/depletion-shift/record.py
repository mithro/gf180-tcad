# SPDX-License-Identifier: Apache-2.0
"""Write one cell's record from its variants' runs (issue #108).

    uv run --locked python experiments/depletion-shift/record.py WORKDIR DEVICE GID OUT.json

For every variant of ``WORKDIR/DEVICE/GID`` with a ``result.json``, the record holds its depletion
and inversion crossings and their shifts from the SPICE TT curve, computed by the validation's own
comparison (:func:`gf180tcad.calibrate.cv.compare`) on the target's grid, its C-V curve (``vg``,
``cgg_total_ff``, so the crossings can be computed again from the record) and its pins.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from gf180tcad.calibrate import cv as calcv
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import moscap2d, process
from gf180tcad.tcad.__main__ import geometry_of

#: The keys variant.py, split.py and doping.py add to moscap2d.to_dict's data (its with_sd is the
#: C-V's own field).
EXTRA = ("variant", "gid", "with_bias", "sd_doping", "sd_contacts", "poly_bias_nm", "calibration_sha256",
         "edge_fit", "elapsed_s", "doping_change", "mesh_level")  # fmt: skip


def crossings(device: str, gid: str, result: dict) -> dict:
    """The crossings and their shifts of one variant's ``result`` against the SPICE TT curve."""
    cv = moscap2d.from_dict({k: v for k, v in result.items() if k not in EXTRA})
    geometry = geometry_of(device, gid)
    target = calcv.load_target(device, geometry)
    total = [c * cv.w_um for c in cv.cgg_ff_per_um]
    polarity = 1 if process.load(device).polarity == "n" else -1
    comp, _ = calcv.compare(target, cv.vg, total, polarity)
    m = comp["metrics"]
    return {
        "u_dep_v": comp["tcad_crossings"]["u_dep"],
        "u_inv_v": comp["tcad_crossings"]["u_inv"],
        "dv_dep_v": m["dv_dep_v"],
        "dv_inv_v": m["dv_inv_v"],
        "spice_u_dep_v": comp["spice_regions"]["u_dep"],
        "spice_u_inv_v": comp["spice_regions"]["u_inv"],
    }


def _at(commit: str, path: str) -> bytes:
    """The bytes of ``path`` at ``commit``."""
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=REPO_ROOT, check=True,
                          capture_output=True).stdout  # fmt: skip


#: split.py's variants (run.py's SPLITS); every other variant ran variant.py.
SPLITS = ("float", "contacts")
#: doping.py's variants (run.py's DOPING).
DOPING = ("peak-half", "peak-double", "depth-shallow", "depth-deep", "reach-half", "reach-double")
#: finer.py's suffix (run.py's FINER).
FINER = "@finer"


def script(variant: str) -> str:
    """The experiment script ``variant`` ran: finer.py for a name ending in :data:`FINER`,
    split.py for a split, doping.py for a doping change, else variant.py."""
    if variant.endswith(FINER):
        return "finer.py"
    if variant in SPLITS:
        return "split.py"
    return "doping.py" if variant in DOPING else "variant.py"


def pins_at(commit: str, variant: str) -> dict:
    """What a run of ``variant`` at ``commit`` used, read from git: the plugin commit, its
    script's name and sha256 and the 2D writer's generator_sha256 (the committed moscap2d
    provenance). A finer.py run also pins the script finer.py ran the variant with
    (``base_script``, ``base_script_sha256``)."""
    tree = subprocess.run(["git", "ls-tree", commit, "third_party/gplugins"], cwd=REPO_ROOT,
                          check=True, capture_output=True, text=True).stdout.split()  # fmt: skip
    prov = json.loads(_at(commit, "results/tcad/moscap2d/provenance.json"))
    source = _at(commit, f"experiments/depletion-shift/{script(variant)}")
    out = {
        "gplugins_commit": tree[2],
        "script": script(variant),
        "script_sha256": hashlib.sha256(source).hexdigest(),
        "generator_sha256": prov["generator_sha256"],
    }
    if variant.endswith(FINER):
        base = script(variant.removesuffix(FINER))
        out["base_script"] = base
        out["base_script_sha256"] = hashlib.sha256(
            _at(commit, f"experiments/depletion-shift/{base}")
        ).hexdigest()
    return out


def main(workdir: Path, device: str, gid: str, out: Path) -> int:
    variants = {}
    for run in sorted((workdir / device / gid).iterdir()):
        if not (run / "result.json").is_file():
            continue
        result = json.loads((run / "result.json").read_text("utf-8"))
        if result["variant"] != run.name:
            print(f"{run}: result.json is of {result['variant']!r}", file=sys.stderr)
            return 1
        pins = json.loads((run / "pins.json").read_text("utf-8"))
        variants[run.name] = {
            **crossings(device, gid, result),
            **{k: result[k] for k in ("with_bias", "with_sd", "poly_bias_nm")},
            # variant.py's runs have both source/drain parts or neither
            "sd_doping": result.get("sd_doping", result["with_sd"]),
            "sd_contacts": result.get("sd_contacts", result["with_sd"]),
            "points": len(result["vg"]),
            "vg": result["vg"],
            "cgg_total_ff": [c * result["w_um"] for c in result["cgg_ff_per_um"]],
            "pins": {**pins, **pins_at(pins["commit"], run.name)},
            "calibration_sha256": result["calibration_sha256"],
            "edge_fit": result["edge_fit"],
            # doping.py's runs: the changed property, its factor and value, and the straggles
            **({"doping_change": result["doping_change"]} if "doping_change" in result else {}),
            # finer.py's runs: the mesh-convergence study's level they ran on, and its spec
            **(
                {"mesh_level": result["mesh_level"], "mesh": result["mesh"]}
                if "mesh_level" in result
                else {}
            ),
        }
    if not variants:
        print(f"no finished variant under {workdir / device / gid}", file=sys.stderr)
        return 1
    record = {"device": device, "gid": gid, "variants": variants}
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], sys.argv[3], Path(sys.argv[4])))
