# SPDX-License-Identifier: Apache-2.0
"""The three house rules that ``tools/docs_lint.py --rules`` checks (spec §10.3, owner
2026-11-03 02:00): FIGURE (a described situation has a figure), EQUATION (every equation is a
labelled display block with a "where" list defining each symbol and its unit) and FILELINK
(every file or path mentioned is a link). Each check has a positive control (it fires) and a
negative control (the house form passes)."""

from __future__ import annotations

import ast
import importlib.util
import re
import subprocess
import sys
import textwrap
from functools import cache
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
LINT = ROOT / "tools" / "docs_lint.py"


@cache
def lint():
    spec = importlib.util.spec_from_file_location("docs_lint", LINT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def found(text: str, check: str) -> list[tuple[int, str]]:
    text = textwrap.dedent(text).lstrip("\n")
    return [(line, msg) for line, c, msg in lint().rule_findings(text) if c == check]


# --- FIGURE -------------------------------------------------------------------------------


def test_figure_fires_on_described_situation_without_figure():
    page = """
        # Title

        ## The mesh

        The mesh has finer cells near the oxide than in the body.
        """
    hits = found(page, "FIGURE")
    assert [line for line, _ in hits] == [5]
    assert "mesh" in hits[0][1]


@pytest.mark.parametrize(
    "noun", ["curve", "meshes", "stack", "profile", "cross-section", "regions", "sweep",
             "layout", "die", "junctions"],
)  # fmt: skip
def test_figure_word_list(noun):
    assert found(f"# T\n\nThe {noun} is shown here in words only.\n", "FIGURE")


def test_figure_section_with_named_figure_passes():
    page = """
        # Title

        ## The mesh

        The mesh has finer cells near the oxide, see {numref}`fig-mesh`.

        ```{figure} /_generated/mesh.svg
        :name: fig-mesh
        :alt: A mesh.

        The mesh of the 1D cell.
        ```
        """
    assert found(page, "FIGURE") == []


def test_figure_numref_to_another_section_passes():
    page = """
        # Title

        ## The curve again

        The curve of {numref}`fig-cv` falls at the threshold.
        """
    assert found(page, "FIGURE") == []


@pytest.mark.parametrize(
    "page",
    [
        "# T\n\n## Verdicts\n\n| Device | Curve |\n|---|---|\n| nfet | agree |\n",
        "# T\n\n## Mesh profile\n\nThe run takes ten minutes on one core.\n",
        "# T\n\n## Files\n\nThe function `mesh_profile` writes the output.\n",
        "# T\n\n## Build\n\n```text\nmake curve mesh stack\n```\n",
        "# T\n\n```{glossary}\nmesh\n  The cells the equations are solved on.\n```\n",
        "# T\n\n<!-- the mesh is described in a comment -->\n",
        "# T\n\nSee {doc}`the junction page </explained/pn-junction>`.\n",
    ],
    ids=["table", "heading-only", "code-span", "code-fence", "glossary", "comment", "role-target"],
)
def test_figure_is_quiet_on_non_descriptive_text(page):
    assert found(page, "FIGURE") == []


def test_figure_checks_each_section_on_its_own():
    page = """
        # Title

        ```{figure} a.svg
        :name: fig-a
        :alt: a

        The stack.
        ```

        ## Later

        The stack is thinner here.
        """
    assert [line for line, _ in found(page, "FIGURE")] == [12]


# --- EQUATION -----------------------------------------------------------------------------

GOOD_EQUATION = r"""
    # T

    The capacitance per area of the oxide is {math:numref}`eq-cox`.

    $$
    C_{ox} = \frac{\varepsilon_{ox} \, \varepsilon_0}{t_{ox}}
    $$ (eq-cox)

    where

    - $C_{ox}$ is the oxide capacitance per area, in F/m²;
    - $\varepsilon_{ox}$ is the relative permittivity of the oxide, dimensionless;
    - $\varepsilon_0$ is the permittivity of vacuum, in F/m;
    - $t_{ox}$ is the oxide thickness,
      in m.
    """


def test_equation_house_form_passes():
    assert found(GOOD_EQUATION, "EQUATION") == []


@pytest.mark.parametrize(
    ("latex", "symbols"),
    [
        (r"V_{bi} = V_t \, \ln \frac{N_A \, N_D}{n_i^2}", {"V_bi", "V_t", "N_A", "N_D", "n_i"}),
        (
            (r"W = \sqrt{\frac{2 \, \varepsilon_{si} \, V_{bi}}{q} \left( \frac{1}{N_A} + "
            r"\frac{1}{N_D} \right)}"),
            {"W", r"\varepsilon_si", "V_bi", "q", "N_A", "N_D"},
        ),
        (r"C_{ox} = \frac{\varepsilon_{ox} \, \varepsilon_0}{t_{ox}}",
         {"C_ox", r"\varepsilon_ox", r"\varepsilon_0", "t_ox"}),
        (r"V_{\mathrm{fb}} = \phi_m - \phi_s \quad \text{(volts)}", {"V_fb", r"\phi_m", r"\phi_s"}),
        (r"n = N_C \exp\left( -\frac{E_C - E_F}{k T} \right)",
         {"n", "N_C", "E_C", "E_F", "k", "T"}),
    ],
)  # fmt: skip
def test_equation_symbols_parsed_from_latex(latex, symbols):
    assert lint().latex_symbols(latex) == symbols


def test_equation_fires_without_where_list():
    page = """
        # T

        $$
        V_{bi} = V_t \\, \\ln \\frac{N_A \\, N_D}{n_i^2}
        $$ (eq-vbi)

        Here $N_A$ and $N_D$ are the densities.
        """
    hits = found(page, "EQUATION")
    assert [line for line, _ in hits] == [3]
    assert "where" in hits[0][1] and "V_bi" in hits[0][1]


def test_equation_fires_on_undefined_symbol():
    page = GOOD_EQUATION.replace(
        "    - $\\varepsilon_0$ is the permittivity of vacuum, in F/m;\n", ""
    )
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "\\varepsilon_0" in hits[0][1]


def test_equation_fires_on_item_without_unit():
    page = GOOD_EQUATION.replace("thickness,\n      in m.", "thickness.")
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "unit" in hits[0][1] and "t_{ox}" in hits[0][1]


def test_equation_fires_without_label():
    page = GOOD_EQUATION.replace("$$ (eq-cox)", "$$")
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "label" in hits[0][1]


def test_equation_fires_on_math_directive():
    page = """
        # T

        ```{math}
        :label: eq-w
        W = 1
        ```

        where

        - $W$ is the width, in m.
        """
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "$$" in hits[0][1]


def test_equation_one_line_block():
    page = "# T\n\n$$ W = 2 L $$ (eq-w)\n\nwhere\n\n- $W$ is the width, in m;\n- $L$ is the length, in m.\n"
    assert found(page, "EQUATION") == []


def test_inline_math_is_not_an_equation():
    assert found("# T\n\nThe width $W$ is shown.\n", "EQUATION") == []


# --- FILELINK -----------------------------------------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "See `results/tcad/calibration/nfet_05v0.result.json` for the fit.",
        "The card is `nfet_05v0.toml`.",
        "The mesh file `mesh.msh` is large.",
        "Run `tools/sandbox-run` first.",
        "The page `docs/explained/cv-curve.md` explains it.",
        "Data in `data/process/` and `sweep.csv`.",
        "| File |\n|---|\n| `tests/test_doc_style.py` |",
        "The test `tests/test_docgen.py::test_docs_build_offline` checks it.",
    ],
)
def test_filelink_fires_on_bare_path(line):
    assert found(f"# T\n\n{line}\n", "FILELINK")


