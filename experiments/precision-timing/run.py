# SPDX-License-Identifier: Apache-2.0
"""Time the first QS points of the nfet W 10 / L 0.6 um cell in double and in extended precision,
each precision twice, alternating, one run after the other in the sandbox (issue #78, item 1).

    uv run --locked python experiments/precision-timing/run.py SCRATCH

On a clean checkout, with no other sandbox job running. Each run is ``job.py`` in the 2D results
image (16 GiB, one CPU). It writes ``results/precision-timing/<mode>-<n>.json`` (n = 1, 2) with
the commit; then ``make manifest``.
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
#: The runs, in order: each precision twice, alternating, so a drift of the host shows.
RUNS = (("double", 1), ("extended", 1), ("double", 2), ("extended", 2))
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
    image = image_ref(job_image(2, None))
    OUT.mkdir(parents=True, exist_ok=True)
    for mode, n in RUNS:
        work = scratch / f"{mode}-{n}"
        if work.exists() and any(work.iterdir()):
            # a saved state there would be resumed, and its points not timed
            print(f"{work} is not empty: give an empty SCRATCH", file=sys.stderr)
            return 2
        work.mkdir(parents=True, exist_ok=True)
        cmd = ["python3", "/work/src/experiments/precision-timing/job.py", DEVICE, GID, mode,
               str(POINTS), image, "/work/out"]  # fmt: skip
        res = sandbox.run(cmd, out_dir=work, image=image, mem=JOB_MEM_2D, cpus=JOB_CPUS)
        print(res.stdout.strip().splitlines()[-1], flush=True)
        rec = json.loads((work / "record.json").read_text("utf-8"))
        rec["commit"] = commit
        rec["run"] = n
        (OUT / f"{mode}-{n}.json").write_text(json.dumps(rec, indent=1, sort_keys=True) + "\n",
                                             "utf-8")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1])))
