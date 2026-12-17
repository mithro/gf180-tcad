# SPDX-License-Identifier: Apache-2.0
"""The host records of reruns (gf180tcad.hostrecord): the SPICE reference (issue #144) and the
TCAD subset of make reproduce-quick (issues #249, #82)."""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from gf180tcad import hostrecord

ROOT = Path(__file__).resolve().parents[1]
CPUINFO = (
    "processor\t: 0\nmodel name\t: AMD EPYC 7571\n\nprocessor\t: 1\nmodel name\t: AMD EPYC 7571\n"
)


def _tree(tmp_path: Path) -> tuple[Path, Path]:
    tree = tmp_path / "spice"
    (tree / "ngspice").mkdir(parents=True)
    (tree / "provenance.json").write_bytes(b"{}\n")
    (tree / "ngspice" / "a.csv").write_bytes(b"1,2\n")
    lines = [
        f"{hashlib.sha256(p.read_bytes()).hexdigest()}  spice/{p.relative_to(tree).as_posix()}\n"
        for p in sorted(tree.rglob("*")) if p.is_file()
    ]  # fmt: skip
    lines.append(f"{'0' * 64}  tcad/other.json\n")  # another tree's entry is not required
    man = tmp_path / "MANIFEST.sha256"
    man.write_text("".join(lines), "utf-8")
    return tree, man


def test_cpu_model_and_count():
    assert hostrecord.cpu_model(CPUINFO) == "AMD EPYC 7571"
    with pytest.raises(ValueError):
        hostrecord.cpu_model("processor\t: 0\n")


def test_record_of_an_identical_tree(tmp_path):
    tree, man = _tree(tmp_path)
    rec = hostrecord.record(
        tree, against=man, start="s", end="e", jobs=4, cpuinfo=CPUINFO, commit="c"
    )
    assert rec["cpu_model"] == "AMD EPYC 7571" and rec["logical_cpus"] == 2
    assert rec["files_compared"] == 2 and rec["jobs"] == 4


@pytest.mark.parametrize("change", ["edit", "extra", "missing"])
def test_no_record_when_the_tree_differs(tmp_path, change):
    tree, man = _tree(tmp_path)
    if change == "edit":
        (tree / "ngspice" / "a.csv").write_bytes(b"1,3\n")
    elif change == "extra":
        (tree / "ngspice" / "b.csv").write_bytes(b"x\n")
    else:
        (tree / "ngspice" / "a.csv").unlink()
    with pytest.raises(ValueError):
        hostrecord.record(
            tree, against=man, start="s", end="e", jobs=4, cpuinfo=CPUINFO, commit="c"
        )


def test_committed_record_names_the_cpu():
    """The committed record names a CPU and the full reference's file count."""
    rec = json.loads(hostrecord.RECORD.read_text("utf-8"))
    spice = [ln for ln in (ROOT / "results" / "MANIFEST.sha256").read_text().splitlines()
             if ln.split("  ", 1)[1].startswith("spice/")]  # fmt: skip
    assert rec["cpu_model"] and rec["files_compared"] == len(spice)
    # Tied to the manifest it matched: a regenerated reference with a rewritten manifest shows
    # this record as stale until it is rewritten with a new rerun.
    assert rec["manifest_spice"] == hostrecord.manifest_digest(ROOT / "results" / "MANIFEST.sha256")
    assert rec["result"].startswith("byte-identical")


@pytest.fixture
def no_runs(monkeypatch, tmp_path):
    """A clean checkout, and both ways a rerun starts (``reference.main`` for SPICE,
    ``subprocess.run`` of crosscheck-tcad-run for TCAD) recorded instead of run: a guard test
    then fails on the guard, never by starting a simulator (review of #276). Both records point
    under ``tmp_path``, so a regressed guard cannot rewrite a committed record either."""
    ran = []
    monkeypatch.setattr(hostrecord, "RECORD", tmp_path / "spice-host.json")
    monkeypatch.setattr(hostrecord, "TCAD_QUICK_RECORD", tmp_path / "host-tcad-quick.json")
    monkeypatch.setattr(hostrecord, "_git", lambda *a: "" if a[0] == "status" else "c")
    monkeypatch.setattr(hostrecord.reference, "main", lambda argv: ran.append(argv) or 0)
    monkeypatch.setattr(hostrecord.subprocess, "run", lambda *a, **k: ran.append(a) or 0)
    return ran


def test_the_rerun_tree_is_never_the_reference(no_runs):
    with pytest.raises(SystemExit):
        hostrecord.main(["--jobs", "1", "--scratch", str(ROOT / "results" / "spice")])
    assert not no_runs


def test_a_dirty_checkout_is_refused(tmp_path, monkeypatch):
    """The record's commit must name the code that ran, so uncommitted changes stop it before
    any simulator runs."""
    monkeypatch.setattr(hostrecord, "_git", lambda *a: " M src/x.py" if a[0] == "status" else "c")
    ran = []
    monkeypatch.setattr(hostrecord.reference, "main", lambda argv: ran.append(argv) or 0)
    with pytest.raises(SystemExit):
        hostrecord.main(["--jobs", "1", "--scratch", str(tmp_path / "rerun")])
    assert not ran


