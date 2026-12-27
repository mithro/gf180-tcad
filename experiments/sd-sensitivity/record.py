# SPDX-License-Identifier: Apache-2.0
"""Write the record of the pfet source/drain-peak variants of one cell (issue #203).

    uv run --locked python experiments/sd-sensitivity/record.py WORKDIR GID OUT

It reads ``WORKDIR/GID/<peak>/result.json`` and ``pins.json`` (``run.py``'s) and writes ``OUT``
(``results/sd-sensitivity/pfet_05v0-<gid>.json``): for each peak its gate biases, its total Cgg
(fF) and its vertical straggle, and for the record what every run used, read from git at the
runs' commit (:func:`pins_at`). A record needs every peak of ``variant.PEAKS``, every run with the fitted
poly length bias, and all runs at one commit and one image. Then ``make manifest`` is to be run.
"""

import hashlib
import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from gf180tcad.sandbox import REPO_ROOT

#: The device of every record (variant.DEVICE).
DEVICE = "pfet_05v0"
HERE = Path(__file__).resolve().parent
#: The scripts a run used, as repository paths.
SCRIPTS = ("experiments/sd-sensitivity/variant.py", "experiments/sd-sensitivity/run.py")
#: The inputs a run read that its commit fixes, pinned by sha256 so a test can compare them with
#: the live files without git: the process file and the mesh a 2D job uses.
INPUTS = (
    f"data/process/{DEVICE}.toml",
    f"results/tcad/meshconv/moscap2d/{DEVICE}/selected.json",
)


def _at(commit: str, path: str) -> bytes:
    """The bytes of ``path`` at ``commit``."""
    return subprocess.run(["git", "show", f"{commit}:{path}"], cwd=REPO_ROOT, check=True,
                          capture_output=True).stdout  # fmt: skip


def pins_at(commit: str) -> dict:
    """What a run at ``commit`` used, read from git: the plugin commit, each script's and each
    input's sha256, and the 2D writer's generator_sha256 (the committed moscap2d provenance)."""
    tree = subprocess.run(["git", "ls-tree", commit, "third_party/gplugins"], cwd=REPO_ROOT,
                          check=True, capture_output=True, text=True).stdout.split()  # fmt: skip
    prov = json.loads(_at(commit, "results/tcad/moscap2d/provenance.json"))
    return {
        "gplugins_commit": tree[2],
        "generator_sha256": prov["generator_sha256"],
        "sha256": {p: hashlib.sha256(_at(commit, p)).hexdigest() for p in (*SCRIPTS, *INPUTS)},
    }


def _peaks() -> set[str]:
    """variant.PEAKS as run.py names them (repr), from the loaded, not run, variant.py."""
    spec = importlib.util.spec_from_file_location("sd_sensitivity_variant", HERE / "variant.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return {repr(p) for p in mod.PEAKS}


def main(workdir: Path, gid: str, out: Path) -> int:
    peaks, pins = {}, set()
    for run in sorted((workdir / gid).iterdir()):
        if not (run / "result.json").is_file():
            continue
        result = json.loads((run / "result.json").read_text("utf-8"))
        p = json.loads((run / "pins.json").read_text("utf-8"))
        if (result["gid"], repr(result["sd_peak_cm3"]), p["gid"], p["peak"]) != (
            gid, run.name, gid, run.name,
        ):  # fmt: skip
            print(f"{run}: its result or pins are of another run", file=sys.stderr)
            return 1
        if result["edge_fit"] is None:
            print(f"{run}: ran without the fitted poly length bias", file=sys.stderr)
            return 1
        pins.add((p["commit"], p["image"]))
        peaks[run.name] = {
            "vg": result["vg"],
            "cgg_total_ff": [c * result["w_um"] for c in result["cgg_ff_per_um"]],
            "sd_straggle_um": result["sd_straggle_um"],
            "poly_bias_nm": result["poly_bias_nm"],
            "calibration_sha256": result["calibration_sha256"],
            "edge_fit": result["edge_fit"],
        }
    if set(peaks) != (want := _peaks()):
        print(f"{workdir / gid} has the peaks {sorted(peaks)}; a record needs {sorted(want)}",
              file=sys.stderr)  # fmt: skip
        return 1
    if len(pins) != 1:
        print(f"the runs of {gid} have different commits or images: {sorted(pins)}",
              file=sys.stderr)  # fmt: skip
        return 1
    ((commit, image),) = pins
    record = {
        "device": DEVICE,
        "gid": gid,
        "params": "calibrated, with the fitted poly length bias",
        "commit": commit,
        "image": image,
        "pins": pins_at(commit),
        "peaks": peaks,
    }
    out.write_text(json.dumps(record, indent=1, sort_keys=True) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], Path(sys.argv[3])))
