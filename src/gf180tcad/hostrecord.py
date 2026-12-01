# SPDX-License-Identifier: Apache-2.0
"""The host record of a SPICE reference run (issue #144): which CPU a byte-identical rerun of the
committed reference ran on.

The generator (:mod:`gf180tcad.reference`) replaces its output tree and must write the same bytes
on every host, so it cannot name the host. A maintainer who reruns the reference writes this record
by hand after the rerun, with ``python -m gf180tcad.hostrecord TREE``. It is written only when
every file of the rerun tree equals the committed manifest entry ``spice/<relpath>`` and the tree
holds every such entry, so the record never names a host whose run differed. A reproducer never
writes it, so ``python -m gf180tcad.manifest verify results/`` stays exact.

The record (``results/spice-host.json``) holds the run's start and end (UTC), the CPU model and
logical CPU count read from the host's ``/proc/cpuinfo``, the concurrent jobs, the number of files
compared and the commit the rerun ran at.
"""

from __future__ import annotations

import argparse
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from gf180tcad import manifest
from gf180tcad.sandbox import REPO_ROOT

#: The committed record.
RECORD = REPO_ROOT / "results" / "spice-host.json"
#: The manifest prefix of the SPICE reference tree.
PREFIX = "spice/"


def cpu_model(cpuinfo: str) -> str:
    """The first ``model name`` of a ``/proc/cpuinfo`` text; ValueError when there is none."""
    for line in cpuinfo.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "model name":
            return value.strip()
    raise ValueError("no 'model name' line in /proc/cpuinfo")


def check_tree(tree: Path, against: Path) -> int:
    """The number of files of ``tree``, all equal to their ``spice/`` manifest entries, with no
    entry missing; ValueError naming every difference otherwise."""
    bad = [f"{p}: {why}" for p, why in manifest.verify_files(tree, against, PREFIX)]
    want = {p for p in manifest._load(against) if p.startswith(PREFIX)}
    have = {PREFIX + p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()}
    bad += [f"{p}: missing from the rerun" for p in sorted(want - have)]
    if bad:
        raise ValueError(f"{tree} differs from {against}:\n" + "\n".join(bad))
    return len(have)


def record(tree: Path, *, against: Path, start: str, end: str, jobs: int, cpuinfo: str,
           commit: str) -> dict:  # fmt: skip
    """The host record of a rerun ``tree`` (see the module notes)."""
    files = check_tree(tree, against)
    return {
        "start_utc": start,
        "end_utc": end,
        "cpu_model": cpu_model(cpuinfo),
        "logical_cpus": sum(1 for ln in cpuinfo.splitlines() if ln.startswith("processor")),
        "jobs": jobs,
        "files_compared": files,
        "result": "byte-identical to results/MANIFEST.sha256 (spice/)",
        "commit": commit,
    }


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gf180tcad.hostrecord", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("tree", type=Path, help="the rerun's --out tree")
    ap.add_argument("--start", required=True, help="the run's start, UTC, ISO 8601")
    ap.add_argument("--end", required=True, help="the run's end, UTC, ISO 8601")
    ap.add_argument("--jobs", type=int, required=True, help="the run's --jobs")
    ap.add_argument("--manifest", type=Path, default=REPO_ROOT / "results" / "MANIFEST.sha256")
    ap.add_argument("--out", type=Path, default=RECORD)
    a = ap.parse_args(argv)
    commit = subprocess.run(["git", "-C", str(REPO_ROOT), "rev-parse", "HEAD"],
                            capture_output=True, text=True, check=True).stdout.strip()  # fmt: skip
    try:
        rec = record(a.tree, against=a.manifest, start=a.start, end=a.end, jobs=a.jobs,
                     cpuinfo=Path("/proc/cpuinfo").read_text("utf-8"), commit=commit)  # fmt: skip
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    a.out.write_text(json.dumps(rec, indent=2) + "\n", "utf-8")
    print(f"wrote {a.out} ({rec['cpu_model']}, {rec['files_compared']} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
