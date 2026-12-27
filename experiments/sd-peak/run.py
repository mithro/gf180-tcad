# SPDX-License-Identifier: Apache-2.0
"""Record the pfet source/drain-peak runs of the 2D test driver (issue #203).

    uv run --locked python experiments/sd-peak/run.py SCRATCH [lmin|l2 ...]

On a clean checkout, one case after the other (a failed job raises :class:`gf180tcad.sandbox.SandboxError`), each in the sandbox (the image and the 16 GiB, one
CPU, that ``tests/tcad/test_moscap2d.py`` gives these cases), this runs
``tests/tcad/moscap2d_driver.py sd_pfet_05v0_<case>``. That driver case solves the pfet cell at
W = 10 um and the case's gate length (``lmin`` 0.5 um, ``l2`` 2 um) for the source/drain peaks
5e19, 1e20 and 2e20 cm^-3, each at 21 gate biases. The driver's JSON is written to
``results/sd-peak/pfet_05v0-<case>.json`` with the commit, the driver's sha256 and the image.
Then ``make manifest`` is to be run.
"""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

from gf180tcad import sandbox
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import TCAD_IMAGE
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D

#: The driver cases, by the name given on the command line.
CASES = {"lmin": "sd_pfet_05v0_lmin", "l2": "sd_pfet_05v0_l2"}
#: The driver, as a repository path.
DRIVER = "tests/tcad/moscap2d_driver.py"
#: The committed records.
OUT = REPO_ROOT / "results" / "sd-peak"


def main(scratch: Path, names: list[str]) -> int:
    git = ["git", "-C", str(REPO_ROOT)]
    if dirty := subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True,
                               check=True).stdout:  # fmt: skip
        print(f"the checkout has uncommitted changes:\n{dirty}", file=sys.stderr)
        return 2
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()  # fmt: skip
    driver_sha256 = hashlib.sha256((REPO_ROOT / DRIVER).read_bytes()).hexdigest()
    OUT.mkdir(parents=True, exist_ok=True)
    for name in names or list(CASES):
        case = CASES[name]
        work = scratch / name
        work.mkdir(parents=True, exist_ok=True)
        res = sandbox.run(["python3", f"/work/src/{DRIVER}", case], out_dir=work,
                          image=TCAD_IMAGE, mem=JOB_MEM_2D, cpus=JOB_CPUS)  # fmt: skip
        print(f"{case}: done, {len(res.stdout)} bytes of output", flush=True)
        curves = json.loads((work / f"{case}.json").read_text("utf-8"))
        rec = {"case": case, "commit": commit, "driver": DRIVER, "driver_sha256": driver_sha256,
               "image": TCAD_IMAGE, "mem": JOB_MEM_2D, "peaks": curves}  # fmt: skip
        (OUT / f"pfet_05v0-{name}.json").write_text(json.dumps(rec, indent=1, sort_keys=True)
                                                    + "\n", "utf-8")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2:]))
