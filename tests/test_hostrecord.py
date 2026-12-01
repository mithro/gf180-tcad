# SPDX-License-Identifier: Apache-2.0
"""The host record of a SPICE reference rerun (gf180tcad.hostrecord, issue #144)."""

from __future__ import annotations

import hashlib
import json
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


def test_the_rerun_tree_is_never_the_reference(tmp_path):
    with pytest.raises(SystemExit):
        hostrecord.main(["--jobs", "1", "--scratch", str(ROOT / "results" / "spice")])


def test_a_dirty_checkout_is_refused(tmp_path, monkeypatch):
    """The record's commit must name the code that ran, so uncommitted changes stop it before
    any simulator runs."""
    monkeypatch.setattr(hostrecord, "_git", lambda *a: " M src/x.py" if a[0] == "status" else "c")
    ran = []
    monkeypatch.setattr(hostrecord.reference, "main", lambda argv: ran.append(argv) or 0)
    with pytest.raises(SystemExit):
        hostrecord.main(["--jobs", "1", "--scratch", str(tmp_path / "rerun")])
    assert not ran
