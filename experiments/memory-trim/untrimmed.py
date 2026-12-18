# SPDX-License-Identifier: Apache-2.0
"""Run the calibrated nfet L = 2 um cell's QS sweep untrimmed, in the sandbox (issue #261).

    uv run --locked python experiments/memory-trim/untrimmed.py SCRATCH [--no-thp] [--stop-after N]

It runs the same ``moscap-job`` the cell's ``--method qs`` step runs (the 2D results image, 16 GiB,
one CPU), with ``untrimmed_site/sitecustomize.py`` first on ``PYTHONPATH`` so that the job
neither trims its heap nor restarts. Its progress log, ``SCRATCH/progress_qs.log``, records the
resident memory after every point until the job finishes or the sandbox stops it. The stop
is reported with its exit status, not raised: 137 is a kill, at the memory limit when the last
logged reading is next to it. The record is then written by
``untrimmed_record.py``. Run it on a clean checkout and nothing else beside it.

``--no-thp`` turns transparent huge pages off for the job, and ``--stop-after N`` ends it after
point N (issue #281; ``untrimmed_site/sitecustomize.py``). The job's own output, where
``--no-thp`` prints the process's ``THP_enabled`` line, is kept as ``SCRATCH/job-output.log``.
"""

import subprocess
import sys
from pathlib import Path

from gf180tcad import sandbox
from gf180tcad.tcad import image_ref
from gf180tcad.tcad.__main__ import JOB_CPUS, JOB_MEM_2D, job_image

DEVICE, PARAMS, GID = "nfet_05v0", "calibrated", "w10p0_l2p00"
SITE = "/work/src/experiments/memory-trim/untrimmed_site"


def command(no_thp: bool = False, stop_after: int = 0) -> list[str]:
    """The sandboxed command: the cell's ``moscap-job --method qs`` with the site first on
    ``PYTHONPATH`` (``/work/src/src`` is what sandbox-run puts there)."""
    switches = [*(["GF180TCAD_NO_THP=1"] if no_thp else []),
                *([f"GF180TCAD_STOP_AFTER={stop_after}"] if stop_after else [])]  # fmt: skip
    return [
        "env", "GF180TCAD_UNTRIMMED=1", *switches, f"PYTHONPATH={SITE}:/work/src/src",
        "python3", "-m", "gf180tcad.tcad", "moscap-job", "--device", DEVICE, "--dim", "2",
        "--params", PARAMS, "--out", "/work/out", "--geometry", GID, "--method", "qs",
    ]  # fmt: skip


def main(scratch: Path, no_thp: bool = False, stop_after: int = 0) -> int:
    head = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                          check=True).stdout  # fmt: skip
    if head:
        print(f"the checkout has uncommitted changes:\n{head}", file=sys.stderr)
        return 2
    scratch.mkdir(parents=True, exist_ok=True)
    print(f"progress in {scratch / 'progress_qs.log'}", flush=True)
    try:
        res = sandbox.run(command(no_thp, stop_after), out_dir=scratch,
                          image=image_ref(job_image(2, None)), mem=JOB_MEM_2D,
                          cpus=JOB_CPUS)  # fmt: skip
        print(f"the sweep finished (rc {res.returncode})")
    except sandbox.SandboxError as e:
        res = e.result
        if res is None:  # no job ran (sandbox.SandboxNotConfined): nothing to keep
            print(f"the sandbox ran no job: {e}")
            return 1
        print(
            f"the sandbox stopped the job (rc {res.returncode}); 137 is a kill, at the "
            "memory limit when the last logged rss is next to it"
        )
    keep_output(scratch, res)
    return 0


def keep_output(scratch: Path, res) -> Path:
    """Write the job's stdout and stderr to ``scratch/job-output.log``: the sandbox removes the
    container, and with it the only other copy."""
    path = scratch / "job-output.log"
    path.write_text(f"--- stdout\n{res.stdout or ''}--- stderr\n{res.stderr or ''}", "utf-8")
    return path


if __name__ == "__main__":
    import argparse

    ap = argparse.ArgumentParser(prog="experiments/memory-trim/untrimmed.py")
    ap.add_argument("scratch", type=Path)
    ap.add_argument("--no-thp", action="store_true", help="transparent huge pages off (#281)")
    ap.add_argument("--stop-after", type=int, default=0, help="end after this point (#281)")
    a = ap.parse_args()
    sys.exit(main(a.scratch, a.no_thp, a.stop_after))
