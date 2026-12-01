# SPDX-License-Identifier: Apache-2.0
"""The caps of the two docs skills of spec §10.3, measured over the docs sources.

- writing-sourced-docs: the vendored ``tools/measure_docs.py`` (paragraph 100, list item 60,
  sentence 45, table cell 25 and first sentence 25 words).
- docs-writing: the vendored ``tools/docs_lint.py`` (banned words and phrases, sentence 25 words,
  lists of 7, 15 links per page, titles, headings, alt text), with ``--no-front-matter``.

The pages do not meet every cap yet, so ``tests/doc_measure_baseline.json`` holds the current
count of each kind of finding, and a count may only fall. Lower the baseline in the PR that
fixes pages: ``uv run --locked python tests/test_doc_measure.py --write-baseline``.

Two kinds of measure_docs.py finding are not counted, by the house decision on citations of
spec §10.3 (inline links and MyST roles, no footnotes): "inline URL not in any footnote
definition" and "number with no marker or 'typical' label".
"""

from __future__ import annotations

import json
import re
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest
from doc_style import ROOT, source_pages

TOOL = ROOT / "tools" / "measure_docs.py"
LINT = ROOT / "tools" / "docs_lint.py"
BASELINE = Path(__file__).with_name("doc_measure_baseline.json")
NOT_COUNTED = ("inline URL not in any footnote definition", "number with no marker")


def _measure() -> Counter:
    pages = [str(p) for p in source_pages()]
    r = subprocess.run(
        [sys.executable, "-I", str(TOOL), *pages], capture_output=True, text=True, check=False
    )
    assert r.returncode in (0, 1), r.stderr
    counts: Counter = Counter()
    for line in r.stdout.splitlines():
        if line.endswith("file(s) measured") or any(k in line for k in NOT_COUNTED):
            continue
        m = re.search(r": (first sentence|sentence|paragraph|item|cell) \d+ words", line)
        kind = m.group(1) if m else "footnote"
        counts[f"measure_docs {kind}"] += 1
    return counts


