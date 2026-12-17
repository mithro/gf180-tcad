# SPDX-License-Identifier: Apache-2.0
"""Where a rerun's scratch tree may go (issue #284).

The reruns that check committed results byte for byte (:mod:`gf180tcad.hostrecord`,
:repo:`tools/crosscheck-tcad-run`) write, and may clear, a scratch tree. A mistyped path must never
reach committed results or someone's files. :func:`unsafe` refuses a path that:

- has a ``results`` component (this checkout's or another's committed results);
- is the filesystem root or the home folder, or holds one of them;
- lies in a git checkout, unless it is under this checkout's ``tmp/`` (and not ``tmp/`` itself,
  which holds other sessions' files).

A path outside every checkout, such as one under ``~/.cache`` or a CI runner's temporary
folder, passes.
"""

from __future__ import annotations

import subprocess
from pathlib import Path

# Bound at import: tests that stub subprocess.run to catch a rerun starting must not catch this
# module's git query.
_run = subprocess.run


def _work_tree(path: Path) -> Path | None:
    """The top of the git checkout that holds ``path`` (or its nearest existing parent), or None
    when it is in none."""
    probe = path
    while not probe.exists():
        probe = probe.parent
    if not probe.is_dir():
        probe = probe.parent
    res = _run(["git", "-C", str(probe), "rev-parse", "--show-toplevel"],
               capture_output=True, text=True, check=False)  # fmt: skip
    return Path(res.stdout.strip()).resolve() if res.returncode == 0 else None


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
