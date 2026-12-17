# SPDX-License-Identifier: Apache-2.0
"""Notice a doubling of the CI test suite's cost (issue #274).

A single CI run cannot show it: the same suite takes up to twice as long on one runner as on
another, so a time limit low enough to catch a doubling fails the slowest runs. This tool looks at
many runs instead. For each job of ``ci.yml`` that runs the test suite it takes the wall time of
the last successful runs on ``main``. It compares the median of the newest ``--recent`` runs with
the median of up to ``--baseline`` runs before them (at least ``--min-baseline``). It also
compares it with the job's committed :data:`REFERENCE` median. It fails when either ratio reaches
``--factor``. A median over several runs moves far less between runners than one run does.

The first comparison catches a sudden step. The second catches a slow drift, which moves the
runs before along with the newest and so never shows in the first. When the suite grows on
purpose, its pull request raises :data:`REFERENCE`, where review sees it. The first comparison
still fails from about the 4th to about the 16th run after the merge, until the slower runs fill
most of the runs before. When the suite gets faster, lowering :data:`REFERENCE` keeps the drift
check as tight.

The defaults come from the 13 such runs of 2026-12-16 and 2026-12-17 (UTC). One run of
docs-tests took 6.6 to 11.4 min. Put in the worst order for this check, the seven slowest of those
runs after the six fastest, they give a ratio of 1.53 with no change; the seven slowest against
the reference give 1.29. So ``--factor`` is 1.6. The same 13 runs followed by seven doubled runs,
the fastest seven doubled, give 1.72 against the runs before and against the reference.

Limits: those margins rest on 13 runs. A doubling measured against a baseline of only the slowest
runners can stay under 1.6 in the first comparison; the reference comparison still sees it. A
false alarm turns the scheduled run red and blocks nothing.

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
#: Each suite job's median wall time in seconds over the 13 successful main runs of 2026-12-16 and
#: 2026-12-17 UTC. A pull request that makes the suite slower on purpose raises it.
REFERENCE = {"lint-test": 464.0, "docs-tests": 515.0}
#: The defaults of ``check``: the newest runs, the most and the fewest runs before them, and the
#: ratio that fails (see the module notes for where they come from).
DEFAULTS = {"recent": 7, "baseline": 20, "min_baseline": 6, "factor": 1.6}
#: The most runs ``fetch`` reads: one page of the GitHub API.
MAX_RUNS = 100


def _gh(*args: str) -> object:
    res = subprocess.run(["gh", *args], capture_output=True, text=True, check=False)
    if res.returncode:
        # gh's own message (a rate limit, a missing permission) is the cause a red run needs
        raise RuntimeError(f"gh {' '.join(args)} exited {res.returncode}: {res.stderr.strip()}")
    return json.loads(res.stdout)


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
          factor: float, reference: dict[str, float] = REFERENCE) -> list[str]:  # fmt: skip
    """One line per job: the newest median against the runs before and against ``reference``,
    and FAIL when either ratio reaches ``factor``. A job with fewer than ``recent + min_baseline``
    runs, or with no reference, is FAIL too: the check cannot be made, and a silent pass would
    hide that."""
    lines = []
    for job, ts in durations.items():
        if job not in reference:
            lines.append(f"{job}: no reference median: FAIL")
            continue
        if len(ts) < recent + min_baseline:
            lines.append(f"{job}: {len(ts)} runs, fewer than the {recent + min_baseline} the "
                         "check needs: FAIL")  # fmt: skip
            continue
        new = statistics.median(ts[-recent:])
        before = ts[:-recent][-baseline:]
        old = statistics.median(before)
        ratio, drift = new / old, new / reference[job]
        verdict = "FAIL" if max(ratio, drift) >= factor else "ok"
        lines.append(f"{job}: median of the last {recent} runs {new / 60:.1f} min, of the "
                     f"{len(before)} before {old / 60:.1f} min, ratio {ratio:.2f}; reference "
                     f"{reference[job] / 60:.1f} min, ratio {drift:.2f}: {verdict}")  # fmt: skip
    return lines


def parser() -> argparse.ArgumentParser:
    """The command line: ``fetch`` and ``check``."""
    ap = argparse.ArgumentParser(prog="tools/ci_cost.py", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("fetch", "check"):
        p = sub.add_parser(name)
        p.add_argument("--repo", help="OWNER/REPO, for the GitHub API")
        p.add_argument("--runs", type=int, default=60,
                       help=f"successful main runs to read, at most {MAX_RUNS}")  # fmt: skip
    sub.choices["fetch"].add_argument("--out", type=Path, required=True)
    c = sub.choices["check"]
    c.add_argument("--durations", type=Path, help="a file written by fetch, instead of the API")
    c.add_argument("--recent", type=int, default=DEFAULTS["recent"])
    c.add_argument("--baseline", type=int, default=DEFAULTS["baseline"])
    c.add_argument("--min-baseline", type=int, default=DEFAULTS["min_baseline"])
    c.add_argument("--factor", type=float, default=DEFAULTS["factor"])
    return ap


def main(argv: list[str] | None = None) -> int:
    ap = parser()
    a = ap.parse_args(argv)
    if not 1 <= a.runs <= MAX_RUNS:
        ap.error(f"--runs must be 1 to {MAX_RUNS}, one page of the GitHub API")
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
