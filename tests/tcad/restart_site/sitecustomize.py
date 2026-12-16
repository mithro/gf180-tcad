# SPDX-License-Identifier: Apache-2.0
"""Put first on ``PYTHONPATH`` by tests/tcad/moscap2d_split_driver.py's ``-restart`` steps.

The production restart replaces the job with ``python -m gf180tcad.tcad moscap-job``
(:func:`gf180tcad.tcad.__main__._restart_sweep`). Python imports this module at start-up, so
that real command runs on the test's small case with the memory budget at 0 (issue #251).
It does nothing unless the driver set :data:`moscap2d_small_case.ENV`.
"""

import os

if os.environ.get("GF180TCAD_TEST_SMALL_CASE") == "budget0":
    import moscap2d_small_case

    moscap2d_small_case.apply(budget_zero=True)
