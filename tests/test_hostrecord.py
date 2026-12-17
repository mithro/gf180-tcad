# SPDX-License-Identifier: Apache-2.0
"""The host records of reruns (gf180tcad.hostrecord): the SPICE reference (issue #144) and the
TCAD subset of make reproduce-quick (issues #249, #82)."""

from __future__ import annotations

import hashlib
import json
import shutil
import subprocess
from pathlib import Path

import pytest

from gf180tcad import hostrecord, io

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
    ``subprocess.run`` of crosscheck-tcad-run for TCAD) replaced by an assertion that names the
    rerun: a regressed guard fails its test there, with that message, and never starts a
    simulator (review of #276). Both records point under ``tmp_path``, so a regressed guard
    cannot rewrite a committed record either."""

    def started(*a, **k):
        raise AssertionError(f"a guard let a rerun start: {a}")

    monkeypatch.setattr(hostrecord, "RECORD", tmp_path / "spice-host.json")
    monkeypatch.setattr(hostrecord, "TCAD_QUICK_RECORD", tmp_path / "host-tcad-quick.json")
    monkeypatch.setattr(hostrecord, "CALIBRATION_RECORD", tmp_path / "host-calibration.json")
    monkeypatch.setattr(hostrecord, "VALIDATION_RECORD", tmp_path / "host-validation.json")
    monkeypatch.setattr(
        hostrecord,
        "TREE_RECORDS",
        {k: tmp_path / f"host-{k}.json" for k in hostrecord.TREE_RECORDS},
    )
    monkeypatch.setattr(hostrecord, "_git", lambda *a: "" if a[0] == "status" else "c")
    monkeypatch.setattr(hostrecord.reference, "main", started)
    monkeypatch.setattr(hostrecord.subprocess, "run", started)


def test_the_rerun_tree_is_never_the_reference(no_runs):
    with pytest.raises(SystemExit):
        hostrecord.main(["--jobs", "1", "--scratch", str(ROOT / "results" / "spice")])


@pytest.mark.parametrize(
    "kind", [["--jobs", "1"], ["--kind", "tcad-quick"], ["--kind", "calibration"]]
)
def test_a_dirty_checkout_is_refused(tmp_path, monkeypatch, no_runs, kind):
    """The record's commit must name the code that ran, so uncommitted changes stop it before
    any simulator runs (no_runs fails the test if one would start)."""
    monkeypatch.setattr(hostrecord, "_git", lambda *a: " M src/x.py" if a[0] == "status" else "c")
    with pytest.raises(SystemExit):
        hostrecord.main([*kind, "--scratch", str(tmp_path / "rerun")])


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
    for kind in ("tcad-quick", "calibration", "validation"):
        with pytest.raises(SystemExit):
            hostrecord.main(["--kind", kind, "--jobs", "4", "--scratch", str(tmp_path / "x")])


@pytest.mark.parametrize("kind", ["tcad-quick", "calibration", "validation"])
def test_the_tcad_rerun_tree_is_never_under_results(no_runs, kind):
    with pytest.raises(SystemExit):
        hostrecord.main(["--kind", kind, "--scratch", str(ROOT / "results" / "x")])


@pytest.mark.parametrize("case", ["subfolder", "other file", "unrelated json", "file", "symlink"])
def test_the_calibration_scratch_is_cleared_only_when_it_is_a_calibration_tree(
    tmp_path, no_runs, case
):
    """--kind calibration clears its scratch only when it is a real folder holding nothing but a
    calibration tree's own files (each device's .json and .result.json, and provenance.json).
    Anything else (a subfolder, another file, an unrelated .json, a plain file, a symlink) stops
    it, rc 2, untouched, before any rerun starts: a mistyped --scratch deletes nothing."""
    scratch = tmp_path / "s"
    scratch.mkdir()
    (scratch / "nfet_05v0.json").write_text("{}")
    target = scratch
    if case == "subfolder":
        (scratch / "inner").mkdir()
    elif case == "other file":
        (scratch / "notes.txt").write_text("x")
    elif case == "unrelated json":
        (scratch / "settings.json").write_text("{}")
    elif case == "file":
        target = scratch / "nfet_05v0.json"
    else:
        target = tmp_path / "link"
        target.symlink_to(scratch)
    assert hostrecord.main(["--kind", "calibration", "--scratch", str(target)]) == 2
    assert (scratch / "nfet_05v0.json").exists()


def test_the_calibration_scratch_of_an_earlier_rerun_is_cleared(tmp_path, monkeypatch, no_runs):
    """An earlier calibration rerun's own files are removed before the first device runs."""
    scratch = tmp_path / "s"
    scratch.mkdir()
    for name in ("nfet_05v0.json", "pfet_05v0.result.json", "provenance.json"):
        (scratch / name).write_text("{}")
    seen = []

    def failing(cmd, **kwargs):
        seen.append(sorted(p.name for p in scratch.iterdir()))
        return subprocess.CompletedProcess(cmd, 3)

    monkeypatch.setattr(hostrecord.subprocess, "run", failing)
    assert hostrecord.main(["--kind", "calibration", "--scratch", str(scratch)]) == 3
    assert seen == [[]]


