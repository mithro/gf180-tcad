# SPDX-License-Identifier: Apache-2.0
"""TCAD provenance: the generator registry, TCAD_GENERATORS and every committed tree root's
provenance.json.

As for the SPICE reference (tests/test_reference.py, tests/test_results_provenance.py), each TCAD
entry point's hashed module list is tied to its own import graph (issue #34: one list per entry
point, so a change to code a tree's writer never imports leaves that tree's hash alone), each
committed tree root is tied to the entry point that writes it (TREE_GENERATORS), and each
committed ``results/tcad/<tree>/provenance.json`` must equal what that entry point would write
now. The registry is data, src/gf180tcad/generators.json (Charon plan Task B0), never hashed;
the tests here make it as strict as code. These need the plugin submodule checked out
(``git submodule update --init``).
"""

import ast
import fnmatch
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest

from gf180tcad import manifest, reference, sandbox, tcad, treedigest
from gf180tcad.layout import PROVENANCE_NAME
from gf180tcad.tcad import calibration

REPO = Path(__file__).resolve().parents[2]
RESULTS = REPO / "results"
TCAD_RESULTS = RESULTS / "tcad"
REGISTRY = REPO / "src" / "gf180tcad" / "generators.json"
# The TCAD entry points.
TCAD_MAIN = "gf180tcad.tcad.__main__"
CALIBRATE_MAIN = "gf180tcad.calibrate.__main__"
ROOTS = (TCAD_MAIN, CALIBRATE_MAIN)
# The reduced mesh artefact generator (renders plan Task R0): an entry point of the registry
# that writes the per-image trees tcad/meshes/<image> once their artefacts are committed.
MESHCUT_MAIN = "gf180tcad.meshcut.__main__"
# The corner fits (Phase 2 plan, Task 16a): an entry point of the registry that writes the tree
# tcad/corners once its results are committed.
CORNERS_MAIN = "gf180tcad.calibrate.corners"
# The frozen poly length bias fit (2D edge plan, Task E3): an entry point of the registry that
# writes the tree tcad/edgefit once its fits are committed (E3b).
EDGE_MAIN = "gf180tcad.calibrate.edge"
ENTRY_POINTS = (*ROOTS, MESHCUT_MAIN, CORNERS_MAIN, EDGE_MAIN)
# The entry point that writes each tree root, by its path relative to results/
# (docs/reproduce/index.md, tcad-provenance).
WRITERS = {
    "tcad/moscap1d": TCAD_MAIN,
    "tcad/moscap2d": TCAD_MAIN,
    "tcad/meshconv": TCAD_MAIN,
    "tcad/calibration": CALIBRATE_MAIN,
    "tcad/validation": CALIBRATE_MAIN,
    "tcad/meshes/stable": MESHCUT_MAIN,
    "tcad/corners": CORNERS_MAIN,
    "tcad/edgefit": EDGE_MAIN,
}
# The tree roots of the plan's results layout (Global Constraints, "Result files"; Task 16a),
# and the per-image tree of reduced mesh artefacts (renders plan, Task R0).
TREE_ROOTS = (
    "moscap1d",
    "moscap2d",
    "meshconv",
    "calibration",
    "validation",
    "meshes/stable",
    "corners",
    "edgefit",
)
REGENERATE = (
    "regenerate the tree for each device with `uv run --locked python -m ...`: "
    "moscap1d: `gf180tcad.tcad moscap --device <device> --dim 1 --params start` (and "
    "`--params calibrated`) `--out results/tcad/moscap1d`; "
    "moscap2d: `gf180tcad.tcad moscap --device <device> --dim 2 --params start --geometry <gid> "
    "--out results/tcad/moscap2d`, one 16 GiB job at a time (L = 2 um: `--method qs`, then "
    "`--method combine-qs`); "
    "meshconv: `gf180tcad.tcad meshconv --device <device> --dim 1|2 --jobs 1 --out "
    "results/tcad/meshconv`; "
    "calibration: `gf180tcad.calibrate run --device <device> --out results/tcad/calibration`; "
    "validation (after the calibration is committed): `gf180tcad.calibrate validate --device "
    "<device> --out results/tcad/validation`; "
    "meshes/stable: `gf180tcad.meshcut cut --job results/tcad/moscap2d/<device>/calibrated/<gid> "
    "--out results/tcad/meshes/stable` per committed artefact; corners: `make -j4 tcad-corners`; "
    "then `make manifest`. A tree whose data are not "
    "regenerated is restamped with `uv run --locked python tools/restamp-tcad-provenance "
    "results/tcad/<tree>` and recorded on docs/reproduce/index.md (tcad-provenance)"
)


def _ast_import_closure(roots: tuple[str, ...]) -> set[str]:
    """gf180tcad modules imported (transitively, parents included) by ``roots``, from the AST."""
    src = sandbox.REPO_ROOT / "src"

    def file_of(name: str) -> Path | None:
        base = src.joinpath(*name.split("."))
        for f in (base / "__init__.py", base.with_suffix(".py")):
            if f.is_file():
                return f
        return None

    def with_parents(name: str) -> set[str]:
        parts = name.split(".")
        return {".".join(parts[:i]) for i in range(1, len(parts) + 1)}

    seen: set[str] = set()
    todo = list(roots)
    while todo:
        name = todo.pop()
        for m in with_parents(name) - seen:
            seen.add(m)
            tree = ast.parse(file_of(m).read_text(encoding="utf-8"))
            for node in ast.walk(tree):
                found = []
                if isinstance(node, ast.Import):
                    found = [a.name for a in node.names]
                elif isinstance(node, ast.ImportFrom):
                    assert node.level == 0, f"{m}: relative import"
                    found = [node.module]
                    found += [f"{node.module}.{a.name}" for a in node.names]
                todo += [
                    f for f in found if f.split(".")[0] == "gf180tcad" and file_of(f) is not None
                ]
    return seen


def test_tcad_generators_are_the_registered_entry_points():
    assert set(tcad.TCAD_GENERATORS) == set(ENTRY_POINTS)
    assert (tcad.TCAD_MAIN, tcad.CALIBRATE_MAIN) == ROOTS
    for entry, modules in tcad.TCAD_GENERATORS.items():
        assert entry in modules
        assert list(modules) == sorted(set(modules)), entry


def test_tree_generators_tie_each_tree_to_its_writer():
    assert tcad.TREE_GENERATORS == WRITERS
    assert {k.removeprefix("tcad/") for k in tcad.TREE_GENERATORS} == set(TREE_ROOTS)


# --- the registry (Charon plan Task B0) --------------------------------------------------------


