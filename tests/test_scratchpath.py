# SPDX-License-Identifier: Apache-2.0
"""Where a rerun's scratch tree may go (gf180tcad.scratchpath, issue #284)."""

from __future__ import annotations

import importlib.machinery
import importlib.util
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from gf180tcad import hostrecord, scratchpath

ROOT = Path(__file__).resolve().parents[1]


def _checkout(path: Path) -> Path:
    """A git checkout at ``path`` with a committed results/ folder, as another clone would be."""
    (path / "results" / "tcad" / "calibration").mkdir(parents=True)
    subprocess.run(["git", "init", "-q", str(path)], check=True)
    return path


def test_this_checkouts_tmp_is_allowed_but_not_tmp_itself():
    assert scratchpath.unsafe(ROOT / "tmp" / "calibration-host-rerun", ROOT) is None
    assert scratchpath.unsafe(ROOT / "tmp", ROOT)
    assert scratchpath.unsafe(ROOT / "src", ROOT)
    assert scratchpath.unsafe(ROOT, ROOT)


def test_outside_every_checkout_is_allowed(tmp_path):
    assert scratchpath.unsafe(tmp_path / "rerun", ROOT) is None


@pytest.mark.parametrize("where", ["results", "results/tcad/calibration", "tmp/x", "src", "."])
def test_another_checkout_is_refused(tmp_path, where):
    other = _checkout(tmp_path / "other")
    assert scratchpath.unsafe(other / where, ROOT)


def test_a_checkout_git_cannot_read_is_refused(tmp_path):
    """A worktree whose admin folder was pruned: git fails on it, the guard still refuses."""
    stale = tmp_path / "stale"
    (stale / "src").mkdir(parents=True)
    (stale / ".git").write_text("gitdir: /nonexistent/.git/worktrees/x\n")
    assert "git checkout" in scratchpath.unsafe(stale / "src", ROOT)
    assert scratchpath.unsafe(stale / "absent" / "deeper", ROOT)
    dangling = tmp_path / "dangling"
    dangling.mkdir()
    (dangling / ".git").symlink_to(tmp_path / "nonexistent")
    assert "git checkout" in scratchpath.unsafe(dangling / "x", ROOT)


def test_a_clone_inside_this_checkouts_tmp_is_refused(tmp_path):
    """A separate checkout kept under this checkout's tmp/ is not this checkout's scratch."""
    (ROOT / "tmp").mkdir(exist_ok=True)  # untracked: a fresh checkout has none
    clone = Path(tempfile.mkdtemp(prefix="scratchpath-clone-", dir=ROOT / "tmp"))
    try:
        _checkout(clone)
        assert scratchpath.unsafe(clone / "src", ROOT)
        assert scratchpath.unsafe(clone / "tmp" / "x", ROOT)
    finally:
        shutil.rmtree(clone)


def test_a_results_folder_anywhere_is_refused(tmp_path):
    assert "results" in scratchpath.unsafe(tmp_path / "results" / "x", ROOT)


def test_home_and_root_are_refused():
    assert scratchpath.unsafe(Path.home(), ROOT)
    assert scratchpath.unsafe(Path("/"), ROOT)


def test_hostrecord_refuses_another_checkouts_calibration(tmp_path, monkeypatch):
    """hostrecord stops before anything runs when --scratch is another checkout's committed
    calibration folder, whose five files have the calibration's own names."""
    other = _checkout(tmp_path / "other")
    target = other / "results" / "tcad" / "calibration"
    (target / "nfet_05v0.json").write_text("{}")
    monkeypatch.setattr(hostrecord, "_git", lambda *a: "" if a[0] == "status" else "c")

    def started(*a, **k):  # a regressed guard fails here and starts no simulator
        raise AssertionError(f"a guard let a rerun start: {a}")

    monkeypatch.setattr(hostrecord.subprocess, "run", started)
    monkeypatch.setattr(hostrecord.reference, "main", started)
    monkeypatch.setattr(hostrecord, "CALIBRATION_RECORD", tmp_path / "host-calibration.json")
    monkeypatch.setattr(
        hostrecord,
        "TREE_RECORDS",
        {k: tmp_path / f"host-{k}.json" for k in hostrecord.TREE_RECORDS},
    )
    with pytest.raises(SystemExit):
        hostrecord.main(["--kind", "calibration", "--scratch", str(target)])
    assert (target / "nfet_05v0.json").exists()


def test_crosscheck_tcad_run_refuses_another_checkout(tmp_path):
    """tools/crosscheck-tcad-run refuses --out in another checkout, even with --clean."""
    path = ROOT / "tools" / "crosscheck-tcad-run"
    loader = importlib.machinery.SourceFileLoader("crosscheck_tcad_run_284", str(path))
    spec = importlib.util.spec_from_loader(loader.name, loader)
    tool = importlib.util.module_from_spec(spec)
    loader.exec_module(tool)
    other = _checkout(tmp_path / "other")
    out = other / "tmp" / "q"
    out.mkdir(parents=True)
    (out / "f").write_text("x")
    with pytest.raises(ValueError, match="git checkout"):
        tool.check_out(out, clean=True)
    assert (out / "f").exists()
