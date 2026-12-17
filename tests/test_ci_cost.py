# SPDX-License-Identifier: Apache-2.0
"""tools/ci_cost.py: a doubling of the suite's cost fails; runner spread does not (issue #274)."""

import importlib.machinery
import importlib.util
import json
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
_loader = importlib.machinery.SourceFileLoader("ci_cost", str(ROOT / "tools" / "ci_cost.py"))
_spec = importlib.util.spec_from_loader(_loader.name, _loader)
ci_cost = importlib.util.module_from_spec(_spec)
_loader.exec_module(ci_cost)

#: The docs-tests wall times (s) of the 13 successful main runs of 2026-12-16 and 2026-12-17 UTC,
#: oldest first: the runner spread the defaults are chosen against.
MEASURED = [682, 665, 450, 664, 682, 442, 643, 511, 424, 423, 515, 397, 597]
#: The lint-test wall times (s) of the same 13 runs.
MEASURED_LINT = [643, 455, 383, 435, 477, 508, 449, 464, 654, 448, 582, 442, 599]
DEFAULTS = {"recent": 7, "baseline": 20, "min_baseline": 6, "factor": 1.6}


def _verdict(ts):
    (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS)
    return line.rsplit(" ", 1)[-1]


def test_the_measured_runs_pass():
    assert _verdict(MEASURED) == "ok"


@pytest.mark.parametrize("order", ["as run", "slowest last", "slowest first"])
def test_runner_spread_alone_never_fails(order):
    """The measured times in any order: the slowest seven last is the worst case (ratio 1.53)."""
    ts = {"as run": MEASURED, "slowest last": sorted(MEASURED),
          "slowest first": sorted(MEASURED, reverse=True)}[order]  # fmt: skip
    assert _verdict(ts) == "ok"
    if order == "slowest last":
        (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS)
        assert "ratio 1.53" in line and "ratio 1.29" in line


@pytest.mark.parametrize("order", ["as run", "fastest last"])
def test_a_doubled_suite_fails(order):
    """Seven runs of twice the fastest seven measured times after the measured runs (ratio 1.72
    as run), also when the measured runs come slowest first."""
    base = MEASURED if order == "as run" else sorted(MEASURED, reverse=True)
    doubled = sorted(2 * t for t in MEASURED)[:7]
    assert _verdict(base + doubled) == "FAIL"
    if order == "as run":
        (line,) = ci_cost.check({"docs-tests": base + doubled}, **DEFAULTS)
        assert line.count("ratio 1.72") == 2


def test_too_few_runs_fail_rather_than_pass():
    (line,) = ci_cost.check({"lint-test": MEASURED[:12]}, **DEFAULTS)
    assert line.endswith("FAIL") and "fewer than the 13" in line


def test_main_exit_status(tmp_path, capsys):
    path = tmp_path / "d.json"
    path.write_text(json.dumps({"lint-test": MEASURED, "docs-tests": MEASURED}), "utf-8")
    assert ci_cost.main(["check", "--durations", str(path)]) == 0
    path.write_text(json.dumps({"lint-test": MEASURED, "docs-tests": MEASURED + [2000] * 7}),
                    "utf-8")  # fmt: skip
    assert ci_cost.main(["check", "--durations", str(path)]) == 1
    assert "docs-tests:" in capsys.readouterr().out


def test_fetch_takes_the_longest_matrix_job_and_drops_failed_runs(monkeypatch):
    """docs-tests is the longest of its matrix jobs; a run with a failed suite job is left out;
    the runs come back oldest first."""

    def job(name, minutes, conclusion="success"):
        return {"name": name, "conclusion": conclusion, "started_at": "2026-12-17T00:00:00Z",
                "completed_at": f"2026-12-17T00:{minutes:02d}:00Z"}  # fmt: skip

    jobs = {
        1: [
            job("lint-test", 8),
            job("docs-tests (a)", 7),
            job("docs-tests (b)", 11),
            job("docs", 3),
        ],
        2: [job("lint-test", 9, "failure"), job("docs-tests (a)", 7)],
        3: [job("lint-test", 6), job("docs-tests (a)", 9)],
    }

    def gh(*args):
        if args[3].endswith("/runs"):
            return {"workflow_runs": [{"id": 3}, {"id": 2}, {"id": 1}]}  # newest first
        return {"jobs": jobs[int(args[3].split("/")[-2])]}

    monkeypatch.setattr(ci_cost, "_gh", gh)
    assert ci_cost.fetch("o/r", 3) == {"lint-test": [480.0, 360.0], "docs-tests": [660.0, 540.0]}


def test_the_command_line_defaults_separate_spread_from_a_doubling(tmp_path):
    """Through main with its own defaults: the worst order of the measured runs (ratio 1.53)
    passes, and seven doubled runs after them (ratio 1.72) fail."""
    path = tmp_path / "d.json"
    doubled = sorted(2 * t for t in MEASURED)[:7]
    for ts, status in ((sorted(MEASURED), 0), (MEASURED + doubled, 1)):
        path.write_text(json.dumps({"docs-tests": ts}), "utf-8")
        assert ci_cost.main(["check", "--durations", str(path)]) == status