def test_a_failed_calibration_stops_before_the_next_device(tmp_path, monkeypatch, no_runs):
    """The first device's failure ends the rerun: the second does not run, no record is
    written, and main returns that failure's exit status."""
    ran = []

    def failing(cmd, **kwargs):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 3)

    monkeypatch.setattr(hostrecord.subprocess, "run", failing)
    out = tmp_path / "rec.json"
    rc = hostrecord.main(["--kind", "calibration", "--scratch", str(tmp_path / "rerun"),
                          "--out", str(out)])  # fmt: skip
    assert rc == 3 and not out.exists()
    assert len(ran) == 1 and hostrecord.CALIBRATION_DEVICES[0] in ran[0]


def test_page_durations_from_the_records():
    """The reproduce page's wall times are the records' start to end, in minutes and seconds."""
    from gf180tcad import reproduce_figures

    subs = reproduce_figures.substitutions()
    calib = json.loads(hostrecord.CALIBRATION_RECORD.read_text("utf-8"))["devices"]
    valid = json.loads(hostrecord.VALIDATION_RECORD.read_text("utf-8"))["devices"]
    cases = [("repro_spice_host_duration", json.loads(hostrecord.RECORD.read_text("utf-8"))),
             ("repro_tcad_quick_duration",
              json.loads(hostrecord.TCAD_QUICK_RECORD.read_text("utf-8"))),
             ("repro_calib_nfet_duration", calib["nfet_05v0"]),
             ("repro_calib_pfet_duration", calib["pfet_05v0"]),
             ("repro_valid_nfet_duration", valid["nfet_05v0"]),
             ("repro_valid_pfet_duration", valid["pfet_05v0"])]  # fmt: skip
    for kind in ("corners", "meshconv1d"):
        steps = list(json.loads(hostrecord.TREE_RECORDS[kind].read_text("utf-8"))[
            hostrecord.RERUN_TREES[kind].times_key].values())  # fmt: skip
        cases.append((f"repro_{kind}_duration",
                      {"start_utc": steps[0]["start_utc"], "end_utc": steps[-1]["end_utc"]}))  # fmt: skip
    for key, rec in cases:
        start, end = (rec[k] for k in ("start_utc", "end_utc"))
        import datetime

        secs = int((datetime.datetime.fromisoformat(end) - datetime.datetime.fromisoformat(start))
                   .total_seconds())  # fmt: skip
        want = f"{secs // 60} min {secs % 60} s" if secs >= 60 else f"{secs} s"
        assert subs[key] == want, key


#: Each kind's committed tree, which its rerun writes again.
SOURCE = {"calibration": "calibration", "validation": "validation", "corners": "corners",
          "meshconv1d": "meshconv"}  # fmt: skip
KINDS = list(hostrecord.RERUN_TREES)
MANIFEST = ROOT / "results" / "MANIFEST.sha256"


