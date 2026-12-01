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


def _sentence_fails(files: list[str]) -> Counter:
    r = subprocess.run(
        [sys.executable, "-I", str(LINT), "--no-front-matter", *files],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    assert r.returncode in (0, 1), r.stderr
    return Counter(
        Path(ln.split(":")[0]).name for ln in r.stdout.splitlines() if ": FAIL sentence of" in ln
    )


def _filled_in_growth(pages: list[Path], subs: dict[str, str], tmp: Path) -> dict[str, tuple]:
    """Pages whose count of over-long sentences grows when every substitution is filled in."""
    out = {}
    for page in pages:
        text = page.read_text(encoding="utf-8")
        if not _SUBST.search(text):
            continue
        filled = tmp / page.name
        filled.write_text(_SUBST.sub(lambda m: subs.get(m.group(1), m.group(0)), text), "utf-8")
        before, after = _sentence_fails([str(page)]), _sentence_fails([str(filled)])
        if after[page.name] > before[page.name]:
            out[page.name] = (before[page.name], after[page.name])
    return out


def test_filled_in_substitutions_add_no_long_sentence(tmp_path):
    """docs_lint counts a substitution as one word (spec §10.3), and some render as a clause or
    a whole sentence: lint each page again with the values the docs build fills in, and allow
    no page more over-long sentences than its source shows (#245)."""
    grown = _filled_in_growth(source_pages(), _substitutions(), tmp_path)
    assert not grown, (
        f"over-long sentences once substitutions are filled in (source, filled): {grown}"
    )


def test_positive_control_filled_in_growth(tmp_path):
    """A one-word substitution that renders as 30 words is caught; a short one is not."""
    page = tmp_path / "src" / "p.md"
    page.parent.mkdir()
    page.write_text("# T\n\nThe value is {{ long }} and that is all.\n", "utf-8")
    (tmp_path / "out").mkdir()
    long = " ".join(["word"] * 30)
    assert _filled_in_growth([page], {"long": long}, tmp_path / "out") == {"p.md": (0, 1)}
    assert _filled_in_growth([page], {"long": "short"}, tmp_path / "out") == {}
