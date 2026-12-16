# SPDX-License-Identifier: Apache-2.0
"""The small case of the 2D split, resume and restart tests (tests/tcad/moscap2d_split_driver.py).

:func:`apply` sets it up by patching module attributes that the production code reads at call
time: the selected mesh (:func:`gf180tcad.tcad.meshconv.selected_spec`), the gate biases
(:data:`gf180tcad.tcad.process.CV_VG`, read by ``job_vg``) and the AC stride. It patches no name
of ``gf180tcad.tcad.__main__``, so it also works in a process started as
``python -m gf180tcad.tcad``, where that module runs as ``__main__`` (issue #251).
"""

from gf180tcad.tcad import jobmem, meshconv, moscap2d, process

DEVICE, GID = "nfet_05v0", "w10p0_l0p60"
SPEC = meshconv.START[2].scaled(2.0, refine_grading=True)
VG = (-5.0, -2.5, 0.0, 2.5, 5.0)
#: The environment variable that has restart_site/sitecustomize.py apply the small case, with
#: the memory budget at 0, in a restarted ``moscap-job`` process.
ENV = "GF180TCAD_TEST_SMALL_CASE"


def apply(budget_zero: bool = False) -> None:
    """Set up the small case; with ``budget_zero`` also put the memory budget at 0, so each
    sweep restarts after every point but its last."""
    meshconv.selected_spec = lambda device, dim: SPEC
    process.CV_VG = VG
    moscap2d.AC_STRIDE = 2
    if budget_zero:
        jobmem.BUDGET_FRACTION = jobmem.GROWTH_FRACTION = 0.0
