# SPDX-License-Identifier: Apache-2.0
"""The explainer section ``docs/explained/`` and its machinery, :mod:`gf180tcad.explain`.

Every number on an explainer page enters by a ``{{ x_<name> }}`` substitution from
:mod:`gf180tcad.explain.numbers` (a committed file, a textbook entry or an idealised example),
and every figure is drawn by :mod:`gf180tcad.explain.figures` from committed files, in a light
and a dark twin. These tests hold the pages and the code to that (plan
``docs/superpowers/plans/2026-10-27-explainer-docs.md``, Global Constraints).
"""

from __future__ import annotations

import ast
import json
import math
import re
import subprocess
import sys
import textwrap
import tomllib
from collections import Counter
from itertools import pairwise
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
EXPLAINED = ROOT / "docs" / "explained"
LITERATURE = ROOT / "docs" / "limitations" / "literature.md"
TEXTBOOK = ROOT / "data" / "explain" / "textbook.toml"
DISPLAY = ROOT / "data" / "render" / "display.toml"
EXPLAIN_SRC = ROOT / "src" / "gf180tcad" / "explain"
SRC = ROOT / "src"

_SUBST = re.compile(r"\{\{\s*(x_\w+)\s*\}\}")


def pages() -> list[Path]:
    return sorted(EXPLAINED.glob("*.md"))


def explanation_pages() -> list[Path]:
    return [p for p in pages() if p.name != "index.md"]


def _numbers():
    from gf180tcad.explain import numbers

    return numbers


# --- the number registry ---------------------------------------------------------------------


def test_there_are_pages():
    assert (EXPLAINED / "index.md").is_file()
    assert explanation_pages(), "docs/explained/ holds no explanation page"


def test_substitutions_defined():
    from gf180tcad import explain

    subs = explain.substitutions()
    for page in pages():
        for name in _SUBST.findall(page.read_text(encoding="utf-8")):
            assert name in subs, f"{page.relative_to(ROOT)}: {{{{ {name} }}}} is not registered"


def _used_names() -> set[str]:
    used: set[str] = set()
    for page in pages():
        for key in _SUBST.findall(page.read_text(encoding="utf-8")):
            used.add(key.removeprefix("x_").removesuffix("_label"))
    return used


def test_every_registered_number_is_used():
    """A registry entry is on a page, or is an input of one that is (directly or not)."""
    numbers = _numbers()
    needed = set(_used_names()) & set(numbers.REGISTRY)
    todo = list(needed)
    while todo:
        for i in numbers.REGISTRY[todo.pop()].inputs:
            if i not in needed:
                needed.add(i)
                todo.append(i)
    unused = sorted(set(numbers.REGISTRY) - needed)
    assert not unused, f"registered but on no page and input of none: {unused}"


def test_inputs_are_registered_and_kinds_closed():
    numbers = _numbers()
    for n in numbers.REGISTRY.values():
        assert n.kind in numbers.KINDS, n
        for i in n.inputs:
            assert i in numbers.REGISTRY, f"{n.name}: input {i!r} is not registered"
        if n.kind == "idealised":
            assert n.formula and n.inputs, f"{n.name}: an idealised number is a formula"
        else:
            assert n.source and n.key, f"{n.name}: a {n.kind} number is read from a file"


def test_sources_exist():
    for n in _numbers().REGISTRY.values():
        if n.source is not None:
            assert (ROOT / n.source).is_file(), f"{n.name}: {n.source} does not exist"
            _numbers().value(n.name)  # the key resolves


def test_textbook_entries_cite_literature():
    anchors = set(re.findall(r"^\((lit-[\w-]+)\)=$", LITERATURE.read_text("utf-8"), re.MULTILINE))
    numbers = _numbers()
    textbook = [n for n in numbers.REGISTRY.values() if n.kind == "textbook"]
    for n in textbook:
        assert n.source in (
            str(TEXTBOOK.relative_to(ROOT)),
            str(DISPLAY.relative_to(ROOT)),
        ), n
        cite = numbers.citation(n.name)
        found = re.findall(r"\((lit-[\w-]+)\)", cite)
        assert found and set(found) <= anchors, f"{n.name}: {cite!r} names no literature anchor"


def _toml_keys(path: Path) -> set[tuple[str, str]]:
    if not path.is_file():
        return set()
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    meta = ("sources", "units")  # each table's metadata, not values
    return {(s, k) for s, t in data.items() if isinstance(t, dict) for k in t if k not in meta}


def test_no_textbook_value_twice():
    both = _toml_keys(TEXTBOOK) & _toml_keys(DISPLAY)
    assert not both, f"defined in both {TEXTBOOK.name} and {DISPLAY.name}: {sorted(both)}"


def test_value_text_and_labels():
    numbers = _numbers()
    subs = numbers.substitutions()
    for name, n in numbers.REGISTRY.items():
        assert subs[f"x_{name}"] == numbers.text(name)
        assert subs[f"x_{name}_label"] == numbers.LABELS[n.kind]
        assert math.isfinite(numbers.value(name))


@pytest.mark.parametrize(
    ("value", "digits", "unit", "text"),
    [
        (8.813323306821749e16, 3, "cm⁻³", "8.81\u00a0×\u00a010¹⁶\u00a0cm⁻³"),
        (1e20, 2, "cm⁻³", "1.0\u00a0×\u00a010²⁰\u00a0cm⁻³"),
        (8265841554.853887, 3, "cm⁻³", "8.27\u00a0×\u00a010⁹\u00a0cm⁻³"),
        (298.15, 5, "K", "298.15\u00a0K"),
        (775.2, 3, "cm⁻³", "775\u00a0cm⁻³"),
        (0.0371, 2, "V", "0.037\u00a0V"),
        (-0.25, 2, "V", "−0.25\u00a0V"),
        (2.15, 3, "fF/µm²", "2.15\u00a0fF/\u2060µm²"),
        (0.67, 2, "%", "0.67\u00a0%"),
    ],
)
def test_format(value, digits, unit, text):
    assert _numbers().format_value(value, digits, unit) == text


def test_committed_values_are_the_files():
    """Three entries traced to their files by hand (not through the registry's own reader)."""
    numbers = _numbers()
    meta = json.loads(
        (ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated/per_area.meta.json").read_text("utf-8")
    )
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    assert numbers.value("n_ch_nfet_cal") == meta["stack"]["n_ch_cm3"]
    assert numbers.value("n_i_tcad") == meta["constants"]["n_i_cm3"]
    assert numbers.value("ngate_nfet") == proc["param"]["ngate_cm3"]["value"]


def test_conf_merges_the_substitutions():
    sys.path.insert(0, str(ROOT / "docs"))
    try:
        import importlib

        conf = importlib.import_module("conf")
    finally:
        sys.path.remove(str(ROOT / "docs"))
    from gf180tcad import explain

    subs = explain.substitutions()
    for key, val in subs.items():
        assert conf.myst_substitutions[key] == val
    assert not set(subs) & set(conf._TOOLS)


def _sentences(text: str) -> list[str]:
    """The prose sentences of a page, wrapped lines joined (display math and directives kept
    whole, so a sentence never spans them)."""
    paras = re.split(r"\n\s*\n", re.sub(r"\$\$.*?\$\$", "\n\n", text, flags=re.DOTALL))
    out = []
    for para in paras:
        flat = " ".join(para.split())
        out += re.split(r"(?<=[.?!])\s+(?=[A-Z{])", flat)
    return out


def unlabelled(text: str) -> list[str]:
    """Sentences carrying a textbook value without a literature link, or an idealised value
    without the word "idealised"."""
    reg = _numbers().REGISTRY
    bad = []
    for sent in _sentences(text):
        for key in _SUBST.findall(sent):
            n = reg.get(key.removeprefix("x_"))
            if n is None:
                continue
            if n.kind == "textbook" and not re.search(r"<lit-[\w-]+>`", sent):
                bad.append(sent)
            if n.kind == "idealised" and "idealised" not in sent:
                bad.append(sent)
    return bad


def test_non_committed_values_are_labelled():
    bad = [f"{p.name}: {s}" for p in pages() for s in unlabelled(p.read_text("utf-8"))]
    assert not bad, "\n".join(bad)


# A textbook entry of the test's own for the controls, read from the display file.
_NC = {"name": "nc_si", "kind": "textbook", "unit": "cm⁻³", "digits": 2,
       "source": "data/render/display.toml", "key": {"toml": ["silicon", "nc_cm3"]}}  # fmt: skip


@pytest.fixture
def textbook_entry(monkeypatch):
    numbers = _numbers()
    monkeypatch.setitem(numbers.REGISTRY, "nc_si", numbers.Number(**_NC))
    numbers.value.cache_clear()
    yield numbers
    numbers.value.cache_clear()


def test_citation_reads_the_sources_table(textbook_entry):
    cite = textbook_entry.citation("nc_si")
    assert "(lit-wikipedia-effective-mass)" in cite and "1.09 m_0" in cite
    with pytest.raises(ValueError, match="not a textbook value"):
        textbook_entry.citation("n_i_tcad")


def test_positive_control_unlabelled(textbook_entry):
    text = "Electrons number {{ x_n_minority_nfet }} here. The gap uses {{ x_nc_si }} as well.\n"
    assert len(unlabelled(text)) == 2
    ok = (
        "In an idealised example electrons number {{ x_n_minority_nfet }}. It uses"
        " {{ x_nc_si }} ({ref}`Sze and Ng <lit-sze>`).\n"
    )
    assert unlabelled(ok) == []


# --- the idealised formulas ------------------------------------------------------------------


def test_idealised_table_is_closed_and_documented():
    from gf180tcad.explain import idealised

    assert set(idealised.FORMULAS) == {
        "abrupt_junction", "boltzmann_fermi", "built_in_potential", "degenerate_offset",
        "depletion_width", "mass_action", "bulk_potential", "flat_band", "threshold",
        "depletion_depth", "surface_bending", "atoms_per_dopant", "doping_mobility",
        "resistivity", "intrinsic_resistivity", "dos_at_temperature",
    }  # fmt: skip
    for f in idealised.FORMULAS.values():
        doc = " ".join((f.fn.__doc__ or "").split())
        assert f.equation in doc and f"Reference: {f.reference}." in doc, f.name


def test_derive_against_hand_values():
    """Each idealised formula against a value worked by hand.

    - mass_action: n_i = 1e10 cm⁻³ and N_A = 1e17 cm⁻³ give n = n_i²/N_A = 1e20/1e17 = 1e3.
    - boltzmann_fermi: n = 1e17, n_i = 1e10, V_t = 0.025 V give E_F − E_i =
      0.025·ln(1e7) = 0.025 × 16.11810 = 0.4029524 eV.
    - degenerate_offset: F_½(0) = 0.7651470 (the tabulated Fermi–Dirac integral at η = 0,
      Blakemore 1982, Solid-State Electron. 25, 1067, Table 1). At n/N_c = 0.7651470 Fermi–Dirac
      puts the Fermi level at the band edge (η = 0), Boltzmann at η = ln(0.7651470) = −0.267683,
      so with V_t = 0.025 V the offset is 0.025 × 0.267683 = 6.692 mV.
    - degenerate_offset at n/N_c = 1e20/2.8e19 = 3.5714: the Joyce–Dixon series
      η = ln r + r/√8 + (3/16 − √3/9)·r² ≈ 1.27297 + 1.26270 − 0.06316 = 2.4725 gives
      (2.4725 − 1.27297) × 0.025 = 30.0 mV, within 1 mV of the exact inverse (the series'
      next terms are below 0.04 in η at this r).
    """
    from gf180tcad.explain import idealised

    assert idealised.mass_action(1e10, 1e17) == pytest.approx(1e3, rel=1e-12)
    assert idealised.boltzmann_fermi(1e17, 1e10, 0.025) == pytest.approx(0.4029524, rel=1e-6)
    assert idealised.degenerate_offset(0.7651470 * 2.8e19, 2.8e19, 0.025) == pytest.approx(
        6.692e-3, abs=2e-6
    )
    assert idealised.degenerate_offset(1e20, 2.8e19, 0.025) == pytest.approx(30.0e-3, abs=1e-3)


def test_no_formula_twice():
    from gf180tcad import derive
    from gf180tcad.explain import idealised

    assert not set(idealised.FORMULAS) & set(derive.FORMULAS)
    eq_d = {f.equation for f in derive.FORMULAS.values()}
    for f in idealised.FORMULAS.values():
        assert f.equation not in eq_d, f.name


# --- no bare numbers on a page ---------------------------------------------------------------

# Proper names that carry digits, allowed in prose (plan, Global Constraints).
PROPER_NAMES = (
    "GF180MCU",
    "gf180mcu",
    "5 V transistor",
    "nfet_05v0",
    "pfet_05v0",
    "1D",
    "2D",
    "3D",
    "BSIM4",
    "Poly2",  # the PDK's gate layer, named in the plan view's alt text
    "Tier 1",
    "Tier 2",
    "Tier 3",
)
_GEOMETRY_ID = re.compile(r"\bw\d+p\d+_l\d+p\d+\b")
_STRIP = (
    re.compile(r"\$\$.*?\$\$", re.DOTALL),  # display math
    re.compile(r"\$[^$\n]+\$"),  # inline math
    re.compile(r"<!--.*?-->", re.DOTALL),  # comments
    re.compile(r"\{[\w:.-]+\}`[^`]*`"),  # roles and their targets
    re.compile(r"`[^`]*`"),  # code spans
    _SUBST,  # substitutions
    re.compile(r"\]\([^)]*\)"),  # link targets
    re.compile(r"\bch\. \d+"),  # citation: chapter
    re.compile(r"§\d+(\.\d+)*"),  # citation: section
    re.compile(r"(?<![\w#])#\d+"),  # issue and PR numbers
    _GEOMETRY_ID,
)


def bare_numbers(text: str) -> list[tuple[int, str]]:
    """(line, text) of each line of ``text`` holding a digit outside the allowed places."""
    out = []
    for i, line in enumerate(_strip_blocks(text).splitlines(), 1):
        if re.search(r"<!--\s*number-ok:\s*\S", line):
            continue
        s = line
        for rx in _STRIP:
            s = rx.sub(" ", s)
        for name in PROPER_NAMES:
            s = s.replace(name, " ")
        if re.search(r"[0-9]", s):
            out.append((i, line))
    return out


def _strip_blocks(text: str) -> str:
    """Blank the display-math blocks (keeping line numbers) and the directive option lines,
    except the text of an ``:alt:`` line, which the reader sees and the scan reads."""
    text = re.sub(r"\$\$.*?\$\$", lambda m: "\n" * m.group(0).count("\n"), text, flags=re.DOTALL)
    text = re.sub(r"^:alt:", "", text, flags=re.MULTILINE)
    return re.sub(r"^:[\w-]+:.*$", "", text, flags=re.MULTILINE)


def test_no_bare_numbers():
    problems = [
        f"{p.relative_to(ROOT)}:{i}: {line}" for p in pages() for i, line in bare_numbers(p.read_text("utf-8"))
    ]  # fmt: skip
    assert not problems, "\n".join(problems)


def test_positive_control_bare_numbers():
    bad = (
        "The body holds 1.7e17 acceptors per cubic centimetre.\nAt 300 K it is intrinsic.\n"
        ":alt: A curve that peaks at 1e17.\n:figclass: only-light\n"
    )
    assert [i for i, _ in bare_numbers(bad)] == [1, 2, 3]
    good = textwrap.dedent(
        """\
        The body holds {{ x_n_ch_nfet_cal }} of acceptors ({ref}`Sze and Ng, ch. 1 <lit-sze>`).
        The GF180MCU 5 V transistor {term}`nfet_05v0` in 1D and 2D, $n p = n_i^2$, see #46.
        $$
        n = 10^{17}
        $$
        A typed 42 here is allowed. <!-- number-ok: a control -->
        """
    )
    assert bare_numbers(good) == []


# --- the figure module -----------------------------------------------------------------------


# The two tables a figure module may hold numbers in: STYLE (sizes, colours, line widths, label
# offsets, scale factors) and UNITS (unit conversions).
TABLES = ("STYLE", "UNITS")


def _table_nodes(tree: ast.Module) -> list[ast.AST]:
    out = []
    for node in tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign):
            targets = node.targets if isinstance(node, ast.Assign) else [node.target]
            if any(isinstance(t, ast.Name) and t.id in TABLES for t in targets):
                out.append(node)
    return out


def numeric_literals(source: str) -> list[tuple[int, object]]:
    """(line, value) of each number literal outside the tables, other than 0, 1, 2."""
    tree = ast.parse(source)
    allowed = {n for t in _table_nodes(tree) for n in ast.walk(t)}
    doc_nodes = {
        n.body[0].value
        for n in ast.walk(tree)
        if isinstance(n, ast.Module | ast.FunctionDef | ast.ClassDef)
        and n.body
        and isinstance(n.body[0], ast.Expr)
        and isinstance(n.body[0].value, ast.Constant)
    }
    out = []
    for node in ast.walk(tree):
        if node in allowed or node in doc_nodes or not isinstance(node, ast.Constant):
            continue
        v = node.value
        if isinstance(v, int | float | complex) and not isinstance(v, bool) and v not in (0, 1, 2):
            out.append((node.lineno, v))
    return out


@pytest.mark.parametrize("module", ["figures.py", "model.py"])
def test_figure_code_has_no_numeric_literals(module):
    found = numeric_literals((EXPLAIN_SRC / module).read_text(encoding="utf-8"))
    assert not found, f"{module}: number literals outside {TABLES}: {found}"


def test_positive_control_numeric_literals():
    src = "STYLE = {'w': 6.4}\nUNITS = {'nm_per_um': 1e3}\ndef f(x):\n    return x * 40 + 1\n"
    assert numeric_literals(src) == [(4, 40)]


def test_figures_have_dark_twins(tmp_path):
    from gf180tcad.explain import figures

    figures.write_all(tmp_path)
    light = sorted(p.name.removesuffix("-light.svg") for p in tmp_path.glob("*-light.svg"))
    dark = sorted(p.name.removesuffix("-dark.svg") for p in tmp_path.glob("*-dark.svg"))
    assert light and light == dark == sorted(figures.FIGURES)
    for name in light:
        a = (tmp_path / f"{name}-light.svg").read_bytes()
        b = (tmp_path / f"{name}-dark.svg").read_bytes()
        assert a.startswith(b"<?xml") and b.startswith(b"<?xml") and a != b
    for page in explanation_pages():
        text = page.read_text(encoding="utf-8")
        for name in re.findall(r"/_generated/explained/([\w-]+)-light\.svg", text):
            assert f"/_generated/explained/{name}-dark.svg" in text, (page.name, name)
            assert name in figures.FIGURES, (page.name, name)
        assert text.count(":figclass: only-light") == text.count(":figclass: only-dark"), page


def test_figures_legible_at_400px():
    """An SVG is scaled to the content width, so text at 400 px is pt × 400 / (width_in × 72)."""
    from gf180tcad.explain import figures

    width_in, _height_in = figures.STYLE["size_in"]
    px = figures.STYLE["text_pt"] * 400 / (width_in * 72)
    assert px >= 9, f"{px:.1f} px at 400 px"


# --- copied images and their licence notes ---------------------------------------------------

IMAGES = EXPLAINED / "images"
_LICENCE_LINE = re.compile(r"^Licence:\s*\S", re.MULTILINE)
_SOURCE_LINE = re.compile(r"^Source:\s*https://\S", re.MULTILINE)


def licence_problems(images: Path) -> list[str]:
    """Each copied image needs ``<name>.licence.txt`` beside it naming its source and licence;
    each note needs its image."""
    out = []
    for f in sorted(images.iterdir()):
        if f.name.endswith(".licence.txt"):
            if not (images / f.name.removesuffix(".licence.txt")).is_file():
                out.append(f"{f.name}: a licence note with no image")
            continue
        note = images / f"{f.name}.licence.txt"
        if not note.is_file():
            out.append(f"{f.name}: no licence note")
            continue
        text = note.read_text(encoding="utf-8")
        if not _LICENCE_LINE.search(text):
            out.append(f"{note.name}: no 'Licence:' line")
        if not _SOURCE_LINE.search(text):
            out.append(f"{note.name}: no 'Source: https://' line")
    return out


def test_every_copied_image_has_a_licence_note():
    assert IMAGES.is_dir() and any(IMAGES.iterdir())
    problems = licence_problems(IMAGES)
    assert not problems, "\n".join(problems)


def test_positive_control_licence_notes(tmp_path):
    (tmp_path / "a.png").write_bytes(b"x")
    (tmp_path / "b.jpg").write_bytes(b"x")
    (tmp_path / "b.jpg.licence.txt").write_text(
        "Source: https://example.org/b\nLicence:\n", encoding="utf-8"
    )
    (tmp_path / "c.png.licence.txt").write_text(
        "Source: https://x\nLicence: CC BY\n", encoding="utf-8"
    )
    assert licence_problems(tmp_path) == [
        "a.png: no licence note",
        "b.jpg.licence.txt: no 'Licence:' line",
        "c.png.licence.txt: a licence note with no image",
    ]


def test_every_copied_image_is_on_a_page():
    used = "".join(p.read_text(encoding="utf-8") for p in pages())
    for f in IMAGES.iterdir():
        if not f.name.endswith(".licence.txt"):
            assert f"images/{f.name}" in used, f.name


def test_exaggeration_statement_follows_the_scales():
    from gf180tcad.explain import model

    assert model.exaggeration({}) == "Drawn to scale."
    assert model.exaggeration({"oxide": 1.0}) == "Drawn to scale."
    assert model.exaggeration({"oxide": 5.0}) == "Oxide thickness ×5, not to scale."


