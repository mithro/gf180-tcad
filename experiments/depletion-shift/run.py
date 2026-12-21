# SPDX-License-Identifier: Apache-2.0
"""Run variants of a calibrated 2D cell one after the other, each in the sandbox (issue #108).

    uv run --locked python experiments/depletion-shift/run.py WORKDIR DEVICE GID VARIANT...

On a clean checkout, with no other sandbox job running. Each variant is ``variant.py``
(``split.py`` for one of :data:`SPLITS`,
``doping.py`` for one of :data:`DOPING`, ``finer.py`` for a name ending in :data:`FINER`, which
sweeps the rest of the name on the next finer mesh level) in the 2D results image (16 GiB, one CPU), in
``WORKDIR/DEVICE/GID/VARIANT``, which must be outside the repository. A variant whose
``result.json`` exists is skipped, and one that was cut off resumes from its saved points, only
under the same pins. Each run's ``pins.json`` holds the commit and the image.
"""

import json
import subprocess
import sys
from pathlib import Path

from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import image_ref
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

#: split.py's variants (they run split.py; doping.py's run doping.py; every other name runs
#: variant.py).
SPLITS = ("float", "contacts")  # record.SPLITS
#: doping.py's variants (record.DOPING).
DOPING = ("peak-half", "peak-double", "depth-shallow", "depth-deep", "reach-half", "reach-double")
#: finer.py's suffix (record.FINER): ``VARIANT@finer`` sweeps VARIANT on the next finer mesh level.
FINER = "@finer"


def script(variant: str) -> str:
    """The experiment script ``variant`` runs: finer.py for a name ending in :data:`FINER`,
    split.py for one of :data:`SPLITS`, doping.py for one of :data:`DOPING`, else variant.py."""
    if variant.endswith(FINER):
        return "finer.py"
    if variant in SPLITS:
        return "split.py"
    return "doping.py" if variant in DOPING else "variant.py"


def main(workdir: Path, device: str, gid: str, variants: list[str]) -> int:
    git = ["git", "-C", str(REPO_ROOT)]
    if dirty := subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True,
                               check=True).stdout:  # fmt: skip
        print(f"the checkout has uncommitted changes:\n{dirty}", file=sys.stderr)
        return 2
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()  # fmt: skip
    image = image_ref(job_image(2, None))
    for variant in variants:
        work = workdir / device / gid / variant
        if (work / "result.json").exists():
            print(f"{variant}: done already", flush=True)
            continue
        work.mkdir(parents=True, exist_ok=True)
        pins = {"commit": commit, "image": image, "device": device, "gid": gid, "variant": variant}
        if (work / "pins.json").exists():
            before = json.loads((work / "pins.json").read_text("utf-8"))
            if before != pins:
                print(f"{variant}: began under other pins {before}; not resumed", file=sys.stderr)
                return 2
        (work / "pins.json").write_text(json.dumps(pins, indent=1, sort_keys=True) + "\n", "utf-8")
        cmd = ["python3", f"/work/src/experiments/depletion-shift/{script(variant)}", device, gid, variant,
               "/work/out"]  # fmt: skip
        argv = [str(REPO_ROOT / "tools" / "sandbox-run"), "--mem", JOB_MEM_2D, "--cpus",
                str(JOB_CPUS), "--image", image, "--workdir", str(work.resolve()), "--", *cmd]  # fmt: skip
        with (work / "variant.log").open("a", encoding="utf-8") as log:
            res = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, check=False)
        print(f"{variant}: rc {res.returncode}", flush=True)
        if res.returncode:
            return res.returncode
    return 0


if __name__ == "__main__":
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], sys.argv[3], sys.argv[4:]))