def test_filelink_fires_in_a_figure_caption():
    page = "# T\n\n```{figure} a.svg\n:name: fig-a\n:alt: a\n\nDrawn from `results/a.json`.\n```\n"
    assert [line for line, _ in found(page, "FILELINK")] == [7]


@pytest.mark.parametrize(
    "line",
    [
        "See {repo}`results/tcad/calibration/nfet_05v0.result.json`.",
        "See {repo}`the result <results/tcad/calibration/nfet_05v0.result.json>`.",
        "See [`tools/sandbox-run`](https://github.com/mithro/gf180-tcad/blob/main/tools/sandbox-run).",
        "See {test}`tests/test_docgen.py::test_docs_build_offline`.",
        "The device `nfet_05v0` and the key `t_ox_eff_nm`.",
        "Run `uv run --locked pytest tests/test_doc_style.py` to check.",
        "See `https://example.org/a.json`.",
        "```text\ntools/sandbox-run results/a.json\n```",
        "$$ W = 1 $$ (eq-a)\n\nwhere\n\n- $W$ is a width, in m.",
    ],
)
def test_filelink_quiet_on_links_and_non_paths(line):
    assert found(f"# T\n\n{line}\n", "FILELINK") == []


# --- the command line ---------------------------------------------------------------------


def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run(
        [sys.executable, "-I", str(LINT), *args], capture_output=True, text=True, check=False
    )


def test_help_documents_the_three_checks():
    out = _run("--help").stdout
    for check in (
        "FIGURE",
        "FIGURE-FORM",
        "FIGURE-OK",
        "NUMBER-REF",
        "EQUATION",
        "FILELINK",
        "--rules",
    ):
        assert check in out


def test_rules_are_opt_in_and_print_file_and_line(tmp_path):
    page = tmp_path / "page.md"
    page.write_text("# T\n\nThe mesh is in `results/a.json`.\n", encoding="utf-8")
    plain = _run("--no-front-matter", str(page))
    assert plain.returncode == 0 and "FIGURE" not in plain.stdout
    ruled = _run("--no-front-matter", "--rules", "all", str(page))
    assert ruled.returncode == 1
    assert f"{page}:3: FAIL FIGURE" in ruled.stdout
    assert f"{page}:3: FAIL FILELINK" in ruled.stdout
    only = _run("--no-front-matter", "--rules", "filelink", str(page))
    assert "FILELINK" in only.stdout and "FIGURE" not in only.stdout


# --- FIGURE: opt-out, software senses, pages outside Sphinx --------------------------------


def test_figure_opt_out_with_a_reason():
    page = "# T\n\n## Files\n\n<!-- figure-ok: the mesh here is a file, not a shape -->\n\nThe mesh file is 9 MB.\n"
    assert found(page, "FIGURE") == []


def test_figure_opt_out_needs_a_reason():
    page = "# T\n\n## Files\n\n<!-- figure-ok: -->\n\nThe mesh file is 9 MB.\n"
    assert found(page, "FIGURE")


@pytest.mark.parametrize(
    "line", ["The TCAD stack is at its latest releases.", "It runs on the latest stack.",
             "The software stack of 2023 is pinned."],
)  # fmt: skip
def test_figure_ignores_a_software_stack(line):
    assert found(f"# T\n\n{line}\n", "FIGURE") == []


def test_figure_outside_sphinx_accepts_an_image():
    page = "# T\n\n![The 2D cell](docs/a.png)\n\nThe stack of the cell.\n"
    assert lint().rule_findings(page, sphinx=False) == []
    assert found(page, "FIGURE")  # in Sphinx an image is not a numbered figure


def test_figure_outside_sphinx_accepts_a_picture():
    """README.md's figures follow GitHub's theme: a <picture> whose <img> carries alt text."""
    page = (
        "# T\n\n<picture>\n"
        '<source media="(prefers-color-scheme: dark)" srcset="docs/a-dark.svg">\n'
        '<img alt="The 2D cell" src="docs/a-light.svg">\n</picture>\n\nThe stack of the cell.\n'
    )
    assert lint().rule_findings(page, sphinx=False) == []
    no_alt = page.replace('alt="The 2D cell" ', "")
    assert [f for f in lint().rule_findings(no_alt, sphinx=False) if f[1] == "FIGURE"]


# --- the house forms build in Sphinx with the docs' MyST settings ---------------------------


def _site_conf() -> dict:
    """The figure and MyST settings of docs/conf.py, read without running it (it runs docgen):
    its extension list, myst_enable_extensions, numfig and numfig_format."""
    tree = ast.parse((ROOT / "docs" / "conf.py").read_text(encoding="utf-8"))
    out = {}
    for node in tree.body:
        if isinstance(node, ast.Assign) and len(node.targets) == 1:
            name = getattr(node.targets[0], "id", None)
            if name in ("extensions", "myst_enable_extensions", "numfig", "numfig_format"):
                out[name] = ast.literal_eval(node.value)
    return out


def test_house_forms_build_and_number(tmp_path):
    """The figure and equation forms of spec §10.3 build under -W with docs/conf.py's own
    extensions (docs/_ext on the path), with numfig on; {numref} and {math:numref} resolve; and
    a light/dark twin pair (the light twin named, the dark twin not) is one figure, identified
    by its label (docs/_ext/stable_ids.py)."""
    pytest.importorskip("sphinx")
    pytest.importorskip("myst_parser")
    site = _site_conf()
    src = tmp_path / "src"
    src.mkdir()
    (src / "conf.py").write_text(
        "import sys\n"
        f"sys.path.insert(0, {str(ROOT / 'docs' / '_ext')!r})\n"
        f"extensions = {site['extensions']!r}\n"
        f"myst_enable_extensions = {site['myst_enable_extensions']!r}\n"
        "numfig = True\n"
        f"numfig_format = {site.get('numfig_format', {'figure': 'Fig. %s'})!r}\n",
        encoding="utf-8",
    )
    for name in ("pic.svg", "pic-dark.svg", "two.svg"):
        (src / name).write_text(
            '<svg xmlns="http://www.w3.org/2000/svg" width="1" height="1"></svg>', "utf-8"
        )
    page = textwrap.dedent(GOOD_EQUATION).lstrip("\n") + textwrap.dedent(
        """
        The stack is drawn in {numref}`fig-stack`, the mesh in {numref}`fig-two`.

        ```{figure} pic.svg
        :name: fig-stack
        :alt: The stack.
        :figclass: only-light

        The stack.
        ```

        ```{figure} pic-dark.svg
        :alt: The stack.
        :figclass: only-dark

        The stack.
        ```

        ```{figure} two.svg
        :name: fig-two
        :alt: The mesh.

        The mesh.
        ```
        """
    )
    assert lint().rule_findings(page) == []
    (src / "index.md").write_text(page, "utf-8")
    r = subprocess.run(
        [sys.executable, "-m", "sphinx", "-W", "-q", "-b", "html", str(src), str(tmp_path / "o")],
        capture_output=True, text=True, check=False, timeout=300,
    )  # fmt: skip
    assert r.returncode == 0, r.stdout + r.stderr
    html = (tmp_path / "o" / "index.html").read_text(encoding="utf-8")
    assert 'href="#equation-eq-cox"' in html

    def cited(name):
        m = re.search(rf'href="#{name}"[^>]*><span[^>]*>([^<]*)</span>', html)
        assert m, f"no {{numref}} reference to {name}"
        return m.group(1)

    assert cited("fig-stack") == "Figure stack"
    assert cited("fig-two") == "Figure two"
    assert "theme_figures" in site["extensions"]  # docs/_ext/theme_figures.py, PR #140
    assert "stable_ids" in site["extensions"]  # docs/_ext/stable_ids.py
    # the dark twin is merged into the light one: two figures, two captions
    assert re.findall(r'<span class="caption-number">([^<]*)</span>', html) == [
        "Figure stack: ",
        "Figure two: ",
    ]