def _tcad_tree(tmp_path: Path) -> Path:
    """A copy of the committed results of the reproduce-quick subset: each job directory and
    its tree's provenance.json, as tools/crosscheck-tcad-run writes them (the meshes' mesh.msh
    files are not committed and not compared)."""
    from gf180tcad import manifest

    tree = tmp_path / "tcad"
    src = ROOT / "results" / "tcad"
    for job in manifest.load_subset(ROOT / hostrecord.TCAD_SUBSET, kind="tcad"):
        shutil.copytree(src / job, tree / job, ignore=shutil.ignore_patterns("mesh.msh"))
    for t in manifest.tcad_trees(manifest.load_subset(ROOT / hostrecord.TCAD_SUBSET, kind="tcad")):
        (tree / t).mkdir(parents=True, exist_ok=True)
        shutil.copy(src / t / "provenance.json", tree / t / "provenance.json")
    return tree


def test_tcad_quick_record_of_the_committed_subset(tmp_path):
    tree = _tcad_tree(tmp_path)
    subset = ROOT / hostrecord.TCAD_SUBSET
    rec = hostrecord.tcad_quick_record(
        tree, against=ROOT / "results" / "MANIFEST.sha256", subset=subset, start="s", end="e",
        cpuinfo=CPUINFO, commit="c",
    )  # fmt: skip
    assert rec["cpu_model"] == "AMD EPYC 7571" and rec["logical_cpus"] == 2
    assert rec["subset"] == "tests/crosscheck_tcad_subset.txt"
    assert rec["subset_sha256"] == hashlib.sha256(subset.read_bytes()).hexdigest()
    assert len(rec["jobs"]) == 4
    assert rec["files_compared"] == sum(1 for p in tree.rglob("*") if p.is_file())


@pytest.mark.parametrize("change", ["edit", "extra", "missing"])
def test_no_tcad_quick_record_when_the_tree_differs(tmp_path, change):
    tree = _tcad_tree(tmp_path)
    job = tree / "moscap1d" / "nfet_05v0" / "calibrated"
    if change == "edit":
        target = next(p for p in sorted(job.rglob("*.csv")))
        target.write_bytes(target.read_bytes() + b"\n")
    elif change == "extra":
        (job / "extra.csv").write_bytes(b"x\n")
    else:
        next(p for p in sorted(job.rglob("*.csv"))).unlink()
    with pytest.raises(ValueError):
        hostrecord.tcad_quick_record(
            tree, against=ROOT / "results" / "MANIFEST.sha256",
            subset=ROOT / hostrecord.TCAD_SUBSET, start="s", end="e", cpuinfo=CPUINFO,
            commit="c",
        )  # fmt: skip


def test_committed_tcad_quick_record_is_current():
    """The committed TCAD record names a CPU, the current subset file, and the manifest entries
    of its jobs as they are now: a restamp or a regenerated job shows it as stale until it is
    written again with a new rerun."""
    from gf180tcad import manifest

    rec = json.loads(hostrecord.TCAD_QUICK_RECORD.read_text("utf-8"))
    subset = ROOT / hostrecord.TCAD_SUBSET
    jobs = manifest.load_subset(subset, kind="tcad")
    assert rec["cpu_model"] and rec["result"].startswith("byte-identical")
    assert rec["subset_sha256"] == hashlib.sha256(subset.read_bytes()).hexdigest()
    assert rec["jobs"] == list(jobs)
    digest = hostrecord.subset_manifest_digest(ROOT / "results" / "MANIFEST.sha256", jobs)
    assert rec["manifest_subset"] == digest
    assert rec["files_compared"] == digest["files"]


def test_spice_needs_jobs_and_tcad_quick_refuses_them(tmp_path, no_runs):
    with pytest.raises(SystemExit):
        hostrecord.main(["--kind", "spice", "--scratch", str(tmp_path / "x")])
    with pytest.raises(SystemExit):
        hostrecord.main(["--kind", "tcad-quick", "--jobs", "4", "--scratch", str(tmp_path / "x")])
    assert not no_runs


def test_the_tcad_quick_rerun_tree_is_never_under_results(no_runs):
    with pytest.raises(SystemExit):
        hostrecord.main(["--kind", "tcad-quick", "--scratch", str(ROOT / "results" / "x")])
    assert not no_runs


def test_page_durations_from_the_records():
    """The reproduce page's wall times are the records' start to end, in minutes and seconds."""
    from gf180tcad import reproduce_figures

    subs = reproduce_figures.substitutions()
    for key, path in (("repro_spice_host_duration", hostrecord.RECORD),
                      ("repro_tcad_quick_duration", hostrecord.TCAD_QUICK_RECORD)):  # fmt: skip
        rec = json.loads(path.read_text("utf-8"))
        start, end = (rec[k] for k in ("start_utc", "end_utc"))
        import datetime

        secs = int((datetime.datetime.fromisoformat(end) - datetime.datetime.fromisoformat(start))
                   .total_seconds())  # fmt: skip
        assert subs[key] == f"{secs // 60} min {secs % 60} s", key