def test_registry_is_plain_data():
    """generators.json: its keys, plain JSON (strings, lists, dicts), and the module-level
    dicts of gf180tcad.tcad are exactly its contents."""
    reg = json.loads(REGISTRY.read_bytes())
    assert set(reg) == {
        "calibration_dirs", "entry_points", "extra_files", "images", "input_trees",
        "plugin_excludes", "schema", "tested_reads", "trees",
    }  # fmt: skip
    assert reg["schema"] == 1
    assert tcad.REGISTRY_FILE == REGISTRY
    assert tcad.TCAD_GENERATORS == {e: tuple(m) for e, m in reg["entry_points"].items()}
    assert tcad.TREE_GENERATORS == reg["trees"]
    assert tcad.PLUGIN_EXCLUDES == {e: tuple(p) for e, p in reg["plugin_excludes"].items()}
    assert tcad.IMAGES == {
        n: (Path(v["pin"]), Path(v["versions"])) for n, v in reg["images"].items()
    }
    assert tcad.CALIBRATION_DIRS == {b: Path(d) for b, d in reg["calibration_dirs"].items()}
    assert tcad.EXTRA_FILES == {e: tuple(f) for e, f in reg["extra_files"].items()}
    assert set(reg["extra_files"]) <= set(reg["entry_points"])
    assert tcad.INPUT_TREES == {t: tuple(p) for t, p in reg["input_trees"].items()}
    assert set(reg["input_trees"]) <= set(reg["trees"])
    for tree, prefixes in reg["input_trees"].items():
        assert prefixes == sorted(set(prefixes)) and tree not in prefixes, tree
        assert all((RESULTS / p).is_dir() for p in prefixes), prefixes
    for files in reg["extra_files"].values():
        assert all((REPO / f).is_file() for f in files), files
    # tested_reads (#192): trees that read one file of each input folder, drawn on the reproduce
    # page; no tree is in both, and the edge-fit folder may be absent (no fit committed)
    assert set(reg["tested_reads"]) <= set(reg["trees"])
    assert not set(reg["tested_reads"]) & set(reg["input_trees"])
    for tree, prefixes in reg["tested_reads"].items():
        assert prefixes == sorted(set(prefixes)) and tree not in prefixes, tree
    for entry, modules in reg["entry_points"].items():
        assert entry in modules and modules == sorted(set(modules)), entry
    # every tree, exclusion and image is of a known entry point / an existing file
    assert set(reg["trees"].values()) <= set(reg["entry_points"])
    assert set(reg["plugin_excludes"]) <= set(reg["entry_points"])
    for v in reg["images"].values():
        assert (REPO / v["pin"]).is_file() and (REPO / v["versions"]).is_file(), v
    for patterns in reg["plugin_excludes"].values():
        assert all(p.startswith("gplugins/devsim/") and p.endswith("/*") for p in patterns)
    # the file is written as io.write_json would write it: sorted keys, two-space indent
    text = json.dumps(reg, indent=2, sort_keys=True, ensure_ascii=False) + "\n"
    assert REGISTRY.read_text(encoding="utf-8") == text


def test_registry_file_is_not_hashed(monkeypatch):
    """The registry decides what is hashed and is not itself hashed: no entry point hashes it,
    and a change to its bytes changes no generator_sha256."""
    rel = REGISTRY.relative_to(REPO).as_posix()
    before = {e: tcad.generator_sha256(e) for e in tcad.TCAD_GENERATORS}
    for entry in tcad.TCAD_GENERATORS:
        assert rel not in tcad.generator_files(entry), entry
    real = tcad._sha256
    monkeypatch.setattr(
        tcad, "_sha256", lambda p: "0" * 64 if p.as_posix().endswith(rel) else real(p)
    )
    assert {e: tcad.generator_sha256(e) for e in tcad.TCAD_GENERATORS} == before


def test_excluded_plugin_files_are_left_out_of_the_hash(monkeypatch):
    """A tracked plugin file under an entry point's plugin_excludes is not hashed for it."""
    real = tcad._git

    def git(args, cwd):
        out = real(args, cwd)
        if args[:2] == ["ls-files", "-z"]:
            out += "gplugins/devsim/backends/charon/deck.py\0gplugins/devsim/backends/x.py\0"
        return out

    monkeypatch.setattr(tcad, "_git", git)
    for entry in (TCAD_MAIN, CALIBRATE_MAIN):
        files = tcad.generator_files(entry, REPO)
        assert "third_party/gplugins/gplugins/devsim/backends/x.py" in files, entry
        assert not any("backends/charon" in f for f in files), entry
    monkeypatch.setattr(tcad, "PLUGIN_EXCLUDES", {})
    files = tcad.generator_files(TCAD_MAIN, REPO)
    assert "third_party/gplugins/gplugins/devsim/backends/charon/deck.py" in files


def _excluded_modules() -> set[str]:
    """The plugin packages the DEVSIM entry points leave out of their hash, as module names."""
    return {
        p.removesuffix("/*").replace("/", ".")
        for patterns in tcad.PLUGIN_EXCLUDES.values()
        for p in patterns
    }


def _imports_of(rel: str, source: str) -> set[str]:
    """Every module that the plugin file ``rel`` (relative to the submodule) names in an import,
    relative imports resolved, ``from a import b`` giving both ``a`` and ``a.b``, plus every
    string constant that looks like a dotted or slashed module path (importlib by name)."""
    package = rel.split("/")[:-1]  # of a module and of a package's __init__.py alike
    out: set[str] = set()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Import):
            out |= {a.name for a in node.names}
        elif isinstance(node, ast.ImportFrom):
            if node.level:
                base = package[: len(package) - (node.level - 1)]
                mod = ".".join([*base, *([node.module] if node.module else [])])
            else:
                mod = node.module
            out.add(mod)
            out |= {f"{mod}.{a.name}" for a in node.names}
        elif (
            isinstance(node, ast.Constant)
            and isinstance(node.value, str)
            and re.fullmatch(r"[\w./]+", node.value)
        ):
            out.add(node.value.replace("/", "."))
    return out


def _imports_excluded(rel: str, source: str) -> list[str]:
    excluded = _excluded_modules()
    return sorted(m for m in _imports_of(rel, source) if any(x in m for x in excluded))


def test_excluded_plugin_files_are_not_imported_by_the_hashed_ones():
    """No hashed gplugins/devsim module imports the excluded backends/charon/ package, so a DEVSIM
    tree can never run code its hash leaves out (Charon plan Task B0). The plugin's own pytest
    files (``tests/`` and ``test_*.py``) may import it: no job runs them, and the check below
    makes sure no module imports one of them."""
    assert _excluded_modules() == {"gplugins.devsim.backends.charon"}
    # positive controls: each way of reaching the excluded package is caught
    for rel, src in [
        ("gplugins/devsim/cv.py", "from .backends import charon\n"),
        ("gplugins/devsim/cv.py", "from .backends.charon import deck\n"),
        ("gplugins/devsim/backends/__init__.py", "from . import charon\n"),
        ("gplugins/devsim/backends/devsim.py", "from ..backends.charon.deck import write\n"),
        ("gplugins/devsim/x.py", "import gplugins.devsim.backends.charon\n"),
        ("gplugins/devsim/x.py", "importlib.import_module('gplugins.devsim.backends.charon')\n"),
    ]:
        assert _imports_excluded(rel, src), (rel, src)
    assert not _imports_excluded("gplugins/devsim/cv.py", "from .backends import devsim\n")
    sub = REPO / tcad.GPLUGINS_SUBMODULE
    tracked = tcad._git(["ls-files", "-z", "--", tcad.GPLUGINS_HASHED_DIR], sub).split("\0")
    patterns = [p for ps in tcad.PLUGIN_EXCLUDES.values() for p in ps]
    hashed = [
        f
        for f in tracked
        if f.endswith(".py") and not any(fnmatch.fnmatchcase(f, p) for p in patterns)
    ]
    assert "gplugins/devsim/cv.py" in hashed

    def is_test(rel: str) -> bool:
        return "/tests/" in rel or rel.rsplit("/", 1)[-1].startswith("test_")

    modules = [f for f in hashed if not is_test(f)]
    assert "gplugins/devsim/cv.py" in modules
    assert any(is_test(f) for f in hashed)
    for rel in modules:
        names = _imports_of(rel, (sub / rel).read_text(encoding="utf-8"))
        found = _imports_excluded(rel, (sub / rel).read_text(encoding="utf-8"))
        assert not found, f"{rel} imports the excluded {found}"
        tests = sorted(
            n for n in names if n.startswith("gplugins.devsim.") and is_test(n.replace(".", "/"))
        )
        assert not tests, f"{rel} imports the plugin's test files {tests}"