# --- FIGURE: the nouns of the review of PR #143 ---------------------------------------------


@pytest.mark.parametrize(
    "line",
    [
        "The valence band and the conduction band are separated by a gap.",
        "The bands bend near the surface.",
        "The band diagram bends near the oxide.",
        "Poly depletion adds a thin depleted layer at the gate's lower face.",
        "The fringe adds capacitance at the poly sidewalls.",
        "The doping falls off with depth.",
        "The cross section shows the oxide.",
        "The plan view shows the well.",
        "The gate sits on the oxide.",
        "The channel forms under the gate.",
        "The n-well holds the PMOS devices.",
        "The drawing shows the two contacts.",
        "The electric field is largest at the surface.",
        "Each atom of the crystal shares its electrons.",
        "Each shared pair is a bond.",
    ],
)  # fmt: skip
def test_figure_fires_on_the_review_nouns(line):
    assert found(f"# T\n\n{line}\n", "FIGURE"), line


@pytest.mark.parametrize(
    "line",
    [
        "The run works well on one core.",
        "As well as the tests, the build checks links.",
        "It is the stack of the final results.",
        "Each geometry runs in one sandbox job.",
        "The Phase 3 entry gate must be closed first.",
        "The field `t_ox_eff_nm` holds the thickness.",
    ],
)  # fmt: skip
def test_figure_quiet_on_non_physical_senses(line):
    assert found(f"# T\n\n{line}\n", "FIGURE") == [], line


def test_figure_fires_on_a_figure_above_without_numref():
    hits = found("# T\n\n## Later\n\nThe figure above shows it.\n", "FIGURE")
    assert hits and "above" in hits[0][1]


# --- FIGURE-FORM: a named, captioned figure that the page cites -----------------------------


def _figure(name=True, caption=True, figclass=None, path="a.svg"):
    opts = (
        [":alt: a"]
        + ([":name: fig-a"] if name else [])
        + ([f":figclass: {figclass}"] if figclass else [])
    )
    body = "\n\nThe stack of the cell." if caption else ""
    return "```{figure} " + path + "\n" + "\n".join(opts) + body + "\n```\n"


def test_figure_form_house_form_passes():
    page = "# T\n\nThe stack is in {numref}`fig-a`.\n\n" + _figure()
    assert found(page, "FIGURE-FORM") == []


@pytest.mark.parametrize(
    ("page", "word"),
    [
        ("# T\n\nThe mesh is fine.\n\n" + _figure(name=False), ":name:"),
        ("# T\n\nThe stack is in {numref}`fig-a`.\n\n" + _figure(caption=False), "caption"),
        ("# T\n\nThe stack is shown.\n\n" + _figure(), "numref"),
    ],
    ids=["no-name", "no-caption", "not-cited"],
)
def test_figure_form_fires(page, word):
    hits = found(page, "FIGURE-FORM")
    assert len(hits) == 1 and hits[0][0] == 5 and word in hits[0][1]


def test_figure_form_dark_twin_is_exempt():
    page = (
        "# T\n\nThe stack is in {numref}`fig-a`.\n\n"
        + _figure(figclass="only-light")
        + "\n"
        + _figure(name=False, figclass="only-dark", path="b.svg")
    )
    assert found(page, "FIGURE-FORM") == []


def test_figure_form_numref_with_text_cites():
    page = "# T\n\nSee {numref}`the stack <fig-a>`.\n\n" + _figure()
    assert found(page, "FIGURE-FORM") == []


# --- FIGURE-OK: opt-outs are listed and need a reason of six words ---------------------------


def test_figure_opt_out_needs_six_words():
    short = "# T\n\n<!-- figure-ok: a mesh file here -->\n\nThe mesh file is 9 MB.\n"
    assert found(short, "FIGURE")
    long = "# T\n\n<!-- figure-ok: the mesh here is a file name -->\n\nThe mesh file is 9 MB.\n"
    assert found(long, "FIGURE") == []


def test_figure_opt_outs_are_listed():
    page = "# T\n\n<!-- figure-ok: the mesh here is a file name -->\n\nThe mesh file is 9 MB.\n"
    assert lint().figure_opt_outs(page) == [(3, "the mesh here is a file name")]
    assert lint().figure_opt_outs("# T\n\n<!-- figure-ok: too short -->\n") == []


def test_rules_output_lists_opt_outs(tmp_path):
    page = tmp_path / "page.md"
    page.write_text(
        "# T\n\n<!-- figure-ok: the mesh here is a file name -->\n\nThe mesh file is 9 MB.\n",
        encoding="utf-8",
    )
    r = _run("--no-front-matter", "--rules", "all", str(page))
    assert r.returncode == 0
    assert f"{page}:3: NOTE FIGURE-OK the mesh here is a file name" in r.stdout


# --- FILELINK: the gaps and false positives of the review of PR #143 ------------------------


@pytest.mark.parametrize(
    "line",
    [
        "Run `Makefile` targets.",
        "The image is built from `docker/tcad-dev/Dockerfile`.",
        "Build with the `Dockerfile`.",
        "See `README` for the setup.",
        "See `plots.py:37` for the colour.",
        "See `src/gf180tcad/docgen.py:120-140` for the table.",
        "Run make with the Makefile in the root.",
        "The image is built from docker/tcad-dev/Dockerfile here.",
        "The cv.csv files are committed.",
        "The fit is in results/tcad/calibration/nfet_05v0.result.json today.",
    ],
)  # fmt: skip
def test_filelink_fires_on_the_review_gaps(line):
    assert found(f"# T\n\n{line}\n", "FILELINK"), line


@pytest.mark.parametrize(
    "line",
    [
        "The model uses `np.log` of the ratio.",
        "The handler calls `logger.log` once.",
        "The method reads `self.md` first.",
        "The page reads `numbers.format_value` and `math.pi`.",
        "See [cv.csv](https://github.com/mithro/gf180-tcad/blob/main/cv.csv).",
        "See {repo}`results/a.json` and https://example.org/b.json too.",
        "The site devsim.org hosts it.",
        "The cache is `~/.cache/gf180-tcad/out`.",
        "The cache holds `~/.cache/gf180-tcad/out/a.json` and ~/.cache/gf180-tcad/b.json.",
        "A makefile is a list of rules.",
    ],
)  # fmt: skip
def test_filelink_quiet_on_code_names(line):
    assert found(f"# T\n\n{line}\n", "FILELINK") == [], line


# --- EQUATION: units and extra items ---------------------------------------------------------


@pytest.mark.parametrize(
    "unit", ["in F/m²", "in cm⁻³", "in m²/(V·s)", "in eV", "in V", "in cm^-3", "dimensionless"],
)  # fmt: skip
def test_equation_unit_symbols_pass(unit):
    page = (
        "# T\n\n$$ W = 2 L $$ (eq-w)\n\nwhere\n\n- $W$ is the width, in m;\n"
        f"- $L$ is the length, {unit}.\n"
    )
    assert found(page, "EQUATION") == []


@pytest.mark.parametrize("unit", ["in the oxide", "in farads per square metre", "in units"])
def test_equation_unit_words_fire(unit):
    page = (
        "# T\n\n$$ W = 2 L $$ (eq-w)\n\nwhere\n\n- $W$ is the width, in m;\n"
        f"- $L$ is the length, {unit}.\n"
    )
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "unit" in hits[0][1]