def _device_tree(tmp_path: Path, kind: str) -> Path:
    """The files a rerun of ``kind`` writes, from the committed tree; a provenance file the kind
    compares in part (meshconv1d) as a rerun writes it, without the dropped entry."""
    spec = hostrecord.RERUN_TREES[kind]
    tree = tmp_path / kind
    for f in spec.files:
        (tree / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / "results" / "tcad" / SOURCE[kind] / f, tree / f)
    if spec.provenance:
        obj = json.loads((tree / "provenance.json").read_text("utf-8"))
        node = obj
        for key in spec.provenance_drop[:-1]:
            node = node[key]
        del node[spec.provenance_drop[-1]]
        io.write_json(tree / "provenance.json", obj)
    return tree


def test_meshconv1d_needs_the_committed_provenance_to_match_its_manifest_entry(tmp_path):
    """The committed provenance file the rerun's is compared with must be the one the manifest
    names: a manifest whose entry for it differs gives no record."""
    tree = _device_tree(tmp_path, "meshconv1d")
    key = hostrecord.RERUN_TREES["meshconv1d"].provenance
    lines = MANIFEST.read_text("utf-8").splitlines(keepends=True)
    results = tmp_path / "results"
    results.mkdir()
    for f in (*hostrecord.RERUN_TREES["meshconv1d"].files, "provenance.json"):
        src = ROOT / "results" / "tcad" / "meshconv" / f
        (results / "tcad" / "meshconv" / f).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(src, results / "tcad" / "meshconv" / f)
    bad = results / "MANIFEST.sha256"
    bad.write_text("".join(("0" * 64 + ln[64:]) if ln.endswith(f"  {key}\n") else ln
                           for ln in lines), "utf-8")  # fmt: skip
    with pytest.raises(ValueError, match="manifest entry"):
        hostrecord.calibration_record(
            tree, against=bad, times={}, cpuinfo=CPUINFO, commit="c", kind="meshconv1d",
        )  # fmt: skip


def test_meshconv1d_checks_the_provenance_without_the_2d_image(tmp_path):
    """The 1D rerun's provenance file must equal the committed one without images.moscap2d: a
    changed generator hash, or the committed file left whole, gives no record."""
    for change in ("generator", "whole"):
        tree = _device_tree(tmp_path / change, "meshconv1d")
        prov = tree / "provenance.json"
        if change == "whole":
            shutil.copyfile(ROOT / "results" / "tcad" / "meshconv" / "provenance.json", prov)
        else:
            obj = json.loads(prov.read_text("utf-8"))
            obj["generator_sha256"] = "0" * 64
            io.write_json(prov, obj)
        with pytest.raises(ValueError, match="provenance"):
            hostrecord.calibration_record(
                tree, against=MANIFEST, times={}, cpuinfo=CPUINFO, commit="c", kind="meshconv1d",
            )  # fmt: skip


def _extra(kind: str) -> tuple[str, ...]:
    p = hostrecord.RERUN_TREES[kind].provenance
    return (p,) if p else ()


def _labels(kind: str) -> list[str]:
    return [label for label, _ in hostrecord.RERUN_TREES[kind].steps]


def test_the_kinds_follow_the_makefile():
    """Each kind's steps are its make target's commands, in their order, with --out last; the
    corner fits are the corners module's (:data:`gf180tcad.calibrate.corners.FIT_CORNERS`)."""
    from gf180tcad.calibrate import corners

    assert hostrecord.CORNER_FITS == corners.FIT_CORNERS
    make = (ROOT / "Makefile").read_text("utf-8")
    assert "foreach d,nfet_05v0 pfet_05v0,$(foreach c,ff ss fs sf,corner-fit-$(d)-$(c))" in make
    corner_fit = (
        "corner-fit-%:\n\t$(CORNERS) run --device $(word 1,$(subst -, ,$*)) "
        "--corner $(word 2,$(subst -, ,$*)) \\\n\t\t--out results/tcad/corners\n"
    )
    assert corner_fit in make
    summaries = "".join(f"\t$(CORNERS) summary --device {d} --out results/tcad/corners\n"
                        for d in hostrecord.CALIBRATION_DEVICES)  # fmt: skip
    assert f"tcad-corners: $(CORNER_FITS)\n{summaries}" in make
    for kind, target in (("calibration", "tcad-calibrate"), ("validation", "tcad-validate"),
                         ("meshconv1d", "tcad-meshconv")):  # fmt: skip
        body = make.split(f"\n{target}:", 1)[1].split("\n\n", 1)[0]
        lines = [ln.strip() for ln in body.splitlines() if ln.strip()]
        for label, args in hostrecord.RERUN_TREES[kind].steps:
            module = args[1]
            assert any(module.split(".")[-1].upper() in ln or module in ln for ln in lines), kind
            tail = " ".join(args[2:])
            assert any(tail in ln for ln in lines), (kind, tail)