def test_calibration_file_per_backend():
    assert tcad.calibration_file("nfet_05v0") == REPO / "results/tcad/calibration/nfet_05v0.json"
    assert tcad.calibration_file("nfet_05v0", backend="devsim") == tcad.calibration_file(
        "nfet_05v0"
    )
    assert tcad.CALIBRATION_DIR == Path("results/tcad/calibration")
    with pytest.raises(KeyError):
        tcad.calibration_file("nfet_05v0", backend="spice")


@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_registry_lists_match_the_import_graph(entry):
    graph = _ast_import_closure((entry,))
    listed = set(tcad.TCAD_GENERATORS[entry])
    assert not graph - listed, f"imported by {entry} but not hashed: {sorted(graph - listed)}"
    assert not listed - graph, f"hashed for {entry} but not imported: {sorted(listed - graph)}"


@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_tcad_generator_modules_cover_what_python_loads(entry):
    """Importing the entry point loads only listed modules. The list can hold more: imports inside
    functions count too (the static closure of the test above)."""
    code = (
        f"import sys, {entry}; "
        "print(' '.join(sorted(m for m in sys.modules if m.split('.')[0] == 'gf180tcad')))"
    )
    res = subprocess.run(
        [sys.executable, "-c", code], capture_output=True, text=True, check=True, cwd=REPO
    )
    loaded = set(res.stdout.split())
    assert entry in loaded
    assert not loaded - set(tcad.TCAD_GENERATORS[entry]), sorted(
        loaded - set(tcad.TCAD_GENERATORS[entry])
    )


def test_the_tcad_entry_point_does_not_hash_the_calibration_code():
    """The point of issue #34: the MOS capacitor and mesh-convergence trees do not depend on the
    calibration-only modules, and the calibration trees do not depend on the CLI of the jobs."""
    tcad_main = set(tcad.TCAD_GENERATORS[TCAD_MAIN])
    calibrate_main = set(tcad.TCAD_GENERATORS[CALIBRATE_MAIN])
    assert {"gf180tcad.calibrate", "gf180tcad.calibrate.cv", "gf180tcad.specwindow"} <= (
        calibrate_main - tcad_main
    )
    assert TCAD_MAIN not in calibrate_main and CALIBRATE_MAIN not in tcad_main


# --- the meshcut entry point (renders plan Task R0) -----------------------------------------


def test_meshcut_modules_match_the_import_graph():
    """The meshcut entry point hashes its whole static closure: its own modules and the TCAD
    modules it rebuilds the job's cross-section with (stack, moscap2d, the tcad CLI's
    load_params and geometry_of), and nothing of the calibration or the output cache."""
    listed = set(tcad.TCAD_GENERATORS[MESHCUT_MAIN])
    assert listed == _ast_import_closure((MESHCUT_MAIN,))
    assert {
        "gf180tcad.meshcut", "gf180tcad.meshcut.__main__", "gf180tcad.meshcut.artefact",
        "gf180tcad.meshcut.job", "gf180tcad.meshcut.msh", "gf180tcad.meshcut.npz",
        "gf180tcad.meshcut.window", "gf180tcad.tcad.__main__", "gf180tcad.tcad.moscap2d",
        "gf180tcad.tcad.stack",
    } <= listed  # fmt: skip
    assert not {m for m in listed if m.startswith(("gf180tcad.calibrate", "gf180tcad.render"))}
    assert "gf180tcad.outcache" not in listed
    assert tcad.PLUGIN_EXCLUDES[MESHCUT_MAIN] == tcad.PLUGIN_EXCLUDES[TCAD_MAIN]


def test_no_other_entry_point_imports_meshcut():
    """meshcut imports TCAD modules, never the reverse, so no existing closure (and no committed
    tree's generator_sha256) changes with it."""
    for entry in ROOTS:
        assert not [m for m in tcad.TCAD_GENERATORS[entry] if m.startswith("gf180tcad.meshcut")]
        assert not [m for m in _ast_import_closure((entry,)) if m.startswith("gf180tcad.meshcut")]


def test_meshcut_hash_is_its_own(monkeypatch):
    """A change to a meshcut module moves only the meshcut hash; a change to the tcad CLI it
    imports moves it and the TCAD entry point's, never the calibration's."""
    before = {e: tcad.generator_sha256(e) for e in ENTRY_POINTS}
    assert len(set(before.values())) == len(ENTRY_POINTS)
    real = tcad._sha256
    target = ""

    def changed(path):
        return "0" * 64 if path.as_posix().endswith(target) else real(path)

    monkeypatch.setattr(tcad, "_sha256", changed)
    target = "src/gf180tcad/meshcut/job.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: False, CALIBRATE_MAIN: False, MESHCUT_MAIN: True, CORNERS_MAIN: False,
        EDGE_MAIN: False,
    }  # fmt: skip
    target = "src/gf180tcad/tcad/__main__.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: True, CALIBRATE_MAIN: False, MESHCUT_MAIN: True, CORNERS_MAIN: False,
        EDGE_MAIN: False,
    }  # fmt: skip


# --- the corners entry point (Phase 2 plan, Task 16a) -----------------------------------------


def test_corners_modules_match_the_import_graph():
    """The corner fits hash their whole static closure: the calibration code they reuse and their
    own module, never the calibration CLI, the TCAD CLI or meshcut."""
    listed = set(tcad.TCAD_GENERATORS[CORNERS_MAIN])
    assert listed == _ast_import_closure((CORNERS_MAIN,))
    assert {CORNERS_MAIN, "gf180tcad.calibrate.cv", "gf180tcad.tcad.process"} <= listed
    assert not {CALIBRATE_MAIN, TCAD_MAIN} & listed
    assert not {m for m in listed if m.startswith(("gf180tcad.meshcut", "gf180tcad.render"))}
    assert tcad.PLUGIN_EXCLUDES[CORNERS_MAIN] == tcad.PLUGIN_EXCLUDES[CALIBRATE_MAIN]


def test_no_other_entry_point_imports_corners():
    """The corners module imports the calibration code, never the reverse, so no other closure
    (and no committed tree's generator_sha256) changes with it."""
    for entry in (*ROOTS, MESHCUT_MAIN):
        assert CORNERS_MAIN not in tcad.TCAD_GENERATORS[entry]
        assert CORNERS_MAIN not in _ast_import_closure((entry,))