def test_equation_fires_on_extra_where_item():
    page = (
        "# T\n\n$$ W = 2 L $$ (eq-w)\n\nwhere\n\n- $W$ is the width, in m;\n"
        "- $L$ is the length, in m;\n- $H$ is the height, in m.\n"
    )
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "H" in hits[0][1] and "not" in hits[0][1]


def test_filelink_quiet_in_a_code_span_across_lines():
    page = "# T\n\nRun `python -m gf180tcad.manifest verify --against\nresults/MANIFEST.sha256 --subset tests/a.txt` once.\n"
    assert found(page, "FILELINK") == []
    page = "# T\n\nRun `make\nall` then read results/MANIFEST.sha256 by hand.\n"
    assert [line for line, _ in found(page, "FILELINK")] == [4]


# --- the 28 sections the review of PR #143 found unflagged --------------------------------
# Each is a section of a reader page with physical words and, at the head of PR #143, no FIGURE
# finding. Each is now flagged (None) or is not a described situation (the reason).
REVIEW_SECTIONS = [
    ("docs/comparison/agreement.md", "In plain language", None),
    ("docs/comparison/agreement.md", "Comparison space",
     "a list of W/L sizes, bias ranges and engines, not a physical arrangement"),
    ("docs/comparison/agreement.md", "Calibration and validation are kept apart", None),
    ("docs/comparison/cv-agreement.md", "C–V calibration of the TCAD MOS capacitor", None),
    ("docs/comparison/cv-agreement.md", 'Verdicts and the "Same process" windows', None),
    ("docs/comparison/index.md", "Comparison with the PDK",
     "a landing paragraph naming the comparison pages and their summary matrix"),
    ("docs/comparison/pdk-versions.md", "Which model files differ",
     "a line-by-line diff of two SPICE model files"),
    ("docs/comparison/pdk-versions.md", "Card values re-checked", None),
    ("docs/comparison/process-data.md", "Card values", None),
    ("docs/explained/bands-and-fermi-level.md", "Two bands of energy", None),
    ("docs/explained/bands-and-fermi-level.md", "The Fermi level", None),
    ("docs/explained/bands-and-fermi-level.md", "Where this repo's results differ", None),
    ("docs/explained/index.md", "The basics", None),
    ("docs/explained/oxide-and-poly.md", "The oxide", None),
    ("docs/explained/oxide-and-poly.md", "Oxide capacitance", None),
    ("docs/explained/oxide-and-poly.md", "The poly-silicon gate", None),
    ("docs/explained/silicon-and-carriers.md", "Atoms and bonds", None),
    ("docs/explained/silicon-and-carriers.md", "Electrons and holes", None),
    ("docs/explained/silicon-and-carriers.md", "How many carriers", None),
    ("docs/explained/transistor-parts.md", "The gate oxide", None),
    ("docs/explained/transistor-parts.md", "The body and the wells", None),
    ("docs/explained/transistor-parts.md", "The lightly doped drain", None),
    ("docs/limitations/literature.md",
     "Inverse modelling of doping from I-V and C-V (the calibration method)", None),
    ("docs/limitations/moscap2d.md", "The 2D cell at L = 10 µm: the equilibrium solve fails",
     "a solver failure and the issue that tracks it, with no arrangement described"),
    ("docs/limitations/moscap2d.md", "C/Cox > 1 that is physics: the fringe", None),
    ("docs/reproduce/image.md", "What the build uses",
     "a list of physical constants and their units, not an arrangement"),
    ("docs/reproduce/render-manifest.md", "Display-only values", None),
    ("docs/roadmap.md", "Phase 3: the MOSFET", "the entry gate is a project step, not a gate"),
]  # fmt: skip


def _section(rel: str, heading: str):
    rows = lint()._rule_lines((ROOT / rel).read_text(encoding="utf-8"))
    sec = None
    for row in rows:
        if row[2] == "heading":
            if sec is not None:
                break
            if row[1].lstrip("#").strip() == heading:
                sec = []
        if sec is not None:
            sec.append(row)
    assert sec, f"{rel}: no heading {heading!r}"
    return sec


@pytest.mark.parametrize(("rel", "heading", "reason"), REVIEW_SECTIONS)
def test_review_sections_are_flagged_or_not_situations(rel, heading, reason):
    sec = _section(rel, heading)
    text = (ROOT / rel).read_text(encoding="utf-8")
    first, last = sec[0][0], sec[-1][0]
    flagged = any(first <= n <= last and c == "FIGURE" for n, c, _ in lint().rule_findings(text))
    drawn = any(k == "figure" or "{numref}" in ln or "figure-ok:" in ln for _, ln, k in sec)
    if reason is None:
        assert flagged or drawn, f"{rel} '{heading}' describes a situation: FIGURE must see it"
    else:
        assert not flagged, f"{rel} '{heading}' is listed as not a situation ({reason})"


# --- EQUATION: function names are not symbols ------------------------------------------------


@pytest.mark.parametrize(
    ("latex", "symbols"),
    [
        (r"y = A \sin(k x)", {"y", "A", "k", "x"}),
        (r"y = A sin(k x)", {"y", "A", "k", "x"}),
        (r"y = \exp(-E / kT) + ln x + log x + cos x + tanh x", {"y", "E", "k", "T", "x"}),
        (r"V = max(a, b) - min(a, b)", {"V", "a", "b"}),
        (r"n = s i", {"n", "s", "i"}),
        # A function name inside a longer run of letters is not one: T m a x, not T and max.
        (r"x = Tmax", {"x", "T", "m", "a"}),
        (r"y = a\,sin x + Texp", {"y", "a", "x", "T", "e", "p"}),
    ],
)  # fmt: skip
def test_equation_function_names_are_not_symbols(latex, symbols):
    assert lint().latex_symbols(latex) == symbols


# --- EQUATION: two symbols defined in one where item -----------------------------------------

TWO_IN_ONE = "# T\n\n$$ E = m c $$ (eq-e)\n\nwhere\n\n- $c$ is the speed of light, in m/s;\n"


def test_equation_two_definitions_in_one_item_both_count():
    page = TWO_IN_ONE + "- $E$ is the energy, in J; $m$ is the mass, in kg.\n"
    assert found(page, "EQUATION") == []


def test_equation_two_definitions_in_one_item_each_needs_a_unit():
    page = TWO_IN_ONE + "- $E$ is the energy, in J; $m$ is the mass.\n"
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "unit" in hits[0][1] and "$m$" in hits[0][1]


def test_equation_symbol_named_inside_an_item_is_not_defined():
    page = TWO_IN_ONE + "- $E$ is the energy of the mass $m$, in J.\n"
    hits = found(page, "EQUATION")
    assert len(hits) == 1 and "does not define m" in hits[0][1]


# --- FIGURE-FORM: a {numref} to another page names that page --------------------------------
# The link text says where the link leads: "Figure stack of The oxide", not "Figure stack".


@pytest.mark.parametrize(
    "cite",
    [
        "{numref}`fig-elsewhere`",
        "{numref}`Figure %s <fig-elsewhere>`",
        "{numref}`Fig. {number} <fig-elsewhere>`",
    ],
)
def test_cross_page_numref_without_the_page_title_fires(cite):
    page = f"# T\n\nThe stack is in {cite}.\n"
    hits = found(page, "FIGURE-FORM")
    assert len(hits) == 1 and hits[0][0] == 3 and "another page" in hits[0][1]


@pytest.mark.parametrize(
    "page",
    [
        "# T\n\nThe stack is in {numref}`fig-a`.\n\n" + _figure(),
        "# T\n\nSee {numref}`Figure %s of The oxide and the poly gate <fig-elsewhere>`.\n",
        "# T\n\n(tab-a)=\n\nSee {numref}`tab-a`.\n",
    ],
    ids=["same-page", "cross-page-with-title", "same-page-label"],
)
def test_numref_with_a_target_on_the_page_or_a_title_passes(page):
    assert found(page, "FIGURE-FORM") == []