@pytest.mark.parametrize("kind", KINDS)
def test_calibration_record_of_the_committed_tree(tmp_path, kind):
    tree = _device_tree(tmp_path, kind)
    spec = hostrecord.RERUN_TREES[kind]
    times = {label: ("s", "e") for label in _labels(kind)}
    rec = hostrecord.calibration_record(
        tree, against=MANIFEST, times=times, cpuinfo=CPUINFO, commit="c", kind=kind,
    )  # fmt: skip
    assert rec["cpu_model"] == "AMD EPYC 7571" and rec["logical_cpus"] == 2
    assert list(rec[spec.times_key]) == _labels(kind)
    checked = tree / spec.checked
    count = sum(1 for p in checked.rglob("*") if p.is_file()) + bool(spec.provenance)
    assert rec["files_compared"] == count
    assert rec["files_compared"] == rec[f"manifest_{kind}"]["files"]
    assert f"({spec.prefix})" in rec["result"]


@pytest.mark.parametrize("kind", KINDS)
@pytest.mark.parametrize("change", ["edit", "extra", "missing"])
def test_no_calibration_record_when_the_tree_differs(tmp_path, change, kind):
    tree = _device_tree(tmp_path, kind)
    spec = hostrecord.RERUN_TREES[kind]
    target = tree / next(f for f in spec.files if f != "provenance.json")
    if change == "edit":
        target.write_bytes(target.read_bytes() + b"\n")
    elif change == "extra":
        (target.parent / "extra.json").write_bytes(b"{}\n")
    else:
        target.unlink()
    with pytest.raises(ValueError):
        hostrecord.calibration_record(
            tree, against=MANIFEST, times={}, cpuinfo=CPUINFO, commit="c", kind=kind,
        )  # fmt: skip


def test_a_tree_of_the_other_kind_gives_no_record(tmp_path):
    """Each kind's tree checked as another kind differs: a record matches its own prefix only."""
    for kind in KINDS:
        for other in KINDS:
            if other != kind:
                with pytest.raises(ValueError):
                    hostrecord.calibration_record(
                        _device_tree(tmp_path / kind, other), against=MANIFEST, times={},
                        cpuinfo=CPUINFO, commit="c", kind=kind,
                    )  # fmt: skip


@pytest.mark.parametrize("kind", KINDS)
def test_committed_calibration_record_is_current(kind):
    """Each committed record names a CPU, every step with a start no later than its end (a
    corner summary takes under a second), and the
    manifest entries of its tree as they are now: a new run or a restamp shows the record as stale
    until it is written again with a new rerun (issues #75, #249, #287)."""
    spec = hostrecord.RERUN_TREES[kind]
    rec = json.loads(hostrecord.TREE_RECORDS[kind].read_text("utf-8"))
    assert rec["cpu_model"] and rec["result"].startswith("byte-identical")
    assert list(rec[spec.times_key]) == _labels(kind)
    for d in rec[spec.times_key].values():
        assert d["start_utc"] <= d["end_utc"]
    digest = hostrecord.calibration_manifest_digest(MANIFEST, spec.prefix, _extra(kind))
    assert rec[f"manifest_{kind}"] == digest
    assert rec["files_compared"] == digest["files"]


def test_a_validation_scratch_holding_a_calibration_tree_is_refused(tmp_path, no_runs):
    """--kind validation clears only its own files: a calibration tree's ``.result.json`` there
    stops it, rc 2, untouched."""
    scratch = tmp_path / "s"
    scratch.mkdir()
    (scratch / "nfet_05v0.result.json").write_text("{}")
    assert hostrecord.main(["--kind", "validation", "--scratch", str(scratch)]) == 2
    assert (scratch / "nfet_05v0.result.json").exists()


