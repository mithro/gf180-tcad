# SPDX-License-Identifier: Apache-2.0
"""Put first on ``PYTHONPATH`` by experiments/memory-trim/untrimmed.py (issue #261).

The 2D sweep trims the heap after every point and restarts itself before its memory limit
(:mod:`gf180tcad.tcad.jobmem`). This turns both off in the sandboxed job, so its progress log
records the resident memory of an untrimmed sweep point by point, as the sweeps ran before
issue #233: ``trim`` finds no ``malloc_trim`` (the log says "trim unavailable") and no budget
is ever reached. It changes nothing unless the runner set ``GF180TCAD_UNTRIMMED=1``.
"""

import os

if os.environ.get("GF180TCAD_UNTRIMMED") == "1":
    from gf180tcad.tcad import jobmem

    jobmem._malloc_trim = lambda: None
    jobmem.BUDGET_FRACTION = jobmem.GROWTH_FRACTION = float("inf")