# --- {table}: a captioned, named table is checked like any table, and is not a figure --------

_TABLE = (
    "~~~{table} The oxide thickness of each device.\n:name: tab-tox\n\n"
    "| Device | t_ox (nm) |\n|---|---|\n| nfet | 15 |\n~~~\n"
)


def test_table_caption_is_checked_for_banned_words(tmp_path):
    """Positive control: the upstream checks read a {table}'s caption (a banned word fires) and
    go on reading the page after the table (the closing fence does not open a code block)."""
    page = tmp_path / "page.md"
    page.write_text(
        "# T\n\n" + _TABLE.replace("The oxide", "Simply the oxide") + "\nThis is just text.\n",
        encoding="utf-8",
    )
    out = _run("--no-front-matter", str(page)).stdout
    assert "page.md:3: FAIL banned word 'simply'" in out, out
    assert "page.md:11: FAIL banned word 'just'" in out, out
    page.write_text("# T\n\n{numref}`tab-tox` lists them.\n\n" + _TABLE, encoding="utf-8")
    assert _run("--no-front-matter", "--rules", "all", str(page)).returncode == 0


def test_table_caption_is_checked_for_file_links():
    page = "# T\n\n{numref}`tab-tox` lists them.\n\n" + _TABLE.replace(
        "each device.", "each device, from `results/a.json`."
    )
    assert [c for _, c, _ in lint().rule_findings(page)] == ["FILELINK"]


def test_numref_to_a_table_is_not_a_figure():
    """Positive control: a section that describes the oxide and cites only a table still has
    no figure; a {numref} to a table on the page needs no page title."""
    page = "# T\n\nThe oxide is 15 nm thick; {numref}`tab-tox` lists it.\n\n" + _TABLE
    assert [c for _, c, _ in lint().rule_findings(page)] == ["FIGURE"]
    other = "# T\n\nThe oxide is 15 nm thick, {numref}`Table %s of Process data <tab-x>`.\n"
    assert [c for _, c, _ in lint().rule_findings(other)] == ["FIGURE"]


def test_table_cells_in_a_table_directive_are_checked():
    """tests/doc_style.py reads the cells of a {table} (a prose cell fires) and the text after
    its closing fence is not a code block (a later table is read too)."""
    from doc_style import tables

    prose = _TABLE.replace("| nfet | 15 |", "| nfet | " + "word " * 30 + "|")
    text = prose + "\n| A | B |\n|---|---|\n| 1 | 2 |\n"
    found = tables(text, "x")
    assert len(found) == 2 and found[0].problems and not found[1].problems


