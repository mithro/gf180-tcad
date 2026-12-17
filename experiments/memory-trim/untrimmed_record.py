# SPDX-License-Identifier: Apache-2.0
"""Write the record of the untrimmed run of untrimmed.py (issue #261).

    uv run --locked python experiments/memory-trim/untrimmed_record.py LOG COMMIT RC OUT.json [FIRST]

LOG is the run's ``progress_qs.log``; COMMIT the commit it ran at; RC the exit status
untrimmed.py reported for the sandboxed job (137: the sandbox stopped it at its memory limit).
The record holds the resident memory after every point the job logged, checked to be points
1, 2, … with no trim, the memory limit, the node count of the mesh it built, the last bias
point's elapsed time and RC. Copy the log before anything removes the scratch directory.

FIRST (issue #281) records only the points from FIRST on: the run resumed from the saved state
of points 1 to FIRST - 1 in a fresh process, whose log line ``resumed: points 0..FIRST-2 kept``
must be the last resume in LOG. The record then names FIRST, and its points start there.
"""

import json
import re
import sys
from pathlib import Path

SCHEMA = 1
DEVICE, PARAMS, GID = "nfet_05v0", "calibrated", "w10p0_l2p00"
COMMAND = "experiments/memory-trim/untrimmed.py (moscap-job --method qs, no trim, no restart)"
_POINT = re.compile(r"memory after point (\d+): rss (\d+) MiB, (.*?), limit (\d+) MiB$")
_MESH = re.compile(r"meshed: (\d+) nodes")
_BIAS = re.compile(r"qs bias (\d+)/(\d+) vg (\S+) V elapsed ([\d.]+) s")
_RESUMED = re.compile(r"resumed: points 0\.\.(\d+) kept")


def record(log: str, commit: str, rc: int, first: int = 1) -> dict:
    lines = log.splitlines()
    if first == 1 and any(_RESUMED.search(ln) for ln in lines):
        raise ValueError("the log has a resume: give FIRST to record one segment")
    if first > 1:
        resumes = [i for i, ln in enumerate(lines) if _RESUMED.search(ln)]
        if not resumes or int(_RESUMED.search(lines[resumes[-1]])[1]) != first - 2:
            raise ValueError(f"the log's last resume does not keep points 1 to {first - 1}")
        lines = lines[max(0, resumes[-1] - 1) :]  # the mesh line just before it, then on
    points, limits, nodes, last_bias = [], set(), None, None
    for line in lines:
        if m := _POINT.search(line):
            if m[3] != "trim unavailable":
                raise ValueError(f"a point was trimmed: {line!r}")
            points.append({"point": int(m[1]), "rss_mib": int(m[2])})
            limits.add(int(m[4]))
        elif m := _MESH.search(line):
            nodes = int(m[1])
        elif m := _BIAS.search(line):
            last_bias = {"point": int(m[1]), "of": int(m[2]), "vg": float(m[3]),
                         "elapsed_s": float(m[4])}  # fmt: skip
    if [p["point"] for p in points] != list(range(first, first + len(points))):
        raise ValueError(f"the logged points are not {first}, {first + 1}, … in order")
    (limit,) = limits
    if nodes is None or last_bias is None:
        raise ValueError("the log has no mesh line or no bias line")
    return {
        "schema": SCHEMA,
        "device": DEVICE,
        "params": PARAMS,
        "geometry": GID,
        "commit": commit,
        "command": COMMAND,
        "node_count": nodes,
        "limit_mib": limit,
        "exit_status": rc,
        "first_point": first,
        "last_bias": last_bias,
        "points": points,
    }


if __name__ == "__main__":
    log, commit, rc, out = sys.argv[1:5]
    first = int(sys.argv[5]) if len(sys.argv) > 5 else 1
    rec = record(Path(log).read_text(encoding="utf-8"), commit, int(rc), first)
    Path(out).write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}: {len(rec['points'])} points, exit {rc}")