def test_corners_hash_is_its_own(monkeypatch):
    """A change to corners.py (or to the corner table whose sha256 it pins) moves only the
    corners hash; a change to the calibration code it reuses moves it and the calibration
    entry point's, never the TCAD entry point's."""
    before = {e: tcad.generator_sha256(e) for e in ENTRY_POINTS}
    real = tcad._sha256
    target = ""

    def changed(path):
        return "0" * 64 if path.as_posix().endswith(target) else real(path)

    monkeypatch.setattr(tcad, "_sha256", changed)
    target = "src/gf180tcad/calibrate/corners.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: False, CALIBRATE_MAIN: False, MESHCUT_MAIN: False, CORNERS_MAIN: True,
        EDGE_MAIN: False,
    }  # fmt: skip
    target = "src/gf180tcad/calibrate/cv.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: False, CALIBRATE_MAIN: True, MESHCUT_MAIN: False, CORNERS_MAIN: True,
        EDGE_MAIN: True,
    }  # fmt: skip


def test_edge_hash_is_its_own(monkeypatch):
    """A change to the edge fit module moves only its own hash. A change to the edgefit reader
    moves every hash: the TCAD and meshcut entry points apply the fit, and the calibration code
    (which the corners reuse) checks the 2D cells against it in the validation."""
    before = {e: tcad.generator_sha256(e) for e in ENTRY_POINTS}
    real = tcad._sha256
    target = ""

    def changed(path):
        return "0" * 64 if path.as_posix().endswith(target) else real(path)

    monkeypatch.setattr(tcad, "_sha256", changed)
    target = "src/gf180tcad/calibrate/edge.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: False, CALIBRATE_MAIN: False, MESHCUT_MAIN: False, CORNERS_MAIN: False,
        EDGE_MAIN: True,
    }  # fmt: skip
    target = "src/gf180tcad/tcad/edgefit.py"
    assert {e: tcad.generator_sha256(e) != before[e] for e in ENTRY_POINTS} == {
        TCAD_MAIN: True, CALIBRATE_MAIN: True, MESHCUT_MAIN: True, CORNERS_MAIN: True,
        EDGE_MAIN: True,
    }  # fmt: skip


def test_no_other_entry_point_imports_the_edge_fit():
    """Only its own closure holds the fit module, so no committed tree's hash moves with it."""
    for entry in (*ROOTS, MESHCUT_MAIN, CORNERS_MAIN):
        assert EDGE_MAIN not in tcad.TCAD_GENERATORS[entry]
        assert EDGE_MAIN not in _ast_import_closure((entry,))


CORNERS = TCAD_RESULTS / "corners"


def test_corners_writes_a_tree_only_with_its_results():
    """The registry gains the tcad/corners row with the committed corner fits (Task 16a, part
    2), as every tree row comes with its results."""
    rows = {k for k, v in tcad.TREE_GENERATORS.items() if v == CORNERS_MAIN}
    assert rows <= {"tcad/corners"}
    assert bool(rows) == CORNERS.is_dir()


MESHES = TCAD_RESULTS / "meshes"


def test_meshcut_writes_a_tree_only_with_its_results():
    """The registry gains the tcad/meshes/<image> rows with the first committed artefacts
    (renders plan Step 5), as every tree row comes with its results; until then the meshcut
    entry point writes no registered tree and results/tcad/meshes does not exist."""
    meshes_rows = {k for k, v in tcad.TREE_GENERATORS.items() if v == MESHCUT_MAIN}
    assert meshes_rows <= {f"tcad/meshes/{image}" for image in tcad.IMAGES}
    assert bool(meshes_rows) == MESHES.is_dir()


def test_meshes_tree_provenance_current():
    """Each committed tcad/meshes/<image> tree's provenance.json is what the meshcut entry point
    would write now, with the tree's image under ``meshes``."""
    roots = sorted(MESHES / k.removeprefix("tcad/meshes/") for k, v in tcad.TREE_GENERATORS.items()
                   if v == MESHCUT_MAIN)  # fmt: skip
    assert bool(roots) == MESHES.is_dir()
    for root in roots:
        committed = json.loads((root / PROVENANCE_NAME).read_bytes())
        current = tcad.tree_provenance(root, {"meshes": root.name}, generator=MESHCUT_MAIN)
        assert committed == current, f"{root.relative_to(REPO)}: rerun the cut or restamp"


def test_spice_provenance_untouched_by_tcad():
    """No TCAD module is a SPICE generator module, and the reverse holds for the TCAD-only ones."""
    every = {m for modules in tcad.TCAD_GENERATORS.values() for m in modules}
    tcad_only = {m for m in every if m.startswith(("gf180tcad.tcad", "gf180tcad.meshcut"))}
    assert any(m.startswith("gf180tcad.meshcut") for m in tcad_only)
    assert not tcad_only & set(reference.GENERATOR_MODULES)


@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_generator_files_cover_plugin_process_and_sandbox(entry):
    files = tcad.generator_files(entry)
    assert "tools/sandbox-run" in files
    assert "data/process/nfet_05v0.toml" in files and "data/process/pfet_05v0.toml" in files
    assert "third_party/gplugins/gplugins/devsim/cv.py" in files
    assert "third_party/gplugins/gplugins/devsim/stack1d.py" in files
    assert "src/gf180tcad/tcad/moscap1d.py" in files
    assert files == sorted(files, key=lambda s: s.encode())
    assert not any("__pycache__" in f for f in files)
    modules = {tcad.module_relpath(m).as_posix() for m in tcad.TCAD_GENERATORS[entry]}
    assert {f for f in files if f.startswith("src/")} == modules


def test_generator_files_per_entry_point():
    tcad_files = set(tcad.generator_files(TCAD_MAIN))
    calibrate_files = set(tcad.generator_files(CALIBRATE_MAIN))
    assert "src/gf180tcad/tcad/__main__.py" in tcad_files - calibrate_files
    assert "src/gf180tcad/calibrate/cv.py" in calibrate_files - tcad_files
    assert "src/gf180tcad/specwindow.py" in calibrate_files - tcad_files
    # the shared non-module inputs are the same for both; the calibration adds its own
    # extra_files (issue #145)
    shared = {f for f in tcad_files if not f.startswith("src/")}
    extra = set(tcad.EXTRA_FILES[CALIBRATE_MAIN])
    assert extra and not extra & tcad_files
    assert shared | extra == {f for f in calibrate_files if not f.startswith("src/")}
    with pytest.raises(KeyError):
        tcad.generator_files("gf180tcad.__main__")


