# SPDX-License-Identifier: Apache-2.0
"""Write the record of the trimmed rerun of the calibrated nfet L = 2 um cell (issue #233).

    uv run --locked python experiments/memory-trim/record.py POINTS JOB COMMIT OUT.json

POINTS is a text file with one line per QS point, ``<point> <rss MiB> <trim freed MiB>``, taken
from the job's ``memory after point`` progress lines (:func:`gf180tcad.tcad.jobmem.after_point`).
JOB is the job directory that ``--method combine-qs`` wrote. COMMIT is the commit the job ran
at. Beside OUT.json it copies the job's cv.csv as OUT.cv.csv, so the difference can be
checked from the repository. The record holds the points, the job's node count and mesh sha256, the memory limit, and
the largest relative difference of the job's capacitances from the committed cell's
(``results/tcad/moscap2d/<device>/<params>/<geometry>/cv.csv``), which the job reran.
"""

import json
import shutil
import sys
from pathlib import Path

from gf180tcad import io
from gf180tcad.tcad import moscap2d

SCHEMA = 1
DEVICE, PARAMS, GID = "nfet_05v0", "calibrated", "w10p0_l2p00"
LIMIT_MIB = 16 * 1024
COMMAND = (
    "python -m gf180tcad.tcad moscap --device nfet_05v0 --dim 2 --params calibrated "
    "--geometry w10p0_l2p00 --method qs --resume <scratch>, then --method combine-qs"
)
CAPACITANCES = ("c_per_area", "cgg_per_um", "cgg_total")


def points(path: Path) -> list[dict]:
    """The per-point readings of ``path``, checked to be points 1, 2, … in order."""
    rows = []
    for n, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        try:
            point, rss, freed = (int(x) for x in line.split())
        except ValueError:
            raise ValueError(f"{path}:{n}: not '<point> <rss MiB> <freed MiB>': {line!r}") from None
        rows.append({"point": point, "rss_mib": rss, "trim_freed_mib": freed})
    if [r["point"] for r in rows] != list(range(1, len(rows) + 1)):
        raise ValueError(f"{path}: the points are not 1 to {len(rows)} in order")
    return rows


def largest_difference(job: Path, committed: Path) -> float:
    """The largest relative difference of :data:`CAPACITANCES` between two cv.csv files with
    the same biases."""
    a, _ = io.read_csv(committed / moscap2d.CV_CSV)
    b, _ = io.read_csv(job / moscap2d.CV_CSV)
    if list(a["vg"]) != list(b["vg"]):
        raise ValueError("the two curves have different biases")
    worst = 0.0
    for k in CAPACITANCES:
        for x, y in zip(a[k], b[k], strict=True):
            if x != y:
                worst = max(worst, abs(x - y) / max(abs(x), abs(y)))
    return worst


def record(pts: Path, job: Path, commit: str, repo: Path) -> dict:
    meta = json.loads((job / moscap2d.META_JSON).read_text(encoding="utf-8"))
    committed = repo / "results" / "tcad" / "moscap2d" / DEVICE / PARAMS / GID
    return {
        "schema": SCHEMA,
        "device": DEVICE,
        "params": PARAMS,
        "geometry": GID,
        "commit": commit,
        "command": COMMAND,
        "node_count": meta["node_count"],
        "mesh_sha256": meta["mesh_sha256"],
        "resumed": meta["resumed"],
        "limit_mib": LIMIT_MIB,
        "points": points(pts),
        "largest_relative_difference": largest_difference(job, committed),
    }


if __name__ == "__main__":
    src, job, commit, out = sys.argv[1:5]
    repo = Path(__file__).resolve().parents[2]
    rec = record(Path(src), Path(job), commit, repo)
    Path(out).write_text(json.dumps(rec, indent=1) + "\n", encoding="utf-8")
    shutil.copyfile(Path(job) / moscap2d.CV_CSV, Path(out).with_suffix(".cv.csv"))
    print(f"wrote {out}: {len(rec['points'])} points")