def test_measure_docs_reads_table_directive_caption_and_cells():
    spec = importlib.util.spec_from_file_location(
        "measure_docs", ROOT / "tools" / "measure_docs.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    got = list(mod.blocks(_TABLE + "\nAfter the table.\n"))
    assert ("paragraph", 1, "The oxide thickness of each device.") in got
    assert ("cell", 6, "nfet") in got and ("paragraph", 9, "After the table.") in got


# --- TABLE-REF: a table cited by its place instead of {numref} --------------------------------


@pytest.mark.parametrize(
    "line",
    ["The table below lists them.", "As the tables above show, it holds.",
     "The following table gives the values.", "In this table none means no value.",
     "See the next table.", "The values are in the figure, and the table below repeats them.",
     "The rows of these tables hold one value.", "In the table none means no value.",
     "The gm is not the gm of those tables.", "The table gives both lines.",
     "The tables give one value per cell.", "It is fitted. The tables list the values.",
     "The table shows the verdicts.", "The table holds the card.", "The table asks for gm.",
     "The table has one row per cell.", "The table contains the card.",
     "The table records each run.", "The tables compare both engines.",
     "See the table for the values.", "Both tables give the bounds.",
     "The second table gives the pfet.", "It is fitted, and the table gives the values.",
     "The table\nbelow lists them.", "The values of these\ntables are fitted.",
     "The table's last row is the pfet.", "The rows of the table hold one value.",
     "The gm is in the last column of the table.", "The table at the end gives the bounds.",
     "The table reports each run.", "The two tables give the bounds.",
     "The other table gives the nfet.", "The values are those of the table; the fit uses them.",
     "Both\ntables give the bounds.", "The gm is in the last column of the\ntable."],
)  # fmt: skip
def test_table_ref_fires_on_a_place_reference(line):
    """Positive control: a table named by its place, in prose or in a figure caption."""
    assert [c for _, c, _ in lint().rule_findings(f"# T\n\n{line}\n") if c == "TABLE-REF"]
    caption = f"# T\n\nSee {{numref}}`fig-a`.\n\n```{{figure}} a.svg\n:name: fig-a\n:alt: a\n\n{line}\n```\n"
    assert [c for _, c, _ in lint().rule_findings(caption) if c == "TABLE-REF"]


@pytest.mark.parametrize(
    "line",
    ["{numref}`tab-a` lists them.", "The tolerance table of the design spec sets it.",
     "Wikipedia's table gives 1.14 eV.", "Never write `the table below`.",
     "Wikipedia's table of band gaps at 302 K gives it.", "Each table gives one value per cell.",
     "The values are in the tables of the PDK manual.",
     "These tables of Green's paper give 1.12 eV.", "In the table of the standard, Vt is 0.7 V.",
     "This table-driven fit converges.", "Both tables of the PDK manual give it.",
     "The other table of the standard gives 5 V.", "The second table of the user manual gives it.",
     "The two tables of the PDK manual give it.", "The rows of the table of the standard agree.",
     "The value of the table of Green's paper is 1.12 eV.", "The table-driven fit's last row.",
     "Wikipedia's table reports 1.14 eV.", "It is in the table of the user manual."],
)  # fmt: skip
def test_table_ref_quiet_on_citations_and_other_tables(line):
    assert not [c for _, c, _ in lint().rule_findings(f"# T\n\n{line}\n") if c == "TABLE-REF"]


# --- FIGURE-FORM: labels in an {include}d file are on the page -------------------------------

_INCLUDING = (
    "# T\n\n{numref}`tab-frag` gives the values.\n\n```{include} /_generated/frag.inc.md\n```\n"
)
_FRAGMENT = "~~~{table} The values.\n:name: tab-frag\n\n| A |\n|---|\n| 1 |\n~~~\n"


def test_figure_form_follows_includes(tmp_path):
    """A {numref} to a table that an {include}d fragment holds cites the same page; read from
    the docs folder (the nearest folder with conf.py) or from docgen output elsewhere."""
    docs = tmp_path / "docs"
    (docs / "comparison").mkdir(parents=True)
    (docs / "conf.py").write_text("", "utf-8")
    page = docs / "comparison" / "p.md"
    page.write_text(_INCLUDING, "utf-8")
    form = [m for _, c, m in lint().rule_findings(_INCLUDING, include_text=lint().include_reader(page))
            if c == "FIGURE-FORM"]  # fmt: skip
    # Positive control: the fragment is not there yet. The message names the unread include and
    # says to build first; it does not send the reader to another page.
    assert len(form) == 1, form
    assert "cannot read included /_generated/frag.inc.md" in form[0], form
    assert "run a docs build first" in form[0] and "another page" not in form[0], form
    (docs / "_generated").mkdir()
    (docs / "_generated" / "frag.inc.md").write_text(_FRAGMENT, "utf-8")
    reader = lint().include_reader(page)
    assert not [c for _, c, _ in lint().rule_findings(_INCLUDING, include_text=reader)
                if c == "FIGURE-FORM"]  # fmt: skip
    elsewhere = tmp_path / "gen"
    elsewhere.mkdir()
    (elsewhere / "frag.inc.md").write_text(_FRAGMENT, "utf-8")
    (docs / "_generated" / "frag.inc.md").unlink()
    reader = lint().include_reader(page, generated=elsewhere)
    assert not [c for _, c, _ in lint().rule_findings(_INCLUDING, include_text=reader)
                if c == "FIGURE-FORM"]  # fmt: skip


def test_figure_form_names_a_table_as_a_table():
    """An unknown "tab-" target is reported as a table on another page, with "Table %s of"."""
    msgs = [m for _, c, m in lint().rule_findings(_INCLUDING) if c == "FIGURE-FORM"]
    assert len(msgs) == 1 and "a table on another page" in msgs[0], msgs
    assert "{numref}`Table %s of <title> <tab-frag>`" in msgs[0], msgs
    fig = [m for _, c, m in lint().rule_findings("# T\n\nSee {numref}`fig-x`.\n")
           if c == "FIGURE-FORM"]  # fmt: skip
    assert "a figure on another page" in fig[0] and "Figure %s of" in fig[0], fig


def test_table_ref_wrap_case_needs_the_lines_joined():
    """The wrapped positive cases above split their phrase across the line break: neither line
    alone is a hit, so they pass only because each paragraph is read with its lines joined."""
    rule = lint()._TABLE_REF
    for line in (
        "The table\nbelow lists them.",
        "The values of these\ntables are fitted.",
        "Both\ntables give the bounds.",
        "The gm is in the last column of the\ntable.",
    ):
        assert not any(rule.search(part) for part in line.split("\n")), line
        assert rule.search(" ".join(line.split("\n"))), line


def test_table_ref_across_a_line_wrap_reports_its_first_line():
    """The paragraph is read with its lines joined; the finding names the line the phrase
    starts on, and a phrase in a later paragraph keeps its own line."""
    page = "# T\n\nThe values are fitted. The table\nbelow lists them.\n\nOther text.\nSee this table.\n"
    hits = [(n, m) for n, c, m in lint().rule_findings(page) if c == "TABLE-REF"]
    assert [n for n, _ in hits] == [3, 7], hits
    assert "'table below'" in hits[0][1], hits


# --- NUMBER-REF: "Figure 3" typed by hand ------------------------------------------------------
# Figures and tables are identified by their labels (docs/_ext/stable_ids.py), so no number of
# the site's own names one.


@pytest.mark.parametrize(
    "line",
    ["As Figure 3 shows, it rises.", "Fig. 3 draws it.", "Table 12 lists them.",
     "Tables 2 and 3 agree.", "See Figs 4.", "The values (Table 1.2) agree.",
     "It rises, as\nFigure 3 shows."],
)  # fmt: skip
def test_number_ref_fires_on_a_typed_number(line):
    """Positive control: in prose, wrapped across two lines too."""
    hits = found(f"# T\n\n{line}\n", "NUMBER-REF")
    assert len(hits) == 1 and hits[0][0] == 3 + line.count("\n"), hits


def test_number_ref_fires_in_a_caption_and_a_table_cell():
    caption = "# T\n\nSee {numref}`fig-a`.\n\n```{figure} a.svg\n:name: fig-a\n:alt: a\n\nAs in Table 2.\n```\n"
    assert found(caption, "NUMBER-REF"), caption
    table = "# T\n\n| A | B |\n|---|---|\n| see Figure 4 | 1 |\n"
    assert found(table, "NUMBER-REF"), table


@pytest.mark.parametrize(
    "line",
    ["{numref}`fig-a` shows it.", "{numref}`Figure %s of The oxide <fig-a>` shows it.",
     "The commits that Table 2-1 of the user manual names.", "Figure 3 of Sze gives it.",
     "Never write `Table 3`.", "The table has 12 rows.", "Figure stack shows it.",
     "Three tables, 12 figures."],
)  # fmt: skip
def test_number_ref_quiet_on_citations_and_other_documents(line):
    assert found(f"# T\n\n{line}\n", "NUMBER-REF") == []


def test_number_ref_skips_pages_read_on_github():
    """README.md and CONTRIBUTING.md (sphinx=False) number their own figures by hand."""
    page = "# T\n\n![a](a.svg)\n\nAs Figure 1 shows.\n"
    assert [c for _, c, _ in lint().rule_findings(page, sphinx=False) if c == "NUMBER-REF"] == []
    assert [c for _, c, _ in lint().rule_findings(page) if c == "NUMBER-REF"]


# --- Blocks indented under a list item -----------------------------------------------------


def _sentence_fails(tmp_path, text: str) -> list[str]:
    page = tmp_path / "page.md"
    page.write_text(textwrap.dedent(text).lstrip("\n"), encoding="utf-8")
    out = _run("--no-front-matter", str(page)).stdout
    return [ln for ln in out.splitlines() if "FAIL sentence" in ln]


def test_table_indented_under_a_list_item_is_a_table(tmp_path):
    """A {table} directive inside a list item: its rows are a table, its caption a sentence."""
    page = """
        # T

        - An item that gives a table.

          ~~~{table} The values.
          :name: tab-a

          | Sweep | ngspice 4.5 (PDK as published) | ngspice 4.6 (forced version) | the difference of the two settings |
          |---|---|---|---|
          | `idvg_lin` | 5.62e-3 | 1.47e-4 | 1 |
          ~~~
        """
    assert _sentence_fails(tmp_path, page) == []
    long_caption = page.replace("The values.", "The values " + "of the sweep " * 9 + "here.")
    assert len(_sentence_fails(tmp_path, long_caption)) == 1


def test_wrapped_prose_line_starting_with_a_pipe_is_prose(tmp_path):
    """Negative control: an indented line that starts with |x| but does not end in a pipe."""
    page = """
        # T

        - The relative error is
          |update| / (|psi| + 1e-10 V) per node, summed over the equations and the regions of
          the device and over every node of every region in it.
        """
    assert len(_sentence_fails(tmp_path, page)) == 1


def test_code_fence_indented_under_a_list_item_is_skipped(tmp_path):
    page = """
        # T

        - Run this.

          ```
          a very long command line that has far more than twenty five words in it so that it would fail as prose if it were read as a sentence by the linter
          ```
        """
    assert _sentence_fails(tmp_path, page) == []


def test_indented_pipe_lines_without_a_delimiter_row_are_prose(tmp_path):
    """Negative control: a wrapped prose line that starts and ends with a pipe is not a table."""
    page = """
        # T

        - The relative error of the update in every node of the device that the solver checks is
          |update| / |psi|
          summed over the equations and the regions.
        """
    assert len(_sentence_fails(tmp_path, page)) == 1


def test_a_link_wrapped_across_lines_is_counted_by_its_text(tmp_path):
    """The URL of a link that wraps onto a second line is not counted as words."""
    page = """
        # T

        - Altermatt, Schenk, Geelhaar and Heiser, "[Reassessment of the intrinsic carrier density in
          crystalline silicon in view of band-gap narrowing](https://doi.org/10.1063/1.1529297)".
          J. Appl. Phys. 93(3), 1598-1604, 2003.
        """
    assert _sentence_fails(tmp_path, page) == []


def test_a_lone_quote_does_not_hide_the_next_lines(tmp_path):
    """An unmatched straight quote (an inch mark) hides nothing beyond its own line."""
    page = """
        # T

        The chuck holds a 3.5" wafer.
        The wafer is held on the chuck by a vacuum that the operator checks before every run with a gauge on the side of the tool.
        The tool is "quoted" here.
        """
    assert len(_sentence_fails(tmp_path, page)) == 1


def test_a_quotation_wrapped_across_lines_hides_no_prose(tmp_path):
    """#239: the quotation is a mention, and the prose after it on the next line is counted: per
    line, its closing quote would pair with the next quote and hide the words between."""
    page = """
        # T

        The guide says "the operator checks the vacuum
        before every run" and the wafer is held on the chuck by a vacuum that the operator checks with a gauge on the side of the tool "always".
        """
    fails = _sentence_fails(tmp_path, page)
    assert len(fails) == 1 and "sentence of 29 words" in fails[0]


LONG_LINE = (
    "The wafer is held on the chuck by a vacuum that the operator checks before every run with a "
    "gauge on the side of the tool."
)


def _long_line_counted(tmp_path, first: str, last: str) -> bool:
    """Whether the long sentence between ``first`` and ``last`` is flagged."""
    path = tmp_path / "page.md"
    path.write_text(f"# T\n\n{first}\n{LONG_LINE}\n{last}\n", encoding="utf-8")
    out = _run("--no-front-matter", str(path)).stdout
    return any("FAIL sentence" in ln for ln in out.splitlines())


@pytest.mark.parametrize(
    "first, last",
    [
        ('The chuck takes a 6" wafer.', 'It also takes an 8" wafer.'),  # two inch marks
        ('Type `"` to quote.', 'Type `"` again.'),  # quotes inside code spans
        ('The chuck takes a 6" wafer.', 'It is "flat" on an 8" chuck.'),  # inch marks and a pair
        ("The label reads “Vacuum on.", "The second label reads “Gas on” in red."),  # curly
        ('The guide says "always.', 'It says "check" twice.'),  # an opener never closed
        ('The guide says "always.', 'It takes an 8" wafer.'),  # an inch mark closes nothing
        ('Type ` "quoted` here.', 'It ends" there.'),  # an opener inside code opens nothing
        ("The label reads “Vacuum on.", 'It ends" there.'),  # curly and straight never pair
        ('The chuck takes a 6" wafer.', 'It ends" there.'),  # an inch mark opens nothing
        ('Set the value to "5" first.', 'It is marked—"stop".'),  # a quotation ending in a digit
        ('The label "5" is set.', 'The guide says—"always".'),  # … closes, so pairs no later quote
        ('He said "the label reads “Vacuum on” in red"', "and then"),  # nested quotations
        ('He said "a “b" and', "the wafer ” end."),  # interleaved kinds
        ('Type ``a`b`` and "x.', 'It ends" there.'),  # a backtick inside a double-backtick span
    ],
)
def test_quotes_that_do_not_pair_hide_no_prose(tmp_path, first, last):
    """#239, reviews of #291: whatever the quotes around it, the long sentence in the middle is
    still flagged, as the per-line stripping flags it."""
    assert _long_line_counted(tmp_path, first, last), (first, last)


@pytest.mark.parametrize(
    "text",
    ['He wrote **"Vacuum on"** on the label.', 'She typed `"`, then "Gas on".'],
)
def test_a_quotation_in_bold_or_after_code_is_one_word(tmp_path, text):
    """A quotation inside bold, or after a code span holding a quote, is one word."""
    path = tmp_path / "page.md"
    path.write_text(f"# T\n\n{text}\n", encoding="utf-8")
    out = _run("--no-front-matter", str(path)).stdout
    assert not any("FAIL sentence" in ln for ln in out.splitlines())


@pytest.mark.parametrize("third", ['A 6" wafer.', 'It ends" there.'])
def test_a_sentence_hidden_by_the_pairing_is_still_flagged(tmp_path, third):
    """Re-review of #291: a typo opener that the pairing closes far away hides a sentence, while
    two inch marks on a later line make per-line stripping keep fewer words in total. The
    sentence is still reported, because each stripping is checked on its own."""
    marks = 'Use a 5" chuck. ' + "It is fine. " * 9 + 'It is an 8" chuck.'
    path = tmp_path / "page.md"
    path.write_text(f'# T\n\nThe "typo label.\n{LONG_LINE}\n{third}\n{marks}\n', encoding="utf-8")
    out = _run("--no-front-matter", str(path)).stdout
    assert any("FAIL sentence of 26 words: The wafer is held" in ln for ln in out.splitlines())


def test_a_sentence_over_the_cap_in_both_strippings_is_reported_once(tmp_path):
    path = tmp_path / "page.md"
    path.write_text(f"# T\n\n{LONG_LINE}\n", encoding="utf-8")
    out = _run("--no-front-matter", str(path)).stdout
    assert sum("FAIL sentence" in ln for ln in out.splitlines()) == 1


def _lint_module():
    spec = importlib.util.spec_from_file_location("docs_lint_239", ROOT / "tools" / "docs_lint.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _run_page(tmp_path, text: str) -> str:
    page = tmp_path / "page.md"
    page.write_text(text.replace("LONG", LONG), encoding="utf-8")
    return _run("--no-front-matter", str(page)).stdout


LONG = (
    "This sentence after the list runs on for well over twenty five words so that the linter "
    "has to flag it whenever it reads the line as prose at all."
)


def test_an_unclosed_fence_under_a_list_item_ends_with_the_item(tmp_path):
    """#239: the paragraph after the list is still checked, and the open fence is warned about."""
    out = _run_page(
        tmp_path,
        """# T

- Run this.

  ```
  make it

LONG
""",
    )
    assert sum("FAIL sentence" in ln for ln in out.splitlines()) == 1
    assert "page.md:5: warn fence never closed: it ends with its list item" in out


def test_an_unclosed_fence_at_column_0_is_warned_about(tmp_path):
    out = _run_page(
        tmp_path,
        """# T

```
LONG
""",
    )
    assert "FAIL sentence" not in out
    assert "page.md:3: warn fence never closed: it runs to the end of the page" in out


def test_a_close_indented_by_four_more_spaces_is_content(tmp_path):
    """#239: CommonMark reads a close four or more spaces deeper than the opener as content."""
    out = _run_page(
        tmp_path,
        """# T

```
    ```
LONG
```

LONG
""",
    )
    fails = [ln.split(":")[1] for ln in out.splitlines() if "FAIL sentence" in ln]
    assert fails == ["8"]
    assert "never closed" not in out


def test_a_close_indented_by_three_spaces_closes(tmp_path):
    """Positive control for the one above."""
    out = _run_page(
        tmp_path,
        """# T

```
   ```
LONG
""",
    )
    assert sum("FAIL sentence" in ln for ln in out.splitlines()) == 1


def test_a_wrapped_line_starting_with_inline_code_opens_no_fence(tmp_path):
    """#239: ```x``` at the start of a wrapped line is a code span, not a fence opener."""
    out = _run_page(
        tmp_path,
        """# T

The command is
```make docs``` and it builds the site.

LONG
""",
    )
    assert sum("FAIL sentence" in ln for ln in out.splitlines()) == 1
    assert "never closed" not in out


def _sentence_lines(out: str) -> list[str]:
    return [ln.split(":")[1] for ln in out.splitlines() if "FAIL sentence" in ln]


def test_a_top_level_fence_indented_one_space_holds_column_0_code(tmp_path):
    """Review of #240: a top-level opener may sit 1 to 3 spaces in; its content may sit at column 0."""
    out = _run_page(tmp_path, "# T\n\n ```\ncode at col0\n ```\n\nLONG\n")
    assert _sentence_lines(out) == ["7"]
    assert "never closed" not in out


def test_a_fence_three_spaces_into_an_item_holds_code_at_the_item_column(tmp_path):
    out = _run_page(tmp_path, "- item\n\n   ```\n  code at item col\n   ```\n\nLONG\n")
    assert _sentence_lines(out) == ["7"]
    assert "never closed" not in out


def test_a_close_longer_than_the_opener_closes(tmp_path):
    out = _run_page(tmp_path, "# T\n\n```\ncode\n````\n\nLONG\n")
    assert _sentence_lines(out) == ["7"]
    assert "never closed" not in out


def test_a_close_left_of_the_item_column_ends_the_item_first(tmp_path):
    """CommonMark: the column-0 ``` ends the item, then opens a new fence that hides the rest."""
    out = _run_page(tmp_path, "- item\n\n  ```\n  code\n```\n\nLONG\n")
    assert _sentence_lines(out) == []
    assert ":3: warn fence never closed: it ends with its list item" in out
    assert ":5: warn fence never closed: it runs to the end of the page" in out


def test_a_fence_ended_by_its_item_keeps_the_paragraphs_apart(tmp_path):
    out = _run_page(tmp_path, "- item\n\t```\n\tcode\n\nLONG\n")
    assert _sentence_lines(out) == ["5"]


def test_a_lazy_continuation_line_keeps_the_fence_in_its_item(tmp_path):
    """Re-review of #240: an unindented wrapped line after an item's text is still the item."""
    out = _run_page(
        tmp_path, "# T\n\n- item text\nlazy continuation line\n\n  ```\n  code\n\nLONG\n"
    )
    assert _sentence_lines(out) == ["9"]
    assert ":6: warn fence never closed: it ends with its list item" in out


def test_five_spaces_after_a_marker_set_the_column_one_past_it(tmp_path):
    """Re-review of #240: five or more spaces after the marker start an indented code block."""
    out = _run_page(tmp_path, "# T\n\n-     code block start\n\n  ```\n  code\n\nLONG\n")
    assert _sentence_lines(out) == ["8"]


def test_a_close_four_spaces_in_at_top_level_is_content(tmp_path):
    """Re-review of #240: the close limit counts from the item column (0 here), not the opener."""
    out = _run_page(tmp_path, "# T\n\n   ```\ncode\n    ```\n\nLONG\n")
    assert _sentence_lines(out) == []
    assert ":3: warn fence never closed: it runs to the end of the page" in out


def test_a_sentence_starting_with_a_role_is_split_from_the_one_before(tmp_path):
    """#229: two short sentences, the second opening with a role, are not one long sentence."""
    page = (
        "# T\n\nThe first sentence of this pair has exactly fifteen words in it and then it stops.\n"
        "{repo}`data/process/nfet_05v0.toml` holds the second sentence of the pair, also fairly short.\n"
    )
    assert _sentence_lines(_run_page(tmp_path, page)) == []


def test_a_sentence_starting_with_a_substitution_or_bold_is_split(tmp_path):
    page = (
        "# T\n\nThe first sentence of this pair has exactly fifteen words in it and then it stops.\n"
        "{{ x_value }} is the value that the second sentence of the pair gives, fairly short.\n\n"
        "**Locks.** The package set is pinned by the lock file and the image, which the build checks.\n"
        "**The factor** is the second sentence here and it is short enough to pass the cap alone.\n"
    )
    assert _sentence_lines(_run_page(tmp_path, page)) == []


def test_a_role_counts_as_its_text_or_one_word(tmp_path):
    """#229: a role name is not a word; a term counts as its text; a substitution is one word."""
    words_22 = " ".join(["word"] * 22)
    ok = f"# T\n\n{words_22} {{term}}`flat band` {{{{ gf180mcu_models }}}}.\n"  # 22 + 2 + 1 = 25
    assert _sentence_lines(_run_page(tmp_path, ok)) == []
    over = (
        f"# T\n\n{words_22} {{term}}`flat band <glossary>` and {{{{ gf180mcu_models }}}}.\n"  # 26
    )
    assert _sentence_lines(_run_page(tmp_path, over)) == ["3"]


def test_a_long_sentence_after_a_role_still_fails(tmp_path):
    """Negative control: splitting at a role does not hide a long sentence after it."""
    page = "# T\n\nShort one.\n{repo}`x.toml` " + " ".join(["word"] * 26) + ".\n"
    assert _sentence_lines(_run_page(tmp_path, page)) == ["3"]


def test_a_role_target_is_not_counted(tmp_path):
    """Review of #244: a 25-word sentence whose term carries a <target> passes."""
    words_22 = " ".join(["word"] * 22)
    page = f"# T\n\n{words_22} {{term}}`flat band <glossary>` {{{{ x }}}}.\n"
    assert _sentence_lines(_run_page(tmp_path, page)) == []


def test_role_syntax_inside_code_is_code(tmp_path):
    """Review of #244: `{term}` or `{{` written as code does not pair with a later backtick and
    swallow the prose between; the long sentences still fail."""
    filler = " ".join(["word"] * 22)
    page = (
        f"# T\n\nWrite `{{term}}` and {filler} then `x` and four more words.\n\n"
        f"Jinja opens with `{{{{` and {filler} closes with `}}}}` here.\n"
    )
    assert _sentence_lines(_run_page(tmp_path, page)) == ["3", "5"]


def test_an_html_attribute_value_is_a_mention(tmp_path):
    """The quoted value of an HTML attribute (the README's <picture> sources) counts as one word."""
    page = """
        # T

        <picture>
        <source media="(prefers-color-scheme: dark)" srcset="docs/images/a-dark.svg one two three four five six seven eight nine ten eleven twelve thirteen fourteen fifteen sixteen seventeen eighteen nineteen twenty">
        </picture>
        """
    assert _sentence_fails(tmp_path, page) == []


@pytest.mark.parametrize(
    "text, stripped",
    [
        ('a 6" b c" d', 'a 6" b c" d'),  # neither an inch mark nor a word-end quote opens
        ('set "5" and "x" now', "set  X  and  X  now"),  # a digit closes an open quotation
        ('it is "a`" and "b"', "it is  X  and  X "),  # a backtick inside a quotation is text
        ('type ``a`b`` and "x" now', "type ``a`b`` and  X  now"),  # a run closes a run as long
        ('type ``a` "q" `b`` and "x"', 'type ``a` "q" `b`` and  X '),  # quotes in code stay
        ('he wrote **"Vacuum on"** here', "he wrote ** X ** here"),  # a closer before bold
        ('He said "a “b” c" end', "He said  X  end"),  # nested: one word
        ('he said "a and "b" end', 'he said "a and  X  end'),  # only a closing quote pairs
    ],
)
def test_the_pairing_strips_exactly_the_quotations(text, stripped):
    """#239: the paired quotes of a paragraph, checked on their own (the linter also reads the
    paragraph per line and reports what either reading finds, which would hide a pairing bug)."""
    assert _lint_module()._paired_quotes_stripped(text) == stripped


def test_the_paragraph_warning_counts_the_per_line_split(tmp_path):
    """The paragraph-length warning reads the per-line split, as upstream: a quotation that
    wraps across lines and holds sentence ends splits into more sentences per line than paired."""
    text = 'He said "Stop. Wait.\nGo. Now." Then he left. It rained. We ran. It ended.\n'
    lint = _lint_module()
    paired, per_line = lint._quote_strippings(text.splitlines())
    split = re.compile(r"(?<=[.!?])\s+(?=[A-Z\"'(“])")
    assert len(split.split(paired.strip())) <= 5 < len(split.split(per_line.strip()))
    path = tmp_path / "page.md"
    path.write_text(f"# T\n\n{text}", encoding="utf-8")
    out = _run("--no-front-matter", str(path)).stdout
    assert any("paragraph of" in ln and "sentences" in ln for ln in out.splitlines())