def test_generator_sha256_per_entry_point(monkeypatch):
    """Deterministic, different per entry point, and a change to a calibration-only file changes
    the calibration entry point's hash only (a change to a shared file changes both)."""
    before = {e: tcad.generator_sha256(e) for e in ROOTS}
    assert before == {e: tcad.generator_sha256(e) for e in ROOTS}
    assert len(set(before.values())) == 2 and all(len(h) == 64 for h in before.values())
    real = tcad._sha256

    def changed(path):
        return "0" * 64 if path.as_posix().endswith(target) else real(path)

    monkeypatch.setattr(tcad, "_sha256", changed)
    target = "src/gf180tcad/calibrate/cv.py"
    assert tcad.generator_sha256(TCAD_MAIN) == before[TCAD_MAIN]
    assert tcad.generator_sha256(CALIBRATE_MAIN) != before[CALIBRATE_MAIN]
    target = "src/gf180tcad/tcad/__main__.py"
    assert tcad.generator_sha256(TCAD_MAIN) != before[TCAD_MAIN]
    assert tcad.generator_sha256(CALIBRATE_MAIN) == before[CALIBRATE_MAIN]
    for target in ("tools/sandbox-run", "data/process/nfet_05v0.toml", "src/gf180tcad/io.py"):
        for e in ROOTS:
            assert tcad.generator_sha256(e) != before[e], (target, e)


def test_the_spec_file_is_hashed_by_the_calibration_entry_points_only(monkeypatch):
    """Issue #145: data/pdk_elec_spec.json, whose Cox spec the calibration and corner-fit
    entry points copy into their results, is in their hashed files and in no other's, and a
    change to it moves only their hashes."""
    spec = "data/pdk_elec_spec.json"
    # the edge fit imports the calibration package, whose cv module reads the spec
    readers = {CALIBRATE_MAIN, "gf180tcad.calibrate.corners", EDGE_MAIN}
    for entry in tcad.TCAD_GENERATORS:
        assert (spec in tcad.generator_files(entry)) == (entry in readers), entry
    before = {e: tcad.generator_sha256(e) for e in tcad.TCAD_GENERATORS}
    real = tcad._sha256
    monkeypatch.setattr(
        tcad, "_sha256", lambda p: "0" * 64 if p.as_posix().endswith(spec) else real(p)
    )
    after = {e: tcad.generator_sha256(e) for e in tcad.TCAD_GENERATORS}
    assert {e for e in before if before[e] != after[e]} == readers


def test_every_entry_point_that_reads_the_spec_hashes_it():
    """Review of #187: the spec file is read only through gf180tcad.specwindow (SPEC_PATH), so an
    entry point hashes it exactly when specwindow is in its import closure. A new entry point that
    starts importing specwindow without listing the file in extra_files fails here."""
    from gf180tcad import specwindow

    spec = specwindow.SPEC_PATH.relative_to(REPO).as_posix()
    assert spec == "data/pdk_elec_spec.json"
    for entry, modules in tcad.TCAD_GENERATORS.items():
        reads = "gf180tcad.specwindow" in modules
        assert (spec in tcad.EXTRA_FILES.get(entry, ())) == reads, entry
    # specwindow is the only module whose code names the file, so every reader goes through it:
    # every string constant of every module, docstrings left out, is scanned, whatever the
    # spelling ("pdk_elec_spec.json", "data/pdk_elec_spec.json", ...)
    assert _modules_naming("pdk_elec_spec.json") == ["src/gf180tcad/specwindow.py"]


def _modules_naming(name: str) -> list[str]:
    """The repo-relative modules under src/ with a string constant, not a docstring, that ends
    in ``name``."""
    import ast

    found = []
    for path in sorted((REPO / "src").rglob("*.py")):
        tree = ast.parse(path.read_text(encoding="utf-8"))
        docstrings = {
            id(node.body[0].value)
            for node in ast.walk(tree)
            if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef))
            and node.body
            and isinstance(node.body[0], ast.Expr)
            and isinstance(node.body[0].value, ast.Constant)
        }
        if any(
            isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docstrings
            and n.value.endswith(name)
            for n in ast.walk(tree)
        ):  # fmt: skip
            found.append(path.relative_to(REPO).as_posix())
    return found


def test_the_spec_scan_finds_every_spelling(tmp_path, monkeypatch):
    """Positive control for _modules_naming: a module spelling the path whole is found, and a
    docstring that names it is not."""
    src = tmp_path / "src"
    src.mkdir()
    (src / "a.py").write_text(
        '"""Reads ``data/pdk_elec_spec.json``."""\nX = "data/pdk_elec_spec.json"\n'
    )
    (src / "b.py").write_text('"""Mentions data/pdk_elec_spec.json in a docstring only."""\n')
    monkeypatch.setattr(sys.modules[__name__], "REPO", tmp_path)
    assert _modules_naming("pdk_elec_spec.json") == ["src/a.py"]


@pytest.mark.parametrize("entry", ENTRY_POINTS)
def test_provenance_names_its_generator(entry):
    prov = tcad.provenance(images={"moscap1d": "dev"}, generator=entry)
    assert prov["generator"] == entry
    assert prov["generator_sha256"] == tcad.generator_sha256(entry)
    with pytest.raises(KeyError):
        tcad.provenance(images={"moscap1d": "dev"}, generator="gf180tcad.__main__")
    with pytest.raises(TypeError):
        tcad.provenance(images={"moscap1d": "dev"})  # the generator is never implied


def test_provenance_contents():
    prov = tcad.provenance(images={"moscap1d": "dev", "moscap2d": "stable"}, generator=TCAD_MAIN)
    assert set(prov) == {"generator", "generator_sha256", "gplugins_commit", "images"}
    assert prov["images"] == {
        "moscap1d": {
            "name": "dev",
            "ref": tcad.TCAD_DEV_IMAGE,
            "versions": json.loads((REPO / "docker/tcad-dev/versions.json").read_bytes()),
        },
        "moscap2d": {
            "name": "stable",
            "ref": tcad.TCAD_IMAGE,
            "versions": json.loads((REPO / "docker/tcad/versions.json").read_bytes()),
        },
    }
    res = subprocess.run(
        ["git", "-C", "third_party/gplugins", "rev-parse", "HEAD"],
        cwd=REPO, capture_output=True, text=True, check=True,
    )  # fmt: skip
    assert prov["gplugins_commit"] == res.stdout.strip()
    # no run date and no host path; the versions are the committed versions.json files (the
    # dev image's records its upstream sources' commit dates, which are inputs, not run dates)
    text = json.dumps({k: v for k, v in prov.items() if k != "images"}).lower()
    assert "date" not in text and str(REPO).lower() not in text
    assert str(REPO).lower() not in json.dumps(prov).lower()