def test_model_reads_the_committed_stack():
    from gf180tcad.explain import model

    meta = json.loads(
        (ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated/per_area.meta.json").read_text("utf-8")
    )
    d = model.device("nfet_05v0", "calibrated", scales={})
    by = {layer.part: layer for layer in d.layers}
    assert [layer.part for layer in d.layers] == ["gate", "oxide", "body"]
    assert by["gate"].thickness_um == meta["stack"]["poly_um"]
    assert by["oxide"].thickness_um == meta["stack"]["t_ox_nm"] / 1000
    assert by["body"].thickness_um == meta["stack"]["body_um"]
    assert by["body"].doping_cm3 == meta["stack"]["n_ch_cm3"]
    assert (by["gate"].dopant, by["body"].dopant) == ("donor", "acceptor")
    p = model.device("pfet_05v0", "calibrated", scales={})
    assert [layer.dopant for layer in p.layers] == ["acceptor", None, "donor"]


# --- the pages -------------------------------------------------------------------------------

NOT_COUNTED = ("inline URL not in any footnote definition", "number with no marker")


def _cap_findings(files: list[str]) -> list[str]:
    """The findings of both docs linters on ``files`` that the house rules count."""
    m = subprocess.run(
        [sys.executable, "-I", str(ROOT / "tools" / "measure_docs.py"), *files],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    found = [
        ln for ln in m.stdout.splitlines()
        if not ln.endswith("file(s) measured") and not any(k in ln for k in NOT_COUNTED)
    ]  # fmt: skip
    lint = subprocess.run(
        [sys.executable, "-I", str(ROOT / "tools" / "docs_lint.py"), "--no-front-matter", *files],
        capture_output=True, text=True, check=False,
    )  # fmt: skip
    found += [
        ln for ln in (lint.stdout + lint.stderr).splitlines() if re.search(r": (FAIL|warn) ", ln)
    ]
    return found


def test_explained_pages_meet_every_cap():
    found = _cap_findings([str(p) for p in pages()])
    assert not found, "\n".join(found)


def test_explained_pages_meet_every_cap_with_substitutions_filled_in(tmp_path):
    """The linters see only ``{{ x_name }}`` in the source, so a long generated clause would
    pass them: lint each page again with every substitution filled in."""
    from gf180tcad import explain

    subs = explain.substitutions()
    files = []
    for page in pages():
        out = tmp_path / page.name
        out.write_text(_render(page.read_text(encoding="utf-8"), subs), "utf-8")
        files.append(str(out))
    found = _cap_findings(files)
    assert not found, "\n".join(found)


def test_positive_control_filled_in_caps(tmp_path):
    long = "The clause " + " ".join(["word"] * 30) + " ends here."
    page = tmp_path / "long.md"
    page.write_text("# Title\n\n{{ x_long }}\n", "utf-8")
    assert not _cap_findings([str(page)])
    page.write_text(_render(page.read_text("utf-8"), {"x_long": long}), "utf-8")
    assert _cap_findings([str(page)])


@pytest.mark.parametrize("page", explanation_pages(), ids=lambda p: p.name)
def test_explained_pages_are_explanations(page):
    text = page.read_text(encoding="utf-8")
    heads = re.findall(r"^## (.+)$", text, re.MULTILINE)
    assert 1 <= len(heads) <= 7, heads
    assert "Where this repo's results differ" in heads
    assert not re.search(r"^\s*\d+\. ", text, re.MULTILINE), "numbered steps on an explanation page"
    first_head = text.index("\n## ")
    assert "```{figure} /_generated/explained/" in text[:first_head], "no opening figure"
    assert len(re.findall(r"^# ", text, re.MULTILINE)) == 1


def test_landing_lists_every_page():
    text = (EXPLAINED / "index.md").read_text(encoding="utf-8")
    toc = re.search(r"```\{toctree\}\n(.*?)```", text, re.DOTALL)
    assert toc, "docs/explained/index.md has no toctree"
    entries = [ln.strip() for ln in toc.group(1).splitlines() if ln.strip() and ":" not in ln]
    names = [p.stem for p in explanation_pages()]
    assert sorted(entries) == sorted(names)
    for name in names:
        assert re.search(rf"^- \{{doc\}}`[^`<]+<{re.escape(name)}>`: ", text, re.MULTILINE), name
    prose = [
        ln for ln in text[: toc.start()].splitlines()
        if ln.strip() and not ln.startswith(("# ", "## ", "### ", "- ", "(")) and not ln.startswith("  ")
    ]  # fmt: skip
    assert len(prose) <= 2, f"a landing page is one line per destination: {prose}"
    # One heading per tier keeps each list within the 7-item cap.
    for head in re.findall(r"^## (.+)$", text[: toc.start()], re.MULTILINE):
        assert head in ("The basics", "The MOS capacitor", "The MOSFET"), head


def test_explained_is_first_in_the_top_toctree():
    text = (ROOT / "docs" / "index.md").read_text(encoding="utf-8")
    toc = re.search(r"```\{toctree\}\n(.*?)```", text, re.DOTALL).group(1)
    entries = [ln.strip() for ln in toc.splitlines() if ln.strip() and not ln.startswith(":")]
    assert entries[0] == "explained/index"
    assert "five sections" in text


# --- isolation from the generators -----------------------------------------------------------


def _module_file(name: str) -> Path | None:
    parts = name.split(".")
    base = SRC.joinpath(*parts)
    for cand in (base.with_suffix(".py"), base / "__init__.py"):
        if cand.is_file():
            return cand
    return None


def _imports(path: Path, modname: str) -> set[str]:
    out: set[str] = set()
    pkg = modname if path.name == "__init__.py" else modname.rpartition(".")[0]
    for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(node, ast.Import):
            out.update(a.name for a in node.names)
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = pkg.split(".")
                base = base[: len(base) - node.level + 1]
                mod = ".".join([*base, node.module] if node.module else base)
            else:
                mod = node.module or ""
            out.add(mod)
            out.update(f"{mod}.{a.name}" for a in node.names)
    return out


def hashed_closures() -> dict[str, list[str]]:
    """Every hashed module list: the TCAD entry points, the SPICE reference, the renders."""
    from gf180tcad import reference

    reg = json.loads((SRC / "gf180tcad" / "generators.json").read_text(encoding="utf-8"))
    out = {f"tcad:{k}": list(v) for k, v in reg["entry_points"].items()}
    out["spice:reference"] = list(reference.GENERATOR_MODULES)
    renders = reg.get("renders")
    if isinstance(renders, dict):
        out["renders"] = list(renders.get("shared_modules", [])) + list(
            renders.get("module_list", [])
        )
    return out


def test_explain_in_no_generator_closure():
    for closure, mods in hashed_closures().items():
        assert mods, closure
        for mod in mods:
            assert not mod.startswith("gf180tcad.explain"), (closure, mod)
            if closure != "renders":
                assert mod != "gf180tcad.quantity", (closure, mod)
            path = _module_file(mod)
            if path is None:
                continue
            bad = {i for i in _imports(path, mod) if i.startswith("gf180tcad.explain")}
            assert not bad, f"{closure}: {mod} imports {sorted(bad)}"


def test_positive_control_import_scan(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("from gf180tcad.explain import numbers\nfrom . import explain\n", "utf-8")
    found = _imports(f, "gf180tcad.m")
    assert "gf180tcad.explain.numbers" in found and "gf180tcad.explain" in found


def _explain_modules() -> list[tuple[Path, str]]:
    pkg = SRC / "gf180tcad" / "explain"
    out = []
    for path in sorted(pkg.rglob("*.py")):
        rel = path.relative_to(SRC).with_suffix("")
        parts = rel.parts[:-1] if path.name == "__init__.py" else rel.parts
        out.append((path, ".".join(parts)))
    return out


# The one explain module that may read through gf180tcad.tcad, and what it may import: the 1D
# reader and the process-file reader the results pages use, both standard-library only (plan,
# task E2 as built). Every other explain module imports nothing from gf180tcad.tcad, and
# gf180tcad.tcad.stack (gdsfactory, shapely) is forbidden everywhere.
TCAD_ALLOWED = {"gf180tcad.explain.data": ("gf180tcad.tcad.moscap1d", "gf180tcad.tcad.process")}


def tcad_import_violations(path: Path, mod: str) -> set[str]:
    """The ``gf180tcad.tcad`` imports of module ``mod`` (file ``path``) outside
    :data:`TCAD_ALLOWED`; the bare package name counts only where nothing else is imported."""
    tcad = {i for i in _imports(path, mod) if i.split(".")[:2] == ["gf180tcad", "tcad"]}
    allowed = TCAD_ALLOWED.get(mod, ())
    bad = {
        i for i in tcad
        if i != "gf180tcad.tcad" and not any(i == a or i.startswith(f"{a}.") for a in allowed)
    }  # fmt: skip
    if tcad == {"gf180tcad.tcad"}:
        bad.add("gf180tcad.tcad")
    return bad


def test_explain_imports_nothing_from_tcad():
    """The explainer redraws the cell from committed data; only ``explain.data`` reads through
    the two standard-library-only TCAD readers (:data:`TCAD_ALLOWED`)."""
    mods = _explain_modules()
    assert {m for _, m in mods} >= {"gf180tcad.explain", "gf180tcad.explain.model", *TCAD_ALLOWED}
    for path, mod in mods:
        bad = tcad_import_violations(path, mod)
        assert not bad, f"{mod} imports {sorted(bad)}"


def test_positive_control_tcad_import_scan(tmp_path):
    f = tmp_path / "m.py"
    f.write_text("import gf180tcad.tcad.stack\nfrom ..tcad import moscap1d\n", "utf-8")
    found = _imports(f, "gf180tcad.explain.m")
    assert "gf180tcad.tcad.stack" in found and "gf180tcad.tcad.moscap1d" in found
    # Any tcad import outside explain.data fails, even an allowed reader.
    assert tcad_import_violations(f, "gf180tcad.explain.model") == {
        "gf180tcad.tcad.stack", "gf180tcad.tcad.moscap1d",
    }  # fmt: skip
    # In explain.data the two readers pass and the stack still fails.
    assert tcad_import_violations(f, "gf180tcad.explain.data") == {"gf180tcad.tcad.stack"}
    g = tmp_path / "d.py"
    g.write_text("from gf180tcad.tcad import moscap1d, process\n", "utf-8")
    assert tcad_import_violations(g, "gf180tcad.explain.data") == set()
    assert tcad_import_violations(g, "gf180tcad.explain.figures") == {
        "gf180tcad.tcad.moscap1d", "gf180tcad.tcad.process",
    }  # fmt: skip


_DOCS_GROUP_ONLY = textwrap.dedent(
    """
    import sys
    for name in ("gdsfactory", "gplugins", "shapely", "gf180mcu", "devsim"):
        sys.modules[name] = None
    from pathlib import Path
    import gf180tcad.explain
    from gf180tcad.explain import figures, numbers
    figures.write_all(Path(sys.argv[1]))
    numbers.substitutions()
    print(sorted(p.name for p in Path(sys.argv[1]).iterdir()))
    """
)


def test_explain_runs_with_the_docs_group_only(tmp_path):
    r = subprocess.run(
        [sys.executable, "-c", _DOCS_GROUP_ONLY, str(tmp_path)],
        capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    assert r.returncode == 0, r.stderr[-3000:]
    assert "-dark.svg" in r.stdout and "-light.svg" in r.stdout


def test_glossary_terms_of_the_section():
    text = (ROOT / "docs" / "glossary.md").read_text(encoding="utf-8")
    terms = Counter(re.findall(r"^(\S[^\n]*)\n  ", text, re.MULTILINE))
    for t in (
        "electron",
        "hole",
        "dopant",
        "donor",
        "acceptor",
        "intrinsic carrier density",
        "majority carrier",
        "minority carrier",
    ):
        assert terms[t] == 1, t


# --- the oxide and poly-silicon page (task E1) -----------------------------------------------

OXIDE_PAGE = EXPLAINED / "oxide-and-poly.md"
_RESULT = "results/tcad/calibration/nfet_05v0.result.json"


def test_unitless_value_has_no_trailing_space():
    assert _numbers().format_value(3.9, 2, "") == "3.9"


def test_oxide_capacitance_is_the_shared_formula():
    """C_ox comes from gf180tcad.derive.oxide_capacitance, never from a second copy, and agrees
    with the calibration result's own check.

    Hand value: ε_ox = 3.9, ε_0 = 8.8541878128e-14 F/cm and TOXE = 15.2 nm = 1.52e-6 cm give
    C_ox = 3.9 × 8.8541878128e-14 / 1.52e-6 = 2.271798e-7 F/cm² = 2.271798 fF/µm².
    """
    from gf180tcad import derive
    from gf180tcad.explain import idealised

    numbers = _numbers()
    assert "oxide_capacitance" not in idealised.FORMULAS
    assert "oxide_capacitance" in derive.FORMULAS
    for name in ("cox_nfet_cal", "cox_toxe_nfet"):
        n = numbers.REGISTRY[name]
        assert (n.kind, n.formula) == ("idealised", "oxide_capacitance"), name
    assert numbers.value("cox_toxe_nfet") == pytest.approx(2.271798, rel=1e-6)
    result = json.loads((ROOT / _RESULT).read_text("utf-8"))
    assert numbers.value("cox_nfet_cal") == pytest.approx(
        result["cox_check"]["c_ox_ff_per_um2"], rel=1e-12
    )
    assert numbers.value("cox_check_nfet") == result["cox_check"]["c_ox_ff_per_um2"]


def test_oxide_values_are_the_files():
    """The thicknesses and bounds the oxide page prints, traced to their files by hand."""
    numbers = _numbers()
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    meta = json.loads(
        (ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated/per_area.meta.json").read_text("utf-8")
    )
    result = json.loads((ROOT / _RESULT).read_text("utf-8"))
    assert numbers.value("toxe_nfet") == proc["param"]["toxe_nm"]["value"]
    assert numbers.value("toxp_nfet") == proc["param"]["toxp_nm"]["value"]
    assert numbers.value("epsrox_nfet") == proc["param"]["epsrox"]["value"]
    assert numbers.value("delta_nfet") == proc["centroid_allowance"]["delta_nm"]
    assert numbers.value("t_ox_nfet_cal") == meta["stack"]["t_ox_nm"]
    assert numbers.value("t_ox_upper_nfet") == result["bounds"]["t_ox_eff_nm"][1]
    assert numbers.value("poly_nfet") == meta["stack"]["poly_um"]
    assert numbers.value("cox_spec_min") == result["cox_check"]["spec"]["min"]
    assert numbers.value("cox_spec_max") == result["cox_check"]["spec"]["max"]


def test_stack_figure_draws_the_model():
    """Every drawn layer of the stack figure is the model's thickness times its stated scale,
    the layers touch, and the figure is written in both palettes."""
    from gf180tcad.explain import figures, model

    dev = model.device("nfet_05v0", "calibrated", scales=figures.STYLE["scales"])
    drawn = figures.stack_extents(dev)
    assert [layer.part for layer, _a, _b in drawn] == ["gate", "oxide", "body"]
    for layer, a, b in drawn:
        assert b - a == pytest.approx(layer.thickness_um * dev.scales.get(layer.part, 1)), layer
    for (_l, _a, b), (_m, c, _d) in pairwise(drawn):
        assert b == pytest.approx(c)
    assert "oxide-stack" in figures.FIGURES
    light = figures.FIGURES["oxide-stack"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["oxide-stack"]("dark")


def test_oxide_page_prints_its_numbers():
    text = OXIDE_PAGE.read_text(encoding="utf-8")
    for key in ("toxe_nfet", "toxp_nfet", "t_ox_nfet_cal", "cox_nfet_cal", "cox_check_nfet"):
        assert "{{ x_" + key + " }}" in text, key
    assert "/_generated/explained/oxide-stack-light.svg" in text


def test_gate_voltage_shift_is_printed_from_the_calibration_file():
    """PR #95 re-review: the silicon page states the calibrated gate-voltage shift as a value."""
    numbers = _numbers()
    cal = json.loads((ROOT / "results/tcad/calibration/nfet_05v0.json").read_text("utf-8"))
    assert numbers.value("dv_fb_nfet_cal") == cal["values"]["dv_fb_v"]
    text = (EXPLAINED / "silicon-and-carriers.md").read_text(encoding="utf-8")
    assert "{{ x_dv_fb_nfet_cal }}" in text
    assert "small shift" not in text


# --- the energy bands and Fermi level page (task E1b) ----------------------------------------

BANDS_PAGE = EXPLAINED / "bands-and-fermi-level.md"


def test_band_gap_is_the_display_value_with_a_checked_source():
    """The band gap has one home, data/render/display.toml (plan, Decisions), and the source it
    cites there is the Ioffe archive page that was read (lit-ioffe), as #88 asked."""
    numbers = _numbers()
    display = tomllib.loads(DISPLAY.read_text("utf-8"))
    n = numbers.REGISTRY["band_gap_si"]
    assert (n.kind, n.source) == ("textbook", "data/render/display.toml")
    assert numbers.value("band_gap_si") == display["silicon"]["band_gap_ev"]
    assert "(lit-ioffe)" in numbers.citation("band_gap_si")
    assert "(lit-ioffe)=" in LITERATURE.read_text("utf-8")


def test_fermi_levels_against_hand_values():
    """The two Fermi levels the bands page prints, idealised from the committed dopings.

    Hand values (nfet calibrated per_area.meta.json: n_i = 8.265841554853887e9 cm⁻³,
    V_t = 0.02569257912108585 V, n_ch = 8.813323306821749e16 cm⁻³; NGATE = 1e20 cm⁻³):
    - gate: E_F − E_i = V_t·ln(1e20 / 8.2658e9) = 0.025692579 × 23.21653 = 0.596487 eV;
    - body: n = n_i²/n_ch = 775.24 cm⁻³, E_F − E_i = V_t·ln(775.24 / 8.2658e9) = −0.415763 eV,
      printed as 0.416 eV below the middle of the gap (factor −1).
    """
    numbers = _numbers()
    assert numbers.REGISTRY["fermi_gate_nfet"].formula == "boltzmann_fermi"
    assert numbers.value("fermi_gate_nfet") == pytest.approx(0.596487, abs=1e-6)
    assert numbers.value("fermi_body_nfet") == pytest.approx(-0.415763, abs=1e-6)
    assert numbers.text("fermi_body_nfet") == "0.416\u00a0eV"
    meta = json.loads(
        (ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated/per_area.meta.json").read_text("utf-8")
    )
    assert numbers.value("vt_tcad") == meta["constants"]["vt_v"]


def test_band_figure_draws_the_numbers():
    """The flat band diagram puts each level where the page's numbers put it: the band edges
    half the gap above and below the middle, the Fermi level at the idealised value."""
    from gf180tcad.explain import figures, model

    numbers = _numbers()
    dev = model.device("nfet_05v0", "calibrated", scales=figures.STYLE["scales"])
    half = numbers.value("band_gap_si") / 2
    for part, fermi in (("gate", "fermi_gate_nfet"), ("body", "fermi_body_nfet")):
        lv = figures.band_levels(dev, part)
        assert lv["conduction"] == pytest.approx(half)
        assert lv["valence"] == pytest.approx(-half)
        assert lv["intrinsic"] == 0
        assert lv["fermi"] == pytest.approx(numbers.value(fermi), rel=1e-12), part
    assert dev.vt_v == numbers.value("vt_tcad")
    for name in ("bands-flat", "bands-stack"):
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark"), name


def test_bands_page_prints_its_numbers():
    text = BANDS_PAGE.read_text(encoding="utf-8")
    for key in ("band_gap_si", "fermi_gate_nfet", "fermi_body_nfet", "vt_tcad"):
        assert "{{ x_" + key + " }}" in text, key
    for name in ("bands-stack", "bands-flat"):
        assert f"/_generated/explained/{name}-light.svg" in text, name


def test_glossary_terms_of_the_bands_page():
    text = (ROOT / "docs" / "glossary.md").read_text(encoding="utf-8")
    terms = Counter(re.findall(r"^(\S[^\n]*)\n  ", text, re.MULTILINE))
    for t in ("conduction band", "valence band", "band gap", "Fermi level"):
        assert terms[t] == 1, t


# --- the 2D cell, the pn junction and the transistor's parts (task E1b-2) --------------------

JUNCTION_PAGE = EXPLAINED / "pn-junction.md"
PARTS_PAGE = EXPLAINED / "transistor-parts.md"
_CELL = "results/tcad/moscap2d/nfet_05v0/calibrated/w10p0_l0p70/cv.meta.json"


def test_junction_formulas_against_hand_values():
    """The built-in potential and the depletion width of an idealised abrupt junction.

    - built_in_potential: N_A = N_D = 1e17 cm⁻³, n_i = 1e10 cm⁻³, V_t = 0.025 V give
      V_bi = 0.025·ln(1e34 / 1e20) = 0.025 × 32.23619 = 0.8059048 V.
    - depletion_width: N_A = N_D = 1e16 cm⁻³, V_bi = 0.7 V, ε_r = 11.7,
      ε_0 = 8.8541878128e-14 F/cm, q = 1.602176634e-19 C give
      W = √(2 × 11.7 × 8.8541878128e-14 × 0.7 × (2e-16) / 1.602176634e-19)
        = √(1.810429e-9) = 4.254917e-5 cm = 0.4255 µm.
    - The committed nfet values (calibrated n_ch = 8.813323306821749e16 cm⁻³, NSD peak 1e20 cm⁻³,
      n_i = 8.265841554853887e9 cm⁻³, V_t = 0.02569257912108585 V): V_bi = V_t·ln(8.8133e36 /
      6.8324e19) = 0.02569258 × 39.39857 = 1.012250 V, and W = 0.121925 µm.
    """
    from gf180tcad.explain import idealised

    assert idealised.built_in_potential(1e17, 1e17, 1e10, 0.025) == pytest.approx(
        0.8059048, rel=1e-6
    )
    w = idealised.depletion_width(1e16, 1e16, 0.7, 11.7, 8.8541878128e-14, 1.602176634e-19)
    assert w == pytest.approx(4.254917e-5, rel=1e-6)
    numbers = _numbers()
    assert numbers.value("vbi_nfet") == pytest.approx(1.012250, abs=1e-6)
    assert numbers.value("w_dep_nfet") * numbers.REGISTRY["w_dep_nfet"].factor == pytest.approx(
        0.121925, abs=1e-6
    )
    assert numbers.text("w_dep_nfet") == "0.122\u00a0µm"


def test_abrupt_junction_profile_is_consistent():
    """The drawn charge, field and potential of the depletion approximation: neutral overall, the
    field peaks at the junction and vanishes at both depletion edges, and the potential rises by
    the built-in potential across the region."""
    import numpy as np

    from gf180tcad.explain import idealised

    n_a, n_d, vbi, eps, e0, q = 1e17, 1e18, 0.9, 11.7, 8.8541878128e-14, 1.602176634e-19
    w = idealised.depletion_width(n_a, n_d, vbi, eps, e0, q)
    x = np.linspace(-w, w, 200001)
    p = idealised.abrupt_junction(x, n_a, n_d, vbi, eps, e0, q)
    # neutral to the grid step (1e-5 W) at each of the four edges
    assert np.trapezoid(p["charge_cm3"], x) == pytest.approx(0, abs=1e-4 * n_d * w)
    assert np.argmax(np.abs(p["field_v_per_cm"])) == np.argmin(np.abs(x))
    assert p["field_v_per_cm"][0] == pytest.approx(0, abs=1) and p["field_v_per_cm"][
        -1
    ] == pytest.approx(0, abs=1)
    assert p["potential_v"][0] - p["potential_v"][-1] == pytest.approx(vbi, rel=1e-9)


def test_cell_reads_the_committed_files():
    """The 2D cell of the model from cv.meta.json, the process file and the 1D stack only."""
    from gf180tcad.explain import model

    meta = json.loads((ROOT / _CELL).read_text("utf-8"))
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    stack = json.loads(
        (ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated/per_area.meta.json").read_text("utf-8")
    )["stack"]
    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p70", scales={})
    assert c.l_um == meta["geometry"]["l_um"] and c.w_um == meta["geometry"]["w_um"]
    assert c.t_ox_um == meta["meshed_t_ox_nm"] / 1000
    assert c.xj_um == proc["param"]["xj_um"]["value"]
    assert (c.poly_um, c.body_um) == (stack["poly_um"], stack["body_um"])
    assert c.n_sd_cm3 == meta["sd_peak_cm3"]
    assert c.n_body_cm3 == meta["tunables"]["n_ch_cm3"]["value"]
    assert c.contacts == tuple(meta["contacts"])
    assert (c.sd_dopant, c.body_dopant) == ("donor", "acceptor")


def test_cell_source_and_drain_widths_come_from_the_artefact():
    """The source and drain widths are the reduced mesh artefact's (issue #128): from the body's
    ends to the gate's edges in the full mesh, and the gate there is the cell's meshed gate
    length (the drawn L plus any fitted poly length bias at each end)."""
    from gf180tcad.explain import model

    path = ROOT / model.artefact_meta_path("nfet_05v0", "calibrated", "w10p0_l0p70")
    assert path == ROOT / "results/tcad/meshes/stable/nfet_05v0/calibrated/w10p0_l0p70" / (
        "mesh-window.meta.json"
    )
    bounds = json.loads(path.read_text("utf-8"))["region_bounds_um"]
    body, gate = bounds["body"]["x_um"], bounds["gate_poly"]["x_um"]
    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p70", scales={})
    assert (c.source_um, c.drain_um) == (gate[0] - body[0], body[1] - gate[1])
    assert c.source_um > 0 and c.drain_um > 0
    assert gate[1] - gate[0] == pytest.approx(c.gate_um)
    with pytest.raises(ValueError, match="expected one reduced mesh artefact"):
        model.artefact_meta_path("nfet_05v0", "start", "w10p0_l0p70")


def test_cell_gate_is_drawn_as_meshed(tmp_path, monkeypatch):
    """Plan Task E3: a cell whose meta records a fitted poly length bias draws its gate (and the
    oxide under it) longer by that bias at each end, and the meshcut window around it grows
    with it; without one, the gate is the drawn L. The committed cell records the fit; a copy
    of its meta without it draws the drawn L."""
    import shutil

    from gf180tcad.explain import figures as ef
    from gf180tcad.explain import model

    args = ("nfet_05v0", "calibrated", "w10p0_l0p70")
    committed = model.cell(*args, scales={})
    fit = json.loads((ROOT / model.cell_meta_path(*args)).read_text("utf-8"))["edge_fit"]
    nm_per_um = 1e3
    bias_um = fit["poly_bias_nm"] / nm_per_um
    assert committed.poly_bias_um == pytest.approx(bias_um) and bias_um > 0
    assert committed.gate_um == pytest.approx(committed.l_um + 2 * bias_um)
    ext = ef.cell_extents(committed)
    for part in ("gate", "oxide"):
        assert ext[part].x1 - ext[part].x0 == pytest.approx(committed.gate_um)
    w = ef.window_box(committed)
    assert (ext["gate"].x0 - w.x0) == pytest.approx(meshcut_kx() * committed.gate_um)
    for rel in (model.cell_meta_path(*args), model.meta_path(*args[:2]),
                model.artefact_meta_path(*args), f"data/process/{args[0]}.toml"):  # fmt: skip
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    meta_file = tmp_path / model.cell_meta_path(*args)
    meta = json.loads(meta_file.read_text("utf-8"))
    del meta["edge_fit"]
    meta_file.write_text(json.dumps(meta), "utf-8")
    monkeypatch.setattr(model, "ROOT", tmp_path)
    c = model.cell(*args, scales={})
    assert c.poly_bias_um == 0.0
    assert c.gate_um == c.l_um
    ext = ef.cell_extents(c)
    for part in ("gate", "oxide"):
        assert ext[part].x1 - ext[part].x0 == pytest.approx(c.gate_um)
    w = ef.window_box(c)
    assert (ext["gate"].x0 - w.x0) == pytest.approx(meshcut_kx() * c.gate_um)


def meshcut_kx() -> float:
    from gf180tcad import meshcut

    return meshcut.WINDOW_KX


def test_cell_source_and_drain_widths_follow_an_edited_artefact(tmp_path, monkeypatch):
    """Issue #128, mutation-proof: in a copy of the committed files whose artefact meta moves the
    body's ends out by 0.25 µm (source) and 0.13 µm (drain), the cell's widths move by exactly
    those amounts. A width written into the code as a literal cannot follow the edit."""
    import shutil

    from gf180tcad.explain import model

    args = ("nfet_05v0", "calibrated", "w10p0_l0p70")
    committed = model.cell(*args, scales={})
    for rel in (model.cell_meta_path(*args), model.meta_path(*args[:2]),
                f"data/process/{args[0]}.toml"):  # fmt: skip
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(ROOT / rel, tmp_path / rel)
    rel = model.artefact_meta_path(*args)
    meta = json.loads((ROOT / rel).read_text("utf-8"))
    body = meta["region_bounds_um"]["body"]["x_um"]
    meta["region_bounds_um"]["body"]["x_um"] = [body[0] - 0.25, body[1] + 0.13]
    (tmp_path / rel).parent.mkdir(parents=True)
    (tmp_path / rel).write_text(json.dumps(meta), encoding="utf-8")
    monkeypatch.setattr(model, "ROOT", tmp_path)
    edited = model.cell(*args, scales={})
    assert edited.source_um == pytest.approx(committed.source_um + 0.25)
    assert edited.drain_um == pytest.approx(committed.drain_um + 0.13)


def test_cross_section_matches_cell():
    """Every drawn part of the cross-section is the cell's dimension times its stated scale; the
    source and drain are drawn at the artefact's widths, so the statement names only scales."""
    from gf180tcad.explain import figures, model

    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p70", scales=figures.STYLE["scales"])
    ext = figures.cell_extents(c)
    s_ox = c.scales.get("oxide", 1)
    gx0, gx1, gy0, gy1 = ext["gate"]
    assert gx1 - gx0 == pytest.approx(c.gate_um)  # the meshed gate: L + 2 δ
    assert gy1 - gy0 == pytest.approx(c.poly_um)
    ox = ext["oxide"]
    assert ox[1] - ox[0] == pytest.approx(c.gate_um) and ox[3] - ox[2] == pytest.approx(
        c.t_ox_um * s_ox
    )
    assert ox[2] == pytest.approx(gy1) and ox[3] == pytest.approx(0)
    for side, width in (("source", c.source_um), ("drain", c.drain_um)):
        x0, x1, y0, y1 = ext[side]
        assert (y0, y1) == (0, pytest.approx(c.xj_um))
        assert x1 - x0 == pytest.approx(width)
    assert ext["source"][1] == pytest.approx(gx0) and ext["drain"][0] == pytest.approx(gx1)
    bx0, bx1, by0, by1 = ext["body"]
    assert (bx0, bx1) == (pytest.approx(ext["source"][0]), pytest.approx(ext["drain"][1]))
    assert by1 - by0 == pytest.approx(c.body_um)
    statement = model.exaggeration(c.scales)
    assert statement == "Oxide thickness ×5, not to scale."
    assert "drawing" not in statement and "source" not in statement.lower()
    subs = figures.substitutions()
    assert subs["x_fig_parts_cell_scale"] == subs["x_fig_junction_cell_scale"] == statement
    assert "x_fig_junction_panels_scale" not in subs  # a plot of curves, not a drawing
    for name in ("parts-cell", "junction-cell", "junction-panels"):
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark"), name


def test_parts_and_junction_pages_print_their_numbers():
    parts = PARTS_PAGE.read_text(encoding="utf-8")
    for key in ("l_cell", "w_cell", "t_ox_cell", "xj_nfet", "node_count_cell", "cgdl_nfet"):
        assert "{{ x_" + key + " }}" in parts, key
    assert "/_generated/explained/parts-cell-light.svg" in parts
    junction = JUNCTION_PAGE.read_text(encoding="utf-8")
    for key in ("vbi_nfet", "w_dep_nfet", "xj_nfet", "sd_peak_nfet", "n_ch_nfet_cal"):
        assert "{{ x_" + key + " }}" in junction, key
    for name in ("junction-cell", "junction-panels"):
        assert f"/_generated/explained/{name}-light.svg" in junction, name


def test_cell_values_are_the_files():
    numbers = _numbers()
    meta = json.loads((ROOT / _CELL).read_text("utf-8"))
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    assert numbers.value("l_cell") == meta["geometry"]["l_um"]
    assert numbers.value("w_cell") == meta["geometry"]["w_um"]
    assert numbers.value("t_ox_cell") == meta["meshed_t_ox_nm"]
    assert numbers.value("node_count_cell") == meta["node_count"]
    assert numbers.value("xj_nfet") == proc["param"]["xj_um"]["value"]
    assert numbers.value("cgdl_nfet") == proc["param"]["cgdl_f_per_m"]["value"]


def test_glossary_terms_of_the_junction_page():
    text = (ROOT / "docs" / "glossary.md").read_text(encoding="utf-8")
    terms = Counter(re.findall(r"^(\S[^\n]*)\n  ", text, re.MULTILINE))
    assert terms["pn junction"] == 1


# --- the MOS capacitor page (task E2a) -------------------------------------------------------

MOSCAP_PAGE = EXPLAINED / "mos-capacitor.md"
_L10 = "w10p0_l10p00"
_SPICE_L10 = f"results/spice/ngspice/typical/nfet_05v0/{_L10}/metrics.json"


def test_docgen_reads_curves_through_explain_data():
    """The 1D and SPICE curve readers live once, in ``gf180tcad.explain.data``; the results
    figures (:mod:`gf180tcad.results_figures`, which docgen draws through) call them (plan, task
    E2), and neither module keeps a copy."""
    import ast

    for module in ("docgen.py", "results_figures.py"):
        src = (SRC / "gf180tcad" / module).read_text(encoding="utf-8")
        for gone in ("def _cols(", "def _u_sorted(", "1e15", "def spice_columns(", "def u_sorted("):
            assert gone not in src, (module, gone)
    tree = ast.parse((SRC / "gf180tcad" / "results_figures.py").read_text(encoding="utf-8"))
    called = {
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "data"
    }
    assert {"spice_columns", "spice_cv", "tcad_cgg", "u_sorted", "read_moscap"} <= called


def test_cv_figure_reads_the_committed_curves():
    """The moscap-cv curves are the committed 1D C per area through the BSIM4 bookkeeping and the
    committed SPICE cv sweeps, traced here by hand."""
    from gf180tcad.devices import CORNERS, DEVICES, geometry_id
    from gf180tcad.explain import figures
    from gf180tcad.tcad import moscap1d, process

    curves = figures.cv_curves("nfet_05v0", "calibrated", _L10)
    (geom,) = [g for g in DEVICES["nfet_05v0"].geometries if geometry_id(g) == _L10]
    m = moscap1d.read(ROOT / "results/tcad/moscap1d/nfet_05v0/calibrated")
    vg, _i, _p, total = m.area_scaled(geom, process.load("nfet_05v0"))
    assert list(curves["u"]) == sorted(vg)
    assert curves["tcad"][0] == pytest.approx(total[vg.index(min(vg))], rel=1e-12)
    tt = (ROOT / f"results/spice/ngspice/typical/nfet_05v0/{_L10}/cv.csv").read_text("utf-8")
    rows = [ln.split(",") for ln in tt.splitlines() if ln and not ln.startswith("#")]
    head, body = rows[0], rows[1:]
    cgg = [float(r[head.index("cgg")]) * 1e15 for r in body]
    vgs = [float(r[head.index("vg")]) for r in body]
    assert list(curves["u_spice"]) == sorted(vgs)
    assert curves["spice_tt"][0] == pytest.approx(cgg[vgs.index(min(vgs))], rel=1e-12)
    assert len(CORNERS) == 5
    assert all(curves["spice_lo"] <= curves["spice_tt"]) and all(
        curves["spice_tt"] <= curves["spice_hi"]
    )


def test_moscap_figures_are_registered():
    from gf180tcad.explain import figures

    for name in ("moscap-cell", "moscap-cv"):
        assert name in figures.FIGURES, name
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark")
    subs = figures.substitutions()
    assert "x_fig_moscap_cell_scale" in subs and "x_fig_moscap_cv_scale" not in subs


def test_moscap_values_are_the_files():
    numbers = _numbers()
    spice = json.loads((ROOT / _SPICE_L10).read_text("utf-8"))["metrics"]
    rec = json.loads((ROOT / _RESULT).read_text("utf-8"))["per_geometry"][_L10]
    assert numbers.value("cgg_acc_l10") == spice["cgg_acc_ff"]
    assert numbers.value("cgg_inv_l10") == spice["cgg_inv_ff"]
    assert numbers.value("plateau_acc_l10") == rec["metrics"]["plateau_acc_max_rel"]
    assert numbers.value("plateau_inv_l10") == rec["metrics"]["plateau_inv_max_rel"]
    assert numbers.value("plateau_tol_l10") == rec["verdicts"]["plateau_acc"]["tolerance"]
    assert (
        rec["verdicts"]["plateau_inv"]["tolerance"] == rec["verdicts"]["plateau_acc"]["tolerance"]
    )
    assert numbers.text("plateau_tol_l10") == "5\u00a0%"


_VERDICT_FILES = {
    "verdict_nfet_1d": ("results/tcad/calibration/nfet_05v0.result.json", ["verdict"]),
    "verdict_pfet_1d": ("results/tcad/calibration/pfet_05v0.result.json", ["verdict"]),
}  # fmt: skip
# The crossing checks' verdicts at w10p0_l10p00, printed by the regions page.
_CROSSING_VERDICTS = {
    f"verdict_{c}_l10": ("results/tcad/calibration/nfet_05v0.result.json",
                         ["per_geometry", "w10p0_l10p00", "verdicts", c, "verdict"])
    for c in ("dv_dep", "dv_inv")
}  # fmt: skip


def test_verdict_words_are_read_from_the_result_files():
    numbers = _numbers()
    assert set(numbers.WORDS) == set(_VERDICT_FILES) | set(_CROSSING_VERDICTS)
    subs = numbers.substitutions()
    for name, (path, keys) in {**_VERDICT_FILES, **_CROSSING_VERDICTS}.items():
        v = json.loads((ROOT / path).read_text("utf-8"))
        for k in keys:
            v = v[k]
        assert numbers.word(name) == v == subs[f"x_{name}"], name
        assert v in ("Agree", "Same process", "Disagree"), (name, v)
        assert subs[f"x_{name}_term"] == f"{{term}}`{v}`", name


def _render(text: str, subs: dict[str, str]) -> str:
    return _SUBST.sub(lambda m: subs[m.group(1)], text)


def test_verdict_sentence_follows_an_edited_result_file(tmp_path):
    """Plan E2 exit criterion: a copy of the pfet result file with a new verdict changes the
    page's sentence, so no verdict is a typed word."""
    numbers = _numbers()
    src = "results/tcad/calibration/pfet_05v0.result.json"
    data = json.loads((ROOT / src).read_text("utf-8"))
    data["verdict"] = "Same process"
    for path, _keys in _VERDICT_FILES.values():
        dst = tmp_path / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / path).read_text("utf-8"), "utf-8")
    (tmp_path / src).write_text(json.dumps(data), "utf-8")
    text = MOSCAP_PAGE.read_text(encoding="utf-8")
    (line,) = [s for s in _sentences(text) if "{{ x_verdict_pfet_1d }}" in s]
    before = {f"x_{n}": numbers.word(n) for n in numbers.WORDS}
    after = {f"x_{n}": numbers.word(n, root=tmp_path) for n in numbers.WORDS}
    assert after["x_verdict_pfet_1d"] == "Same process"
    assert _render(line, {**numbers.substitutions(), **before}) != _render(
        line, {**numbers.substitutions(), **after}
    )
    assert "Same process" in _render(line, {**numbers.substitutions(), **after})


def test_moscap_page_prints_its_numbers():
    text = MOSCAP_PAGE.read_text(encoding="utf-8")
    for key in (*_VERDICT_FILES, "cgg_acc_l10", "cgg_inv_l10", "plateau_acc_l10", "plateau_inv_l10",
                "plateau_tol_l10", "two_d_table", "two_d_disagree", "corner_count",
                "fit_length_count", "dv_fb_nfet_cal"):  # fmt: skip
        assert "{{ x_" + key + " }}" in text, key
    for name in ("moscap-cell", "moscap-cv"):
        assert f"/_generated/explained/{name}-light.svg" in text, name
    for anchor in ("cv-agreement-mismatch", "cv-agreement-validation", "cv-agreement-windows",
                   "cv-agreement-metric"):  # fmt: skip
        assert f"<{anchor}>`" in text or f"{{ref}}`{anchor}`" in text, anchor


# --- the 2D verdicts: every committed one on the page ----------------------------------------

_VALIDATION = ROOT / "results" / "tcad" / "validation"


def _committed_two_d(root: Path = ROOT) -> list[tuple[str, float, float, str]]:
    """(device, W, L, verdict) of every ``two_d`` entry with a verdict, read here by hand."""
    out = []
    for path in sorted((root / "results" / "tcad" / "validation").glob("*.json")):
        doc = json.loads(path.read_text("utf-8"))
        for e in doc.get("two_d", {}).values():
            if e.get("verdict") is not None:
                out.append(
                    (doc["device"], e["geometry"]["w_um"], e["geometry"]["l_um"], e["verdict"])
                )
    return out


def _row(device: str, w: float, length: float, verdict: str) -> str:
    return f"| {{term}}`{device}` | {w:g} µm | {length:g} µm | {{term}}`{verdict}` |"


def test_every_two_d_verdict_is_on_the_page():
    """Each committed 2D verdict is a row of the page's table, and the table has no other row,
    so a new validated cell adds its row with no edit of the page."""
    from gf180tcad import explain

    cells = _committed_two_d()
    assert cells and {d for d, *_ in cells} == {"nfet_05v0", "pfet_05v0"}
    page = _render(MOSCAP_PAGE.read_text(encoding="utf-8"), explain.substitutions())
    rows = [ln for ln in page.splitlines() if ln.startswith("| {term}`")]
    assert sorted(rows) == sorted(_row(*c) for c in cells)
    assert rows == [_row(*c) for c in sorted(cells)]  # grouped by device, then W, then L


def _validation_copy(tmp_path: Path) -> Path:
    dst = tmp_path / "results" / "tcad" / "validation"
    dst.mkdir(parents=True)
    for f in _VALIDATION.glob("*.json"):
        (dst / f.name).write_text(f.read_text("utf-8"), "utf-8")
    return dst


def test_two_d_table_grows_with_a_new_cell(tmp_path):
    numbers = _numbers()
    dst = _validation_copy(tmp_path)
    doc = json.loads((dst / "pfet_05v0.json").read_text("utf-8"))
    assert "w5p0_l0p70" not in doc["two_d"]  # a cell no validation file has
    new = json.loads(json.dumps(doc["two_d"]["w10p0_l0p70"]))
    new["geometry"] = {**new["geometry"], "geometry_id": "w5p0_l0p70", "w_um": 5.0}
    doc["two_d"]["w5p0_l0p70"] = new
    (dst / "pfet_05v0.json").write_text(json.dumps(doc), "utf-8")
    before = numbers.two_d_table().splitlines()
    after = numbers.two_d_table(root=tmp_path).splitlines()
    assert len(after) == len(before) + 1
    assert _row("pfet_05v0", 5.0, 0.7, new["verdict"]) in after


def test_disagree_clause_follows_the_checks(tmp_path):
    numbers = _numbers()
    assert numbers.two_d_disagree(root=tmp_path / "missing") == "No 2D cell is Disagree"
    dst = _validation_copy(tmp_path)
    one = numbers.two_d_disagree(root=tmp_path)
    assert one.startswith("Every Disagree cell fails only one check: ")
    doc = json.loads((dst / "nfet_05v0.json").read_text("utf-8"))
    cell = doc["two_d"]["w10p0_l0p60"]
    assert cell["verdict"] == "Disagree"
    cell["verdicts"]["plateau_acc"]["verdict"] = "Disagree"
    (dst / "nfet_05v0.json").write_text(json.dumps(doc), "utf-8")
    two = numbers.two_d_disagree(root=tmp_path)
    assert numbers.CHECKS["plateau_acc"] in two and two.startswith("The Disagree cells fail on ")


def _u_sign(verdict: dict) -> int:
    """The sign of u where a committed check is measured: a crossing's ``u_tcad``, or the u of
    a plateau's tightest point."""
    u = verdict["u_tcad"] if "u_tcad" in verdict else verdict["window"]["tightest"]["u"]
    return 1 if u > 0 else -1


def check_side_problems(checks: dict[str, str]) -> list[str]:
    """Each check's words must name, for each device, the gate-voltage sign where the check is
    measured: the sign of u in that device's committed result file times its polarity
    (u = polarity × Vg). Returns the mismatches."""
    from gf180tcad.devices import DEVICES

    problems = []
    for device in ("nfet_05v0", "pfet_05v0"):
        path = ROOT / f"results/tcad/calibration/{device}.result.json"
        verdicts = json.loads(path.read_text("utf-8"))["per_geometry"][_L10]["verdicts"]
        short = device.split("_")[0]
        for key, words in checks.items():
            sign = DEVICES[device].polarity * _u_sign(verdicts[key])
            want = ["positive" if sign > 0 else "negative"]
            got = re.findall(rf"{short}'s (negative|positive) side", words)
            if got != want:
                problems.append(f"{key} {device}: words say {got}, the result file gives {want}")
    return problems


def test_check_words_name_both_signs():
    """The checks run in u = polarity × Vg: each device's side is named with its own sign."""
    numbers = _numbers()
    assert set(numbers.CHECKS) == {"plateau_acc", "plateau_inv", "dv_dep", "dv_inv"}
    assert not check_side_problems(numbers.CHECKS)


def test_positive_control_check_sides():
    """A swapped pair (nfet and pfet signs exchanged) and a one-device wording both fail."""
    checks = dict(_numbers().CHECKS)
    swap = {"negative": "positive", "positive": "negative"}
    swapped = {
        k: re.sub(r"negative|positive", lambda m: swap[m.group(0)], v) for k, v in checks.items()
    }
    assert len(check_side_problems(swapped)) == 2 * len(checks)
    one = {**checks, "dv_dep": "the halfway-level crossing on the nfet's negative side"}
    assert check_side_problems(one) == [
        "dv_dep pfet_05v0: words say [], the result file gives ['positive']"
    ]


def test_crossing_words_name_one_level():
    """Both crossing checks use one level definition, (C_min + C_acc)/2 of each curve on its own
    (``calibrate.cv.crossings``): their words name the same level and differ only in the sides,
    so neither suggests a level between the minimum and the inversion flat part. The regions
    page defines that level per curve, and describes the start of inversion, (C_min + C_inv)/2
    of the SPICE curve, without the word "halfway", so a reader does not take the two as one."""
    numbers = _numbers()
    dep, inv = numbers.CHECKS["dv_dep"], numbers.CHECKS["dv_inv"]
    swap = {"negative": "positive", "positive": "negative"}
    assert re.sub(r"negative|positive", lambda m: swap[m.group(0)], dep) == inv
    assert "halfway-level crossing" in dep and " up " not in inv and " down " not in dep
    page = REGIONS_PAGE.read_text(encoding="utf-8")
    dip = page[page.index("(explained-regions-dip)=") : page.index("(explained-regions-bands)=")]
    flat = " ".join(dip.split())
    assert "halfway level of each curve lies midway between its own minimum and its" in flat
    assert "crosses its own halfway level" in flat
    start = flat[flat.index("Inversion starts") :]
    assert "halfway" not in start[: start.index(".")]


def test_disagree_cells_are_the_issue_on_the_page():
    """The page links issue #108 (the depletion crossing) beside the Disagree clause: while a 2D
    cell is Disagree, that check is among the failing ones."""
    numbers = _numbers()
    bad = [c for c in numbers.two_d_cells() if c.verdict == "Disagree"]
    if bad:
        assert all("dv_dep" in c.failing for c in bad)
    assert "issues/108" in MOSCAP_PAGE.read_text(encoding="utf-8")


_COUNT_WORDS = re.compile(
    r"\b(two|three|four|five|six|seven|eight|nine|ten)\s+(\{term\}`)?"
    r"(corners?|gate lengths?|cells?|geometries)",
    re.IGNORECASE,
)


def test_moscap_page_types_no_count():
    """Counts that can drift (corners, fit lengths, cells) come from substitutions; the fixed
    ones (the three layers of the stack, the two plates of a capacitor) are words."""
    assert not _COUNT_WORDS.findall(MOSCAP_PAGE.read_text(encoding="utf-8"))
    for bad in ("spans its five corners", "at three gate lengths", "Disagree at three cells"):
        assert _COUNT_WORDS.search(bad), bad


def test_counts_are_derived(tmp_path):
    from gf180tcad.devices import CORNERS

    numbers = _numbers()
    src = "results/tcad/calibration/nfet_05v0.result.json"
    fit = json.loads((ROOT / src).read_text("utf-8"))
    lengths = {g["geometry"]["l_um"] for g in fit["per_geometry"].values()}
    pfet_fit = json.loads(
        (ROOT / "results/tcad/calibration/pfet_05v0.result.json").read_text("utf-8")
    )
    assert numbers.counts() == {
        "corner_count": len(CORNERS),
        "fit_length_count": len(lengths),
        "budget": fit["budget"],
        "budget_used": fit["budget_used"],
        "nfev_nfet": fit["optimiser"]["nfev"],
        "nfev_pfet": pfet_fit["optimiser"]["nfev"],
    }
    subs = numbers.substitutions()
    assert subs["x_corner_count"] == str(len(CORNERS))
    assert subs["x_fit_length_count"] == str(len(lengths))
    # A copy of the result file with one more fit length: the count follows it.
    extra = json.loads(json.dumps(next(iter(fit["per_geometry"].values()))))
    extra["geometry"] = {**extra["geometry"], "geometry_id": "w10p0_l5p00", "l_um": 5.0}
    fit["per_geometry"]["w10p0_l5p00"] = extra
    (tmp_path / src).parent.mkdir(parents=True)
    (tmp_path / src).write_text(json.dumps(fit), "utf-8")
    pfet = "results/tcad/calibration/pfet_05v0.result.json"  # counts() also reads the budgets
    (tmp_path / pfet).write_text((ROOT / pfet).read_text("utf-8"), "utf-8")
    assert numbers.counts(root=tmp_path)["fit_length_count"] == len(lengths) + 1


# --- the regions page (task E2b) -------------------------------------------------------------

REGIONS_PAGE = EXPLAINED / "accumulation-depletion-inversion.md"
_REGIONS_KEYS = {
    "u_fb_l10": ["spice_regions", "u_fb"],
    "u_t_l10": ["spice_regions", "u_t"],
    "u_min_l10": ["spice_regions", "u_min"],
    "c_min_l10": ["spice_regions", "c_min"],
    "u_dep_spice_l10": ["spice_regions", "u_dep"],
    "u_inv_spice_l10": ["spice_regions", "u_inv"],
    "u_dep_tcad_l10": ["tcad_crossings", "u_dep"],
    "u_inv_tcad_l10": ["tcad_crossings", "u_inv"],
    "dv_tol_l10": ["verdicts", "dv_dep", "tolerance_v"],
}


def _l10_record() -> dict:
    return json.loads((ROOT / _RESULT).read_text("utf-8"))["per_geometry"][_L10]


def test_region_values_are_the_files():
    from gf180tcad.devices import DEVICES

    numbers = _numbers()
    assert DEVICES["nfet_05v0"].polarity == 1  # the nfet's u is its gate voltage
    rec = _l10_record()
    for name, keys in _REGIONS_KEYS.items():
        v = rec
        for k in keys:
            v = v[k]
        assert numbers.value(name) == v, name
    assert rec["verdicts"]["dv_inv"]["tolerance_v"] == rec["verdicts"]["dv_dep"]["tolerance_v"]
    assert numbers.text("dv_tol_l10") == "50\u00a0mV"
    for check in ("dv_dep", "dv_inv"):
        assert numbers.word(f"verdict_{check}_l10") == rec["verdicts"][check]["verdict"], check


def test_regions_follow_the_committed_crossings():
    """Plan E2 test: the shaded region edges of the C-V figure are the result file's marks."""
    from gf180tcad.explain import figures

    rec = _l10_record()["spice_regions"]
    assert figures.region_edges() == (rec["u_fb"], rec["u_t"])
    for palette in figures.PALETTES:
        fig = figures.cv_regions_figure(palette)
        (ax,) = fig.axes
        spans = sorted(
            (p.get_x(), p.get_x() + p.get_width()) for p in ax.patches if p.get_width() > 0
        )
        assert len(spans) == len(figures.REGIONS)
        edges = [b for _a, b in spans[:-1]]
        assert edges == [rec["u_fb"], rec["u_t"]]
        assert [a for a, _b in spans[1:]] == edges
        labels = [t.get_text() for t in ax.texts]
        assert labels == list(figures.REGIONS)
        # the alt text: orange accumulation (holes), a grey dip in depletion, blue inversion
        # (electrons); SPICE solid, the simulated stack dashed
        import figure_looks as fl
        import matplotlib.colors

        lines = {ln.get_label(): ln for ln in ax.get_lines()}
        pal = fl.palette(lines["SPICE, typical"], "text")
        fl.look(lines["SPICE, typical"], "SPICE", label="SPICE, typical", color=pal["text"], ls="-")
        fl.look(
            lines["simulated, fitted"],
            "simulated",
            label="simulated, fitted",
            color=pal["highlight"],
            ls="--",
        )
        shades = [p for p in sorted(ax.patches, key=lambda p: p.get_x()) if p.get_width() > 0]
        for patch, colour in zip(shades, ("hole", "muted", "electron"), strict=True):
            got = matplotlib.colors.to_hex(patch.get_facecolor())
            assert got == matplotlib.colors.to_hex(pal[colour]), (palette, got, colour)
        for t in ax.texts:
            assert matplotlib.colors.to_hex(t.get_color()) == matplotlib.colors.to_hex(pal["text"])


def test_regions_follow_an_edited_result_file(monkeypatch):
    """A new mark in the result file moves the shading: the edges are read, never typed."""
    from gf180tcad.explain import figures

    numbers = _numbers()
    real = numbers.value
    moved = {"u_fb_l10": real("u_fb_l10") - 0.25, "u_t_l10": real("u_t_l10") + 0.25}
    monkeypatch.setattr(numbers, "value", lambda name: moved.get(name, real(name)))
    assert figures.region_edges() == (moved["u_fb_l10"], moved["u_t_l10"])
    (ax,) = figures.cv_regions_figure("light").axes
    starts = sorted(p.get_x() for p in ax.patches if p.get_width() > 0)
    assert starts[1:] == [moved["u_fb_l10"], moved["u_t_l10"]]


def test_flat_band_and_threshold_against_hand_values():
    """V_FB = −V_t·ln(N_gate·N_A/n_i²); V_T = V_FB + 2ψ_B + √(4 ε q N_A ψ_B)/C_ox, worked here
    with plain arithmetic (C_ox in F/cm²: 1 fF/µm² = 1e-7 F/cm²)."""
    from gf180tcad.explain import idealised

    vt, ni, na, ng = 0.025, 1.0e10, 1.0e17, 1.0e20
    vfb = -vt * math.log(ng * na / ni**2)
    assert idealised.flat_band(na, ng, ni, vt) == pytest.approx(vfb, rel=1e-12)
    assert vfb == pytest.approx(-0.978, abs=1e-3)
    psi_b = vt * math.log(na / ni)
    assert idealised.bulk_potential(na, ni, vt) == pytest.approx(psi_b, rel=1e-12)
    eps, e0, q, cox = 11.7, 8.854e-14, 1.602e-19, 2.0
    vth = vfb + 2 * psi_b + math.sqrt(4 * eps * e0 * q * na * psi_b) / (cox * 1e-7)
    assert idealised.threshold(na, ni, vt, vfb, eps, e0, q, cox) == pytest.approx(vth, rel=1e-12)
    # By hand: ψ_B = 0.025 × ln(1e7) = 0.40295; √(4 × 11.7 × 8.854e-14 × 1.602e-19 × 1e17 × ψ_B)
    # = 1.6355e-7 C/cm², over 2e-7 F/cm² = 0.8177 V; V_FB = −0.025 × ln(1e17) = −0.9786 V.
    assert vth == pytest.approx(-0.9786 + 0.8059 + 0.8177, abs=1e-3)


def test_surface_bending_against_hand_values():
    from gf180tcad.explain import idealised

    eps, e0, q, na, psi_s = 11.7, 8.854e-14, 1.602e-19, 1.0e17, 0.8
    w = math.sqrt(2 * eps * e0 * psi_s / (q * na))
    assert idealised.depletion_depth(psi_s, na, eps, e0, q) == pytest.approx(w, rel=1e-12)
    assert w == pytest.approx(1.0175e-5, rel=1e-3)  # 0.102 µm by hand
    x = [0.0, w / 2, w, 2 * w]
    got = idealised.surface_bending(x, psi_s, na, eps, e0, q)
    assert list(got) == pytest.approx([psi_s, psi_s / 4, 0.0, 0.0])
    assert list(idealised.surface_bending(x, 0.0, na, eps, e0, q)) == [0.0] * 4


def test_bulk_potential_is_the_bands_page_value():
    """ψ_B of the regions page is the body's Fermi-level distance the bands page prints."""
    numbers = _numbers()
    from gf180tcad.explain import idealised

    psi_b = idealised.bulk_potential(
        *(numbers.value(k) for k in ("n_ch_nfet_cal", "n_i_tcad", "vt_tcad"))
    )
    assert psi_b == pytest.approx(-numbers.value("fermi_body_nfet"), rel=1e-12)


def test_band_regimes_draw_the_idealised_bending():
    """Each panel's middle of the gap is ψ_B minus the bending of its state, from the formula."""
    from gf180tcad.explain import figures, idealised

    numbers = _numbers()
    na = numbers.value("n_ch_nfet_cal")
    consts = (numbers.value("eps_si_tcad"), numbers.value("eps0_tcad"), numbers.value("q_tcad"))
    psi_b = idealised.bulk_potential(na, numbers.value("n_i_tcad"), numbers.value("vt_tcad"))
    half = numbers.value("band_gap_si") / 2
    fig = figures.band_regimes_figure("light")
    axes = fig.axes
    assert [ax.get_title() for ax in axes] == list(figures.REGIMES)
    for ax, k in zip(axes, figures.REGIMES.values(), strict=True):
        lines = {ln.get_label(): ln for ln in ax.get_lines()}
        x_um, mid = lines["middle of the gap"].get_data()
        assert mid[0] == pytest.approx(psi_b - k * psi_b, abs=1e-12)
        assert mid[-1] == pytest.approx(psi_b, abs=1e-12)
        x_cm = x_um / figures.UNITS["um_per_cm"]
        want = psi_b - idealised.surface_bending(x_cm, k * psi_b, na, *consts)
        assert list(mid) == pytest.approx(list(want))
        _x, top = lines["conduction band edge"].get_data()
        assert list(top - mid) == pytest.approx([half] * len(mid))
    # Inversion: the surface is as n-type as the body is p-type.
    assert axes[-1].get_lines()[1].get_data()[1][0] == pytest.approx(-psi_b)
    # the alt text: four panels in this order; flat bands in accumulation and at flat band,
    # bands bending down near the surface in depletion and further in inversion, read from the
    # drawn middle of the gap
    assert [ax.get_title() for ax in axes] == [
        "accumulation",
        "flat band",
        "depletion",
        "inversion",
    ]
    drop = []
    for ax in axes:
        (mid,) = [ln for ln in ax.get_lines() if ln.get_label() == "middle of the gap"]
        y = mid.get_ydata()
        drop.append(y[-1] - y[0])  # how far the surface lies below the bulk
    assert drop[0] == pytest.approx(0, abs=1e-12) and drop[1] == pytest.approx(0, abs=1e-12)
    assert 0 < drop[2] < drop[3], drop
    # depletion is drawn where the middle of the gap at the surface meets the Fermi level (0):
    # the surface lies psi_B below the bulk
    assert drop[2] == pytest.approx(psi_b, rel=1e-9)
    import figure_looks as fl
    import matplotlib.colors

    pal = figures.PALETTES["light"]
    hexed = matplotlib.colors.to_hex
    for n, ax in enumerate(axes):
        # depth below the oxide along the bottom row, energy up the left column
        assert ax.get_xlabel() == ("depth below the oxide (µm)" if n >= 2 else "")
        assert ax.get_ylabel() == ("energy (eV)" if n % 2 == 0 else "")
        # the Fermi level flat at the zero of energy
        (fermi,) = [ln for ln in ax.get_lines() if ln.get_label() == "Fermi level"]
        assert list(fermi.get_ydata()) == [0, 0]
        # the whole bend and the flat bulk shown: the x range is the drawn depth, and any
        # depleted layer ends inside it
        (mid_line,) = [ln for ln in ax.get_lines() if ln.get_label() == "middle of the gap"]
        x = mid_line.get_xdata()
        assert ax.get_xlim() == (x[0], x[-1])
        for span in ax.patches:
            assert span.get_x() + span.get_width() < x[-1]
    # the figure's legend: each key in the order the panels first draw it, drawn like its artist
    (legend,) = fig.legends
    words = [t.get_text() for t in legend.get_texts()]
    assert words == ["conduction band edge", "middle of the gap", "valence band edge",
                     "Fermi level", "holes at the surface", "no free carriers",
                     "electrons at the surface"], words  # fmt: skip
    looks = {"conduction band edge": ("electron", "-"), "middle of the gap": ("intrinsic", ":"),
             "valence band edge": ("hole", "-"), "Fermi level": ("highlight", "--")}  # fmt: skip
    for text, handle in zip(legend.get_texts(), legend.legend_handles, strict=True):
        word = text.get_text()
        if word in looks:
            colour, ls = looks[word]
            fl.look(handle, word, label=word, color=pal[colour], ls=ls)
        elif word == "no free carriers":
            assert hexed(handle.get_facecolor()[:3]) == hexed(pal["muted"])
        else:
            carrier = "hole" if word.startswith("holes") else "electron"
            fl.look(handle, word, label=word, marker="o", ls="None")
            assert hexed(handle.get_markerfacecolor()) == hexed(pal[carrier]), word


def test_band_regimes_sheets_stand_apart_from_the_band_edges():
    """The carrier sheets (holes in accumulation, electrons in inversion) are circles edged in the
    text colour beyond their band edge, so at 400 px the accumulation panel differs from the
    flat-band panel, whose bands are the same."""
    import matplotlib.colors

    from gf180tcad.explain import figures, idealised

    numbers = _numbers()
    na = numbers.value("n_ch_nfet_cal")
    consts = (numbers.value("eps_si_tcad"), numbers.value("eps0_tcad"), numbers.value("q_tcad"))
    psi_b = idealised.bulk_potential(na, numbers.value("n_i_tcad"), numbers.value("vt_tcad"))
    for palette in figures.PALETTES:
        pal = figures.PALETTES[palette]
        axes = figures.band_regimes_figure(palette).axes
        for ax, k in zip(axes, figures.REGIMES.values(), strict=True):
            # the depleted depth: one muted span from the oxide to the depletion depth, labelled
            # "no free carriers", only where the surface bends down (depletion and inversion)
            spans = [p for p in ax.patches if p.get_label() == "no free carriers"]
            assert len(spans) == (1 if k > 0 else 0), ax.get_title()
            assert len(ax.patches) == len(spans), ax.get_title()
            for span in spans:
                got = matplotlib.colors.to_hex(span.get_facecolor())
                assert got == matplotlib.colors.to_hex(pal["muted"]), got
                w = idealised.depletion_depth(k * psi_b, na, *consts) * figures.UNITS["um_per_cm"]
                assert span.get_x() == pytest.approx(0)
                assert span.get_width() == pytest.approx(w), ax.get_title()
            lines = {ln.get_label(): ln for ln in ax.get_lines()}
            sheets = [lab for lab in lines if lab.endswith("at the surface")]
            want = {"accumulation": ["holes at the surface"],
                    "inversion": ["electrons at the surface"]}.get(ax.get_title(), [])  # fmt: skip
            assert sheets == want, ax.get_title()
            for lab in sheets:
                sheet = lines[lab]
                edge_name = "valence" if lab.startswith("holes") else "conduction"
                edge = lines[f"{edge_name} band edge"]
                assert sheet.get_marker() == "o" and sheet.get_linestyle() == "None"
                assert sheet.get_markeredgecolor() == pal["text"] != edge.get_color()
                e0 = edge.get_ydata()[0]
                # at the surface: within a tenth of the drawn depth
                assert max(sheet.get_xdata()) < 0.1 * ax.get_xlim()[1], lab
                gap = sheet.get_ydata() - e0
                assert all(gap < 0) if lab.startswith("holes") else all(gap > 0)
                # each sheet filled in its carrier's colour, as its band edge is drawn
                carrier = "hole" if lab.startswith("holes") else "electron"
                assert sheet.get_markerfacecolor() == pal[carrier], lab
            # the band edges solid in their carrier's colour, the middle of the gap dotted, the
            # Fermi level dashed
            import figure_looks as fl

            looks = {"conduction band edge": ("electron", "-"), "middle of the gap": ("intrinsic", ":"),
                     "valence band edge": ("hole", "-"), "Fermi level": ("highlight", "--")}  # fmt: skip
            for label, (colour, ls) in looks.items():
                fl.look(lines[label], label, label=label, color=pal[colour], ls=ls)


def test_regions_figures_are_registered():
    from gf180tcad.explain import figures

    for name in ("cv-regions", "band-regimes"):
        assert name in figures.FIGURES, name
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark")
    subs = figures.substitutions()
    assert "x_fig_cv_regions_scale" not in subs and "x_fig_band_regimes_scale" not in subs


def test_regions_page_prints_its_numbers():
    text = REGIONS_PAGE.read_text(encoding="utf-8")
    for key in (*_REGIONS_KEYS, "v_fb_nfet", "v_t_nfet", "verdict_dv_dep_l10",
                "verdict_dv_inv_l10", "verdict_pfet_1d", "two_d_disagree"):  # fmt: skip
        assert "{{ x_" + key + " }}" in text, key
    for name in ("cv-regions", "band-regimes"):
        assert f"/_generated/explained/{name}-light.svg" in text, name
    for anchor in ("cv-agreement-mismatch", "cv-agreement-validation", "cv-agreement-metric"):
        assert f"<{anchor}>`" in text or f"{{ref}}`{anchor}`" in text, anchor
    assert not _COUNT_WORDS.findall(text)


def test_glossary_terms_of_the_regions_page():
    text = (ROOT / "docs" / "glossary.md").read_text(encoding="utf-8")
    terms = Counter(re.findall(r"^(\S[^\n]*)\n  ", text, re.MULTILINE))
    for t in ("accumulation", "depletion", "inversion", "flat band"):
        assert terms[t] == 1, t
        entry = text[text.index(f"\n{t}\n") :].split("\n\n", 1)[0]
        assert "{ref}`explained-regions" in entry, t


# --- the mesh window figure (renders plan Task R0, docs/reproduce/index.md) -------------------

REPRODUCE_PAGE = ROOT / "docs" / "reproduce" / "index.md"


def test_mesh_window_figure_draws_the_window_rule():
    """The reproduce page's figure outlines the window that meshcut cuts with its default rule:
    a quarter of the meshed gate length either side of the gate, from the drawn poly top down to
    WINDOW_DEPTH_UM below the silicon surface (depth grows downwards in the drawing)."""
    from gf180tcad import meshcut
    from gf180tcad.explain import figures, model

    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p60", scales=figures.STYLE["scales"])
    gate = figures.cell_extents(c)["gate"]
    box = figures.window_box(c)
    assert gate.x1 - gate.x0 == pytest.approx(c.gate_um)
    assert box.x0 == pytest.approx(gate.x0 - meshcut.WINDOW_KX * c.gate_um)
    assert box.x1 == pytest.approx(gate.x1 + meshcut.WINDOW_KX * c.gate_um)
    assert box.y0 == pytest.approx(gate.y0)  # the poly top
    assert box.y1 == pytest.approx(meshcut.WINDOW_DEPTH_UM)
    assert "mesh-window" in figures.FIGURES
    light = figures.FIGURES["mesh-window"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["mesh-window"]("dark")
    assert b"window" in light
    text = REPRODUCE_PAGE.read_text(encoding="utf-8")
    for palette in figures.PALETTES:
        assert f"/_generated/explained/mesh-window-{palette}.svg" in text, palette
    assert "{numref}`fig-mesh-window`" in text


# --- the C-V curve page (task E2c) -----------------------------------------------------------

CV_PAGE = EXPLAINED / "cv-curve.md"
# The calibration's start and fitted values of the three tunables, as the result file records
# them, and the registry entries that print them.
_START_KEYS = {
    "t_ox_nfet_start": "t_ox_eff_nm",
    "n_ch_nfet_start": "n_ch_cm3",
    "dv_fb_nfet_start": "dv_fb_v",
}
_FITTED_KEYS = {
    "t_ox_nfet_cal": "t_ox_eff_nm",
    "n_ch_nfet_cal": "n_ch_cm3",
    "dv_fb_nfet_cal": "dv_fb_v",
}
# The fit's errors at w10p0_l10p00, from the result file's metrics.
_CV_METRICS = {
    "dv_dep_l10": "dv_dep_v",
    "dv_inv_l10": "dv_inv_v",
    "depletion_l10": "depletion_max_rel",
}


def test_cv_parts_values_are_the_files():
    """The start and fitted values the page prints are the result file's ``start`` and
    ``values``; the fitted ones are also the calibration file's and the 1D stack's."""
    numbers = _numbers()
    result = json.loads((ROOT / _RESULT).read_text("utf-8"))
    cal = json.loads((ROOT / "results/tcad/calibration/nfet_05v0.json").read_text("utf-8"))
    for name, key in _START_KEYS.items():
        assert numbers.value(name) == result["start"][key], name
    for name, key in _FITTED_KEYS.items():
        assert numbers.value(name) == result["values"][key] == cal["values"][key], name
    # The start values are the process file's values (the card's TOXE and NDEP, and 0 V).
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))["param"]
    for name, key in _START_KEYS.items():
        assert numbers.value(name) == proc[key]["value"], name
    assert numbers.value("t_ox_nfet_start") == numbers.value("toxe_nfet")
    assert numbers.value("n_ch_nfet_start") == numbers.value("ndep_nfet")
    rec = _l10_record()["metrics"]
    for name, key in _CV_METRICS.items():
        assert numbers.value(name) == rec[key], name
    assert numbers.text("dv_fb_nfet_start") == "0\u00a0V"


def test_cv_parts_draws_the_start_and_fitted_curves():
    """The cv-parts figure draws the committed start and calibrated 1D curves through the BSIM4
    bookkeeping, and the SPICE typical curve, read by the readers the results pages use."""
    from gf180tcad.explain import figures

    for palette in figures.PALETTES:
        (ax,) = figures.cv_parts_figure(palette).axes
        lines = {ln.get_label(): ln for ln in ax.get_lines()}
        assert set(figures.CV_PARTS_LINES.values()) <= set(lines)
        for params, label in figures.CV_PARTS_LINES.items():
            want = figures.cv_curves(
                "nfet_05v0", "calibrated" if params == "spice" else params, _L10
            )
            x, y = lines[label].get_data()
            if params == "spice":
                assert list(x) == list(want["u_spice"]) and list(y) == list(want["spice_tt"])
            else:
                assert list(x) == list(want["u"]) and list(y) == list(want["tcad"])
        # the caption: SPICE solid, the start values dotted, the fitted values dashed
        import figure_looks as fl

        pal = figures.PALETTES[palette]
        # the legend's words, pinned here rather than read back from the figure's own table
        assert figures.CV_PARTS_LINES == {"spice": "SPICE, typical",
                                          "start": "simulated, start values",
                                          "calibrated": "simulated, fitted"}  # fmt: skip
        looks = {"spice": ("text", "-"), "start": ("muted", ":"), "calibrated": ("highlight", "--")}
        for params, (colour, ls) in looks.items():
            label = figures.CV_PARTS_LINES[params]
            fl.look(lines[label], label, label=label, color=pal[colour], ls=ls)
    start = figures.cv_curves("nfet_05v0", "start", _L10)["tcad"]
    fitted = figures.cv_curves("nfet_05v0", "calibrated", _L10)["tcad"]
    assert list(start) != list(fitted)
    # the alt text: the dotted start curve has higher flat ends than the fitted and SPICE curves
    spice = figures.cv_curves("nfet_05v0", "calibrated", _L10)["spice_tt"]
    for end in (0, -1):
        assert start[end] > max(fitted[end], spice[end]), end


def test_cv_parts_labels_name_the_parameters_at_the_committed_marks():
    """Each part of the curve carries the parameter that sets it; the dip label points at the
    SPICE minimum and the shift arrow sits on the SPICE falling-side crossing, from the result
    file."""

    from gf180tcad.explain import figures

    numbers = _numbers()
    for palette in figures.PALETTES:
        _check_cv_parts_labels(figures, numbers, palette)


def _check_cv_parts_labels(figures, numbers, palette):
    """One palette of :func:`test_cv_parts_labels_name_the_parameters_at_the_committed_marks`."""
    import matplotlib.colors
    from matplotlib.patches import ArrowStyle

    (ax,) = figures.cv_parts_figure(palette).axes
    texts = {t.get_text(): t for t in ax.texts}
    assert set(figures.CV_PARTS.values()) <= set(texts)
    dip = texts[figures.CV_PARTS["dip"]]
    assert tuple(dip.xy) == (numbers.value("u_min_l10"), numbers.value("c_min_l10"))
    shift = texts[figures.CV_PARTS["position"]]
    assert shift.xy[0] == pytest.approx(numbers.value("u_dep_spice_l10"))
    # The shift arrow: one head, at its more positive end, centred on the crossing.
    (arrow,) = [t for t in ax.texts if not t.get_text() and t.arrow_patch is not None]
    style = arrow.arrow_patch.get_arrowstyle()
    assert isinstance(style, ArrowStyle.CurveB), style
    head, tail = arrow.xy, arrow.xyann
    assert head[0] > tail[0] and head[1] == tail[1]
    assert (head[0] + tail[0]) / 2 == pytest.approx(numbers.value("u_dep_spice_l10"))
    lo, hi = figures.region_edges()
    acc = texts[figures.CV_PARTS["accumulation"]]
    inv = texts[figures.CV_PARTS["inversion"]]
    assert acc.xy[0] < lo and inv.xy[0] > hi
    # the four labels each name the parameter the caption gives for that part
    assert figures.CV_PARTS == {"accumulation": "oxide thickness", "dip": "body doping",
                                "inversion": "oxide thickness\nand gate doping",
                                "position": "voltage shift"}  # fmt: skip
    # the flat-end and dip labels each point at the curve with a leader line
    for part in ("accumulation", "inversion", "dip"):
        assert texts[figures.CV_PARTS[part]].arrow_patch is not None, part
    # every leader line and the shift arrow in the text colour
    text = matplotlib.colors.to_hex(figures.PALETTES[palette]["text"])
    for t in ax.texts:
        if getattr(t, "arrow_patch", None) is not None:
            assert matplotlib.colors.to_hex(t.arrow_patch.get_edgecolor()) == text, t.get_text()


def test_cv_page_dip_order_is_the_curves():
    """The page says the start curve's dip is shallower than the SPICE minimum it prints and the
    fitted curve's dip is deeper: the committed curves' minima, in that order."""
    from gf180tcad.explain import figures

    c_min = _numbers().value("c_min_l10")
    fitted = figures.cv_curves("nfet_05v0", "calibrated", _L10)
    start = figures.cv_curves("nfet_05v0", "start", _L10)
    assert min(fitted["spice_tt"]) == pytest.approx(c_min)
    assert min(fitted["tcad"]) < c_min < min(start["tcad"])


def test_cv_parts_figure_is_registered():
    from gf180tcad.explain import figures

    assert "cv-parts" in figures.FIGURES
    light = figures.FIGURES["cv-parts"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["cv-parts"]("dark")
    assert "x_fig_cv_parts_scale" not in figures.substitutions()


def test_cv_page_prints_its_numbers():
    text = CV_PAGE.read_text(encoding="utf-8")
    for key in (*_START_KEYS, *_FITTED_KEYS, *_CV_METRICS, "plateau_acc_l10", "plateau_inv_l10",
                "plateau_tol_l10", "dv_tol_l10", "cox_toxe_nfet", "cox_nfet_cal",
                "verdict_nfet_1d", "verdict_pfet_1d", "two_d_disagree",
                "fit_length_count", "c_min_l10"):  # fmt: skip
        assert "{{ x_" + key + " }}" in text, key
    assert "/_generated/explained/cv-parts-light.svg" in text
    for anchor in ("cv-agreement-mismatch", "cv-agreement-validation", "cv-agreement-deviation",
                   "explained-regions-dip"):  # fmt: skip
        assert f"<{anchor}>`" in text or f"{{ref}}`{anchor}`" in text, anchor
    assert not _COUNT_WORDS.findall(text)


def test_cv_page_table_rows_are_the_registry():
    """The page's table of tunables has one row per tunable, start then fitted, by substitution."""
    text = CV_PAGE.read_text(encoding="utf-8")
    for start, fitted in zip(_START_KEYS, _FITTED_KEYS, strict=True):
        row = rf"^\|[^|\n]+\| \{{\{{ x_{start} \}}\}} \| \{{\{{ x_{fitted} \}}\}} \|$"
        assert re.search(row, text, re.MULTILINE), (start, fitted)


# --- the calibration page (task E2d) ---------------------------------------------------------

CALIBRATION_PAGE = EXPLAINED / "calibration.md"
_FITS = {d: f"results/tcad/calibration/{d}.result.json" for d in ("nfet_05v0", "pfet_05v0")}


def _fit(device: str, root: Path = ROOT) -> dict:
    return json.loads((root / _FITS[device]).read_text("utf-8"))


def _fit_copy(tmp_path: Path) -> Path:
    for path in _FITS.values():
        dst = tmp_path / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / path).read_text("utf-8"), "utf-8")
    return tmp_path


def test_calibration_table_from_result_file():
    """Plan E2 test: each row of a fit table is the result file's bounds, start and values."""
    numbers = _numbers()
    for device in _FITS:
        doc = _fit(device)
        assert doc["params"] == list(numbers.TUNABLES)
        rows = numbers.fit_table(device).splitlines()
        assert rows[0] == "| Number | Lower limit | Start | Fitted | Upper limit |"
        assert len(rows) == 2 + len(numbers.TUNABLES)
        for row, name in zip(rows[2 : 2 + len(numbers.TUNABLES)], numbers.TUNABLES, strict=True):
            words, unit, most = numbers.TUNABLES[name]
            lo, hi = doc["bounds"][name]
            # The unit sits in the row label, so the cells are narrow enough for a phone.
            want = [f"{words} ({unit})"] + [
                numbers.shortest(v, "", most)
                for v in (lo, doc["start"][name], doc["values"][name], hi)
            ]
            assert [c.strip() for c in row.strip("|").split("|")] == want, (device, name)


def test_fit_table_follows_an_edited_result_file(tmp_path):
    numbers = _numbers()
    root = _fit_copy(tmp_path)
    doc = _fit("pfet_05v0")
    doc["values"]["t_ox_eff_nm"] = 16.25
    doc["bounds"]["dv_fb_v"] = [-0.3, 0.3]
    (root / _FITS["pfet_05v0"]).write_text(json.dumps(doc), "utf-8")
    table = numbers.fit_table("pfet_05v0", root=root)
    assert table != numbers.fit_table("pfet_05v0")
    assert "| Oxide thickness (nm) |" in table and "| 16.25 |" in table
    assert "| −0.3 |" in table and "| 0.3 |" in table


def test_shortest_keeps_the_value():
    numbers = _numbers()
    assert numbers.shortest(0.2, "V", 3) == "0.2\u00a0V"
    assert numbers.shortest(-0.2, "V", 3) == "−0.2\u00a0V"
    assert numbers.shortest(0.0, "V", 3) == "0\u00a0V"
    assert numbers.shortest(16.050483616382458, "nm", 4) == "16.05\u00a0nm"
    assert numbers.shortest(1.7e17, "cm⁻³", 3) == "1.7\u00a0×\u00a010¹⁷\u00a0cm⁻³"
    assert numbers.shortest(6.2967947909822296e16, "cm⁻³", 3) == "6.3\u00a0×\u00a010¹⁶\u00a0cm⁻³"


def test_limit_kinds_are_the_process_files(tmp_path):
    numbers = _numbers()
    want = {}
    for device in _FITS:
        params = tomllib.loads((ROOT / f"data/process/{device}.toml").read_text("utf-8"))["param"]
        want[device] = {
            n: (params[n]["start_kind"], *params[n]["bounds_kind"]) for n in numbers.TUNABLES
        }
    assert want["nfet_05v0"] == want["pfet_05v0"] == numbers.limit_kinds()
    rows = numbers.limit_kinds_table().splitlines()[2:]
    for row, (name, kinds) in zip(rows, want["nfet_05v0"].items(), strict=True):
        cells = [c.strip() for c in row.strip("|").split("|")]
        assert cells == [numbers.TUNABLES[name][0], *(numbers.KIND_WORDS[k] for k in kinds)]
    # A copy whose pfet start comes from elsewhere: the two transistors differ, which the table
    # cannot show in one row, so it refuses.
    for device in _FITS:
        dst = tmp_path / f"data/process/{device}.toml"
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / f"data/process/{device}.toml").read_text("utf-8"), "utf-8")
    p = tmp_path / "data/process/pfet_05v0.toml"
    text = p.read_text("utf-8")
    # Only dv_fb_v's start: poly_bias_nm (TUNABLES_2D) is not in the table.
    head, sep, tail = text.partition("[param.dv_fb_v]")
    block, nxt, rest = tail.partition("\n[param.")
    assert sep and block.count('start_kind = "project-choice"') == 1
    block = block.replace('start_kind = "project-choice"', 'start_kind = "card"')
    p.write_text(head + sep + block + nxt + rest, "utf-8")
    with pytest.raises(ValueError, match="differ"):
        numbers.limit_kinds(root=tmp_path)


def test_bound_hits_sentence_follows_the_result_files(tmp_path):
    numbers = _numbers()
    assert all(_fit(d)["bound_hits"] == {} for d in _FITS)
    assert numbers.bound_hits() == "No fitted value of either transistor sits on a limit"
    root = _fit_copy(tmp_path)
    doc = _fit("nfet_05v0")
    doc["bound_hits"] = {"t_ox_eff_nm": "upper"}
    (root / _FITS["nfet_05v0"]).write_text(json.dumps(doc), "utf-8")
    assert numbers.bound_hits(root=root) == (
        "The fit stopped on a limit for the oxide thickness of the nfet_05v0"
    )


def test_every_fit_verdict_is_a_row(tmp_path):
    numbers = _numbers()
    want = sorted(
        (d, e["geometry"]["w_um"], e["geometry"]["l_um"], e["verdict"])
        for d in _FITS
        for e in _fit(d)["per_geometry"].values()
    )
    rows = numbers.fit_verdict_table().splitlines()[2:]
    assert rows == [_row(*c) for c in want]
    root = _fit_copy(tmp_path)
    doc = _fit("pfet_05v0")
    doc["per_geometry"]["w10p0_l2p00"]["verdict"] = "Agree"
    (root / _FITS["pfet_05v0"]).write_text(json.dumps(doc), "utf-8")
    assert _row("pfet_05v0", 10, 2, "Agree") in numbers.fit_verdict_table(root=root)


def test_corner_spread_is_the_committed_corners():
    """The lowest and highest of each quantity are the min and max over every corner's file;
    the crossings' are the corner window of the result file, which is the same min and max."""
    from gf180tcad.devices import CORNERS

    numbers = _numbers()
    gid = numbers.SPREAD_GEOMETRY
    metrics = {
        c: json.loads(
            (ROOT / f"results/spice/ngspice/{c}/nfet_05v0/{gid}/metrics.json").read_text("utf-8")
        )["metrics"]
        for c in CORNERS
    }
    env = json.loads((ROOT / "results/spice/envelope.json").read_text("utf-8"))
    rec = _fit("nfet_05v0")["per_geometry"][gid]
    got = {s.words: s for s in numbers.corner_spread()}
    for key, words in (
        ("cgg_acc_ff", "Accumulation flat part"),
        ("cgg_inv_ff", "Inversion flat part"),
    ):
        vals = [m[key] for m in metrics.values()]
        s = got[words]
        assert (s.typical, s.lowest, s.highest) == (metrics["typical"][key], min(vals), max(vals))
        assert [s.lowest, s.highest] == env["ngspice"]["nfet_05v0"][gid][key]
        assert s.lowest < s.typical < s.highest
    for check, key, words in (
        ("dv_dep", "u_dep", "{term}`Depletion <depletion>` crossing"),
        ("dv_inv", "u_inv", "Inversion crossing"),
    ):
        w = rec["verdicts"][check]["window"]
        s = got[words]
        assert (s.typical, s.lowest, s.highest) == (rec["spice_regions"][key], w["lo"], w["hi"])
        assert s.lowest < s.typical < s.highest
    rows = numbers.corner_table().splitlines()
    assert rows[0] == "| Quantity | Typical | Lowest | Highest | Spread |"
    for row, s in zip(rows[2:], numbers.corner_spread(), strict=True):
        cells = [c.strip() for c in row.strip("|").split("|")]
        spread = numbers.format_value(s.highest - s.lowest, numbers.SPREAD_DIGITS, s.unit)
        assert cells[0] == s.words and cells[-1] == spread


_CORNERS = {d: f"results/tcad/corners/{d}/summary.json" for d in _FITS}


def _corners(device: str, root: Path = ROOT) -> dict:
    return json.loads((root / _CORNERS[device]).read_text("utf-8"))


def _corners_copy(tmp_path: Path) -> Path:
    for path in _CORNERS.values():
        dst = tmp_path / path
        dst.parent.mkdir(parents=True, exist_ok=True)
        dst.write_text((ROOT / path).read_text("utf-8"), "utf-8")
    return tmp_path


def _cells(row: str) -> list[str]:
    return [c.strip() for c in row.strip("|").split("|")]


def test_corner_bounds_table_is_the_summary():
    """Issue #121: each row of a bounds table is the corner summary's typical, lowest, highest
    and spread of that number; the typical is the committed calibration's fitted value."""
    numbers = _numbers()
    for device in _FITS:
        doc = _corners(device)
        rows = numbers.corner_bounds_table(device).splitlines()
        assert rows[0] == "| Number | Typical | Lowest | Highest | Spread |"
        marked = any(numbers.LIMIT_MARK in r for r in rows)
        assert len(rows) == 2 + len(numbers.TUNABLES) + (2 if marked else 0)
        assert (rows[-1] == numbers.LIMIT_NOTE) == marked
        for row, name in zip(rows[2 : 2 + len(numbers.TUNABLES)], numbers.TUNABLES, strict=True):
            words, unit, most = numbers.TUNABLES[name]
            t = doc["tunables"][name]
            assert t["typical"] == _fit(device)["values"][name], (device, name)
            assert t["min"] <= t["typical"] <= t["max"], (device, name)
            assert t["spread"] == t["max"] - t["min"]
            on = {"typical": name in doc["corners"]["typical"]["bound_hits"],
                  "min": t["min_at_bound"] is not None, "max": t["max_at_bound"] is not None,
                  "spread": False}  # fmt: skip
            want = [f"{words} ({unit})"] + [
                numbers.shortest(t[k], "", most) + (numbers.LIMIT_MARK if on[k] else "")
                for k in ("typical", "min", "max", "spread")
            ]
            assert _cells(row) == want, (device, name)


def test_corner_bounds_follow_an_edited_summary(tmp_path):
    numbers = _numbers()
    root = _corners_copy(tmp_path)
    doc = _corners("nfet_05v0")
    t = doc["tunables"]["t_ox_eff_nm"]
    t["min"], t["min_corner"], t["min_at_bound"] = 15.0, "sf", "lower"
    t["spread"] = t["max"] - t["min"]
    (root / _CORNERS["nfet_05v0"]).write_text(json.dumps(doc), "utf-8")
    table = numbers.corner_bounds_table("nfet_05v0", root=root)
    assert table != numbers.corner_bounds_table("nfet_05v0")
    assert _cells(table.splitlines()[2])[2] == "15†"  # the lowest oxide, on its limit
    assert table.splitlines()[-1] == numbers.LIMIT_NOTE
    rows = numbers.corner_extremes_table(root=root).splitlines()
    assert _cells(rows[2])[2] == "sf"
    assert "The lowest oxide thickness of the nfet_05v0, at sf, sits on its lower limit" in (
        numbers.corner_bound_hits(root=root)
    )
    with pytest.raises(KeyError):
        doc["device"] = "pfet_05v0"
        (root / _CORNERS["nfet_05v0"]).write_text(json.dumps(doc), "utf-8")
        numbers.corner_bounds("nfet_05v0", root=root)


def test_corner_extremes_and_hits_are_the_summaries():
    numbers = _numbers()
    rows = numbers.corner_extremes_table().splitlines()
    assert rows[0] == "| Transistor | Number | Lowest at | Highest at |"
    want = [
        [f"{{term}}`{d}`", numbers.TUNABLES[n][0], t["min_corner"], t["max_corner"]]
        for d in _FITS
        for n in numbers.TUNABLES
        for t in [_corners(d)["tunables"][n]]
    ]
    assert [_cells(r) for r in rows[2:]] == want
    hits = [
        (d, n, side)
        for d in _FITS
        for n, t in _corners(d)["tunables"].items()
        for side in ("min", "max")
        if t[f"{side}_at_bound"] is not None
    ]
    sentence = numbers.corner_bound_hits()
    assert (sentence == "No lowest or highest value sits on a limit of its fit") == (not hits)
    for d, n, side in hits:
        words = numbers.TUNABLES[n][0].lower()
        assert f"The {'lowest' if side == 'min' else 'highest'} {words} of the {d}" in sentence


def test_corner_bounds_figure_draws_the_summaries():
    from gf180tcad.explain import figures

    numbers = _numbers()
    for palette in figures.PALETTES:
        fig = figures.corner_bounds_figure(palette)
        assert len(fig.axes) == len(numbers.TUNABLES)
        for ax, name in zip(fig.axes, numbers.TUNABLES, strict=True):
            assert (ax.get_xscale() == "log") == (name in figures.LOG_TUNABLES)
            xs = [list(line.get_xdata()) for line in ax.get_lines()]
            for device in _FITS:
                t = _corners(device)["tunables"][name]
                assert [t["min"], t["max"]] in xs, (device, name)
                assert [t["typical"]] in xs, (device, name)
                for c in figures.STYLE["corner_markers"]:
                    assert [t["values"][c]] in xs, (device, name, c)
                left, right = ax.get_xlim()
                assert left < t["min"] and t["max"] < right, (palette, name)
            _check_corner_bounds_looks(figures, ax, name, palette)
        # the legend: the bar, the four corners, the typical fit (and the limit ring if any)
        (legend,) = fig.legends
        words = [t.get_text() for t in legend.get_texts()]
        assert words[:6] == ["lowest to highest", *figures.STYLE["corner_markers"], "typical"]
        # "on a limit" is in the legend exactly when some fit value sits on a limit (a ring)
        rings = any(b.on_limit for d in _FITS for b in figures.numbers.corner_bounds(d))
        assert words[6:] == ([figures.LIMIT_RING_LABEL] if rings else []), words
        # the alt text's three panels, each with its unit, and one row per transistor
        units = [unit for _w, unit, _d in numbers.TUNABLES.values()]
        want = [f"{w} ({u})" for w, u in zip(_CORNER_PANEL_WORDS, units, strict=True)]
        assert [ax.get_xlabel() for ax in fig.axes] == want
        for ax in fig.axes:
            assert [t.get_text() for t in ax.get_yticklabels()] == ["nfet", "pfet"]
    assert "corner-bounds" in figures.FIGURES
    light = figures.FIGURES["corner-bounds"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["corner-bounds"]("dark")
    assert "x_fig_corner_bounds_scale" not in figures.substitutions()
    assert "/_generated/explained/corner-bounds-light.svg" in CALIBRATION_PAGE.read_text("utf-8")


#: The panels of the corner-bounds figure, in the words of its alt text.
_CORNER_PANEL_WORDS = ("oxide thickness", "body doping", "gate voltage shift")


def _check_corner_bounds_looks(figures, ax, name, palette):
    """The caption of the corner-bounds figure, in one panel: a grey bar per transistor from its
    lowest to its highest value, a triangle at each of the four other corners (ff and ss in
    colour, the mixed corners muted) and a filled diamond at the typical fit."""
    import matplotlib.colors

    pal = figures.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    lines = ax.get_lines()
    for row, device in enumerate(_FITS):
        t = _corners(device)["tunables"][name]
        on_row = [ln for ln in lines if set(ln.get_ydata()) == {row}]
        (bar,) = [ln for ln in on_row if ln.get_marker() in ("None", None, "")]
        assert list(bar.get_xdata()) == [t["min"], t["max"]] and bar.get_linestyle() == "-"
        assert hexed(bar.get_color()) == hexed(pal["band"]), (device, name)
        # the bar's two end ticks in the text colour
        (ticks,) = [ln for ln in on_row if ln.get_marker() == "|"]
        assert list(ticks.get_xdata()) == [t["min"], t["max"]]
        assert hexed(ticks.get_color()) == hexed(pal["text"]), (device, name)
        # every triangle and the diamond outlined in the text colour
        for ln in on_row:
            if ln.get_marker() in ("^", "v", "<", ">", "D"):
                assert hexed(ln.get_markeredgecolor()) == hexed(pal["text"]), ln.get_marker()
        for corner, marker in figures.STYLE["corner_markers"].items():
            assert marker in ("^", "v", "<", ">"), marker  # triangles, as the caption says
            (mark,) = [ln for ln in on_row if ln.get_marker() == marker]
            assert list(mark.get_xdata()) == [t["values"][corner]], (device, name, corner)
            want = pal[figures.CORNER_HIGHLIGHT.get(corner, "muted")]
            assert hexed(mark.get_markerfacecolor()) == hexed(want), (device, corner)
        assert {c: figures.CORNER_HIGHLIGHT.get(c) for c in ("ff", "ss")} == {
            "ff": "electron", "ss": "hole"}  # fmt: skip
        (diamond,) = [ln for ln in on_row if ln.get_marker() == "D"]
        assert list(diamond.get_xdata()) == [t["typical"]], (device, name)
        assert hexed(diamond.get_markerfacecolor()) == hexed(pal["highlight"]), (device, name)


LIMITS_CORNERS_PAGE = ROOT / "docs" / "limitations" / "corners.md"


def test_crosscheck_numbers_are_the_summaries():
    """The largest cross-check difference of each transistor and number is the summary's
    ``shift_difference`` of largest size, printed with its corner."""
    numbers = _numbers()
    subs = numbers.crosscheck_substitutions()
    for device in _FITS:
        short = device.split("_")[0]
        for name, (key, unit, digits, factor) in numbers.CROSSCHECK.items():
            diffs = _corners(device)["tunables"][name]["shift_difference"]
            corner = max(diffs, key=lambda c: abs(diffs[c]))
            t = _corners(device)["tunables"][name]
            assert diffs[corner] == t["tcad_shift"][corner] - t["card_shift"][corner]
            assert subs[f"x_crosscheck_{key}_corner_{short}"] == corner
            assert subs[f"x_crosscheck_{key}_gap_{short}"] == numbers.shortest(
                diffs[corner] * factor, unit, digits
            )


def test_corner_fit_limits_are_the_files():
    from gf180tcad.devices import CORNERS

    numbers = _numbers()
    for device, typical in _FITS.items():
        fits = {(f.corner, f.name): f for f in numbers.corner_fit_limits(device)}
        assert set(fits) == {(c, n) for c in CORNERS for n in numbers.TUNABLES}
        for c in CORNERS:
            path = typical if c == "typical" else f"results/tcad/corners/{device}/{c}.json"
            doc = json.loads((ROOT / path).read_text("utf-8"))
            for n in numbers.TUNABLES:
                f = fits[(c, n)]
                assert [f.lower, f.upper] == doc["bounds"][n] and f.fitted == doc["values"][n]
                assert f.at_bound == doc["bound_hits"].get(n)
    hits = numbers.corner_fit_hits()
    for device in _FITS:
        for f in numbers.corner_fit_limits(device):
            named = f"The {numbers.TUNABLES[f.name][0].lower()} of the {device} at {f.corner}"
            assert (named in hits) == (f.at_bound is not None), named


def _limit_hit_copy(tmp_path: Path, monkeypatch) -> tuple[Path, float]:
    """A copy of the corner summaries with the pfet's ff flat band on its upper limit (the
    highest value), and :func:`numbers.corner_summary` reading the copy; the ff value."""
    numbers = _numbers()
    root = _corners_copy(tmp_path)
    doc = _corners("pfet_05v0")
    t = doc["tunables"]["dv_fb_v"]
    v = t["values"]["ff"] = t["max"] + 0.05
    t["max"], t["max_corner"], t["max_at_bound"] = v, "ff", "upper"
    t["spread"] = t["max"] - t["min"]
    t["tcad_shift"]["ff"] = v - t["typical"]
    t["shift_difference"]["ff"] = t["tcad_shift"]["ff"] - t["card_shift"]["ff"]
    doc["corners"]["ff"]["bound_hits"] = {"dv_fb_v": "upper"}
    (root / _CORNERS["pfet_05v0"]).write_text(json.dumps(doc), "utf-8")
    real = numbers.corner_summary
    monkeypatch.setattr(numbers, "corner_summary", lambda device, root_=None: real(device, root))
    return root, v


def _rings(fig, colour: str) -> set[tuple[float, float]]:
    """The centres of the open rings in ``colour`` drawn on ``fig`` (the on-a-limit mark)."""
    from matplotlib.colors import same_color

    return {
        (float(line.get_xdata()[0]), float(line.get_ydata()[0]))
        for ax in fig.axes
        for line in ax.get_lines()
        if len(line.get_xdata()) == 1
        and line.get_marker() == "o"
        and line.get_markerfacecolor() == "none"
        and same_color(line.get_markeredgecolor(), colour)
    }


def test_a_limit_set_value_is_marked(tmp_path, monkeypatch):
    """A value that sits on a limit of its fit is marked wherever it is shown: † in the bounds
    table with the note below it, a ring in the hole colour in the bounds and cross-check figures
    (with a legend entry), and no ring or mark when no value sits on a limit."""
    from gf180tcad.explain import figures

    numbers = _numbers()
    for palette in figures.PALETTES:
        pal = figures.PALETTES[palette]
        assert not _rings(figures.corner_bounds_figure(palette), pal["hole"]) or any(
            _corners(d)["corners"][c]["bound_hits"] for d in _FITS for c in _corners(d)["corners"]
        )
    root, v = _limit_hit_copy(tmp_path, monkeypatch)
    rows = numbers.corner_bounds_table("pfet_05v0", root=root).splitlines()
    assert _cells(rows[4])[3] == numbers.shortest(v, "", 3) + numbers.LIMIT_MARK
    assert rows[-1] == numbers.LIMIT_NOTE
    for palette in figures.PALETTES:
        hole = figures.PALETTES[palette]["hole"]
        fig = figures.corner_bounds_figure(palette)
        row = list(numbers.FITS).index("pfet_05v0")
        assert (v, row) in _rings(fig, hole)
        assert figures.LIMIT_RING_LABEL in [t.get_text() for t in fig.legends[0].get_texts()]
        fig = figures.corner_crosscheck_figure(palette)
        t = numbers.corner_summary("pfet_05v0")["tunables"]["dv_fb_v"]
        assert (t["card_shift"]["ff"], t["tcad_shift"]["ff"]) in _rings(fig, hole)
        assert len(_rings(fig, hole)) == 1
        assert figures.LIMIT_RING_LABEL in [t.get_text() for t in fig.legends[0].get_texts()]


def test_corner_limits_doping_axis_has_several_labels():
    """The doping panel of the corner-limits figure (a log axis spanning under a decade) labels
    more than one tick inside its limits."""
    from gf180tcad.explain import figures

    numbers = _numbers()
    fig = figures.corner_limits_figure("light")
    ax = fig.axes[list(numbers.TUNABLES).index("n_ch_cm3")]
    fig.canvas.draw()
    lo, hi = ax.get_xlim()
    labels = [t.get_text() for t in ax.get_xticklabels() if lo <= t.get_position()[0] <= hi]
    assert len([x for x in labels if x]) >= 2, labels
    assert labels[:3] == ["1", "2", "3"], labels
    assert ax.get_xlabel().endswith("(10¹⁷ cm⁻³)"), ax.get_xlabel()


def test_corner_nearest_limit_is_the_files():
    """The sentence names the fit value, not on a limit, closest to one relative to the width
    between its limits, and how far it is from that limit."""
    numbers = _numbers()
    fits = [f for d in _FITS for f in numbers.corner_fit_limits(d) if f.at_bound is None]
    rel = {f: min(f.fitted - f.lower, f.upper - f.fitted) / (f.upper - f.lower) for f in fits}
    f = min(rel, key=rel.get)
    assert numbers.corner_nearest_limit() == f
    sentence = numbers.corner_nearest_limit_sentence()
    assert f"of the {f.device} at {f.corner}" in sentence
    assert numbers.TUNABLES[f.name][0].lower() in sentence
    low = f.fitted - f.lower <= f.upper - f.fitted
    d = f.fitted - f.lower if low else f.upper - f.fitted
    unit = numbers.TUNABLES[f.name][1]
    side = "above its lower" if low else "below its upper"
    assert sentence.endswith(f". It is {numbers.shortest(d, unit, 2)} {side} limit"), sentence


def test_corner_widened_sentence_is_the_files():
    """Each widened fit of :data:`corners.FLAT_BAND_STAGE` is named with the limit it passed
    (the window without widening), its widened limit and its committed value, which lies
    between the two; the half-width is the process files' typical window."""
    from gf180tcad.calibrate import corners

    numbers = _numbers()
    sentence = numbers.corner_widened()
    assert numbers.flatband_half_width() == "0.2\u00a0V"
    for device, corner in corners.FLAT_BAND_STAGE:
        tt = tomllib.loads((ROOT / f"data/process/{device}.toml").read_text("utf-8"))
        lo0, hi0 = (b + corners.tunable_shifts(device, corner)["dv_fb_v"]
                    for b in tt["param"]["dv_fb_v"]["bounds"])  # fmt: skip
        lo, hi = corners.corner_bounds(device, corner)["dv_fb_v"]
        v = json.loads((ROOT / f"results/tcad/corners/{device}/{corner}.json").read_text())[
            "values"]["dv_fb_v"]  # fmt: skip
        assert hi0 < v < hi or lo < v < lo0, (device, corner)
        assert f"The {device} {corner} fit stopped on its " in sentence
        for x in (hi0 if v > hi0 else lo0, hi if v > hi0 else lo, v):
            assert numbers.shortest(x, "V", 4) in sentence, x
    text = LIMITS_CORNERS_PAGE.read_text("utf-8")
    assert "{{ x_corner_widened }}" in text and "eq-corner-flatband-window" in text


def test_corner_verdict_sentence_is_the_summaries():
    numbers = _numbers()
    sentence = numbers.corner_verdicts()
    for device in _FITS:
        verdicts = {
            c: e["verdict"] for c, e in _corners(device)["corners"].items() if c != "typical"
        }
        if len(set(verdicts.values())) == 1:
            (v,) = set(verdicts.values())
            assert f"the {{term}}`{device}` is {{term}}`{v}` at every corner" in sentence


def test_corner_crossing_gaps_back_the_limitations_page():
    """The page says the pfet's depletion crossing shift is positive at its shortest gate and
    negative at its longest at every corner, and the nfet's lines lie near zero: the nfet's
    largest gap is smaller than the pfet's swing at every corner."""
    numbers = _numbers()
    nfet = numbers.corner_crossing_gaps("nfet_05v0")
    pfet = numbers.corner_crossing_gaps("pfet_05v0")
    for corner, gaps in pfet.items():
        lengths = sorted(gaps)
        assert gaps[lengths[0]] > 0 > gaps[lengths[-1]], corner
        swing = gaps[lengths[0]] - gaps[lengths[-1]]
        assert max(abs(v) for v in nfet[corner].values()) < swing / 5, corner
    text = " ".join(LIMITS_CORNERS_PAGE.read_text("utf-8").split())
    assert (
        "At every corner the pfet's shift is positive at its shortest gate and negative at its "
        "longest." in text
    )


def test_corner_figures_are_registered_and_drawn():
    from gf180tcad.explain import figures

    numbers = _numbers()
    text = LIMITS_CORNERS_PAGE.read_text("utf-8")
    for name in ("corner-crosscheck", "corner-crossing", "corner-limits"):
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark")
        assert f"x_fig_{name.replace('-', '_')}_scale" not in figures.substitutions()
        assert f"/_generated/explained/{name}-light.svg" in text
        assert f"/_generated/explained/{name}-dark.svg" in text
    fig = figures.corner_crosscheck_figure("light")
    xs = {(line.get_xdata()[0], line.get_ydata()[0]) for ax in fig.axes for line in ax.get_lines()
          if len(line.get_xdata()) == 1}  # fmt: skip
    for device in _FITS:
        for name, (_w, _u, factor) in figures.CROSSCHECK.items():
            t = _corners(device)["tunables"][name]
            for c in figures.STYLE["corner_markers"]:
                assert (t["card_shift"][c] * factor, t["tcad_shift"][c] * factor) in xs
    fig = figures.corner_limits_figure("light")
    for ax, name in zip(fig.axes, numbers.TUNABLES, strict=True):
        drawn = [list(line.get_xdata()) for line in ax.get_lines()]
        for device in _FITS:
            for f in numbers.corner_fit_limits(device):
                if f.name == name:
                    assert [f.lower, f.upper] in drawn and [f.fitted] in drawn
    for palette in figures.PALETTES:
        _check_corner_crosscheck_looks(figures, palette)
        _check_corner_crossing_looks(figures, palette)
        _check_corner_limits_looks(figures, palette)
        _check_corner_limits_marks_a_fit_on_a_limit(figures, palette)


def _check_corner_limits_marks_a_fit_on_a_limit(figures, palette):
    """With two fits moved next to a limit, inside it by 1e-4 of the limit width (within the
    1e-3 a result file's ``bound_hits`` allow, so ``at_bound`` is set), one at an upper limit and
    one at a lower, those two diamonds, and only those, are drawn in the hole colour: the orange
    of the caption, which no committed fit shows. Being strictly inside, they fail a rule that
    reads the position instead of ``at_bound``."""
    import dataclasses
    from unittest import mock

    import matplotlib.colors

    from gf180tcad.devices import CORNERS

    hexed = matplotlib.colors.to_hex
    pal = figures.PALETTES[palette]
    numbers = figures.numbers
    real = numbers.corner_fit_limits
    targets = {("nfet_05v0", "ff", "t_ox_eff_nm"): "upper", ("pfet_05v0", "ss", "dv_fb_v"): "lower"}

    def moved(device, *args, **kwargs):
        out = []
        for f in real(device, *args, **kwargs):
            side = targets.get((f.device, f.corner, f.name))
            if side is not None:
                step = 1e-4 * (f.upper - f.lower)
                near = f.upper - step if side == "upper" else f.lower + step
                f = dataclasses.replace(f, fitted=near, at_bound=side)
            out.append(f)
        return out

    with mock.patch.object(numbers, "corner_fit_limits", moved):
        fig = figures.corner_limits_figure(palette)
        fits = {(f.device, f.corner, f.name): f for d in _FITS for f in moved(d)}
    for key, side in targets.items():
        f = fits[key]
        assert f.at_bound == side and f.lower < f.fitted < f.upper, key
    rows = [(d, c) for d in ("nfet_05v0", "pfet_05v0") for c in CORNERS]
    orange = []
    for ax, name in zip(fig.axes, numbers.TUNABLES, strict=True):
        for row, key in enumerate(rows):
            (diamond,) = [ln for ln in ax.get_lines()
                          if set(ln.get_ydata()) == {row} and ln.get_marker() == "D"]  # fmt: skip
            assert list(diamond.get_xdata()) == [fits[(*key, name)].fitted]
            if hexed(diamond.get_markerfacecolor()) == hexed(pal["hole"]):
                orange.append((*key, name))
    assert sorted(orange) == sorted(targets), orange


def _check_corner_limits_looks(figures, palette):
    """The alt text and caption of the corner-limits figure: three panels side by side, one per
    fitted number, with ten rows, the nfet and pfet at each of five corners. Each row has a grey
    bar between two tick marks at the fit's limits and a diamond at the fitted value, green inside
    the bar and orange (the hole colour) on its end."""
    import matplotlib.colors

    from gf180tcad.devices import CORNERS

    hexed = matplotlib.colors.to_hex
    pal = figures.PALETTES[palette]
    numbers = _numbers()
    fig = figures.corner_limits_figure(palette)
    fig.canvas.draw()
    boxes = [ax.get_window_extent() for ax in fig.axes]
    assert len(boxes) == 3
    assert boxes[0].x1 <= boxes[1].x0 and boxes[1].x1 <= boxes[2].x0  # side by side
    assert len(CORNERS) == 5
    rows = [(d, c) for d in ("nfet_05v0", "pfet_05v0") for c in CORNERS]
    labels = [t.get_text() for t in fig.axes[0].get_yticklabels()]
    assert labels == [f"{d.split('_')[0]} {c}" for d, c in rows], labels
    fits = {(f.device, f.corner, f.name): f for d in _FITS for f in numbers.corner_fit_limits(d)}
    # one panel per fitted number, in the order and words of the corner-bounds figure
    assert [w.lower() for w, _u, _d in numbers.TUNABLES.values()] == list(_CORNER_PANEL_WORDS)
    for ax, (name, (words, _unit, _d)) in zip(fig.axes, numbers.TUNABLES.items(), strict=True):
        assert ax.get_xlabel().startswith(f"{words.lower()}\n("), ax.get_xlabel()
        for row, key in enumerate(rows):
            f = fits[(*key, name)]
            on_row = [ln for ln in ax.get_lines() if set(ln.get_ydata()) == {row}]
            (bar,) = [ln for ln in on_row if ln.get_marker() in ("None", None, "")]
            assert list(bar.get_xdata()) == [f.lower, f.upper] and bar.get_linestyle() == "-"
            assert hexed(bar.get_color()) == hexed(pal["band"]), (key, name)
            assert bar.get_linewidth() == figures.STYLE["limit_width"]  # a bar, not a thin line
            (ticks,) = [ln for ln in on_row if ln.get_marker() == "|"]
            assert ticks.get_markersize() == figures.STYLE["limit_tick_pt"] > 0
            assert list(ticks.get_xdata()) == [f.lower, f.upper]
            assert hexed(ticks.get_color()) == hexed(pal["text"]), (key, name)
            (diamond,) = [ln for ln in on_row if ln.get_marker() == "D"]
            assert list(diamond.get_xdata()) == [f.fitted], (key, name)
            # green inside the limits, the hole colour on one: a value the result file's
            # bound_hits name (within 1e-3 of the limit width), which sets at_bound
            want = pal["highlight"] if f.at_bound is None else pal["hole"]
            assert hexed(diamond.get_markerfacecolor()) == hexed(want), (key, name)
            assert hexed(diamond.get_markeredgecolor()) == hexed(pal["text"]), (key, name)
            assert len(on_row) == 3, (key, name)
    (legend,) = fig.legends
    assert [t.get_text() for t in legend.get_texts()] == ["limits", "fitted", "on a limit"]
    swatch = [legend.legend_handles[0].get_color()] + [
        h.get_markerfacecolor() for h in legend.legend_handles[1:]]  # fmt: skip
    want = [pal["band"], pal["highlight"], pal["hole"]]
    assert [hexed(c) for c in swatch] == [hexed(c) for c in want], swatch


def _check_corner_crossing_looks(figures, palette):
    """The alt text and caption of the corner-crossing figure: two panels, nfet above pfet, of
    the depletion crossing shift (mV, simulated minus SPICE) against gate length on a log axis,
    one line per fit: solid typical in the text colour, dashed ff and ss in colour, dotted fs and
    dash-dotted sf in grey, every W = 10 µm gate drawn."""
    import matplotlib.colors

    from gf180tcad.devices import DEVICES

    hexed = matplotlib.colors.to_hex
    pal = figures.PALETTES[palette]
    numbers = _numbers()
    fig = figures.corner_crossing_figure(palette)
    fig.canvas.draw()
    top, bottom = fig.axes
    assert top.get_window_extent().y0 > bottom.get_window_extent().y1  # nfet above pfet
    assert figures.CORNER_MIXED_STYLE == {"fs": ":", "sf": "-."}
    want_look = {figures.TYPICAL: ("text", "-"), "ff": ("electron", "--"), "ss": ("hole", "--"),
                 "fs": ("muted", ":"), "sf": ("muted", "-.")}  # fmt: skip
    for ax, device in zip((top, bottom), ("nfet_05v0", "pfet_05v0"), strict=True):
        assert ax.get_title() == device
        assert ax.get_xscale() == "log"
        assert ax.get_ylabel() == "depletion crossing shift (mV)"
        lines = {ln.get_label(): ln for ln in ax.get_lines()}
        gaps = numbers.corner_crossing_gaps(device)
        lengths = sorted(g.l_um for g in DEVICES[device].geometries if g.w_um == 10)
        # the lines in the caption's order: typical, ff, ss, fs, sf
        assert [ln.get_label() for ln in ax.get_lines()] == list(want_look), device
        assert set(lines) == set(gaps) == set(want_look), (device, sorted(lines))
        for corner, g in gaps.items():
            ln = lines[corner]
            colour, ls = want_look[corner]
            assert hexed(ln.get_color()) == hexed(pal[colour]), (device, corner)
            assert ln.get_linestyle() == ls, (device, corner)
            # every W = 10 µm gate of the device, fitted and held out (the caption)
            assert list(ln.get_xdata()) == lengths, (device, corner)
            assert list(ln.get_ydata()) == [v * 1e3 for v in g.values()], (device, corner)
    assert bottom.get_xlabel() == "gate length (µm)"
    (legend,) = fig.legends
    assert [t.get_text() for t in legend.get_texts()] == list(want_look)


def _check_corner_crosscheck_looks(figures, palette):
    """The caption and alt text of the corner cross-check figure: two square panels (oxide
    thickness shift, gate voltage shift) of fitted shift against card shift, circles for the nfet
    and squares for the pfet, coloured by corner, and a dashed line where the two are equal."""
    import matplotlib.colors

    hexed = matplotlib.colors.to_hex
    pal = figures.PALETTES[palette]
    assert figures.STYLE["device_markers"] == {"nfet_05v0": "o", "pfet_05v0": "s"}
    assert {k: (w, u) for k, (w, u, _f) in figures.CROSSCHECK.items()} == {
        "t_ox_eff_nm": ("oxide thickness shift", "nm"), "dv_fb_v": ("gate voltage shift", "V")}  # fmt: skip
    # the caption: the oxide on the left, the gate voltage shift on the right
    assert list(figures.CROSSCHECK) == ["t_ox_eff_nm", "dv_fb_v"]
    fig = figures.corner_crosscheck_figure(palette)
    fig.canvas.draw()
    left, right = (ax.get_window_extent() for ax in fig.axes)
    assert left.x1 <= right.x0
    hits = False
    for ax, (name, (words, unit, factor)) in zip(fig.axes, figures.CROSSCHECK.items(), strict=True):
        assert ax.get_xlabel() == f"card {words} ({unit})"
        assert ax.get_ylabel() == f"fitted {words} ({unit})"
        # square: the same range on both axes and a square box, so the diagonal is at 45°
        assert ax.get_xlim() == ax.get_ylim(), name
        box = ax.get_window_extent()
        assert box.width == pytest.approx(box.height, rel=1e-3), (name, box.width, box.height)
        (diagonal,) = [ln for ln in ax.get_lines() if ln.get_linestyle() == "--"]
        assert list(diagonal.get_xdata()) == list(diagonal.get_ydata())
        assert hexed(diagonal.get_color()) == hexed(pal["text"])
        # the diagonal spans every point (and zero)
        # every filled marker, whatever its shape: the points (limit rings are hollow)
        pts = [ln for ln in ax.get_lines()
               if ln.get_marker() not in ("None", None, "") and ln.get_mfc() != "none"]  # fmt: skip
        assert {ln.get_marker() for ln in pts} <= {"o", "s"}, name
        xy = [v for ln in pts for v in (ln.get_xdata()[0], ln.get_ydata()[0])] + [0.0]
        assert list(diagonal.get_xdata()) == [min(xy), max(xy)], name
        # one point per device and corner, no more
        n = len(figures.STYLE["device_markers"]) * len(figures.STYLE["corner_markers"])
        assert len(pts) == n, (name, len(pts))
        for device, shape in figures.STYLE["device_markers"].items():
            doc = _corners(device)
            t = doc["tunables"][name]
            for c in figures.STYLE["corner_markers"]:
                xy = (t["card_shift"][c] * factor, t["tcad_shift"][c] * factor)
                (pt,) = [ln for ln in ax.get_lines() if ln.get_marker() == shape
                         and (ln.get_xdata()[0], ln.get_ydata()[0]) == xy]  # fmt: skip
                want = pal[figures.CORNER_HIGHLIGHT.get(c, "muted")]
                assert hexed(pt.get_markerfacecolor()) == hexed(want), (device, c)
                assert hexed(pt.get_markeredgecolor()) == hexed(pal["text"]), (device, c)
                hits = hits or name in doc["corners"][c]["bound_hits"]
    (legend,) = fig.legends
    words = [tx.get_text() for tx in legend.get_texts()]
    tail = [figures.LIMIT_RING_LABEL] if hits else []
    assert words == ["ff", "ss", "fs or sf", "nfet", "pfet", "fit = card", *tail], words
    # the legend's corner swatches in the points' colours, its device markers the points' shapes
    handles = legend.legend_handles
    swatch = [hexed(h.get_color()) for h in handles[:3]]
    assert swatch == [hexed(pal["electron"]), hexed(pal["hole"]), hexed(pal["muted"])], swatch
    assert [h.get_marker() for h in handles[3:5]] == ["o", "s"]


def test_calibration_counts_are_derived():
    numbers = _numbers()
    docs = {d: _fit(d) for d in _FITS}
    c = numbers.counts()
    assert {doc["budget"] for doc in docs.values()} == {c["budget"]}
    assert {doc["budget_used"] for doc in docs.values()} == {c["budget_used"]}
    assert c["budget_used"] == len(numbers.TUNABLES)
    assert c["nfev_nfet"] == docs["nfet_05v0"]["optimiser"]["nfev"]
    assert c["nfev_pfet"] == docs["pfet_05v0"]["optimiser"]["nfev"]


def test_calibration_figure_draws_the_result_files():
    from gf180tcad.explain import figures

    numbers = _numbers()
    for palette in figures.PALETTES:
        fig = figures.calibration_limits_figure(palette)
        assert len(fig.axes) == len(numbers.TUNABLES)
        for ax, name in zip(fig.axes, numbers.TUNABLES, strict=True):
            assert (ax.get_xscale() == "log") == (name in figures.LOG_TUNABLES)
            xs = [list(line.get_xdata()) for line in ax.get_lines()]
            for device in _FITS:
                doc = _fit(device)
                lo, hi = doc["bounds"][name]
                assert [lo, hi] in xs, (device, name)
                assert [doc["start"][name]] in xs and [doc["values"][name]] in xs, (device, name)
                left, right = ax.get_xlim()
                assert left < lo and hi < right, (palette, name)  # the limit marks are not clipped
            # the alt text: a grey bar per transistor between two tick marks, an open circle at
            # the start and a filled diamond at the fitted value
            import figure_looks as fl
            import matplotlib.colors

            pal = figures.PALETTES[palette]

            def hexed(c):
                return matplotlib.colors.to_hex(c)

            for row, device in enumerate(_FITS):
                doc = _fit(device)
                lo, hi = doc["bounds"][name]
                on_row = [
                    ln for ln in ax.get_lines() if list(ln.get_ydata()) in ([row], [row, row])
                ]
                (bar,) = [
                    ln
                    for ln in on_row
                    if list(ln.get_xdata()) == [lo, hi] and ln.get_marker() in ("None", "")
                ]
                (ticks,) = [
                    ln
                    for ln in on_row
                    if list(ln.get_xdata()) == [lo, hi] and ln.get_marker() == "|"
                ]
                (start,) = [
                    ln
                    for ln in on_row
                    if list(ln.get_xdata()) == [doc["start"][name]] and ln.get_marker() == "o"
                ]
                (fitted,) = [
                    ln
                    for ln in on_row
                    if list(ln.get_xdata()) == [doc["values"][name]] and ln.get_marker() == "D"
                ]
                fl.look(bar, name, label="limits" if row == 0 else None, color=pal["band"], ls="-")
                fl.look(ticks, name, color=pal["text"], ls="None")
                assert hexed(start.get_markerfacecolor()) == hexed(pal["background"]), name  # open
                assert hexed(start.get_markeredgecolor()) == hexed(pal["text"]), name
                assert hexed(fitted.get_markerfacecolor()) == hexed(pal["highlight"]), (
                    name
                )  # filled
                labels = (bar.get_label(), start.get_label(), fitted.get_label())
                if row == 0:  # one legend entry each, from the first row
                    assert labels == ("limits", "start", "fitted"), labels
                else:
                    assert all(label.startswith("_") for label in labels), labels


def test_calibration_figure_is_registered():
    from gf180tcad.explain import figures

    assert "calibration-limits" in figures.FIGURES
    light = figures.FIGURES["calibration-limits"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["calibration-limits"]("dark")
    assert "x_fig_calibration_limits_scale" not in figures.substitutions()


def test_calibration_page_prints_its_numbers():
    text = CALIBRATION_PAGE.read_text(encoding="utf-8")
    for key in ("fit_table_nfet", "fit_table_pfet", "limit_kinds_table", "bound_hits",
                "fit_verdict_table", "corner_table", "corner_count", "fit_length_count",
                "budget", "budget_used", "nfev_nfet", "nfev_pfet", "verdict_pfet_1d_term",
                "two_d_disagree", "corner_bounds_table_nfet", "corner_bounds_table_pfet",
                "corner_extremes_table", "corner_bound_hits"):  # fmt: skip
        assert "{{ x_" + key + " }}" in text, key
    assert "/_generated/explained/calibration-limits-light.svg" in text
    for anchor in ("cv-agreement-mismatch", "cv-agreement-validation", "cv-agreement-windows",
                   "process-data-tunables"):  # fmt: skip
        assert f"<{anchor}>`" in text or f"{{ref}}`{anchor}`" in text, anchor
    # the corner fits that give each fitted number its bounds, and their limitations page
    assert "{ref}`reproduce-corners`" in text and "{doc}`/limitations/corners`" in text
    assert "/_generated/explained/corner-bounds-light.svg" in text
    assert not _COUNT_WORDS.findall(text)


def test_two_d_cells_reuse_the_fit():
    """The page says the 2D cells reuse the 1D fit unchanged: the validation files' values are the
    calibration files' values."""
    for device in _FITS:
        cal = json.loads((ROOT / f"results/tcad/calibration/{device}.json").read_text("utf-8"))
        val = json.loads((_VALIDATION / f"{device}.json").read_text("utf-8"))
        assert val["values"] == cal["values"], device


def test_crossing_gap_is_weighed_by_the_allowed_gap():
    """The page says the fit weighs each crossing gap by the allowed gap: the scaled residuals
    are the gaps over the tolerance."""
    for device in _FITS:
        for gid, e in _fit(device)["per_geometry"].items():
            for check in ("dv_dep", "dv_inv"):
                v = e["verdicts"][check]
                scaled = e["residuals"][f"{check}_scaled"]
                assert math.isclose(scaled, v["dv_v"] / v["tolerance_v"]), (device, gid, check)


def test_cost_is_half_the_sum_of_the_squared_residuals():
    """The page's cost equation: the optimiser's cost is half the sum of the squares of every
    geometry's residuals (flat-part relative errors and crossing gaps over the tolerance)."""
    for device in _FITS:
        doc = _fit(device)
        res = []
        for e in doc["per_geometry"].values():
            r = e["residuals"]
            res += [
                *r["plateau_acc_rel"],
                *r["plateau_inv_rel"],
                r["dv_dep_scaled"],
                r["dv_inv_scaled"],
            ]
        assert len(res) == doc["optimiser"]["residuals"], device
        assert math.isclose(
            0.5 * math.fsum(x * x for x in res), doc["optimiser"]["cost"], rel_tol=1e-9
        )


def test_compare_figure_marks_what_the_fit_compares():
    """The flat parts the fit compares are shaded from the result file's residual voltages, and
    each curve's crossings are marked at the result file's voltages."""
    from gf180tcad.explain import figures

    rec = _fit("nfet_05v0")["per_geometry"][figures.REGIONS_GEOMETRY]
    acc, inv = rec["residuals"]["plateau_acc_u"], rec["residuals"]["plateau_inv_u"]
    for palette in figures.PALETTES:
        (ax,) = figures.calibration_compare_figure(palette).axes
        spans = sorted(
            (p.get_x(), p.get_x() + p.get_width()) for p in ax.patches if p.get_width() > 0
        )
        assert spans == [(min(acc), max(acc)), (min(inv), max(inv))]
        marks = {line.get_label(): list(line.get_xdata()) for line in ax.get_lines()}
        sp, tc = rec["spice_regions"], rec["tcad_crossings"]
        assert marks[figures.COMPARE_MARKS["spice"]] == [sp["u_dep"], sp["u_inv"]]
        assert marks[figures.COMPARE_MARKS["tcad"]] == [tc["u_dep"], tc["u_inv"]]
        # the alt text and caption: a solid SPICE and a dashed simulated curve, both ends shaded;
        # the rings mark the SPICE crossings and the (filled) diamonds the simulated ones
        import figure_looks as fl
        import matplotlib.colors

        pal = figures.PALETTES[palette]
        lines = {line.get_label(): line for line in ax.get_lines()}
        fl.look(lines["SPICE, typical"], "SPICE", label="SPICE, typical", color=pal["text"], ls="-")
        fl.look(
            lines["simulated, fitted"],
            "simulated",
            label="simulated, fitted",
            color=pal["highlight"],
            ls="--",
        )
        ring, diamond = lines[figures.COMPARE_MARKS["spice"]], lines[figures.COMPARE_MARKS["tcad"]]
        fl.look(
            ring, "SPICE crossings", label="SPICE crossings", marker="o", filled=False, ls="None"
        )
        fl.look(diamond, "simulated crossings", label="simulated crossings", marker="D", ls="None")
        for mark in (ring, diamond):  # the ring and the diamond's outline in the text colour
            got = matplotlib.colors.to_hex(mark.get_markeredgecolor())
            assert got == matplotlib.colors.to_hex(pal["text"]), got
        assert matplotlib.colors.to_hex(diamond.get_markerfacecolor()) == matplotlib.colors.to_hex(
            pal["highlight"])  # fmt: skip
        shaded = [p for p in ax.patches if p.get_width() > 0]
        for patch in shaded:
            got = matplotlib.colors.to_hex(patch.get_facecolor())
            assert got == matplotlib.colors.to_hex(pal["highlight"]), got
        # one legend entry for the two shaded parts
        shown = [
            p.get_label() for p in shaded if p.get_label() and not p.get_label().startswith("_")
        ]
        assert shown == ["flat parts compared"], shown


def test_pfet_figure_draws_the_shortest_and_longest_fit_gates():
    """One panel per end of the pfet's fit lengths, on the true gate voltage (−u for the pfet),
    the SPICE typical and the fitted curves read by the shared readers."""
    from gf180tcad.devices import DEVICES
    from gf180tcad.explain import figures

    pol = DEVICES["pfet_05v0"].polarity
    fit = _fit("pfet_05v0")["per_geometry"]
    by_l = sorted(fit, key=lambda g: fit[g]["geometry"]["l_um"])
    assert figures.pfet_geometries() == (by_l[0], by_l[-1])
    for palette in figures.PALETTES:
        axes = figures.calibration_pfet_figure(palette).axes
        assert len(axes) == len(figures.pfet_geometries())
        for ax, gid in zip(axes, figures.pfet_geometries(), strict=True):
            c = figures.cv_curves("pfet_05v0", "calibrated", gid)
            xs = [list(line.get_xdata()) for line in ax.get_lines()]
            assert list(pol * c["u_spice"]) in xs and list(pol * c["u"]) in xs, gid
            assert ax.get_xlabel() == "gate voltage (V)"
            # the alt text: each panel a solid line in a grey band and a dashed line
            import figure_looks as fl
            import matplotlib.colors
            import matplotlib.text

            pal = figures.PALETTES[palette]
            lines = {line.get_label(): line for line in ax.get_lines()}
            fl.look(lines["SPICE, typical"], gid, label="SPICE, typical", color=pal["text"], ls="-")
            fl.look(
                lines["simulated, fitted"],
                gid,
                label="simulated, fitted",
                color=pal["highlight"],
                ls="--",
            )
            (band,) = ax.collections
            assert band.get_label() == "SPICE, all corners"
            assert matplotlib.colors.to_hex(band.get_facecolor()[0]) == matplotlib.colors.to_hex(
                pal["band"])  # fmt: skip
            # the caption: dotted lines where the SPICE curve leaves accumulation at each length
            # (u_dep of the result file), and an arrow with the shift between them
            hole = matplotlib.colors.to_hex(pal["hole"])
            want = sorted(pol * fit[g]["spice_regions"]["u_dep"] for g in figures.pfet_geometries())
            marks = sorted((ln for ln in ax.get_lines() if ln.get_linestyle() == ":"),
                           key=lambda ln: ln.get_xdata()[0])  # fmt: skip
            assert [list(ln.get_xdata()) for ln in marks] == [[x, x] for x in want], gid
            for ln in marks:
                fl.look(ln, gid, color=pal["hole"], ls=":")
            (arrow,) = [t for t in ax.texts if isinstance(t, matplotlib.text.Annotation)]
            assert sorted([arrow.xy[0], arrow.xyann[0]]) == want, gid
            assert matplotlib.colors.to_hex(arrow.arrow_patch.get_edgecolor()) == hole
            (shift,) = [t for t in ax.texts if t.get_text().endswith("V shift")]
            assert shift.get_text().strip() == f"{want[1] - want[0]:.2f} V shift", shift.get_text()
            assert matplotlib.colors.to_hex(shift.get_color()) == hole


def test_calibration_figures_are_registered():
    from gf180tcad.explain import figures

    for name in ("calibration-compare", "calibration-pfet"):
        assert name in figures.FIGURES, name
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark")
        assert f"x_fig_{name.replace('-', '_')}_scale" not in figures.substitutions()
        assert f"/_generated/explained/{name}-light.svg" in CALIBRATION_PAGE.read_text("utf-8")


def test_calibration_page_numbers_its_figures():
    """Owner rule (2026-11-03): each figure has a name and the text refers to it by number."""
    text = CALIBRATION_PAGE.read_text("utf-8")
    names = re.findall(r"^:name: (fig-[\w-]+)$", text, re.MULTILINE)
    assert len(names) == text.count(":figclass: only-light") and len(set(names)) == len(names)
    for name in names:
        assert f"{{numref}}`{name}`" in text or f"<{name}>`" in text, name


def test_calibration_stack_highlights_the_fitted_layers(monkeypatch):
    """The opening drawing highlights the oxide and the body, the two layers the fit changes."""
    from gf180tcad.explain import figures

    seen = []
    real = figures.stack_1d
    monkeypatch.setattr(
        figures, "stack_1d", lambda dev, hl, pal: seen.append((dev, hl)) or real(dev, hl, pal)
    )
    assert figures.FIGURES["calibration-stack"]("light").startswith(b"<?xml")
    ((dev, hl),) = seen
    assert set(hl) == {"oxide", "body"} and dev.name == "nfet_05v0"
    assert "x_fig_calibration_stack_scale" in figures.substitutions()


# --- the SPICE model's quasi-static switches (cv-curve.md) -----------------------------------

MODEL_CARD = ROOT / "data" / "explain" / "model_card.toml"


def test_model_card_file_names_the_process_files_card():
    """data/explain/model_card.toml reads the card that data/process/nfet_05v0.toml names (same
    file and sha256), with the process file's model among its bins, and every bin holds the
    values the registry prints. tests/tcad/test_process.py ties the bins to the card's length
    bins and, in the sandbox, checks each line in the card."""
    numbers = _numbers()
    card = tomllib.loads(MODEL_CARD.read_text(encoding="utf-8"))
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text(encoding="utf-8"))
    assert card["card"] == {k: proc["card"][k] for k in ("file", "sha256")}
    bins = card["nfet_05v0"]
    assert bins[proc["card"]["model"]]["model_line"] == proc["card"]["model_line"]
    assert len(bins) == 2
    for key in ("acnqsmod", "trnqsmod"):
        n = numbers.REGISTRY[f"{key}_nfet"]
        assert (n.kind, n.source) == ("committed", numbers.MODEL_CARD)
        for model, b in bins.items():
            assert numbers.value(n.name) == b[key]["value"], (model, key)
            assert b[key]["card_line"] > b["model_line"], (model, key)


def test_cv_page_says_quasi_static_only_when_both_switches_are_off():
    """The page calls the SPICE capacitance quasi-static because both selectors are 0, which
    turns BSIM4's non-quasi-static model off (manual section 8.1, appendix A)."""
    numbers = _numbers()
    text = CV_PAGE.read_text(encoding="utf-8")
    assert "{{ x_acnqsmod_nfet }}" in text and "{{ x_trnqsmod_nfet }}" in text
    assert (
        "<lit-bsim4>" in text and "{repo}`model_card.toml <data/explain/model_card.toml>`" in text
    )
    assert "SPICE capacitance is\nquasi-static" in text
    assert numbers.value("acnqsmod_nfet") == 0 and numbers.value("trnqsmod_nfet") == 0


# --- the figures of the docs rules (issue #129) ------------------------------------------------


def _gids(fig) -> Counter:
    """How many artists of each gid the figure holds, over all its axes."""
    found = Counter()
    for ax in fig.axes:
        for artist in [*ax.lines, *ax.patches, *ax.collections]:
            if artist.get_gid():
                found[artist.get_gid()] += 1
    return found


def test_lattice_bonds_give_every_atom_four():
    """Each atom of the grid has four bonds (neighbours or stubs off the edge), so the drawing
    is the four-neighbour bond picture of the silicon page."""
    from gf180tcad.explain import figures

    n = figures.STYLE["lattice_atoms"]
    ends = Counter()
    for a, b in figures.lattice_bonds(n):
        for end in (a, b):
            if end in {(i, j) for i in range(n) for j in range(n)}:
                ends[end] += 1
    assert set(ends) == {(i, j) for i in range(n) for j in range(n)}
    assert set(ends.values()) == {4}


@pytest.mark.parametrize(
    ("panel", "bond_electrons", "free", "holes", "ions"),
    [
        ("perfect crystal", 0, 0, 0, 0),
        ("one broken bond", -1, 1, 1, 0),
        ("donor", 0, 1, 0, 1),
        ("acceptor", -1, 0, 1, 1),
    ],
)
def test_lattice_panels_count_the_carriers(panel, bond_electrons, free, holes, ions):
    """Every bond holds two electrons but the broken one; a broken bond gives one free electron
    and one hole; a donor adds a free electron and an acceptor a hole, the dopant an ion."""
    from gf180tcad.explain import figures

    n = figures.STYLE["lattice_atoms"]
    bonds = len(figures.lattice_bonds(n))
    found = _gids(figures.lattice_figure((panel,), "light"))
    assert found["bond-electron"] == 2 * bonds + bond_electrons
    assert found["free-electron"] == free
    assert found["hole"] == holes
    assert found["ion"] == ions
    assert found["atom"] == n * n - ions


@pytest.mark.parametrize("palette", ["light", "dark"])
@pytest.mark.parametrize("panels", [("perfect crystal", "one broken bond"), ("donor", "acceptor")])
def test_lattice_panels_draw_what_the_alt_texts_say(panels, palette):
    """The alt texts of the bonds and dopants figures: two panels side by side of a
    three-by-three grid of atoms, each joined to its neighbours by lines carrying two dots; a
    broken bond shows an open circle in place of a dot and a larger coloured dot beside it; a
    donor's centre atom is marked plus with a free electron near it, an acceptor's minus with an
    open circle in a nearby bond."""
    import matplotlib.colors
    from matplotlib.patches import Circle

    from gf180tcad.explain import figures

    pal = figures.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    fig = figures.lattice_figure(panels, palette)
    fig.canvas.draw()
    left, right = fig.axes
    assert left.get_window_extent().x1 <= right.get_window_extent().x0
    assert [ax.get_title() for ax in (left, right)] == list(panels)
    n = figures.STYLE["lattice_atoms"]
    assert n == 3
    for ax, name in zip((left, right), panels, strict=True):
        spec = figures.LATTICE_PANELS[name]
        # the grid of atoms: circles edged in the text colour, each labelled Si but the
        # dopant at the centre, labelled + (donor) or − (acceptor) and filled in its carrier's
        # colour
        rings = [p for p in ax.patches if isinstance(p, Circle) and p.get_gid() in ("atom", "ion")]
        assert sorted((round(p.center[0]), round(p.center[1])) for p in rings) == sorted(
            (i, j) for i in range(n) for j in range(n))  # fmt: skip
        for ring in rings:
            assert hexed(ring.get_edgecolor()[:3]) == hexed(pal["text"])
        words = {(round(t.get_position()[0]), round(t.get_position()[1])): t.get_text()
                 for t in ax.texts}  # fmt: skip
        centre = (n // 2, n // 2)
        want = {"donor": "+", "acceptor": "−", None: "Si"}[spec["centre"]]
        assert words[centre] == want, (name, words[centre])
        assert {w for at, w in words.items() if at != centre} == {"Si"}
        if spec["centre"]:
            carrier = {"donor": "electron", "acceptor": "hole"}[spec["centre"]]
            fills = [p for p in ax.patches if isinstance(p, Circle) and p.get_gid() is None
                     and tuple(round(v) for v in p.center) == centre
                     and p.get_facecolor()[3] < 1]  # fmt: skip
            assert [hexed(p.get_facecolor()[:3]) for p in fills] == [hexed(pal[carrier])], name
        # each bond's two dots in the text colour; a free electron a larger dot in the electron
        # colour; a hole an open circle in the hole colour, in place of a bond's dot
        lines = ax.get_lines()
        bond_dots = [ln for ln in lines if ln.get_gid() == "bond-electron"]
        frees = [ln for ln in lines if ln.get_gid() == "free-electron"]
        holes = [ln for ln in lines if ln.get_gid() == "hole"]
        for ln in bond_dots:
            assert ln.get_marker() == "o" and hexed(ln.get_markerfacecolor()) == hexed(pal["text"])
        assert len(frees) == int(spec["free"]) and len(holes) == int(spec["hole"]), name
        for ln in frees:
            assert hexed(ln.get_markerfacecolor()) == hexed(pal["electron"])
            assert hexed(ln.get_markeredgecolor()) == hexed(pal["text"])
            assert ln.get_markersize() > bond_dots[0].get_markersize()  # larger
        for ln in holes:
            assert ln.get_markerfacecolor() == "none"  # open
            assert hexed(ln.get_markeredgecolor()) == hexed(pal["hole"])
        # each bond a line from end to end (the stubs off the edge atoms too), in the muted
        # colour, carrying two dots either side of its middle, or one dot and the hole where
        # the bond is broken
        import numpy as np

        gap = figures.STYLE["bond_pair_gap"]
        segments = {tuple(sorted(map(tuple, zip(ln.get_xdata(), ln.get_ydata()))))
                    for ln in lines if ln.get_gid() is None and len(ln.get_xdata()) == 2}  # fmt: skip
        for ln in lines:
            if ln.get_gid() is None and len(ln.get_xdata()) == 2:
                assert hexed(ln.get_color()) == hexed(pal["muted"]), name
        dots = [(ln.get_xdata()[0], ln.get_ydata()[0]) for ln in bond_dots]
        hole_at = [(ln.get_xdata()[0], ln.get_ydata()[0]) for ln in holes]
        broken = []
        for a, b in figures.lattice_bonds(n):
            assert tuple(sorted((tuple(map(float, a)), tuple(map(float, b))))) in {
                tuple(tuple(map(float, e)) for e in seg) for seg in segments}, (name, a, b)  # fmt: skip
            mid = (np.asarray(a, float) + np.asarray(b, float)) / 2
            across = np.array([-(b[1] - a[1]), b[0] - a[0]], float)
            across /= np.hypot(*across)
            spots = [mid + gap * across, mid - gap * across]

            def at(points, spot):
                return [p for p in points if np.hypot(*(np.asarray(p) - spot)) < 1e-9]

            here = [len(at(dots, sp)) for sp in spots]
            holed = [len(at(hole_at, sp)) for sp in spots]
            assert [d + h for d, h in zip(here, holed, strict=True)] == [1, 1], (name, a, b)
            if sum(holed):
                broken.append((a, b))
        assert len(broken) == len(holes)
        for a, b in broken:
            # the hole on a bond between two silicon atoms: neither end the centre atom, whose
            # own bonds stay whole (an acceptor that took the electron is a negative ion)
            assert tuple(a) != centre and tuple(b) != centre, (name, a, b)
            if spec["centre"] == "acceptor":
                mid = (np.asarray(a, float) + np.asarray(b, float)) / 2
                assert np.hypot(*(mid - centre)) < 1.5, (name, a, b)  # nearby
        # the free electron in a gap of the grid: off every atom and every bond line, and
        # beside the broken bond or near the donor
        r = figures.STYLE["atom_radius"]
        for ln in frees:
            x, y = ln.get_xdata()[0], ln.get_ydata()[0]
            for i in range(n):
                for j in range(n):
                    assert np.hypot(x - i, y - j) >= 1.5 * r, (name, x, y)
            for a, b in figures.lattice_bonds(n):
                d = np.asarray(b, float) - np.asarray(a, float)
                t = np.clip(np.dot([x - a[0], y - a[1]], d) / np.dot(d, d), 0, 1)
                assert np.hypot(*(np.array([x, y]) - (np.asarray(a, float) + t * d))) > gap
            near = hole_at[0] if hole_at else centre
            assert np.hypot(x - near[0], y - near[1]) < 1, (name, x, y, near)
    # the legend: each key drawn like the dots its words name
    (legend,) = fig.legends
    keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
    assert [t.get_text() for t, _h in keys] == ["electron in a bond", "free electron", "hole"]
    (_t, bond), (_t2, free), (_t3, hole) = keys
    assert hexed(bond.get_markerfacecolor()) == hexed(pal["text"])
    assert hexed(free.get_markerfacecolor()) == hexed(pal["electron"])
    assert hexed(free.get_markeredgecolor()) == hexed(pal["text"])
    assert free.get_markersize() > bond.get_markersize()
    assert hole.get_markerfacecolor() == "none"
    assert hexed(hole.get_markeredgecolor()) == hexed(pal["hole"])


@pytest.mark.parametrize(("name", "panels"), [("silicon-bonds", ("perfect crystal", "one broken bond")),
                                              ("silicon-dopants", ("donor", "acceptor"))])  # fmt: skip
def test_lattice_figures_put_the_panels_in_the_alt_texts_order(name, panels, monkeypatch):
    """The published figures draw their panels as the alt texts place them: the perfect crystal
    left of the broken bond, the donor (plus) left of the acceptor (minus)."""
    from gf180tcad.explain import figures

    asked = []
    real = figures.lattice_figure
    monkeypatch.setattr(figures, "lattice_figure", lambda p, pal: asked.append(p) or real(p, pal))
    figures.FIGURES[name]("light")
    assert asked == [panels]


def test_lattice_figures_are_registered():
    from gf180tcad.explain import figures

    for name in ("silicon-bonds", "silicon-dopants"):
        light = figures.FIGURES[name]("light")
        assert light.startswith(b"<?xml") and light != figures.FIGURES[name]("dark"), name
        assert light == figures.FIGURES[name]("light"), name  # byte-deterministic
        assert f"x_fig_{name.replace('-', '_')}_scale" not in figures.substitutions()
    text = (EXPLAINED / "silicon-and-carriers.md").read_text(encoding="utf-8")
    for name in ("silicon-bonds", "silicon-dopants"):
        assert f"/_generated/explained/{name}-light.svg" in text, name


def test_sd_straggle_is_the_simulated_cells():
    """The explainer's source/drain Gaussian is the one the 2D cell is built with: the same
    straggle as gf180tcad.tcad.stack.sd_straggle_um for the cell's peak, body doping and junction
    depth, the peak at the surface and the body doping at the junction depth.

    Hand value: peak 1e20, body 8.813323e16 and XJ 0.15 µm give
    s = 0.15 / √(2 · ln(1e20 / 8.813323e16)) = 0.15 / √(2 · 7.03409) = 0.0399922 µm."""
    from gf180tcad.explain import figures, model
    from gf180tcad.tcad import stack

    c = model.cell(
        "nfet_05v0", "calibrated", "w10p0_l0p70",
        scales=figures.STYLE["scales"],
    )  # fmt: skip

    meta = json.loads((ROOT / _CELL).read_text("utf-8"))
    assert c.n_sd_cm3 == meta["sd_peak_cm3"]
    assert c.n_body_cm3 == meta["tunables"]["n_ch_cm3"]["value"]
    proc = tomllib.loads((ROOT / "data/process/nfet_05v0.toml").read_text("utf-8"))
    assert c.xj_um == proc["param"]["xj_um"]["value"]

    class _Proc:
        def values(self):
            return {"xj_um": c.xj_um, "n_ch_cm3": c.n_body_cm3}

    assert c.sd_straggle_um == pytest.approx(stack.sd_straggle_um(_Proc(), c.n_sd_cm3), rel=1e-12)
    assert c.sd_straggle_um == pytest.approx(0.0399922, rel=1e-5)
    assert c.sd_doping(0.0) == pytest.approx(c.n_sd_cm3)
    assert c.sd_doping(c.xj_um) == pytest.approx(c.n_body_cm3, rel=1e-12)


def test_lateral_spread_is_the_simulated_cells(tmp_path):
    """Across the gate edge the explainer's source doping is gplugins' mask-edge factor
    ½·erfc(x/(√2·s_lat)) with the cell's lateral straggle: half the peak at the edge, the peak far
    into the source and nothing far under the gate; the ratio is the stack's own (read from its
    source, tested equal to the import), and a source without it is an error.

    Hand value: one lateral straggle under the gate, ½·erfc(1/√2) = 0.158655."""
    from gf180tcad.explain import figures, model
    from gf180tcad.tcad import stack

    assert model.lateral_straggle_ratio() == stack.LATERAL_STRAGGLE_RATIO
    c = model.cell(
        "nfet_05v0", "calibrated", "w10p0_l0p70",
        scales=figures.STYLE["scales"],
    )  # fmt: skip
    s_lat = c.sd_straggle_um * stack.LATERAL_STRAGGLE_RATIO
    peak = c.n_sd_cm3
    assert c.sd_doping(0.0, 0.0) == pytest.approx(peak / 2)
    assert c.sd_doping(0.0, s_lat) == pytest.approx(0.158655 * peak, rel=1e-5)
    assert c.sd_doping(0.0, -10 * s_lat) == pytest.approx(peak)
    assert c.sd_doping(0.0, 10 * s_lat) < 1e-20 * peak
    src = tmp_path / model.STACK_SOURCE
    src.parent.mkdir(parents=True)
    src.write_text("OTHER = 2.0\n", encoding="utf-8")
    with pytest.raises(LookupError):
        model.lateral_straggle_ratio(tmp_path)
    src.write_text("LATERAL_STRAGGLE_RATIO = 0.7\n", encoding="utf-8")
    assert model.lateral_straggle_ratio(tmp_path) == 0.7


def test_junction_profile_draws_the_cell():
    """The profile plot's lines are the cell's Gaussian, the abrupt step at the junction depth
    and the uniform body, and the figure is registered with no exaggeration statement."""
    from gf180tcad.explain import figures, model

    c = model.cell(
        "nfet_05v0", "calibrated", "w10p0_l0p70",
        scales=figures.STYLE["scales"],
    )  # fmt: skip
    fig = figures.junction_profile_figure("light")
    ax, ax_lat = fig.axes
    (lateral,) = [ln for ln in ax_lat.lines if ln.get_gid() == "lateral"]
    x = lateral.get_xdata()
    assert list(lateral.get_ydata()) == pytest.approx(list(c.sd_doping(0.0, x)))
    assert x[0] < 0 < x[-1]
    # The labels either side of the gate edge stand apart (PR #153 review should-fix 3).
    fig.canvas.draw()
    r = fig.canvas.get_renderer()
    (src,) = [t for t in ax_lat.texts if t.get_gid() == "label-source"]
    (gate,) = [t for t in ax_lat.texts if t.get_gid() == "label-gate"]
    edge = ax_lat.transData.transform((0.0, 1.0))[0]
    assert src.get_window_extent(r).x1 < edge < gate.get_window_extent(r).x0
    lines = {ln.get_label(): ln for ln in ax.lines}
    g = lines[figures.PROFILE_LINES["gaussian"]]
    assert list(g.get_ydata()) == pytest.approx(list(c.sd_doping(g.get_xdata())))
    step = lines[figures.PROFILE_LINES["step"]]
    assert list(step.get_xdata())[1:] == pytest.approx([c.xj_um, c.xj_um])
    assert step.get_ydata()[0] == pytest.approx(c.n_sd_cm3)
    assert set(lines[figures.PROFILE_LINES["body"]].get_ydata()) == {c.n_body_cm3}
    assert "x_fig_junction_profile_scale" not in figures.substitutions()
    light = figures.FIGURES["junction-profile"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["junction-profile"]("dark")


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_junction_profile_draws_what_the_alt_text_says(palette):
    """The alt text: two log-scale panels of dopant density; top, against depth, a donor curve
    falling from a high value at the surface through a flat acceptor line at the junction depth,
    and a dashed donor step that drops at the same depth; bottom, along the surface, the donor
    curve halves at the gate edge and falls through the acceptor line under the gate. The
    shapes are checked on the cell model, the looks on the figure."""
    import figure_looks as fl
    import matplotlib.colors
    import numpy as np

    from gf180tcad.explain import figures, model

    pal = figures.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    c = model.cell("nfet_05v0", "calibrated", "w10p0_l0p70", scales=figures.STYLE["scales"])
    fig = figures.junction_profile_figure(palette)
    fig.canvas.draw()
    ax, ax_lat = fig.axes
    assert ax.get_window_extent().y0 > ax_lat.get_window_extent().y1  # depth on top
    assert ax.get_title() == "down from the surface, away from the gate"
    assert ax_lat.get_title() == "along the surface, across the gate edge"
    for a in (ax, ax_lat):
        assert a.get_yscale() == "log" and a.get_ylabel() == "dopant density (cm⁻³)"
    assert ax.get_xlabel() == "depth below the silicon surface (µm)"
    assert ax_lat.get_xlabel() == "distance from the gate edge (µm)"
    # top: the donor curve solid, the abrupt step dashed, both electron; the body hole, solid
    assert figures.PROFILE_LINES == {"gaussian": "donors, simulated cell",
                                     "step": "donors, abrupt step", "body": "acceptors, body"}  # fmt: skip
    looks = {"gaussian": ("electron", "-"), "step": ("electron", "--"), "body": ("hole", "-")}
    lines = {ln.get_label(): ln for ln in ax.lines}
    for key, (colour, ls) in looks.items():
        label = figures.PROFILE_LINES[key]
        fl.look(lines[label], key, label=label, color=pal[colour], ls=ls)
    (junction,) = [ln for ln in ax.lines if ln.get_label().startswith("_")]
    assert list(junction.get_xdata()) == pytest.approx([c.xj_um, c.xj_um])
    assert hexed(junction.get_color()) == hexed(pal["text"])
    (word,) = ax.texts
    assert word.get_text() == " junction" and word.get_position()[0] == pytest.approx(c.xj_um)
    # the donor curve, as drawn, falls from a high value at the surface through the flat
    # acceptor line, which spans the panel, at the junction depth
    donor = lines[figures.PROFILE_LINES["gaussian"]]
    y, n = donor.get_xdata(), np.asarray(donor.get_ydata())
    assert list(n) == pytest.approx(list(c.sd_doping(y)))
    assert y[0] == 0 and n[0] == pytest.approx(c.n_sd_cm3) and np.all(np.diff(n) <= 0)
    flat = lines[figures.PROFILE_LINES["body"]]
    assert list(flat.get_xdata()) == [y[0], y[-1]] and set(flat.get_ydata()) == {c.n_body_cm3}
    cross = np.interp(c.n_body_cm3, n[::-1], y[::-1])  # where the drawn curve meets the line
    assert cross == pytest.approx(c.xj_um, rel=1e-3)
    # the dashed step: flat at the peak to the junction depth, then dropping below the body
    step = lines[figures.PROFILE_LINES["step"]]
    assert list(step.get_xdata()) == pytest.approx([0.0, c.xj_um, c.xj_um])
    sy = step.get_ydata()
    assert sy[0] == sy[1] == pytest.approx(c.n_sd_cm3) and sy[2] < c.n_body_cm3
    # bottom: the donor curve electron, the body hole, the gate edge in the text colour
    (lateral,) = [ln for ln in ax_lat.lines if ln.get_gid() == "lateral"]
    fl.look(lateral, "lateral", color=pal["electron"], ls="-")
    others = [ln for ln in ax_lat.lines if ln is not lateral]
    (body,) = [ln for ln in others if len(set(ln.get_xdata())) == 2]
    (edge,) = [ln for ln in others if ln is not body]
    fl.look(body, "lateral body", color=pal["hole"], ls="-")
    assert set(body.get_ydata()) == {c.n_body_cm3}
    assert list(edge.get_xdata()) == [0.0, 0.0]
    assert hexed(edge.get_color()) == hexed(pal["text"])
    # the donor curve, as drawn, halves at the gate edge and falls through the acceptor line
    # under the gate, inside the panel
    x, side = lateral.get_xdata(), np.asarray(lateral.get_ydata())
    assert list(side) == pytest.approx(list(c.sd_doping(0.0, x)))
    at_edge = np.interp(0.0, x, side)
    assert at_edge == pytest.approx(side[0] / 2, rel=1e-3)
    under = side[x > 0]
    assert under[0] > c.n_body_cm3 > under[-1]
    lo_x, hi_x = ax_lat.get_xlim()
    crossing = x[x > 0][np.argmax(under < c.n_body_cm3)]
    assert lo_x <= x[0] < 0 < crossing <= x[-1] <= hi_x
    # the words either side of the gate edge: the source on its left, "under the gate" right
    words = {t.get_gid(): t for t in ax_lat.texts}
    assert words["label-source"].get_text() == "source"
    assert words["label-gate"].get_text() == "under the gate"
    assert words["label-source"].get_position()[0] < 0 < words["label-gate"].get_position()[0]
    # the legend: each key drawn like its line
    (legend,) = fig.legends
    keys = list(zip(legend.get_texts(), legend.legend_handles, strict=True))
    assert [t.get_text() for t, _h in keys] == list(figures.PROFILE_LINES.values())
    for (text, handle), (colour, ls) in zip(keys, looks.values(), strict=True):
        fl.look(handle, text.get_text(), label=text.get_text(), color=pal[colour], ls=ls)


def test_ldd_structure_is_the_textbook_one():
    """The drawn structure is Taur and Ning's (PR #153 review should-fix 4): a spacer against
    each side of the gate and its oxide; the heavily doped source and drain start at the spacers'
    outer edges; the lightly doped drain runs from there under the spacer to a little under the
    gate, from the surface to less than the junction depth. Its drawn sizes are named in the
    statement, and the SVG carries the spacers and the LDD."""
    from gf180tcad.explain import figures, model

    drawn = figures.STYLE["ldd_drawn_um"]
    c = model.cell(
        "nfet_05v0", "calibrated", "w10p0_l0p70", scales=figures.STYLE["scales"], drawn=drawn
    )
    ext = figures.cell_extents(c)
    gate = ext["gate"]
    parts = figures.ldd_parts(c)
    w, reach = drawn["spacer width"], drawn["LDD overlap"]
    for side, sign, edge in (("source", -1, gate.x0), ("drain", 1, gate.x1)):
        sp, ldd, sd = parts[f"spacer-{side}"], parts[f"ldd-{side}"], parts[side]
        outer = edge + sign * w
        assert (sp.y0, sp.y1) == (gate.y0, 0.0), side  # from the gate's top to the surface
        assert sorted((sp.x0, sp.x1)) == pytest.approx(sorted((edge, outer))), side
        near = sd.x1 if side == "source" else sd.x0
        assert near == pytest.approx(outer), side  # n+ starts at the spacer's outer edge
        assert sd.y1 == pytest.approx(c.xj_um), side
        assert sorted((ldd.x0, ldd.x1)) == pytest.approx(sorted((outer, edge - sign * reach))), side
        assert ldd.y0 == 0 and 0 < ldd.y1 < c.xj_um, side
    statement = figures.substitutions()["x_fig_ldd_cell_scale"]
    assert statement == model.exaggeration(c.scales, drawn)
    for name in figures.STYLE["ldd_drawn_um"]:
        assert f"{name[0].upper()}{name[1:]} chosen for the drawing" in statement, name
    light = figures.FIGURES["ldd-cell"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["ldd-cell"]("dark")
    for gid in ("spacer-source", "spacer-drain", "ldd-source", "ldd-drain"):
        assert f'id="{gid}'.encode() in light, gid


def _drawn_figures(monkeypatch) -> dict[str, object]:
    """Every figure of FIGURES in the light palette as its matplotlib figure, caught as it is
    saved."""
    from gf180tcad.explain import figures

    caught = {}
    for name, draw in figures.FIGURES.items():
        monkeypatch.setattr(
            figures, "svg_bytes", lambda fig, name=name: caught.setdefault(name, fig) and b""
        )
        draw("light")
    return caught


def text_outside(fig) -> list[str]:
    """What of ``fig`` is drawn outside the figure: its tight bounding box (every drawn artist,
    tick labels and texts included) against the figure's own, and each title, text and legend
    entry that leaves it, as 'text: extent'. Half a pixel of rounding is allowed."""
    fig.canvas.draw()
    renderer = fig.canvas.get_renderer()
    w, h = fig.bbox.width, fig.bbox.height

    def outside(bb) -> bool:
        return bb.x0 < -0.5 or bb.y0 < -0.5 or bb.x1 > w + 0.5 or bb.y1 > h + 0.5

    out = []
    texts = [*fig.texts, *(t for lg in fig.legends for t in lg.get_texts())]
    for ax in fig.axes:
        texts += [ax.title, ax._left_title, ax._right_title, *ax.texts]
        if ax.get_legend():
            texts += ax.get_legend().get_texts()
    for t in texts:
        if t.get_visible() and t.get_text().strip() and outside(t.get_window_extent(renderer)):
            out.append(f"{t.get_text()!r}: {t.get_window_extent(renderer).bounds}")
    tight = fig.get_tightbbox(renderer).transformed(fig.dpi_scale_trans)
    if not out and outside(tight):
        out.append(f"drawn extent {tight.bounds} beyond the figure {(0, 0, w, h)}")
    return out


def test_every_figure_keeps_its_text_inside(monkeypatch):
    """No title, label or legend entry of any explainer figure is cut off at the figure's edge
    (PR #153 review: the LDD cell's statement lost its first letter and its period)."""
    found = {n: bad for n, fig in _drawn_figures(monkeypatch).items() if (bad := text_outside(fig))}
    assert not found, found


def test_positive_control_text_outside():
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    fig = Figure(figsize=(2, 2), layout="constrained")
    FigureCanvasAgg(fig)
    fig.subplots().set_title("a title much too long for a figure two inches wide, cut at both ends")
    assert text_outside(fig)
    fig = Figure(figsize=(2, 2), layout="constrained")
    FigureCanvasAgg(fig)
    fig.subplots().set_title("short")
    assert not text_outside(fig)


def test_conduction_formulas_against_hand_values():
    """The atoms per dopant, the doping-dependent mobility and the resistivities (issue #99).

    - atoms_per_dopant: 5e22 / 1e17 = 5e5.
    - doping_mobility, the electron fit at N = 1e20 cm⁻³: (1e20 / 8.5e16)^0.72 =
      exp(0.72 × ln 1176.471) = exp(0.72 × 7.070274) = exp(5.090597) = 162.4878, so
      μ = 65 + 1265 / 163.4878 = 65 + 7.737573 = 72.73757 cm²/(V·s).
    - resistivity: q = 1.6e-19 C, N = 1e20 cm⁻³, μ = 100 cm²/(V·s) give
      ρ = 1 / (1.6e-19 × 1e20 × 100) = 1 / 1600 = 6.25e-4 Ω·cm.
    - intrinsic_resistivity: q = 1.6e-19 C, n_i = 1e10 cm⁻³, μ_n + μ_p = 1400 + 450 = 1850
      give ρ_i = 1 / (1.6e-19 × 1e10 × 1850) = 1 / 2.96e-6 = 3.378378e5 Ω·cm.
    """
    from gf180tcad.explain import idealised

    assert idealised.atoms_per_dopant(5e22, 1e17) == pytest.approx(5e5, rel=1e-12)
    mu = idealised.doping_mobility(65.0, 1265.0, 8.5e16, 0.72, 1e20)
    assert mu == pytest.approx(72.73757, rel=1e-6)
    assert idealised.resistivity(1.6e-19, 1e20, 100.0) == pytest.approx(6.25e-4, rel=1e-12)
    assert idealised.intrinsic_resistivity(1.6e-19, 1e10, 1400.0, 450.0) == pytest.approx(
        3.378378e5, rel=1e-6
    )


def test_silicon_resistivity_figure_draws_the_numbers():
    """The resistivity figure: on top the fit's resistivity over its stated range up to the
    nfet's source and drain peak, and the dot of the page's rho_sd_nfet there; below, markers
    at rho_sd_nfet and at pure silicon's rho_intrinsic_tcad, labelled with the simulations'
    temperature; all from the registry."""
    from gf180tcad.explain import figures, idealised

    numbers = _numbers()
    v = numbers.value
    fig = figures.silicon_resistivity_figure("light")
    top, bottom = fig.axes
    lines = {ln.get_gid(): ln for ln in top.get_lines()}
    assert set(lines) == {"doped", "sd-peak"}
    n = lines["doped"].get_xdata()
    assert n[0] == pytest.approx(v("n_min_fit")) and n[-1] == pytest.approx(v("sd_peak_nfet"))
    mu = idealised.doping_mobility(
        v("mu0_n_fit"), v("mu1_n_fit"), v("nref_n_fit"), v("alpha_n_fit"), n
    )
    assert lines["doped"].get_ydata() == pytest.approx(1 / (v("q_tcad") * n * mu), rel=1e-12)
    assert list(lines["sd-peak"].get_xdata()) == [pytest.approx(v("sd_peak_nfet"))]
    assert list(lines["sd-peak"].get_ydata()) == [pytest.approx(v("rho_sd_nfet"))]
    assert lines["doped"].get_ydata()[-1] == pytest.approx(v("rho_sd_nfet"), rel=1e-12)
    points = {ln.get_gid(): ln for ln in bottom.get_lines()}
    assert set(points) == {"point-sd-peak", "point-intrinsic"}
    assert list(points["point-sd-peak"].get_xdata()) == [pytest.approx(v("rho_sd_nfet"))]
    assert list(points["point-intrinsic"].get_xdata()) == [pytest.approx(v("rho_intrinsic_tcad"))]
    assert [list(points[g].get_ydata()) for g in ("point-sd-peak", "point-intrinsic")] == [[0], [1]]
    assert not bottom.patches  # markers, not bars: a log axis gives a bar no meaningful length
    assert bottom.get_axisbelow() is True  # the grid stays under the markers
    labels = [t.get_text() for t in bottom.get_yticklabels()]
    assert f"{v('t_tcad'):g} K" in labels[1]
    assert "x_fig_silicon_resistivity_scale" not in figures.substitutions()
    light = figures.FIGURES["silicon-resistivity"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["silicon-resistivity"]("dark")


def test_pure_silicon_uses_the_simulation_constants():
    """Pure silicon's resistivity on the page uses the committed n_i and constant mobilities
    of the simulation (review of #228), not textbook mobilities at another temperature."""
    numbers = _numbers()
    assert numbers.REGISTRY["rho_intrinsic_tcad"].inputs == (
        "q_tcad", "n_i_tcad", "mu_n_tcad", "mu_p_tcad")  # fmt: skip
    meta = json.loads((ROOT / numbers.REGISTRY["mu_n_tcad"].source).read_text("utf-8"))
    c = meta["constants"]
    want = 1 / (c["q_c"] * c["n_i_cm3"] * (c["mu_n_cm2_per_vs"] + c["mu_p_cm2_per_vs"]))
    assert numbers.value("rho_intrinsic_tcad") == pytest.approx(want, rel=1e-12)


def test_textbook_toml_values_are_the_fetched_ones():
    """data/explain/textbook.toml holds the values of the fetched sources (issue #99): the Ioffe
    archive's atom density, and Wikipedia's electron mobility fit."""
    data = tomllib.loads(TEXTBOOK.read_text(encoding="utf-8"))
    assert data["silicon"]["atom_density_cm3"] == 5e22
    fit = data["mobility_fit"]
    assert (fit["electron_mu0_cm2_per_vs"], fit["electron_mu1_cm2_per_vs"],
            fit["electron_nref_cm3"], fit["electron_alpha"], fit["n_min_cm3"]) == (
        65.0, 1265.0, 8.5e16, 0.72, 1e18)  # fmt: skip
    for table in ("silicon", "mobility_fit"):
        values = {k for k in data[table] if k not in ("units", "sources")}
        assert values == set(data[table]["units"]) == set(data[table]["sources"]), table


def test_parts_mesh_is_the_parts_cell_s_mesh():
    """The parts page's mesh figure draws the artefact cut from the mesh of the cell whose
    cv.meta.json the page cites: a recut of that cell without a new artefact is caught here."""
    from gf180tcad.explain import figures, numbers

    meta = json.loads((figures._PARTS_MESH / "mesh-window.meta.json").read_bytes())
    cv_meta = json.loads((ROOT / numbers._CELL).read_bytes())
    assert meta["full_mesh_sha256"] == cv_meta["mesh_sha256"]
    assert meta["full_mesh_node_count"] == cv_meta["node_count"]
    assert Path(numbers._CELL).parent.parts[-3:] == figures._PARTS_MESH.parts[-3:]


def test_dos_at_temperature_hand_value():
    """#98: N_c scales as T^(3/2). By hand: (298.15 / 300)^1.5 = 0.990763, so 2.86e19 cm⁻³ at
    300 K is 2.83358e19 cm⁻³ at 298.15 K; at 300 K it is unchanged."""
    from gf180tcad import display_sources
    from gf180tcad.explain import idealised

    assert idealised.dos_at_temperature(2.86e19, 298.15) == pytest.approx(2.83358e19, rel=1e-5)
    assert idealised.dos_at_temperature(2.86e19, 300.0) == 2.86e19
    # The same ratio as the density-of-states formula at the two temperatures, for one mass.
    ratio = display_sources.density_of_states_cm3(
        1.09, 298.15
    ) / display_sources.density_of_states_cm3(1.09, 300.0)
    assert idealised.dos_at_temperature(1.0, 298.15) == pytest.approx(ratio, rel=1e-12)


def test_degenerate_gate_uses_n_c_at_the_simulation_temperature():
    """#98: the page's offset takes N_c at the committed temperature, not the 300 K value."""
    from gf180tcad.explain import idealised

    numbers = _numbers()
    v = numbers.value
    nc = idealised.dos_at_temperature(v("nc_si300"), v("t_tcad"))
    assert v("nc_si_tcad") == pytest.approx(nc, rel=1e-12)
    want = idealised.degenerate_offset(v("ngate_nfet"), nc, v("vt_tcad"))
    assert v("degenerate_gate_nfet") == pytest.approx(want, rel=1e-12)
    # By hand, the Joyce–Dixon series: N_c = 2.86e19 × 0.990764 = 2.83358e19, r = 1e20/N_c =
    # 3.52912, ln r = 1.26104, η = ln r + r/√8 + (3/16 − √3/9)·r² = 1.26104 + 1.24774 − 0.06165
    # = 2.44713, V_t = 0.0256926 V: ΔE_F = V_t·(η − ln r) = 30.47 mV. The series' next terms
    # move η by about 0.006 (0.15 mV) at this r, so the exact inverse sits within 0.3 mV.
    assert v("degenerate_gate_nfet") == pytest.approx(30.47e-3, abs=0.3e-3)
    assert numbers.REGISTRY["degenerate_gate_nfet"].factor == 1e3


@pytest.mark.parametrize("palette", ["light", "dark"])
def test_silicon_figures_draw_what_the_alt_texts_say(palette):
    """The alt texts. Resistivity: two panels; on top a log-log line of resistivity falling with
    donor density, with a dot at its high end; below, two markers on a log resistivity axis, one
    row each, the source and drain peak near the left and pure silicon near the right.
    Degenerate gate: a line on a log density axis that stays near zero at low density and rises
    steeply past a vertical line, with a dot on it at the gate doping."""
    import figure_looks as fl
    import matplotlib.colors
    import numpy as np

    from gf180tcad.explain import figures

    pal = figures.PALETTES[palette]
    hexed = matplotlib.colors.to_hex
    fig = figures.silicon_resistivity_figure(palette)
    fig.canvas.draw()
    top, bottom = fig.axes
    assert top.get_window_extent().y0 > bottom.get_window_extent().y1
    assert (top.get_xscale(), top.get_yscale(), bottom.get_xscale()) == ("log", "log", "log")
    assert (top.get_xlabel(), top.get_ylabel()) == ("donor density (cm⁻³)", "resistivity (Ω·cm)")
    assert bottom.get_xlabel() == "resistivity (Ω·cm)"
    lines = {ln.get_gid(): ln for ln in top.get_lines()}
    doped, dot = lines["doped"], lines["sd-peak"]
    fl.look(doped, "doped", label="n-type silicon, from the mobility fit", color=pal["electron"],
            ls="-")  # fmt: skip
    fl.look(dot, "sd-peak", label="nfet source and drain peak", color=pal["electron"],
            marker="o", ls="None")  # fmt: skip
    rho = doped.get_ydata()
    assert np.all(np.diff(rho) < 0)  # falling with donor density
    assert dot.get_xdata()[0] == doped.get_xdata()[-1]  # the dot at the line's high end
    legend = top.get_legend()
    assert [t.get_text() for t in legend.get_texts()] == [doped.get_label(), dot.get_label()]
    rows = {ln.get_gid(): ln for ln in bottom.get_lines()}
    peak, pure = rows["point-sd-peak"], rows["point-intrinsic"]
    fl.look(peak, "point-sd-peak", color=pal["electron"], marker="o", ls="None")
    fl.look(pure, "point-intrinsic", color=pal["intrinsic"], marker="o", ls="None")
    # one row each, the peak's row first (on top: the rows run downwards)
    assert list(peak.get_ydata()) == [0] and list(pure.get_ydata()) == [1]
    assert bottom.get_ylim()[0] > bottom.get_ylim()[1]
    # the peak near the left and pure silicon near the right: on this axis, autoscaled to the
    # two points, that is their order; the page's "conduct far better" is the gap, at least
    # six decades (today about 8.6)
    rho_peak, rho_pure = peak.get_xdata()[0], pure.get_xdata()[0]
    assert np.log10(rho_pure) - np.log10(rho_peak) >= 6, (rho_peak, rho_pure)
    t_k = _numbers().value("t_tcad")  # the simulations' temperature, from the registry
    ticks = [t.get_text() for t in bottom.get_yticklabels()]
    assert ticks == ["nfet source and drain peak", f"pure silicon, $n_i$ at {t_k:g} K"]

    fig = figures.silicon_degenerate_figure(palette)
    (ax,) = fig.axes
    assert ax.get_xscale() == "log"
    assert (ax.get_xlabel(), ax.get_ylabel()) == (
        "electron density (cm⁻³)",
        "Fermi-level offset (mV)",
    )
    lines = {ln.get_gid(): ln for ln in ax.get_lines()}
    offset, gate, nc = lines["offset"], lines["gate"], lines["nc"]
    fl.look(offset, "offset", label="Fermi–Dirac minus Boltzmann Fermi level", color=pal["electron"],
            ls="-")  # fmt: skip
    fl.look(gate, "gate", label="nfet gate doping", color=pal["electron"], marker="o", ls="None")
    assert hexed(nc.get_color()) == hexed(pal["muted"])
    assert nc.get_label() == f"$N_c$ at {t_k:g} K"
    x, y = offset.get_xdata(), offset.get_ydata()
    n_c = nc.get_xdata()[0]
    # near zero at low density, rising steeply past N_c
    assert abs(y[0]) < 0.01 * y[-1] and np.all(np.diff(y) >= 0)
    # "rises steeply past a vertical line": at least four fifths of the rise lies past N_c
    # (today 89 %); an even rise per decade over this axis would give a third
    at_nc = np.interp(np.log(n_c), np.log(x), y)
    assert (y[-1] - at_nc) >= 0.8 * (y[-1] - y[0]), (at_nc, y[0], y[-1])
    # the dot on the line, at the gate doping, past N_c
    gx, gy = gate.get_xdata()[0], gate.get_ydata()[0]
    assert gx > n_c and gy == pytest.approx(np.interp(np.log(gx), np.log(x), y), rel=1e-3)
    assert [t.get_text() for t in ax.get_legend().get_texts()] == [
        offset.get_label(), gate.get_label(), nc.get_label()]  # fmt: skip


def test_silicon_degenerate_figure_draws_the_numbers():
    """The degenerate-gate figure: the offset curve from the registry's N_c and V_t, the dot of
    the page's degenerate_gate_nfet at the gate doping, and N_c as a vertical line."""
    from gf180tcad.explain import figures, idealised

    numbers = _numbers()
    v = numbers.value
    fig = figures.silicon_degenerate_figure("light")
    (ax,) = fig.axes
    lines = {ln.get_gid(): ln for ln in ax.get_lines()}
    assert set(lines) == {"offset", "gate", "nc"}
    n = lines["offset"].get_xdata()
    want = [1e3 * idealised.degenerate_offset(x, v("nc_si_tcad"), v("vt_tcad")) for x in n]
    assert lines["offset"].get_ydata() == pytest.approx(want, rel=1e-12)
    assert n[0] < v("nc_si_tcad") < v("ngate_nfet") < n[-1]
    assert list(lines["gate"].get_xdata()) == [pytest.approx(v("ngate_nfet"))]
    assert list(lines["gate"].get_ydata()) == [pytest.approx(1e3 * v("degenerate_gate_nfet"))]
    assert list(lines["nc"].get_xdata()) == [pytest.approx(v("nc_si_tcad"))] * 2
    light = figures.FIGURES["silicon-degenerate"]("light")
    assert light.startswith(b"<?xml") and light != figures.FIGURES["silicon-degenerate"]("dark")
