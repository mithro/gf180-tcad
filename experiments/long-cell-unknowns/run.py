# SPDX-License-Identifier: Apache-2.0
"""Count the nodes and unknowns of the W 10 / L 10 um cell of each device (issues #78, #58).

    uv run --locked python experiments/long-cell-unknowns/run.py SCRATCH [default|selected]

On a clean checkout, one device after the other, each in the sandbox (the 2D results image,
16 GiB, one CPU), runs ``job.py``, which meshes the cell and counts without solving: at
``MeshSpec.DEFAULT_2D`` (``default``) into ``results/long-cell-unknowns/<device>.json``, or at the
mesh a 2D job uses (``selected``) into ``<device>-selected.json``, each with the commit. Then
``make manifest`` is to be run.
"""

import json
import subprocess
import sys
from pathlib import Path

from gf180tcad import sandbox
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import image_ref
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

DEVICES = ("nfet_05v0", "pfet_05v0")
#: The committed records.
OUT = REPO_ROOT / "results" / "long-cell-unknowns"


def main(scratch: Path, mesh: str = "default") -> int:
    git = ["git", "-C", str(REPO_ROOT)]
    if dirty := subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True,
                               check=True).stdout:  # fmt: skip
        print(f"the checkout has uncommitted changes:\n{dirty}", file=sys.stderr)
        return 2
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    for device in DEVICES:
        work = scratch / mesh / device
        work.mkdir(parents=True, exist_ok=True)
        cmd = ["python3", "/work/src/experiments/long-cell-unknowns/job.py", device, "/work/out",
               mesh]  # fmt: skip
        name = f"{device}.json" if mesh == "default" else f"{device}-{mesh}.json"
        res = sandbox.run(cmd, out_dir=work, image=image_ref(job_image(2, None)),
                          mem=JOB_MEM_2D, cpus=JOB_CPUS)  # fmt: skip
        print(res.stdout.strip().splitlines()[-1])
        rec = json.loads((work / name).read_text("utf-8"))
        rec["commit"] = commit
        (OUT / name).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n",
                                            "utf-8")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), *sys.argv[2:3]))