def test_provenance_records_calibration(tmp_path, monkeypatch):
    values = {"t_ox_eff_nm": 15.9, "n_ch_cm3": 2.0e17, "dv_fb_v": 0.05}
    calib = tmp_path / "nfet_05v0.json"
    calibration.write(calib, "nfet_05v0", values)
    monkeypatch.setattr(tcad, "calibration_file", lambda d, root=None: tmp_path / f"{d}.json")
    prov = tcad.provenance(("nfet_05v0",), images={"moscap1d": "dev"}, generator=CALIBRATE_MAIN)
    assert prov["calibration"] == {
        "nfet_05v0": {
            "file_sha256": hashlib.sha256(calib.read_bytes()).hexdigest(),
            "param_sha256": calibration.param_sha256(values),
        }
    }
    tree = tmp_path / "tree"
    (tree / "nfet_05v0" / "calibrated").mkdir(parents=True)
    (tree / "pfet_05v0" / "start").mkdir(parents=True)
    assert tcad.calibrated_devices(tree) == ("nfet_05v0",)
    # a validation tree: every device validated there used its calibration, recognised by the
    # validation result's content (it records the calibration file's sha256), whatever the
    # tree's directory is called
    validated = json.dumps({"calibration_file_sha256": "0" * 64, "device": "pfet_05v0"})
    for name in ("validation", "elsewhere"):
        val = tmp_path / name
        val.mkdir()
        (val / "pfet_05v0.json").write_text(validated, encoding="utf-8")
        for other in ("provenance.json", "notes.json"):
            (val / other).write_text(validated, encoding="utf-8")
        (val / "nfet_05v0.json").write_text("{}", encoding="utf-8")
        assert tcad.calibrated_devices(val) == ("pfet_05v0",), name
    # the calibration tree itself was computed from the start values: its <device>.json is a
    # calibration file (schema, device, values); the sha256 is only in <device>.result.json
    cal = tmp_path / "calibration"
    cal.mkdir()
    calibration.write(cal / "pfet_05v0.json", "pfet_05v0", values)
    (cal / "pfet_05v0.result.json").write_text(validated, encoding="utf-8")
    assert tcad.calibrated_devices(cal) == ()


@pytest.mark.parametrize(
    ("outputs", "match"),
    [
        ({"status --porcelain": " M gplugins/devsim/cv.py\n"}, "local changes"),
        (
            {
                "ls-tree HEAD third_party/gplugins": "160000 commit "
                + "b" * 40
                + "\tthird_party/gplugins\n"
            },
            "pins",
        ),
        ({"ls-tree HEAD third_party/gplugins": ""}, "not a gitlink"),
    ],
)
def test_provenance_refuses_a_dirty_or_unpinned_plugin(monkeypatch, outputs, match):
    def fake_git(args, cwd):
        key = " ".join(args)
        if key in outputs:
            return outputs[key]
        if key == "rev-parse HEAD":
            return "a" * 40 + "\n"
        if key == "status --porcelain":
            return ""
        if key.startswith("ls-tree"):
            return "160000 commit " + "a" * 40 + "\tthird_party/gplugins\n"
        raise AssertionError(key)

    monkeypatch.setattr(tcad, "_git", fake_git)
    with pytest.raises(tcad.ProvenanceError, match=match):
        tcad.gplugins_commit()


def _tree_roots(results: Path) -> list[Path]:
    """Every TCAD tree root under ``results/tcad*/``, at any depth (the renders plan's
    ``tcad/meshes/{stable,dev}`` are two levels down): each directory holding a
    ``provenance.json`` that is not inside another tree root."""
    found = sorted(p.parent for p in results.glob("tcad*/**/" + PROVENANCE_NAME))
    return [r for r in found if not any(o != r and o in r.parents for o in found)]


def _committed_tree_roots() -> list[Path]:
    """Every committed TCAD tree root (:func:`_tree_roots` of ``results/``)."""
    return _tree_roots(RESULTS)


def _key(root: Path, results: Path = RESULTS) -> str:
    return root.relative_to(results).as_posix()


def _unregistered_dirs(results: Path, trees) -> list[str]:
    """The directories under ``results/tcad*/`` that are neither a registered tree nor on the
    way to one (``tcad/meshes`` is on the way to ``tcad/meshes/stable``), as tree keys."""
    out = []
    todo = [p for top in sorted(results.glob("tcad*")) for p in sorted(top.iterdir()) if p.is_dir()]
    while todo:
        p = todo.pop()
        key = _key(p, results)
        if key in trees:
            continue
        if any(t.startswith(key + "/") for t in trees):
            todo += [c for c in sorted(p.iterdir()) if c.is_dir()]
            continue
        out.append(key)
    return sorted(out)


def test_tree_root_helpers_handle_nested_roots(tmp_path):
    """The helpers find tree roots at any depth (renders plan Task R0: tcad/meshes/stable and
    tcad/meshes/dev), and flag a directory that is neither a tree nor on the way to one."""
    results = tmp_path / "results"
    for rel in ("tcad/moscap1d", "tcad/meshes/stable", "tcad/meshes/dev", "tcad-charon/moscap1d"):
        (results / rel / "nfet_05v0").mkdir(parents=True)
        (results / rel / PROVENANCE_NAME).write_text("{}", encoding="utf-8")
    # a provenance.json inside a tree root is not another root
    (results / "tcad/moscap1d/nfet_05v0" / PROVENANCE_NAME).write_text("{}", encoding="utf-8")
    (results / "tcad/stray").mkdir()
    (results / "tcad/meshes/other").mkdir()
    assert sorted(_key(r, results) for r in _tree_roots(results)) == [
        "tcad-charon/moscap1d", "tcad/meshes/dev", "tcad/meshes/stable", "tcad/moscap1d",
    ]  # fmt: skip
    trees = {"tcad/moscap1d", "tcad/meshes/stable", "tcad/meshes/dev", "tcad-charon/moscap1d"}
    assert _unregistered_dirs(results, trees) == ["tcad/meshes/other", "tcad/stray"]
    assert _unregistered_dirs(results, trees | {"tcad/stray", "tcad/meshes/other"}) == []


def test_registry_trees_cover_every_committed_root():
    """Both directions: every committed TCAD tree root (under results/tcad*/, at any depth) is a
    tree of the registry and names the registry's writer, and every registry tree is a committed
    root (a row whose results are not committed yet is added with them). Every directory under
    results/tcad*/ is a tree or on the way to one. (The renders tree has its own section and
    tests, renders plan.)"""
    roots = _committed_tree_roots()
    assert {_key(r) for r in roots} == set(tcad.TREE_GENERATORS)
    assert set(tcad.TREE_GENERATORS) == set(WRITERS)
    assert not _unregistered_dirs(RESULTS, tcad.TREE_GENERATORS), "not registry trees"
    for root in roots:
        committed = json.loads((root / PROVENANCE_NAME).read_bytes())
        assert committed["generator"] == tcad.TREE_GENERATORS[_key(root)], _key(root)


def test_committed_tree_roots_are_known():
    roots = _committed_tree_roots()
    assert roots, "no committed TCAD tree root"
    layout = {f"tcad/{name}" for name in TREE_ROOTS}
    assert {_key(p) for p in roots if TCAD_RESULTS in p.parents} <= layout
    assert not _unregistered_dirs(RESULTS, layout | {k for k in tcad.TREE_GENERATORS}), (
        "results/tcad* holds a directory that is not a tree root of the layout"
    )


# The calibration, validation and corner trees are computed with the 1D model (Tasks 12, 16a).
MODEL_KINDS = {"calibration": ["moscap1d"], "validation": ["moscap1d"], "corners": ["moscap1d"]}


def _result_kinds(root: Path) -> list[str]:
    """The result kinds (``moscap1d``, ``moscap2d``) a committed tree root holds: itself,
    (meshconv) its ``moscap<n>d`` subtrees, or (calibration, validation) the 1D model's."""
    if root.name in tcad.RESULTS_IMAGE:
        return [root.name]
    if root.name in MODEL_KINDS:
        return MODEL_KINDS[root.name]
    return sorted(p.name for p in root.iterdir() if p.is_dir() and p.name in tcad.RESULTS_IMAGE)


