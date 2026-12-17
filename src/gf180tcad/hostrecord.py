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

``--kind calibration`` (issue #75) runs ``make tcad-calibrate``'s two 1D calibrations
(:data:`CALIBRATION_DEVICES`) into a scratch tree, one device after the other and each timed,
checks every file against its manifest entry under :data:`CALIBRATION_PREFIX` with none missing,
and writes :repo:`results/host-calibration.json` (:data:`CALIBRATION_RECORD`) only when nothing
differs. ``--kind validation`` does the same for ``make tcad-validate``'s two 1D validations
(:data:`VALIDATION_DEVICES`, :data:`VALIDATION_PREFIX`) and writes
:repo:`results/host-validation.json` (:data:`VALIDATION_RECORD`).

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

from gf180tcad import manifest, reference, scratchpath, treedigest
from gf180tcad.sandbox import REPO_ROOT

# The committed record (documented with :no-value: on the API page: it is a host path).
RECORD = REPO_ROOT / "results" / "spice-host.json"
#: The manifest prefix of the SPICE reference tree.
PREFIX = "spice/"
# The committed record of the TCAD subset rerun (documented with :no-value:, a host path).
TCAD_QUICK_RECORD = REPO_ROOT / "results" / "host-tcad-quick.json"
# The committed record of the calibration rerun (documented with :no-value:, a host path).
CALIBRATION_RECORD = REPO_ROOT / "results" / "host-calibration.json"
#: The manifest prefix of the calibration tree.
CALIBRATION_PREFIX = "tcad/calibration/"
#: The devices ``make tcad-calibrate`` fits, in its order.
CALIBRATION_DEVICES = ("nfet_05v0", "pfet_05v0")
# The committed record of the validation rerun (documented with :no-value:, a host path).
VALIDATION_RECORD = REPO_ROOT / "results" / "host-validation.json"
#: The manifest prefix of the validation tree.
VALIDATION_PREFIX = "tcad/validation/"
#: The devices ``make tcad-validate`` checks, in its order.
VALIDATION_DEVICES = ("nfet_05v0", "pfet_05v0")
#: The per-device 1D trees with a host record: kind to the ``gf180tcad.calibrate`` subcommand,
#: the manifest prefix, the devices in ``make``'s order, and the suffixes of each device's files.
DEVICE_TREES = {
    "calibration": ("run", CALIBRATION_PREFIX, CALIBRATION_DEVICES, (".json", ".result.json")),
    "validation": ("validate", VALIDATION_PREFIX, VALIDATION_DEVICES, (".json",)),
}
#: The subset ``make reproduce-quick`` runs, as a repository path.
TCAD_SUBSET = "tests/crosscheck_tcad_subset.txt"


def cpu_model(cpuinfo: str) -> str:
    """The first ``model name`` of a ``/proc/cpuinfo`` text; ValueError when there is none."""
    for line in cpuinfo.splitlines():
        key, sep, value = line.partition(":")
        if sep and key.strip() == "model name":
            return value.strip()
    raise ValueError("no 'model name' line in /proc/cpuinfo")


def check_tree(tree: Path, against: Path, prefix: str = PREFIX) -> int:
    """The number of files of ``tree``, all equal to their manifest entries under ``prefix``
    (the SPICE reference's ``spice/`` by default), with no entry missing; ValueError naming
    every difference otherwise."""
    bad = [f"{p}: {why}" for p, why in manifest.verify_files(tree, against, prefix)]
    want = {p for p in manifest._load(against) if p.startswith(prefix)}
    have = {prefix + p.relative_to(tree).as_posix() for p in tree.rglob("*") if p.is_file()}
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


def calibration_manifest_digest(against: Path, prefix: str = CALIBRATION_PREFIX) -> dict:
    """The manifest entries under ``prefix`` (:data:`CALIBRATION_PREFIX` or
    :data:`VALIDATION_PREFIX`), ``provenance.json`` included, counted and hashed (sha256 of the
    sorted ``<sha256>  <path>`` lines): a new run or a restamp changes it, so a stale record
    shows."""
    want = manifest._load(against)
    keys = sorted(k for k in want if k.startswith(prefix))
    text = "".join(f"{want[k]}  {k}\n" for k in keys)
    return {"files": len(keys), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def calibration_record(tree: Path, *, against: Path, times: dict[str, tuple[str, str]],
                       cpuinfo: str, commit: str, kind: str = "calibration") -> dict:  # fmt: skip
    """The host record of a calibration (or, with ``kind="validation"``, a validation) rerun into
    ``tree``: as :func:`record`, with every file equal to its manifest entry under the kind's
    prefix (:data:`DEVICE_TREES`) and none missing (:func:`check_tree`); ``times`` gives each
    device's run, start and end (UTC)."""
    prefix = DEVICE_TREES[kind][1]
    files = check_tree(tree, against, prefix)
    return {
        "devices": {d: {"start_utc": s, "end_utc": e} for d, (s, e) in times.items()},
        "cpu_model": cpu_model(cpuinfo),
        "logical_cpus": sum(1 for ln in cpuinfo.splitlines() if ln.startswith("processor")),
        "files_compared": files,
        "result": f"byte-identical to results/MANIFEST.sha256 ({prefix})",
        f"manifest_{kind}": calibration_manifest_digest(against, prefix),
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
    ap.add_argument("--kind", choices=("spice", "tcad-quick", *DEVICE_TREES), default="spice",
                    help="spice: the whole SPICE reference; tcad-quick: the TCAD subset of "
                    "make reproduce-quick; calibration: make tcad-calibrate; validation: make "
                    "tcad-validate")  # fmt: skip
    ap.add_argument("--jobs", type=int, help="spice: concurrent jobs of the rerun")
    ap.add_argument("--scratch", type=Path, default=None,
                    help="the rerun's tree, replaced; never under results/")  # fmt: skip
    ap.add_argument("--manifest", type=Path, default=REPO_ROOT / "results" / "MANIFEST.sha256")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    tcad, calib = a.kind == "tcad-quick", a.kind in DEVICE_TREES
    if a.kind == "spice" and a.jobs is None:
        ap.error("--kind spice needs --jobs")
    if a.kind != "spice" and a.jobs is not None:
        ap.error(f"--kind {a.kind} runs its jobs one at a time; --jobs is for --kind spice")
    a.scratch = a.scratch or REPO_ROOT / "tmp" / f"{a.kind}-host-rerun"
    a.out = a.out or {"spice": RECORD, "tcad-quick": TCAD_QUICK_RECORD,
                      "calibration": CALIBRATION_RECORD,
                      "validation": VALIDATION_RECORD}[a.kind]  # fmt: skip
    if a.scratch.resolve().is_relative_to((REPO_ROOT / "results").resolve()):
        ap.error(f"--scratch {a.scratch} is under results/: the rerun must not touch the reference")
    if why := scratchpath.unsafe(a.scratch, REPO_ROOT):
        ap.error(f"--scratch {a.scratch} {why}")
    if dirty := _git("status", "--porcelain"):
        ap.error(f"the checkout has uncommitted changes, so the record's commit would not name the "
                 f"code that ran:\n{dirty}")  # fmt: skip
    commit = _git("rev-parse", "HEAD")
    start = _now()
    times = {}
    if calib:
        command, _, devices, suffixes = DEVICE_TREES[a.kind]
        if a.scratch.exists() or a.scratch.is_symlink():
            # Replaced, as --help says, by removing an earlier rerun's own files one by one;
            # anything else there (a mistyped path, another kind's tree) is refused untouched.
            if a.scratch.is_symlink() or not a.scratch.is_dir():
                print(f"--scratch {a.scratch} is not a folder; not clearing it", file=sys.stderr)
                return 2
            own = {f"{d}{s}" for d in devices for s in suffixes}
            own.add("provenance.json")
            entries = list(a.scratch.iterdir())
            if any(p.name not in own or p.is_symlink() or not p.is_file() for p in entries):
                print(f"--scratch {a.scratch} holds more than a {a.kind} tree's files; "
                      "not clearing it", file=sys.stderr)  # fmt: skip
                return 2
            for p in entries:
                p.unlink()
        rc = 0
        for device in devices:
            t0 = _now()
            rc = subprocess.run([sys.executable, "-m", "gf180tcad.calibrate", command, "--device",
                                 device, "--out", str(a.scratch)], cwd=REPO_ROOT,
                                check=False).returncode  # fmt: skip
            times[device] = (t0, _now())
            if rc:
                break
    elif tcad:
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
        if calib:
            rec = calibration_record(a.scratch, against=a.manifest, times=times,
                                     cpuinfo=cpuinfo, commit=commit, kind=a.kind)  # fmt: skip
        elif tcad:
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
