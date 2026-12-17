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
:repo:`results/host-validation.json` (:data:`VALIDATION_RECORD`). ``--kind corners`` (issue #287)
reruns ``make tcad-corners``: the eight 1D corner fits, then each device's summary, and writes
:repo:`results/host-corners.json`. ``--kind meshconv1d`` reruns the 1D half of ``make
tcad-meshconv`` and writes :repo:`results/host-meshconv1d.json`. It compares the four files
under ``tcad/meshconv/moscap1d/``, and the tree's ``provenance.json`` without its
``images.moscap2d`` entry: that entry names the 2D half's image, which a 1D rerun does not know
(issue #36, as the byte-identity sandbox test in :repo:`tests/tcad/test_meshconv.py` does).
:data:`RERUN_TREES` lists each kind's steps and files.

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
from dataclasses import dataclass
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
#: The corners ``make tcad-corners`` fits for each device, in its order (tt is the calibration).
CORNER_FITS = ("ff", "ss", "fs", "sf")


@dataclass(frozen=True)
class RerunTree:
    """A 1D tree that a host record reruns: its ``make`` steps, one after the other, each a label
    and the ``python`` arguments before ``--out <scratch>``; the files they write, relative to the
    scratch tree; the folder of the scratch tree (``""`` for all of it) checked against the
    manifest entries under ``prefix``; the record's key for the step times. A tree whose
    provenance file lies outside ``prefix`` names it as ``provenance`` (its manifest key), compared
    with the committed one once the key path ``provenance_drop`` is taken out of both."""

    prefix: str
    steps: tuple[tuple[str, tuple[str, ...]], ...]
    files: tuple[str, ...]
    checked: str = ""
    times_key: str = "devices"
    provenance: str = ""
    provenance_drop: tuple[str, ...] = ()


def _per_device(subcommand: str, devices: tuple[str, ...]) -> tuple:
    return tuple((d, ("-m", "gf180tcad.calibrate", subcommand, "--device", d)) for d in devices)


#: The 1D trees with a host record, by kind (``--kind``).
RERUN_TREES = {
    "calibration": RerunTree(
        CALIBRATION_PREFIX, _per_device("run", CALIBRATION_DEVICES),
        (*(f"{d}{s}" for d in CALIBRATION_DEVICES for s in (".json", ".result.json")),
         "provenance.json"),
    ),
    "validation": RerunTree(
        VALIDATION_PREFIX, _per_device("validate", VALIDATION_DEVICES),
        (*(f"{d}.json" for d in VALIDATION_DEVICES), "provenance.json"),
    ),
    "corners": RerunTree(
        "tcad/corners/",
        (*((f"{d} {c}", ("-m", "gf180tcad.calibrate.corners", "run", "--device", d, "--corner", c))
           for d in CALIBRATION_DEVICES for c in CORNER_FITS),
         *((f"{d} summary", ("-m", "gf180tcad.calibrate.corners", "summary", "--device", d))
           for d in CALIBRATION_DEVICES)),
        (*(f"{d}/{n}.json" for d in CALIBRATION_DEVICES for n in (*CORNER_FITS, "summary")),
         "provenance.json"),
        times_key="runs",
    ),
    "meshconv1d": RerunTree(
        "tcad/meshconv/moscap1d/",
        tuple((d, ("-m", "gf180tcad.tcad", "meshconv", "--device", d, "--dim", "1"))
              for d in CALIBRATION_DEVICES),
        (*(f"moscap1d/{d}/{n}.json" for d in CALIBRATION_DEVICES for n in ("report", "selected")),
         "provenance.json"),
        checked="moscap1d",
        provenance="tcad/meshconv/provenance.json",
        provenance_drop=("images", "moscap2d"),
    ),
}  # fmt: skip
# Each kind's committed record, by kind (documented with :no-value:, host paths).
TREE_RECORDS = {
    "calibration": CALIBRATION_RECORD,
    "validation": VALIDATION_RECORD,
    "corners": REPO_ROOT / "results" / "host-corners.json",
    "meshconv1d": REPO_ROOT / "results" / "host-meshconv1d.json",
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


def calibration_manifest_digest(against: Path, prefix: str = CALIBRATION_PREFIX,
                                extra: tuple[str, ...] = ()) -> dict:  # fmt: skip
    """The manifest entries under ``prefix`` (a :class:`RerunTree`'s), counted and hashed (sha256
    of the sorted ``<sha256>  <path>`` lines): a new run or a restamp changes it, so a stale record
    shows. The tree's ``provenance.json`` is among them when it lies under ``prefix`` or is in
    ``extra`` (a :class:`RerunTree`'s ``provenance``)."""
    want = manifest._load(against)
    keys = sorted(k for k in want if k.startswith(prefix) or k in extra)
    text = "".join(f"{want[k]}  {k}\n" for k in keys)
    return {"files": len(keys), "sha256": hashlib.sha256(text.encode("utf-8")).hexdigest()}


def calibration_record(tree: Path, *, against: Path, times: dict[str, tuple[str, str]],
                       cpuinfo: str, commit: str, kind: str = "calibration") -> dict:  # fmt: skip
    """The host record of a rerun of ``kind`` (:data:`RERUN_TREES`) into ``tree``: as
    :func:`record`, with every file of the kind's checked folder equal to its manifest entry under
    the kind's prefix and none missing (:func:`check_tree`); ``times`` gives each step's start and
    end (UTC)."""
    spec = RERUN_TREES[kind]
    prefix = spec.prefix
    checked = Path(tree) / spec.checked
    if not checked.is_dir():
        raise ValueError(f"{checked}: the rerun wrote no {spec.checked or 'tree'} folder")
    files = check_tree(checked, against, prefix)
    extra = (spec.provenance,) if spec.provenance else ()
    if spec.provenance:
        files += _check_provenance(Path(tree) / "provenance.json", against, spec)
    return {
        spec.times_key: {d: {"start_utc": s, "end_utc": e} for d, (s, e) in times.items()},
        "cpu_model": cpu_model(cpuinfo),
        "logical_cpus": sum(1 for ln in cpuinfo.splitlines() if ln.startswith("processor")),
        "files_compared": files,
        "result": f"byte-identical to results/MANIFEST.sha256 ({prefix})"
        + (f"; {spec.provenance} without {'.'.join(spec.provenance_drop)}" if extra else ""),
        f"manifest_{kind}": calibration_manifest_digest(against, prefix, extra),
        "commit": commit,
    }


def _json_text(obj) -> str:
    """The text :func:`gf180tcad.io.write_json` writes for ``obj`` (plain JSON values)."""
    return json.dumps(obj, sort_keys=True, indent=2, ensure_ascii=False, allow_nan=False) + "\n"


def _check_provenance(got: Path, against: Path, spec: RerunTree) -> int:
    """1 when the rerun's provenance file ``got`` equals the committed one (checked against its
    manifest entry) with ``spec.provenance_drop`` taken out; ValueError otherwise."""
    committed = Path(against).parent / spec.provenance
    want = manifest._load(against).get(spec.provenance)
    if want is None or not committed.is_file() or manifest._digest(committed) != want:
        raise ValueError(f"{committed}: missing or not its manifest entry")
    obj = json.loads(committed.read_text("utf-8"))
    node = obj
    for key in spec.provenance_drop[:-1]:
        node = node[key]
    if node.pop(spec.provenance_drop[-1], None) is None:
        raise ValueError(f"{committed}: no {'.'.join(spec.provenance_drop)} entry to leave out")
    if not got.is_file() or got.read_bytes() != _json_text(obj).encode("utf-8"):
        raise ValueError(f"{got}: differs from {committed} without "
                         f"{'.'.join(spec.provenance_drop)}")  # fmt: skip
    return 1


def _not_own(scratch: Path, files: tuple[str, ...]) -> str | None:
    """Why ``scratch`` is not an earlier rerun's tree of ``files`` (relative paths), or None: it
    must be a real folder whose every entry is one of those files (a regular file, not a link) or
    a folder on the way to one."""
    if scratch.is_symlink() or not scratch.is_dir():
        return "is not a folder"
    dirs = {p.as_posix() for f in files for p in Path(f).parents if p != Path(".")}
    for p in sorted(scratch.rglob("*")):
        rel = p.relative_to(scratch).as_posix()
        if p.is_symlink() or not (rel in files and p.is_file() or rel in dirs and p.is_dir()):
            return f"holds {rel}, which is not one of the tree's own files"
    return None


def _clear(scratch: Path, files: tuple[str, ...]) -> None:
    """Remove an earlier rerun's ``files`` from ``scratch`` one by one, then its emptied folders
    (checked first by :func:`_not_own`)."""
    for f in files:
        (scratch / f).unlink(missing_ok=True)
    for d in sorted({p for f in files for p in Path(f).parents if p != Path(".")},
                    key=lambda p: len(p.parts), reverse=True):  # fmt: skip
        if (scratch / d).is_dir():
            (scratch / d).rmdir()


def _git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(REPO_ROOT), *args], capture_output=True, text=True,
                          check=True).stdout.strip()  # fmt: skip


def _now() -> str:
    return datetime.datetime.now(datetime.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m gf180tcad.hostrecord", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)  # fmt: skip
    ap.add_argument("--kind", choices=("spice", "tcad-quick", *RERUN_TREES), default="spice",
                    help="spice: the whole SPICE reference; tcad-quick: the TCAD subset of "
                    "make reproduce-quick; calibration: make tcad-calibrate; validation: make "
                    "tcad-validate; corners: make tcad-corners; meshconv1d: the 1D half of make "
                    "tcad-meshconv")  # fmt: skip
    ap.add_argument("--jobs", type=int, help="spice: concurrent jobs of the rerun")
    ap.add_argument("--scratch", type=Path, default=None,
                    help="the rerun's tree, replaced; never under results/")  # fmt: skip
    ap.add_argument("--manifest", type=Path, default=REPO_ROOT / "results" / "MANIFEST.sha256")
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args(argv)
    tcad, calib = a.kind == "tcad-quick", a.kind in RERUN_TREES
    if a.kind == "spice" and a.jobs is None:
        ap.error("--kind spice needs --jobs")
    if a.kind != "spice" and a.jobs is not None:
        ap.error(f"--kind {a.kind} runs its jobs one at a time; --jobs is for --kind spice")
    a.scratch = a.scratch or REPO_ROOT / "tmp" / f"{a.kind}-host-rerun"
    a.out = a.out or {"spice": RECORD, "tcad-quick": TCAD_QUICK_RECORD, **TREE_RECORDS}[a.kind]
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
        spec = RERUN_TREES[a.kind]
        if a.scratch.exists() or a.scratch.is_symlink():
            # Replaced, as --help says, by removing an earlier rerun's own files one by one;
            # anything else there (a mistyped path, another kind's tree) is refused untouched.
            if why := _not_own(a.scratch, spec.files):
                print(f"--scratch {a.scratch} {why}; not clearing it", file=sys.stderr)
                return 2
            _clear(a.scratch, spec.files)
        rc = 0
        for label, args in spec.steps:
            t0 = _now()
            rc = subprocess.run([sys.executable, *args, "--out", str(a.scratch)], cwd=REPO_ROOT,
                                check=False).returncode  # fmt: skip
            times[label] = (t0, _now())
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
