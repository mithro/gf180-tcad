# SPDX-License-Identifier: Apache-2.0
"""experiments/memory-trim/untrimmed_site/sitecustomize.py: the switches of issue #281."""

import os
import subprocess
import sys
from pathlib import Path

import pytest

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


def test_a_switch_that_cannot_take_effect_ends_the_job(tmp_path):
    """site catches an exception raised in sitecustomize and runs the job on, so a bad switch
    ends the process itself, exit status 1, before the job's code runs."""
    res = _run(tmp_path, "print('job ran')\n", GF180TCAD_UNTRIMMED="1", GF180TCAD_STOP_AFTER="-1")
    assert res.returncode == 1 and "job ran" not in res.stdout
    assert "GF180TCAD_STOP_AFTER must be 1 or more" in res.stderr


def _module(name: str):
    import importlib.util

    path = ROOT / "experiments" / "memory-trim" / f"{name}.py"
    spec = importlib.util.spec_from_file_location(f"memory_trim_{name}", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_runner_passes_the_switches_to_the_job():
    cmd = _module("untrimmed").command(no_thp=True, stop_after=45)
    env = cmd[1 : cmd.index("python3")]
    assert {"GF180TCAD_UNTRIMMED=1", "GF180TCAD_NO_THP=1", "GF180TCAD_STOP_AFTER=45"} <= set(env)
    plain = _module("untrimmed").command()
    assert not any("NO_THP" in a or "STOP_AFTER" in a for a in plain)


def test_the_runner_keeps_the_job_output(tmp_path):
    class Res:
        stdout, stderr = "out\n", "THP_enabled:\t0\n"

    path = _module("untrimmed").keep_output(tmp_path, Res())
    assert path.read_text("utf-8") == "--- stdout\nout\n--- stderr\nTHP_enabled:\t0\n"


def test_the_record_names_the_switches_and_checks_the_stop():
    rec = _module("untrimmed_record")
    log = "\n".join(
        ["q: meshed: 512591 nodes, t_ox 16 nm, L 2 um, 1 s"]
        + [line for n in (1, 2) for line in (
            f"q: qs bias {n}/201 vg -5.0 V elapsed {n}.0 s",
            f"q: memory after point {n}: rss {7000 + n} MiB, trim unavailable, limit 16384 MiB")]
    )  # fmt: skip
    r = rec.record(log, "c", 0, no_thp=True, stop_after=2)
    assert r["command"].endswith(" --no-thp --stop-after 2")
    with pytest.raises(ValueError, match="does not end at point 3"):
        rec.record(log, "c", 0, stop_after=3)


def test_the_thp_check_needs_the_line_to_read_0():
    site = _site()
    assert site.thp_off_line("Name:\tx\nTHP_enabled:\t0\n") == "THP_enabled:\t0"
    with pytest.raises(ValueError, match="still on"):
        site.thp_off_line("THP_enabled:\t1\n")
    with pytest.raises(ValueError, match="no THP_enabled line"):
        site.thp_off_line("Name:\tx\n")


@pytest.mark.parametrize("value", ["0", "-3", "4.5", "x", ""])
def test_a_stop_point_must_be_a_whole_number_of_1_or_more(value):
    with pytest.raises(ValueError, match="GF180TCAD_STOP_AFTER"):
        _site().stop_point(value)


def test_a_stop_point_unset_is_0_and_a_number_is_kept():
    assert _site().stop_point(None) == 0 and _site().stop_point("45") == 45


def test_a_stop_point_that_is_not_a_number_ends_the_job(tmp_path):
    res = _run(tmp_path, "print('job ran')\n", GF180TCAD_UNTRIMMED="1", GF180TCAD_STOP_AFTER="x")
    assert res.returncode == 1 and "job ran" not in res.stdout
    assert "must be a whole number" in res.stderr


def _site():
    """sitecustomize imported with no switch set, so it changes nothing."""
    import importlib.util

    for name in ("GF180TCAD_NO_THP", "GF180TCAD_UNTRIMMED", "GF180TCAD_STOP_AFTER"):
        assert name not in os.environ
    spec = importlib.util.spec_from_file_location("memory_trim_site", SITE / "sitecustomize.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_runner_reports_a_sandbox_that_ran_no_job(tmp_path, monkeypatch, capsys):
    """SandboxNotConfined carries no result: the runner says so, rc 1, and keeps no output."""
    from gf180tcad import sandbox

    runner = _module("untrimmed")

    def refused(*a, **k):
        raise sandbox.SandboxNotConfined("not confined")

    monkeypatch.setattr(runner.sandbox, "run", refused)
    monkeypatch.setattr(runner.subprocess, "run",
                        lambda *a, **k: subprocess.CompletedProcess(a, 0, "", ""))  # fmt: skip
    assert runner.main(tmp_path / "s") == 1
    assert "ran no job: not confined" in capsys.readouterr().out
    assert not (tmp_path / "s" / "job-output.log").exists()
