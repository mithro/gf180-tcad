# SPDX-License-Identifier: Apache-2.0
"""Time the first QS points of the nfet W 10 / L 0.6 um cell in double and in extended precision,
one after the other, each in the sandbox (issue #78, item 1).

    uv run --locked python experiments/precision-timing/run.py SCRATCH

On a clean checkout, with no other sandbox job running. It writes
``results/precision-timing/<device>-<gid>-<mode>.json`` with the commit; then ``make manifest``.
"""

import json
import subprocess
import sys
from pathlib import Path

from gf180tcad import sandbox
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import image_ref
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

DEVICE, GID, POINTS = "nfet_05v0", "w10p0_l0p60", 10
MODES = ("double", "extended")
#: The committed records.
OUT = REPO_ROOT / "results" / "precision-timing"


def main(scratch: Path) -> int:
    git = ["git", "-C", str(REPO_ROOT)]
    if dirty := subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True,
                               check=True).stdout:  # fmt: skip
        print(f"the checkout has uncommitted changes:\n{dirty}", file=sys.stderr)
        return 2
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()  # fmt: skip
    OUT.mkdir(parents=True, exist_ok=True)
    for mode in MODES:
        work = scratch / mode
        work.mkdir(parents=True, exist_ok=True)
        cmd = ["python3", "/work/src/experiments/precision-timing/job.py", DEVICE, GID, mode,
               str(POINTS), "/work/out"]  # fmt: skip
        res = sandbox.run(cmd, out_dir=work, image=image_ref(job_image(2, None)),
                          mem=JOB_MEM_2D, cpus=JOB_CPUS)  # fmt: skip
        print(res.stdout.strip().splitlines()[-1])
        name = f"{DEVICE}-{GID}-{mode}.json"
        rec = json.loads((work / name).read_text("utf-8"))
        rec["commit"] = commit
        (OUT / name).write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n", "utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
