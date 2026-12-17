# SPDX-License-Identifier: Apache-2.0
"""Where a rerun's scratch tree may go (issue #284).

The reruns that check committed results byte for byte (:mod:`gf180tcad.hostrecord`,
:repo:`tools/crosscheck-tcad-run`) write, and may clear, a scratch tree. A mistyped path must never
reach committed results or someone's files. :func:`unsafe` refuses a path that:

- has a ``results`` component (this checkout's or another's committed results);
- is the filesystem root or the home folder, or holds one of them;
- lies in a git checkout, unless it is under this checkout's ``tmp/`` (and not ``tmp/`` itself,
  which holds other sessions' files).

A checkout is found by its ``.git`` entry (a folder, or the file of a worktree or a submodule)
in the path or a parent, not by asking git, so a checkout git cannot read (a worktree whose admin
folder was pruned, one owned by another user) is still refused. A clone or submodule inside this
checkout is its own checkout and is refused too.

A path outside every checkout, such as one under ``~/.cache`` or a CI runner's temporary
folder, passes. A checkout that itself lies under a folder named ``results`` refuses every
path.
"""

from __future__ import annotations

from pathlib import Path


def _work_tree(path: Path) -> Path | None:
    """The nearest of ``path`` and its parents that holds a ``.git`` entry, or None."""
    for top in (path, *path.parents):
        git = top / ".git"
        if git.exists() or git.is_symlink():
            return top
    return None


def unsafe(path: Path, repo_root: Path) -> str | None:
    """Why ``path`` may not hold a rerun's scratch tree, or None when it may (see the module
    notes). ``repo_root`` is this checkout."""
    p = Path(path).resolve()
    if "results" in p.parts:
        return "is inside a results folder"
    home = Path.home().resolve()
    if p == Path(p.anchor) or p == home or home.is_relative_to(p):
        return "is the filesystem root or the home folder, or holds one of them"
    top = _work_tree(p)
    if top is None:
        return None
    root = Path(repo_root).resolve()
    tmp = root / "tmp"
    if top == root and p.is_relative_to(tmp) and p != tmp:
        return None
    return f"is inside the git checkout {top}, not under this checkout's tmp/"
