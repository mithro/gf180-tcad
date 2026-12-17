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
        assert "ratio 1.53" in line


@pytest.mark.parametrize("order", ["as run", "fastest last"])
def test_a_doubled_suite_fails(order):
    """Seven runs of twice the fastest seven measured times after the measured runs (ratio 1.72
    as run), also when the measured runs come slowest first."""
    base = MEASURED if order == "as run" else sorted(MEASURED, reverse=True)
    doubled = sorted(2 * t for t in MEASURED)[:7]
    assert _verdict(base + doubled) == "FAIL"
    if order == "as run":
        (line,) = ci_cost.check({"docs-tests": base + doubled}, **DEFAULTS)
        assert "ratio 1.72" in line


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
