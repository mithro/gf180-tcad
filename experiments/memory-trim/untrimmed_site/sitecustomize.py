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
"""

import ctypes
import os
import sys

#: ``PR_SET_THP_DISABLE`` of ``<linux/prctl.h>``.
PR_SET_THP_DISABLE = 41

if os.environ.get("GF180TCAD_NO_THP") == "1":
    if ctypes.CDLL(None, use_errno=True).prctl(PR_SET_THP_DISABLE, 1, 0, 0, 0) != 0:
        raise OSError(ctypes.get_errno(), "prctl(PR_SET_THP_DISABLE) failed")
    with open("/proc/self/status", encoding="ascii") as f:
        print(next(ln.strip() for ln in f if ln.startswith("THP_enabled")), file=sys.stderr)

if os.environ.get("GF180TCAD_UNTRIMMED") == "1":
    from gf180tcad.tcad import jobmem

    jobmem._malloc_trim = lambda: None
    jobmem.BUDGET_FRACTION = jobmem.GROWTH_FRACTION = float("inf")
    if stop := int(os.environ.get("GF180TCAD_STOP_AFTER", "0")):
        _after_point = jobmem.after_point

        def _stop_after(index, last, log=None):
            _after_point(index, last, log)
            if index + 1 >= stop:
                sys.stdout.flush()
                sys.stderr.flush()
                os._exit(0)

        jobmem.after_point = _stop_after
