# SPDX-License-Identifier: Apache-2.0
"""In-image driver of test_moscap2d.py's split/resume test: one ``moscap-job --dim 2`` step.

``python3 /work/src/tests/tcad/moscap2d_split_driver.py STEP DIR`` runs, in ``/work/out/DIR``,
the 2D job of the nfet Lmin cell (with S/D) on a small case: the start values, a coarse mesh
(``START[2].scaled(2, refine_grading=True)``), 5 QS biases and every 2nd of them for AC. STEP is

- ``both``, ``qs``, ``ac`` or ``combine``: :func:`gf180tcad.tcad.__main__.run_job_2d` with that
  method (the production code path);
- ``qs-interrupt`` / ``ac-interrupt``: that sweep, stopped by an exception after its 2nd point
  (:data:`gf180tcad.tcad.moscap2d.AFTER_POINT`), as a cut-off job would be;
- ``both-restart``, ``qs-restart``, ``ac-restart``: that method with the memory budget at 0
  (:data:`gf180tcad.tcad.jobmem.BUDGET_FRACTION`, :data:`~gf180tcad.tcad.jobmem.GROWTH_FRACTION`),
  so each sweep restarts in a fresh process after every point but its last. The restart is the
  production one, ``python -m gf180tcad.tcad moscap-job`` (issue #251):
  ``restart_site/sitecustomize.py``, put first on ``PYTHONPATH``, sets the small case up again
  in that process (:mod:`moscap2d_small_case`);
- ``mono``: the QS and AC sweeps in one ``sweep_cv`` call each (no per-point state), written to
  ``mono.json`` for the comparison with the per-point sweeps.
"""

import json
import os
import sys
from pathlib import Path

import moscap2d_small_case as small
from moscap2d_small_case import DEVICE, GID, SPEC, VG

from gf180tcad.tcad import __main__ as cli
from gf180tcad.tcad import moscap2d, process

small.apply()


class Interrupt(RuntimeError):
    pass


def main(step: str, sub: str) -> None:
    out = Path("/work/out") / sub
    out.mkdir(parents=True, exist_ok=True)
    if step.endswith("-restart"):
        small.apply(budget_zero=True)
        here = Path(__file__).resolve().parent
        path = [str(here / "restart_site"), str(here), os.environ.get("PYTHONPATH", "")]
        os.environ["PYTHONPATH"] = os.pathsep.join(p for p in path if p)
        os.environ[small.ENV] = "budget0"  # the restarted moscap-job sets the case up again
        cli.run_job_2d(DEVICE, "start", GID, out, method=step.split("-")[0])
        return
    if step.endswith("-interrupt"):
        seen = []

        def stop(i: int) -> None:
            seen.append(i)
            if len(seen) == 2:
                raise Interrupt(f"interrupted after point {i}")

        moscap2d.AFTER_POINT = stop
        try:
            cli.run_job_2d(DEVICE, "start", GID, out, method=step.split("-")[0])
        except Interrupt as e:
            print(e, flush=True)
            return
        raise RuntimeError("the sweep was not interrupted")
    if step == "mono":
        proc = process.load(DEVICE)
        g = cli.geometry_of(DEVICE, GID)
        res = {}
        for method, vg in (("qs", VG), ("ac", VG[::2])):
            cv = moscap2d.simulate(
                proc, g, vg=vg, with_sd=True, method=method, mesh=SPEC,
                freq_hz=moscap2d.AC_FREQ_HZ if method == "ac" else None,
                mesh_file=out / f"mono_{method}.msh",
            )  # fmt: skip
            res[method] = {
                "cgg": list(cv.cgg_ff_per_um),
                "cgx": {k: list(v) for k, v in cv.cgx.items()},
            }
        (out / "mono.json").write_text(json.dumps(res), encoding="utf-8")
        return
    cli.run_job_2d(DEVICE, "start", GID, out, method=step)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