def _expected_images(root: Path) -> dict[str, str]:
    """The image name of each result kind of a committed tree root: RESULTS_IMAGE for the MOS
    capacitor kinds; for a reduced mesh artefact tree ``meshes/<image>``, ``<image>`` under the
    kind ``meshes`` (the image that made its source 2D jobs, in which the cut runs)."""
    if _key(root).startswith("tcad/meshes/"):
        return {"meshes": root.name}
    if _key(root) == "tcad/edgefit":
        # the poly length bias fit runs on the host from committed files; no image makes it
        return {}
    kinds = _result_kinds(root)
    assert kinds, root
    return {k: tcad.RESULTS_IMAGE[k] for k in kinds}


def test_committed_results_come_from_the_results_image():
    """Each committed result kind was made by its image of RESULTS_IMAGE: 1D on dev HEAD, 2D on
    the stable image (docs/reproduce/image.md, "Which image makes which results"). A reduced
    mesh artefact tree is cut in the image its tree is named after, which made its 2D jobs."""
    for root in _committed_tree_roots():
        committed = json.loads((root / PROVENANCE_NAME).read_bytes())
        assert {k: v["name"] for k, v in committed["images"].items()} == _expected_images(root), (
            f"{root.relative_to(REPO)}: {REGENERATE}"
        )


def test_meshes_tree_is_cut_in_the_image_of_its_source_jobs():
    """results/tcad/meshes/<image>: its artefacts' 2D jobs were made on <image> (the moscap2d
    tree's recorded image), and the tree records <image> with the pinned reference."""
    roots = [r for r in _committed_tree_roots() if _key(r).startswith("tcad/meshes/")]
    assert roots, "no committed reduced mesh artefact tree"
    source = json.loads((TCAD_RESULTS / "moscap2d" / PROVENANCE_NAME).read_bytes())
    for root in roots:
        committed = json.loads((root / PROVENANCE_NAME).read_bytes())
        assert source["images"]["moscap2d"]["name"] == root.name
        assert committed["images"]["meshes"]["ref"] == tcad.image_ref(root.name)


def test_committed_tcad_provenance_current():
    for root in _committed_tree_roots():
        committed = json.loads((root / PROVENANCE_NAME).read_bytes())
        writer = WRITERS[_key(root)]
        assert committed.get("generator") == writer, (
            f"{root.relative_to(REPO)}/provenance.json names generator "
            f"{committed.get('generator')!r}, not its writer {writer}; {REGENERATE}"
        )
        current = tcad.tree_provenance(
            root, _expected_images(root), generator=writer,
            inputs=tcad.INPUT_TREES.get(_key(root), ()),
        )  # fmt: skip
        assert committed == current, (
            f"{root.relative_to(REPO)}/provenance.json differs from what the generator would "
            f"write ({sorted(k for k in current if committed.get(k) != current[k])}); {REGENERATE}"
        )


# The result trees each tree's entry point reads, and where (issue #188). The MOS capacitor
# trees and the mesh artefacts read one file of each input folder and record no inputs digest;
# the #192 tests at the end of this file tie their records to those files.
READS = {
    "tcad/calibration": {
        # cv.load_curve: the five-corner ngspice Cgg-Vg curves it fits (cv.SPICE_ROOT)
        "spice/ngspice",
        # meshconv.selected_spec(device, 1): the selected 1D mesh
        "tcad/meshconv/moscap1d",
    },
    "tcad/validation": {
        "spice/ngspice", "tcad/meshconv/moscap1d",
        # cv.load_frozen: the committed calibration (cv.CALIBRATION_ROOT)
        "tcad/calibration",
        # cv.devsim_2d_results: the calibrated 2D cells (cv.MOSCAP2D_ROOT)
        "tcad/moscap2d/nfet_05v0/calibrated", "tcad/moscap2d/pfet_05v0/calibrated",
        # cv._two_d through edgefit.apply: the committed poly length bias fit (plan Task E3)
        "tcad/edgefit",
    },
    "tcad/corners": {"spice/ngspice", "tcad/meshconv/moscap1d", "tcad/calibration"},
}  # fmt: skip


def test_input_trees_are_what_the_code_reads():
    """The registry's input_trees rows are READS, and READS names the roots the code reads."""
    from gf180tcad.calibrate import cv
    from gf180tcad.tcad import meshconv

    assert {t: set(p) for t, p in tcad.INPUT_TREES.items()} == READS
    assert cv.SPICE_ROOT == RESULTS / "spice"
    assert cv.CALIBRATION_ROOT == TCAD_RESULTS / "calibration"
    assert cv.MOSCAP2D_ROOT == TCAD_RESULTS / "moscap2d"
    assert meshconv.job_dir(TCAD_RESULTS / "meshconv", "nfet_05v0", 1) == (
        TCAD_RESULTS / "meshconv" / "moscap1d" / "nfet_05v0"
    )
    assert {p.name for p in (RESULTS / "spice" / "ngspice").iterdir()} >= {"typical", "ff", "ss"}
    for device in tcad.process.DEVICES:
        assert (TCAD_RESULTS / "moscap2d" / device / "calibrated").is_dir()


def test_committed_trees_record_their_committed_inputs():
    """Each tree with input trees records, under ``inputs``, the digest of each one's entries in
    results/MANIFEST.sha256: a regenerated input tree fails here until the tree is regenerated
    from it."""
    entries = manifest._load(RESULTS / "MANIFEST.sha256")
    for tree, prefixes in tcad.INPUT_TREES.items():
        committed = json.loads((RESULTS / tree / PROVENANCE_NAME).read_bytes())
        want = {p: treedigest.prefix_digest(entries, p) for p in prefixes}
        assert committed.get("inputs") == want, (
            f"results/{tree}/provenance.json records other input trees than the committed ones; "
            f"regenerate it ({REGENERATE})"
        )
    # the trees that read no other result tree record none
    for root in _committed_tree_roots():
        if _key(root) not in tcad.INPUT_TREES:
            assert "inputs" not in json.loads((root / PROVENANCE_NAME).read_bytes()), root


def _tree(tmp_path: Path) -> Path:
    results = tmp_path / "results"
    for rel, text in {
        "a/x/one.csv": "1", "a/x/" + PROVENANCE_NAME: "{}", "a/y/two.csv": "2",
        "a/y/mesh.msh": "big", PROVENANCE_NAME: "{}", "b/three.csv": "3",
    }.items():  # fmt: skip
        (results / rel).parent.mkdir(parents=True, exist_ok=True)
        (results / rel).write_text(text, encoding="utf-8")
    return results


def test_tree_digest_is_the_manifest_digest(tmp_path):
    """On disk and from the manifest the digest is the same; it leaves out every provenance.json
    and mesh.msh, and covers only the prefix."""
    results = _tree(tmp_path)
    manifest.update(results, results / "MANIFEST.sha256")
    entries = manifest._load(results / "MANIFEST.sha256")
    got = treedigest.tree_digest(results, "a")
    assert got == treedigest.prefix_digest(entries, "a")
    lines = "".join(f"{entries[r]}  {r}\n" for r in ("a/x/one.csv", "a/y/two.csv"))
    assert got == {"files": 2, "sha256": hashlib.sha256(lines.encode()).hexdigest()}


