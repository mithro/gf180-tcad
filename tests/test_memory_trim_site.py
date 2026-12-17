# SPDX-License-Identifier: Apache-2.0
"""experiments/memory-trim/untrimmed_site/sitecustomize.py: the switches of issue #281."""

import os
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SITE = ROOT / "experiments" / "memory-trim" / "untrimmed_site"


def _run(tmp_path: Path, script: str, **env: str) -> subprocess.CompletedProcess:
    path = tmp_path / "probe.py"
    path.write_text(script, encoding="utf-8")
    full = {**os.environ, "PYTHONPATH": f"{SITE}{os.pathsep}{ROOT / 'src'}", **env}
    return subprocess.run([sys.executable, str(path)], capture_output=True, text=True, env=full,
                          check=False, timeout=60)  # fmt: skip


def test_no_thp_turns_huge_pages_off_for_the_process(tmp_path):
    script = (
        "with open('/proc/self/status') as f:\n"
        "    print(next(ln.strip() for ln in f if ln.startswith('THP_enabled')))\n"
    )
    off = _run(tmp_path, script, GF180TCAD_NO_THP="1")
    assert off.returncode == 0, off.stderr
    assert off.stdout.split() == ["THP_enabled:", "0"]
    assert "THP_enabled:\t0" in off.stderr  # the job's own log line
    on = _run(tmp_path, script)
    assert on.stdout.split() == ["THP_enabled:", "1"]


def test_stop_after_ends_the_job_once_that_point_is_logged(tmp_path):
    """The logged readings run up to point 2, then the process ends with status 0."""
    script = (
        "from gf180tcad.tcad import jobmem\n"
        "for i in range(5):\n"
        "    jobmem.after_point(i, last=False, log=print)\n"
        "print('not stopped')\n"
    )
    res = _run(tmp_path, script, GF180TCAD_UNTRIMMED="1", GF180TCAD_STOP_AFTER="2")
    assert res.returncode == 0, res.stderr
    lines = [ln for ln in res.stdout.splitlines() if ln.startswith("memory after point")]
    assert [ln.split(":")[0] for ln in lines] == ["memory after point 1", "memory after point 2"]
    assert "trim unavailable" in lines[0] and "not stopped" not in res.stdout