def test_each_job_gets_the_full_baseline():
    """The second job's baseline is its own 20 runs, whatever the first job had: here only the
    full baseline shows the second job got ten times slower."""
    lines = ci_cost.check(
        {"lint-test": MEASURED, "docs-tests": [100.0] * 14 + [1000.0] * 13}, **DEFAULTS
    )
    assert lines[0].endswith("ok") and "of the 6 before" in lines[0]
    assert lines[1].endswith("FAIL") and "of the 20 before" in lines[1]


def test_a_slow_drift_fails_against_the_reference():
    """The suite slows by 2 % a run over 50 runs: the newest median and the one before move
    together (ratio 1.31), so only the committed reference shows the drift (2.49)."""
    ts = [515.0 * 1.02**i for i in range(50)]
    (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS)
    assert line.endswith("FAIL")
    ratio, drift = (float(part.split("ratio ")[1].split(":")[0].split(";")[0])
                    for part in line.split("reference"))  # fmt: skip
    assert ratio < DEFAULTS["factor"] <= drift
    assert (ratio, drift) == (1.31, 2.49)


def test_the_reference_is_the_median_of_the_measured_runs():
    assert ci_cost.REFERENCE["docs-tests"] == sorted(MEASURED)[6]
    assert ci_cost.REFERENCE["lint-test"] == sorted(MEASURED_LINT)[6]
    assert set(ci_cost.REFERENCE) == set(ci_cost.SUITE_JOBS)


def test_the_command_line_defaults_are_the_documented_ones():
    """7 newest runs, up to 20 before (at least 6), a ratio of 1.6: what CONTRIBUTING.md and the
    notes state, and what the measured margins were worked out for."""
    assert ci_cost.DEFAULTS == DEFAULTS
    a = ci_cost.parser().parse_args(["check", "--durations", "d.json"])
    assert {k: getattr(a, k) for k in DEFAULTS} == DEFAULTS


def test_runs_above_one_api_page_are_refused(tmp_path, monkeypatch):
    def no_api(*args):
        raise AssertionError("the cap let a fetch start")

    monkeypatch.setattr(ci_cost, "_gh", no_api)
    with pytest.raises(SystemExit):
        ci_cost.main(["fetch", "--repo", "o/r", "--runs", "101", "--out", str(tmp_path / "d")])


def test_a_gh_failure_shows_gh_s_message(monkeypatch):
    class Done:
        returncode, stdout, stderr = 1, "", "HTTP 403: Resource not accessible by integration\n"

    monkeypatch.setattr(ci_cost.subprocess, "run", lambda *a, **k: Done())
    with pytest.raises(RuntimeError, match="exited 1: HTTP 403: Resource not accessible"):
        ci_cost._gh("api", "x")


def test_a_job_without_a_reference_fails():
    (line,) = ci_cost.check({"other": MEASURED}, **DEFAULTS)
    assert line == "other: no reference median: FAIL"


def test_the_baseline_is_the_newest_runs_before_the_recent_ones():
    """30 runs before the newest 7: the baseline is the 20 just before them, not the oldest."""
    ts = [5000.0] * 10 + [515.0] * 20 + [515.0] * 7
    (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS)
    assert line.endswith("ok") and "ratio 1.00;" in line


def test_a_ratio_equal_to_the_factor_fails():
    ts = [500.0] * 6 + [800.0] * 7
    (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS, reference={"docs-tests": 1e9})
    assert "ratio 1.60;" in line and line.endswith("FAIL")


def test_fetch_drops_a_run_missing_a_suite_job(monkeypatch):
    """A run with no docs-tests job (skipped) is left out, not counted with lint-test alone."""

    def gh(*args):
        if args[3].endswith("/runs"):
            return {"workflow_runs": [{"id": 1}]}
        return {"jobs": [{"name": "lint-test", "conclusion": "success",
                          "started_at": "2026-12-17T00:00:00Z",
                          "completed_at": "2026-12-17T00:08:00Z"}]}  # fmt: skip

    monkeypatch.setattr(ci_cost, "_gh", gh)
    assert ci_cost.fetch("o/r", 1) == {"lint-test": [], "docs-tests": []}


@pytest.mark.parametrize("slower", [1.6, 2.0])
def test_after_a_raised_reference_the_window_check_fails_from_run_4_to_16(slower):
    """A deliberate slowdown with REFERENCE raised to match: the window comparison fails from the
    4th to the 16th run after the merge (as the module notes say), the reference one never."""
    reference = {"docs-tests": 515.0 * slower}
    red = []
    for n in range(1, 25):
        ts = [515.0] * 27 + [515.0 * slower] * n
        (line,) = ci_cost.check({"docs-tests": ts}, **DEFAULTS, reference=reference)
        if line.endswith("FAIL"):
            red.append(n)
    assert red == list(range(4, 17))
