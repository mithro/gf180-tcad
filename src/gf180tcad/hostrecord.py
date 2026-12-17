# SPDX-License-Identifier: Apache-2.0
"""The host records of reruns (issues #144, #249, #82): which CPU a byte-identical rerun of a
committed result ran on, and how long it took.

The generator (:mod:`gf180tcad.reference`) replaces its output tree and must write the same bytes
on every host, so it cannot name the host. ``python -m gf180tcad.hostrecord --jobs N`` writes
this record instead: on a clean checkout it runs the whole reference into a scratch tree (never
``results/spice``), times the run itself, and writes ``results/spice-host.json`` only when every
file of that tree equals its committed manifest entry ``spice/<relpath>`` and no entry is
missing. ``make reproduce`` and ``spice-reference`` never call it, so a reproducer's run leaves
the record alone.

``--kind tcad-quick`` does the same for the cross-checked TCAD subset that ``make
reproduce-quick`` runs (:repo:`tests/crosscheck_tcad_subset.txt`): it runs those jobs through
:repo:`tools/crosscheck-tcad-run` into a scratch tree, checks them as ``make reproduce-quick``
does (:func:`gf180tcad.manifest.verify_subset`, ``kind="tcad"``), and writes
:repo:`results/host-tcad-quick.json` (:data:`TCAD_QUICK_RECORD`) only when nothing differs. Its
minutes include pulling the meshes the mesh artefact jobs cut from the output cache.

The record holds the run's start and end (UTC), the CPU model and logical CPU count read from
``/proc/cpuinfo`` of the host that ran it, the concurrent jobs, the number of files compared, the
commit, and the digest of the manifest's ``spice/`` entries it matched
(:func:`gf180tcad.treedigest.prefix_digest`), so a regenerated reference with a rewritten
manifest shows the record as stale.
"""

from __future__ import annotations

import argparse
import datetime
import hashlib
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
# The committed record of the TCAD subset rerun (documented with :no-value:, a host path).
TCAD_QUICK_RECORD = REPO_ROOT / "results" / "host-tcad-quick.json"
#: The subset ``make reproduce-quick`` runs, as a repository path.
TCAD_SUBSET = "tests/crosscheck_tcad_subset.txt"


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


def subset_manifest_digest(against: Path, jobs: tuple[str, ...]) -> dict:
    """The manifest entries of the TCAD subset ``jobs``: every ``tcad/<job>/`` file and each
    tree's ``provenance.json``, counted and hashed (sha256 of the sorted ``<sha256>  <path>``
    lines). A restamp or a regenerated job changes it, so a stale record shows."""
    trees = {f"tcad/{t}/provenance.json" for t in manifest.tcad_trees(jobs)}
    want = manifest._load(against)
    keys = sorted(k for k in want if k in trees or any(k.startswith(f"tcad/{j}/") for j in jobs))
    text = "".join(f"{want[k]}  {k}\n" for k in keys)
    return {"files": len(keys), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def tcad_quick_record(tree: Path, *, against: Path, subset: Path, start: str, end: str,
                      cpuinfo: str, commit: str) -> dict:  # fmt: skip
    """The host record of a rerun of the TCAD ``subset`` into ``tree``: as :func:`record`, the
    files checked by :func:`gf180tcad.manifest.verify_subset` (``kind="tcad"``, prefix
    ``tcad/``); ValueError naming every difference otherwise. It names the subset's jobs and the
    sha256 of the subset file."""
    jobs = manifest.load_subset(subset, kind="tcad")
    bad = manifest.verify_subset(tree, against, "tcad/", jobs, full=manifest.full_jobs("tcad"),
                                 kind="tcad")  # fmt: skip
    if bad:
        raise ValueError(
            f"{tree} differs from {against}:\n" + "\n".join(f"{p}: {w}" for p, w in bad)
        )
    return {
        "start_utc": start,
        "end_utc": end,
        "cpu_model": cpu_model(cpuinfo),
        "logical_cpus": sum(1 for ln in cpuinfo.splitlines() if ln.startswith("processor")),
        "subset": TCAD_SUBSET,
        "subset_sha256": hashlib.sha256(subset.read_bytes()).hexdigest(),
        "jobs": list(jobs),
        "files_compared": len(manifest._scan(tree, against)),
        "result": "byte-identical to results/MANIFEST.sha256 (tcad/, the subset's jobs)",
        "manifest_subset": subset_manifest_digest(against, jobs),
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
    ap.add_argument("--kind", choices=("spice", "tcad-quick"), default="spice",
                    help="spice: the whole SPICE reference; tcad-quick: the TCAD subset of "
                    "make reproduce-quick")  # fmt: skip
    ap.add_argument("--jobs", type=int, help="spice: concurrent jobs of the rerun")
    ap.add_argument("--scratch", type=Path, default=None,
                    help="the rerun's tree, replaced; never under results/")  # fmt: skip
    ap.add_argument("--manifest", type=Path, default=REPO_ROOT / "results" / "MANIFEST.sha256")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    tcad = a.kind == "tcad-quick"
    if not tcad and a.jobs is None:
        ap.error("--kind spice needs --jobs")
    if tcad and a.jobs is not None:
        ap.error("--kind tcad-quick runs its jobs one at a time; --jobs is for --kind spice")
    a.scratch = a.scratch or REPO_ROOT / "tmp" / (
        "tcad-quick-host-rerun" if tcad else "spice-host-rerun"
    )
    a.out = a.out or (TCAD_QUICK_RECORD if tcad else RECORD)
    if a.scratch.resolve().is_relative_to((REPO_ROOT / "results").resolve()):
        ap.error(f"--scratch {a.scratch} is under results/: the rerun must not touch the reference")
    if dirty := _git("status", "--porcelain"):
        ap.error(f"the checkout has uncommitted changes, so the record's commit would not name the "
                 f"code that ran:\n{dirty}")  # fmt: skip
    commit = _git("rev-parse", "HEAD")
    start = _now()
    if tcad:
        rc = subprocess.run([sys.executable, str(REPO_ROOT / "tools" / "crosscheck-tcad-run"),
                             str(REPO_ROOT / TCAD_SUBSET), "--clean", "--out", str(a.scratch)],
                            cwd=REPO_ROOT, check=False).returncode  # fmt: skip
    else:
        rc = reference.main(["spice-reference", "--engine", "both", "--jobs", str(a.jobs),
                             "--out", str(a.scratch)])  # fmt: skip
    end = _now()
    if rc:
        print(f"the rerun failed (rc {rc}); no record written", file=sys.stderr)
        return rc
    cpuinfo = Path("/proc/cpuinfo").read_text("utf-8")
    try:
        if tcad:
            subset = REPO_ROOT / TCAD_SUBSET
            rec = tcad_quick_record(a.scratch, against=a.manifest, subset=subset, start=start,
                                    end=end, cpuinfo=cpuinfo, commit=commit)  # fmt: skip
        else:
            rec = record(a.scratch, against=a.manifest, start=start, end=end, jobs=a.jobs,
                         cpuinfo=cpuinfo, commit=commit)  # fmt: skip
    except ValueError as e:
        print(e, file=sys.stderr)
        return 1
    a.out.write_text(json.dumps(rec, indent=2) + "\n", "utf-8")
    print(f"wrote {a.out} ({rec['cpu_model']}, {rec['files_compared']} files, {start} to {end})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