def test_tree_digest_moves_with_the_data_not_the_provenance(tmp_path):
    results = _tree(tmp_path)
    before = treedigest.tree_digest(results, "a")
    (results / "a" / "x" / PROVENANCE_NAME).write_text('{"generator_sha256": "x"}', "utf-8")
    (results / "b" / "three.csv").write_text("4", "utf-8")
    assert treedigest.tree_digest(results, "a") == before
    (results / "a" / "y" / "two.csv").write_text("5", "utf-8")
    assert treedigest.tree_digest(results, "a") != before


def test_tree_digest_refuses_an_empty_or_missing_tree(tmp_path):
    results = _tree(tmp_path)
    (results / "c").mkdir()
    with pytest.raises(ValueError, match="no file under c/"):
        treedigest.tree_digest(results, "c")
    with pytest.raises(NotADirectoryError):
        treedigest.tree_digest(results, "d")
    # "a" is not a prefix of "ab"
    (results / "ab").mkdir()
    (results / "ab" / "f.csv").write_text("6", "utf-8")
    assert treedigest.prefix_digest({"ab/f.csv": "0" * 64}, "ab")["files"] == 1
    with pytest.raises(ValueError):
        treedigest.prefix_digest({"ab/f.csv": "0" * 64}, "a")


def test_tree_provenance_records_inputs_only_when_given(tmp_path):
    root = tmp_path / "out"
    root.mkdir()
    bare = tcad.tree_provenance(root, {"moscap1d": "dev"}, generator=CALIBRATE_MAIN)
    assert "inputs" not in bare
    prov = tcad.tree_provenance(
        root, {"moscap1d": "dev"}, generator=CALIBRATE_MAIN, inputs=("tcad/calibration",)
    )
    assert prov["inputs"] == {
        "tcad/calibration": treedigest.tree_digest(RESULTS, "tcad/calibration")
    }
    assert {k: v for k, v in prov.items() if k != "inputs"} == bare


def test_manifest_covers_the_tcad_results():
    entries = manifest._load(RESULTS / "MANIFEST.sha256")
    for p in TCAD_RESULTS.rglob("*"):
        if p.is_file() and p.name != "mesh.msh":  # git-ignored; its sha256 is in cv.meta.json
            rel = p.relative_to(RESULTS).as_posix()
            assert entries.get(rel) == hashlib.sha256(p.read_bytes()).hexdigest(), (
                f"results/MANIFEST.sha256 does not match results/{rel}; run `make manifest`"
            )


# --- the inputs of the MOS capacitor trees (issue #192) ------------------------------------------
# results/tcad/moscap1d and moscap2d read two committed result trees, and record no ``inputs``
# digest of them: they read only one file of each. Every job records the mesh spec it used and
# the selected.json it came from (``mesh``, ``mesh_source``), and each tree root records the
# sha256 of every calibration file it applied. These tests tie those records to the committed
# input files, so a job made from another mesh selection or another calibration fails here.
# (results/tcad/meshes/stable, the third tree of #192, is tied to its source jobs by
# tests/test_meshcut.py::test_committed_artefacts_match_their_jobs.)
_JOB_META = {"moscap1d": "per_area.meta.json", "moscap2d": "cv.meta.json"}


def _committed_jobs(kind: str):
    return sorted((RESULTS / "tcad" / kind).rglob(_JOB_META[kind]))


@pytest.mark.parametrize("kind", sorted(_JOB_META))
def test_every_committed_job_used_the_committed_mesh_selection(kind):
    from gf180tcad.tcad import meshconv

    dim = int(kind[len("moscap")])
    jobs = _committed_jobs(kind)
    assert jobs, kind
    for meta_path in jobs:
        meta = json.loads(meta_path.read_bytes())
        device = meta_path.relative_to(RESULTS / "tcad" / kind).parts[0]
        source = f"results/tcad/meshconv/moscap{dim}d/{device}/selected.json"
        assert meta["mesh_source"] == source, meta_path
        assert meta["mesh"] == meshconv.selected_spec(device, dim).as_dict(), meta_path


@pytest.mark.parametrize("kind", sorted(_JOB_META))
def test_committed_tree_applied_the_committed_calibration(kind):
    prov = json.loads((RESULTS / "tcad" / kind / PROVENANCE_NAME).read_bytes())
    assert prov["calibration"], kind
    for device, rec in prov["calibration"].items():
        cal = calibration.read(tcad.calibration_file(device), device)
        assert rec["file_sha256"] == calibration.sha256_file(tcad.calibration_file(device)), device
        assert rec["param_sha256"] == calibration.param_sha256(cal), device
    calibrated = [p for p in _committed_jobs(kind) if "calibrated" in p.parts]
    assert calibrated, kind
    for meta_path in calibrated:
        device = meta_path.relative_to(RESULTS / "tcad" / kind).parts[0]
        recorded = set(_values_of(json.loads(meta_path.read_bytes()), "calibration_sha256"))
        assert recorded == {prov["calibration"][device]["file_sha256"]}, meta_path
    for meta_path in _committed_jobs(kind):
        if "start" in meta_path.parts:  # a start job applies no calibration
            assert not list(_values_of(json.loads(meta_path.read_bytes()), "calibration_sha256"))


def test_every_calibrated_2d_job_used_the_committed_edge_fit():
    """A calibrated 2D job applies the committed edge fit of its device when there is one
    (gf180tcad.tcad.edgefit.apply) and records it as ``edge_fit``; without one it records none."""
    from gf180tcad.tcad import edgefit, process

    jobs = [p for p in _committed_jobs("moscap2d") if "calibrated" in p.parts]
    assert jobs
    for meta_path in jobs:
        device = meta_path.relative_to(RESULTS / "tcad" / "moscap2d").parts[0]
        want = edgefit.apply(process.load(device))[1]
        assert json.loads(meta_path.read_bytes()).get("edge_fit") == want, meta_path


def test_tested_reads_figure_names_what_the_jobs_record():
    """The registry's ``tested_reads`` (drawn on the reproduce page) names each job's
    mesh-convergence folder and the calibration folder."""
    reads = {k: tuple(v) for k, v in tcad._REGISTRY["tested_reads"].items()}
    for kind in _JOB_META:
        assert "tcad/calibration" in reads[f"tcad/{kind}"]
        for meta_path in _committed_jobs(kind):
            src = json.loads(meta_path.read_bytes())["mesh_source"]
            assert src.removeprefix("results/").rsplit("/", 2)[0] in reads[f"tcad/{kind}"], src
    assert reads == {
        "tcad/meshes/stable": ("tcad/moscap2d",),
        "tcad/moscap1d": ("tcad/calibration", "tcad/meshconv/moscap1d"),
        "tcad/moscap2d": ("tcad/calibration", "tcad/edgefit", "tcad/meshconv/moscap2d"),
    }


def _values_of(obj, key: str):
    """Every value of ``key`` anywhere in the JSON ``obj``."""
    if isinstance(obj, dict):
        for k, v in obj.items():
            if k == key:
                yield v
            yield from _values_of(v, key)
    elif isinstance(obj, list):
        for v in obj:
            yield from _values_of(v, key)