@pytest.mark.parametrize("stray", ["nfet_05v0/notes.txt", "pfet_05v0/inner/x.json", "x.json"])
def test_a_corners_scratch_with_anything_else_is_refused(tmp_path, no_runs, stray):
    """--kind corners clears a nested tree only when every file and folder is its own."""
    scratch = _device_tree(tmp_path, "corners")
    (scratch / stray).parent.mkdir(parents=True, exist_ok=True)
    (scratch / stray).write_text("x")
    assert hostrecord.main(["--kind", "corners", "--scratch", str(scratch)]) == 2
    assert (scratch / stray).exists() and (scratch / "nfet_05v0" / "ff.json").exists()


@pytest.mark.parametrize("kind", KINDS)
def test_an_earlier_rerun_of_the_kind_is_cleared(tmp_path, monkeypatch, no_runs, kind):
    """An earlier rerun's own files and their folders are removed before the first step runs."""
    scratch = _device_tree(tmp_path, kind)
    seen = []

    def failing(cmd, **kwargs):
        seen.append(sorted(p.name for p in scratch.rglob("*")))
        return subprocess.CompletedProcess(cmd, 3)

    monkeypatch.setattr(hostrecord.subprocess, "run", failing)
    assert hostrecord.main(["--kind", kind, "--scratch", str(scratch)]) == 3
    assert seen == [[]]


def test_validation_runs_calibrate_validate_per_device(tmp_path, monkeypatch, no_runs):
    """--kind validation runs ``calibrate validate`` once per device, in make's order."""
    ran = []

    def failing(cmd, **kwargs):
        ran.append(cmd)
        return subprocess.CompletedProcess(cmd, 0 if len(ran) == 1 else 3)

    monkeypatch.setattr(hostrecord.subprocess, "run", failing)
    rc = hostrecord.main(["--kind", "validation", "--scratch", str(tmp_path / "rerun")])
    assert rc == 3
    assert [c[3:6] for c in ran] == [["validate", "--device", d] for d in
                                     hostrecord.VALIDATION_DEVICES]  # fmt: skip


def test_corners_runs_every_fit_then_the_summaries(tmp_path, monkeypatch, no_runs):
    """--kind corners runs the eight corner fits in make's order, then each device's summary."""
    ran = []

    def ok(cmd, **kwargs):
        ran.append(cmd[cmd.index("gf180tcad.calibrate.corners") + 1 : cmd.index("--out")])
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(hostrecord.subprocess, "run", ok)
    assert hostrecord.main(["--kind", "corners", "--scratch", str(tmp_path / "rerun")]) == 1
    fits = [["run", "--device", d, "--corner", c] for d in ("nfet_05v0", "pfet_05v0")
            for c in ("ff", "ss", "fs", "sf")]  # fmt: skip
    assert ran == fits + [["summary", "--device", d] for d in ("nfet_05v0", "pfet_05v0")]


@pytest.mark.parametrize("kind", KINDS)
def test_a_clean_rerun_writes_the_kinds_record(tmp_path, monkeypatch, no_runs, kind):
    """End to end through main: a rerun that writes the committed files gives a record of the
    kind's own tree (its prefix, its steps, its digest), at the kind's record path."""
    spec = hostrecord.RERUN_TREES[kind]

    def rerun(cmd, **kwargs):  # stands in for the sandbox jobs: copies the committed files
        out = Path(cmd[cmd.index("--out") + 1])
        if not out.exists():
            shutil.copytree(_device_tree(tmp_path / "src", kind), out)
        return subprocess.CompletedProcess(cmd, 0)

    monkeypatch.setattr(hostrecord.subprocess, "run", rerun)
    out = tmp_path / "record.json"
    args = ["--kind", kind, "--scratch", str(tmp_path / "rerun"), "--out", str(out)]
    assert hostrecord.main(args) == 0
    rec = json.loads(out.read_text("utf-8"))
    assert list(rec[spec.times_key]) == _labels(kind)
    assert f"({spec.prefix})" in rec["result"]
    want = hostrecord.calibration_manifest_digest(MANIFEST, spec.prefix, _extra(kind))
    assert rec[f"manifest_{kind}"] == want
