# SPDX-License-Identifier: Apache-2.0
"""The host record of a SPICE reference rerun (issue #144): which CPU a byte-identical rerun of
the committed reference ran on.

The generator (:mod:`gf180tcad.reference`) replaces its output tree and must write the same bytes
on every host, so it cannot name the host. ``python -m gf180tcad.hostrecord --jobs N`` writes
this record instead: on a clean checkout it runs the whole reference into a scratch tree (never
``results/spice``), times the run itself, and writes ``results/spice-host.json`` only when every
file of that tree equals its committed manifest entry ``spice/<relpath>`` and no entry is
missing. ``make reproduce`` and ``spice-reference`` never call it, so a reproducer's run leaves
the record alone.

The record holds the run's start and end (UTC), the CPU model and logical CPU count read from
``/proc/cpuinfo`` of the host that ran it, the concurrent jobs, the number of files compared, the
commit, and the digest of the manifest's ``spice/`` entries it matched
(:func:`gf180tcad.treedigest.prefix_digest`), so a regenerated reference with a rewritten
manifest shows the record as stale.
"""

from __future__ import annotations

import argparse
import datetime
import json
import subprocess
import sys
from collections.abc import Sequence
from pathlib import Path

from gf180tcad import manifest, reference, treedigest
from gf180tcad.sandbox import REPO_ROOT

# The committed record (documented with :no-value: on the API page: it is a host path).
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


def manifest_digest(against: Path) -> dict:
    """The digest of the manifest's ``spice/`` entries (provenance left out, as in
    :func:`gf180tcad.treedigest.prefix_digest`)."""
    return treedigest.prefix_digest(manifest._load(against), PREFIX.rstrip("/"))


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
        "manifest_spice": manifest_digest(against),
        "commit": commit,
    }


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gf180tcad.hostrecord", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--jobs", type=int, required=True, help="concurrent jobs of the rerun")
    ap.add_argument("--scratch", type=Path, default=REPO_ROOT / "tmp" / "spice-host-rerun",
                    help="the rerun's tree, replaced; never under results/")  # fmt: skip
    ap.add_argument("--manifest", type=Path, default=REPO_ROOT / "results" / "MANIFEST.sha256")
    ap.add_argument("--out", type=Path, default=RECORD)
    a = ap.parse_args(argv)
    if a.scratch.resolve().is_relative_to((REPO_ROOT / "results").resolve()):
        ap.error(f"--scratch {a.scratch} is under results/: the rerun must not touch the reference")
    if dirty := _git("status", "--porcelain"):
        ap.error(f"the checkout has uncommitted changes, so the record's commit would not name the "
                 f"code that ran:\n{dirty}")  # fmt: skip
    commit = _git("rev-parse", "HEAD")
    start = _now()
    rc = reference.main(["spice-reference", "--engine", "both", "--jobs", str(a.jobs),
                         "--out", str(a.scratch)])  # fmt: skip
    end = _now()
    if rc:
        print(f"the rerun failed (rc {rc}); no record written", file=sys.stderr)
        return rc
    try:
        rec = record(a.scratch, against=a.manifest, start=start, end=end, jobs=a.jobs,
                     cpuinfo=Path("/proc/cpuinfo").read_text("utf-8"), commit=commit)  # fmt: skip
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    a.out.write_text(json.dumps(rec, indent=2) + "\n", "utf-8")
    print(f"wrote {a.out} ({rec['cpu_model']}, {rec['files_compared']} files, {start} to {end})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