def _lint() -> Counter:
    pages = [str(p) for p in source_pages()]
    r = subprocess.run(
        [sys.executable, "-I", str(LINT), "--no-front-matter", *pages],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert r.returncode in (0, 1), r.stderr
    counts: Counter = Counter()
    for line in (r.stdout + r.stderr).splitlines():
        m = re.search(r": (FAIL|warn) (.*)$", line)
        if not m:
            continue
        what = re.sub(r"\d+", "N", m.group(2)).split(":")[0]
        what = re.sub(r" '.*", "", what)
        counts[f"docs_lint {m.group(1)} {what}"] += 1
    return counts


def current() -> dict[str, int]:
    return dict(sorted((_measure() + _lint()).items()))


def test_measure_docs_selftest():
    r = subprocess.run([sys.executable, "-I", str(TOOL), "--selftest"], capture_output=True,
                       text=True, check=False)  # fmt: skip
    assert r.returncode == 0 and "selftest OK" in r.stdout, r.stdout + r.stderr


def test_counts_do_not_grow():
    base = json.loads(BASELINE.read_text(encoding="utf-8"))
    now = current()
    grown = {k: (base.get(k, 0), v) for k, v in now.items() if v > base.get(k, 0)}
    assert not grown, f"findings grew (baseline, now): {grown}; fix the pages, see spec §10.3"


def test_table_cells_meet_the_cap():
    """Table cells are at the cap already: no measure_docs.py cell finding is allowed."""
    assert current().get("measure_docs cell", 0) == 0


if __name__ == "__main__" and sys.argv[1:] == ["--write-baseline"]:
    BASELINE.write_text(json.dumps(current(), indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(BASELINE.read_text(encoding="utf-8"))


def test_no_banned_words_or_forbidden_phrases():
    """docs-writing's banned words and forbidden phrases are at zero (spec §10.3)."""
    now = current()
    bad = {k: v for k, v in now.items() if "forbidden phrase" in k or "banned word" in k}
    assert not any(bad.values()), bad


# --- substitutions filled in (#245) -----------------------------------------------------------
_SUBST = re.compile(r"\{\{\s*(\w+)\s*\}\}")


def _substitutions() -> dict[str, str]:
    """``myst_substitutions`` as ``docs/conf.py`` builds them for the docs build."""
    import importlib

    sys.path.insert(0, str(ROOT / "docs"))
    try:
        return dict(importlib.import_module("conf").myst_substitutions)
    finally:
        sys.path.remove(str(ROOT / "docs"))


#: Kinds the filled-in check leaves out: a tool substitution renders as a link, so the link count
#: of a page with many tool names is a separate question (#247).
FILLED_IN_SKIPPED = ("links on the page",)


def _page_findings(page: str) -> Counter:
    """Every counted finding of both linters on one page, by kind (as the ceilings count them)."""
    counts: Counter = Counter()
    for tool, args in ((TOOL, []), (LINT, ["--no-front-matter"])):
        r = subprocess.run([sys.executable, "-I", str(tool), *args, page],
                           capture_output=True, text=True, check=False)  # fmt: skip
        assert r.returncode in (0, 1), r.stderr
        for line in r.stdout.splitlines():
            if any(k in line for k in NOT_COUNTED + FILLED_IN_SKIPPED):
                continue
            if tool == TOOL:
                m = re.search(r": (first sentence|sentence|paragraph|item|cell) \d+ words", line)
                if m:
                    counts[f"measure_docs {m.group(1)}"] += 1
                continue
            m = re.search(r": (FAIL|warn) (.*)$", line)
            if m:
                what = re.sub(r" '.*", "", re.sub(r"\d+", "N", m.group(2)).split(":")[0])
                counts[f"docs_lint {m.group(1)} {what}"] += 1
    return counts


def _filled_in_growth(pages: list[Path], subs: dict[str, str], tmp: Path) -> dict[str, dict]:
    """Pages where a kind of finding grows when every substitution is filled in: {page: {kind:
    (source, filled)}}. An unknown substitution name raises KeyError, so a missing value cannot
    pass unseen."""
    out = {}
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if not _SUBST.search(text):
            continue
        name = str(page.relative_to(ROOT)) if page.is_relative_to(ROOT) else page.name
        filled = tmp / name.replace("/", "__")
        filled.write_text(_SUBST.sub(lambda m: subs[m.group(1)], text), "utf-8")
        before, after = _page_findings(str(page)), _page_findings(str(filled))
        grown = {k: (before[k], v) for k, v in after.items() if v > before[k]}
        if grown:
            out[name] = grown
    return out


def test_filled_in_substitutions_add_no_finding(tmp_path):
    """docs_lint counts a substitution as one word (spec §10.3), and some render as a clause or
    a whole sentence: lint each page again with the values the docs build fills in, and allow
    no page more findings of any counted kind than its source shows (#245)."""
    grown = _filled_in_growth(source_pages(), _substitutions(), tmp_path)
    assert not grown, f"findings that grow once substitutions are filled in: {grown}"


def test_positive_control_filled_in_growth(tmp_path):
    """A one-word substitution that renders as 30 words is caught, and so is one that pushes a
    paragraph past five sentences; a short one is not; an unknown name raises."""
    page = tmp_path / "src" / "p.md"
    page.parent.mkdir()
    page.write_text("# T\n\nThe value is {{ long }} and that is all.\n", "utf-8")
    (tmp_path / "out").mkdir()
    long = " ".join(["word"] * 30)
    grown = _filled_in_growth([page], {"long": long}, tmp_path / "out")
    assert grown["p.md"]["docs_lint FAIL sentence of N words"] == (0, 1)
    assert _filled_in_growth([page], {"long": "short"}, tmp_path / "out") == {}
    many = "One. Two. Three. Four. Five. Six"
    assert (
        "docs_lint warn paragraph of N sentences (N to N wanted)"
        in _filled_in_growth([page], {"long": many}, tmp_path / "out")["p.md"]
    )
    with pytest.raises(KeyError):
        _filled_in_growth([page], {}, tmp_path / "out")
