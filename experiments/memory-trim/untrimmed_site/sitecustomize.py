# SPDX-License-Identifier: Apache-2.0
"""Put first on ``PYTHONPATH`` by experiments/memory-trim/untrimmed.py (issue #261).

The 2D sweep trims the heap after every point and restarts itself before its memory limit
(:mod:`gf180tcad.tcad.jobmem`). This turns both off in the sandboxed job, so its progress log
records the resident memory of an untrimmed sweep point by point, as the sweeps ran before
issue #233: ``trim`` finds no ``malloc_trim`` (the log says "trim unavailable") and no budget
is ever reached. It changes nothing unless the runner set ``GF180TCAD_UNTRIMMED=1``.

Two more switches for issue #281, each off unless the runner sets it:

- ``GF180TCAD_NO_THP=1`` turns transparent huge pages off for the job
  (``prctl(PR_SET_THP_DISABLE)``, before the job allocates), and prints the kernel's
  ``THP_enabled`` line of the process to stderr, so the run's log shows it took effect;
- ``GF180TCAD_STOP_AFTER=N`` ends the job, exit status 0, once the memory after point N is
  logged.

Python's ``site`` catches an exception raised here and goes on, so a switch that cannot take
effect (a failed ``prctl``, an ``N`` below 1) ends the process itself, exit status 1, after saying
why on stderr.
"""

import ctypes
import os
import sys

#: ``PR_SET_THP_DISABLE`` of ``<linux/prctl.h>``.
PR_SET_THP_DISABLE = 41


def _fail(why: str) -> None:
    """End the process, exit status 1: ``site`` would catch an exception and run the job on."""
    print(f"sitecustomize: {why}", file=sys.stderr, flush=True)
    os._exit(1)


def thp_off_line(status: str) -> str:
    """The ``THP_enabled`` line of a ``/proc/<pid>/status`` text when it reads 0 (huge pages
    off); ValueError when the line is missing or reads anything else."""
    lines = [ln.strip() for ln in status.splitlines() if ln.startswith("THP_enabled")]
    if not lines:
        raise ValueError("no THP_enabled line in /proc/self/status")
    if lines[0].split() != ["THP_enabled:", "0"]:
        raise ValueError(f"huge pages still on after prctl: {lines[0]}")
    return lines[0]


def stop_point(value: str | None) -> int:
    """``GF180TCAD_STOP_AFTER`` as a point number: 0 when unset; ValueError unless it is a whole
    number of 1 or more."""
    if value is None:
        return 0
    try:
        stop = int(value)
    except ValueError:
        raise ValueError(f"GF180TCAD_STOP_AFTER must be a whole number, not {value!r}") from None
    if stop < 1:
        raise ValueError(f"GF180TCAD_STOP_AFTER must be 1 or more, not {stop}")
    return stop


if os.environ.get("GF180TCAD_NO_THP") == "1":
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0) != 0:
        _fail(f"prctl(PR_SET_THP_DISABLE) failed, errno {ctypes.get_errno()}")
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            print(thp_off_line(f.read()), file=sys.stderr)
    except (OSError, ValueError) as e:
        _fail(str(e))

if os.environ.get("GF180TCAD_UNTRIMMED") == "1":
    from gf180tcad.tcad import jobmem

    jobmem._malloc_trim = lambda: None
    jobmem.BUDGET_FRACTION = jobmem.GROWTH_FRACTION = float("inf")
    try:
        stop = stop_point(os.environ.get("GF180TCAD_STOP_AFTER"))
    except ValueError as e:
        _fail(str(e))
    if stop:
        _after_point = jobmem.after_point

        def _stop_after(index, last, log=None):
            _after_point(index, last, log)
            if index + 1 >= stop:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(0)

        jobmem.after_point = _stop_after
