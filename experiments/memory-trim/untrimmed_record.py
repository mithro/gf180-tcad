# SPDX-License-Identifier: Apache-2.0
"""Write the record of the untrimmed run of untrimmed.py (issue #261).

    uv run --locked python experiments/memory-trim/untrimmed_record.py LOG COMMIT RC OUT.json

LOG is the run's ``progress_qs.log``; COMMIT the commit it ran at; RC the exit status
untrimmed.py reported for the sandboxed job (137: the sandbox stopped it at its memory limit).
The record holds the resident memory after every point the job logged, checked to be points
1, 2, … with no trim, the memory limit, the node count of the mesh it built, the last bias
point's elapsed time and RC. Copy the log before anything removes the scratch directory.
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


def record(log: str, commit: str, rc: int) -> dict:
    points, limits, nodes, last_bias = [], set(), None, None
    for line in log.splitlines():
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
    if [p["point"] for p in points] != list(range(1, len(points) + 1)):
        raise ValueError("the logged points are not 1, 2, … in order")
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
        "last_bias": last_bias,
        "points": points,
    }


if __name__ == "__main__":
    log, commit, rc, out = sys.argv[1:5]
    rec = record(Path(log).read_text(encoding="utf-8"), commit, int(rc))
    Path(out).write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {out}: {len(rec['points'])} points, exit {rc}")
