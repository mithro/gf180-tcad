# SPDX-License-Identifier: Apache-2.0
"""Notice a doubling of the CI test suite's cost (issue #274).

A single CI run cannot show it: the same suite takes up to twice as long on one runner as on
another, so a time limit low enough to catch a doubling fails the slowest runs. This tool looks at
many runs instead. For each job of ``ci.yml`` that runs the test suite it takes the wall time of
the last successful runs on ``main``. It compares the median of the newest ``--recent`` runs with
the median of up to ``--baseline`` runs before them (at least ``--min-baseline``), and fails when
that ratio reaches ``--factor``. A median over several runs moves far less between runners than
one run does.

The defaults come from the 13 such runs of 2026-12-16 and 2026-12-17 (UTC). One run of
docs-tests took 6.6 to 11.4 min. Put in the worst order for this check, the seven slowest of those
runs after the six fastest, they give a ratio of 1.53 with no change. So ``--factor`` is 1.6. The
same 13 runs followed by seven doubled runs, the fastest seven doubled, give 1.72.

    uv run --no-project python -I tools/ci_cost.py check --repo OWNER/REPO
    uv run --no-project python -I tools/ci_cost.py check --durations FILE

``--durations`` reads a JSON file of ``{job: [seconds, ...]}``, oldest first, instead of the
GitHub API (``gh``); ``fetch`` writes such a file.
"""

from __future__ import annotations

import argparse
import json
import statistics
import subprocess
import sys
from datetime import datetime
from pathlib import Path

#: The jobs of ci.yml whose time is the test suite's: lint-test, and the four docs-tests jobs,
#: taken together as their longest (they run side by side).
SUITE_JOBS = ("lint-test", "docs-tests")


def _gh(*args: str) -> object:
    out = subprocess.run(["gh", *args], capture_output=True, text=True, check=True).stdout
    return json.loads(out)


def _seconds(job: dict) -> float:
    start, end = (datetime.fromisoformat(job[k])
                  for k in ("started_at", "completed_at"))  # fmt: skip
    return (end - start).total_seconds()


def fetch(repo: str, runs: int) -> dict[str, list[float]]:
    """The wall time in seconds of each suite job, over the last ``runs`` successful push runs of
    ci.yml on main, oldest first. A run whose suite jobs did not all succeed is left out."""
    listed = _gh("api", "-X", "GET", f"repos/{repo}/actions/workflows/ci.yml/runs",
                 "-f", "branch=main", "-f", "event=push", "-f", "status=success",
                 "-f", f"per_page={runs}")  # fmt: skip
    out: dict[str, list[float]] = {j: [] for j in SUITE_JOBS}
    for run in reversed(listed["workflow_runs"]):
        jobs = _gh("api", "-X", "GET", f"repos/{repo}/actions/runs/{run['id']}/jobs",
                   "-f", "per_page=100")["jobs"]  # fmt: skip
        times: dict[str, list[float]] = {j: [] for j in SUITE_JOBS}
        ok = True
        for job in jobs:
            name = job["name"].split(" (")[0]
            if name in times:
                ok &= job["conclusion"] == "success"
                times[name].append(_seconds(job))
        if ok and all(times.values()):
            for name, ts in times.items():
                out[name].append(max(ts))
    return out


def check(durations: dict[str, list[float]], *, recent: int, baseline: int, min_baseline: int,
          factor: float) -> list[str]:  # fmt: skip
    """One line per job: the medians and their ratio, and FAIL when the ratio reaches
    ``factor``. A job with fewer than ``recent + min_baseline`` runs is FAIL too: the check cannot
    be made, and a silent pass would hide that."""
    lines = []
    for job, ts in durations.items():
        if len(ts) < recent + min_baseline:
            lines.append(f"{job}: {len(ts)} runs, fewer than the {recent + min_baseline} the "
                         "check needs: FAIL")  # fmt: skip
            continue
        new = statistics.median(ts[-recent:])
        before = ts[:-recent][-baseline:]
        old = statistics.median(before)
        ratio = new / old
        verdict = "FAIL" if ratio >= factor else "ok"
        lines.append(f"{job}: median of the last {recent} runs {new / 60:.1f} min, of the "
                     f"{len(before)} before {old / 60:.1f} min, ratio {ratio:.2f}: {verdict}")  # fmt: skip
    return lines


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="tools/ci_cost.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "check"):
        p = sub.add_parser(name)
        p.add_argument("--repo", help="OWNER/REPO, for the GitHub API")
        p.add_argument("--runs", type=int, default=60, help="successful main runs to read")
    sub.choices["fetch"].add_argument("--out", type=Path, required=True)
    c = sub.choices["check"]
    c.add_argument("--durations", type=Path, help="a file written by fetch, instead of the API")
    c.add_argument("--recent", type=int, default=7)
    c.add_argument("--baseline", type=int, default=20)
    c.add_argument("--min-baseline", type=int, default=6)
    c.add_argument("--factor", type=float, default=1.6)
    a = ap.parse_args(argv)
    if a.cmd == "fetch" or a.durations is None:
        if not a.repo:
            ap.error("--repo is needed to read the GitHub API")
        data = fetch(a.repo, a.runs)
    else:
        data = json.loads(a.durations.read_text("utf-8"))
    if a.cmd == "fetch":
        a.out.write_text(json.dumps(data, indent=2) + "\n", "utf-8")
        print(f"wrote {a.out}: " + ", ".join(f"{j} {len(t)} runs" for j, t in data.items()))
        return 0
    lines = check(data, recent=a.recent, baseline=a.baseline, min_baseline=a.min_baseline,
                  factor=a.factor)  # fmt: skip
    print("\n".join(lines))
    return 1 if any(ln.endswith("FAIL") for ln in lines) else 0


if __name__ == "__main__":
    sys.exit(main())
