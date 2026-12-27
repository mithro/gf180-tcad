# SPDX-License-Identifier: Apache-2.0
"""Run the pfet source/drain-peak variants one after the other, each in the sandbox (issue #203).

    uv run --locked python experiments/sd-sensitivity/run.py WORKDIR GID PEAK...

GID is one of ``variant.GIDS`` and each PEAK one of ``variant.PEAKS`` (as written there, for
example ``5e+19``); both are checked before anything runs. On a clean checkout, with no other
16 GiB sandbox job running. Each peak is ``variant.py`` in the 2D results image (16 GiB, one CPU)
in ``WORKDIR/GID/PEAK``, which must be outside the repository. A peak whose ``result.json``
exists is skipped, and one that was cut off resumes from its saved points, only under the same
pins. Each run's ``pins.json`` holds the commit and the image; ``variant.log`` its output.
"""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

from gf180tcad import sandbox
from gf180tcad.sandbox import REPO_ROOT
from gf180tcad.tcad import image_ref
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

HERE = Path(__file__).resolve().parent


def _variant():
    """variant.py's constants, without its sandbox-only imports run (it is loaded, not run)."""
    spec = importlib.util.spec_from_file_location("sd_sensitivity_variant", HERE / "variant.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def check_args(gid: str, peaks: list[str]) -> str | None:
    """Why ``gid`` and ``peaks`` cannot run, or None when they can."""
    v = _variant()
    if gid not in v.GIDS:
        return f"unknown geometry {gid!r}; known: {', '.join(v.GIDS)}"
    known = [repr(p) for p in v.PEAKS]
    if not peaks:
        return f"no peak given; known: {', '.join(known)}"
    if bad := [p for p in peaks if p not in known]:
        return f"unknown peak {', '.join(bad)}; known: {', '.join(known)}"
    return None


def main(workdir: Path, gid: str, peaks: list[str]) -> int:
    if why := check_args(gid, peaks):
        print(why, file=sys.stderr)
        return 2
    git = ["git", "-C", str(REPO_ROOT)]
    if dirty := subprocess.run([*git, "status", "--porcelain"], capture_output=True, text=True,
                               check=True).stdout:  # fmt: skip
        print(f"the checkout has uncommitted changes:\n{dirty}", file=sys.stderr)
        return 2
    commit = subprocess.run([*git, "rev-parse", "HEAD"], capture_output=True, text=True,
                            check=True).stdout.strip()  # fmt: skip
    image = image_ref(job_image(2, None))
    for peak in peaks:
        work = workdir / gid / peak
        try:  # tools/sandbox-run's rules, checked before anything is written there
            sandbox.check_workdir(work.resolve())
        except ValueError as e:
            print(f"{peak}: {e}", file=sys.stderr)
            return 2
        if (work / "result.json").exists():
            print(f"{peak}: done already", flush=True)
            continue
        work.mkdir(parents=True, exist_ok=True)
        pins = {"commit": commit, "image": image, "gid": gid, "peak": peak}
        if (work / "pins.json").exists():
            before = json.loads((work / "pins.json").read_text("utf-8"))
            if before != pins:
                print(f"{peak}: began under other pins {before}; not resumed", file=sys.stderr)
                return 2
        (work / "pins.json").write_text(json.dumps(pins, indent=1, sort_keys=True) + "\n", "utf-8")
        cmd = ["python3", "/work/src/experiments/sd-sensitivity/variant.py", gid, peak, "/work/out"]
        argv = [str(REPO_ROOT / "tools" / "sandbox-run"), "--mem", JOB_MEM_2D, "--cpus",
                str(JOB_CPUS), "--image", image, "--workdir", str(work.resolve()), "--", *cmd]  # fmt: skip
        with (work / "variant.log").open("a", encoding="utf-8") as log:
            res = subprocess.run(argv, stdout=log, stderr=subprocess.STDOUT, check=False)
        print(f"{peak}: rc {res.returncode}", flush=True)
        if res.returncode:
            return res.returncode
    return 0


if __name__ == "__main__":
    if len(sys.argv) < 3:
        print(__doc__, file=sys.stderr)
        sys.exit(2)
    sys.exit(main(Path(sys.argv[1]), sys.argv[2], sys.argv[3:]))
