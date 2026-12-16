# SPDX-License-Identifier: Apache-2.0
"""GitHub Actions hygiene: pinned actions, minimal permissions, timeouts, one uv version.

Checked by line patterns, except the CI split of the test suite, which reads ci.yml with a YAML
parser (issue #270). ``image.yml`` grants ``packages: write`` to its
build-push job only, below the workflow-level ``contents: read``.
"""

import re
import shlex
import subprocess
import sys
from pathlib import Path

import pytest
import yaml

ROOT = Path(__file__).resolve().parents[1]
WORKFLOWS = ROOT / ".github" / "workflows"
CHECKED = ("ci.yml", "crosscheck.yml", "linkcheck.yml", "image.yml")
USES = re.compile(r"^\s*-?\s*uses:\s*(\S+)(.*)$")
PINNED = re.compile(r"^[\w.-]+/[\w.-]+(/[\w./-]+)?@[0-9a-f]{40}$")
COMMENT = re.compile(r"^\s+# v\d+\.\d+\.\d+$")


def _lines(name: str) -> list[str]:
    return (WORKFLOWS / name).read_text(encoding="utf-8").splitlines()


def _jobs(lines: list[str]) -> dict[str, list[str]]:
    start = lines.index("jobs:")
    jobs: dict[str, list[str]] = {}
    current = None
    for line in lines[start + 1 :]:
        if line and not line.startswith(" "):
            break
        m = re.match(r"^  ([\w-]+):\s*$", line)
        if m:
            current = jobs.setdefault(m.group(1), [])
        elif current is not None:
            current.append(line)
    return jobs


@pytest.mark.parametrize("name", CHECKED)
def test_every_action_is_pinned_to_a_commit_with_its_version(name):
    uses = [USES.match(ln) for ln in _lines(name)]
    uses = [m for m in uses if m]
    assert uses, f"{name} uses no actions?"
    for m in uses:
        ref, rest = m.group(1), m.group(2)
        assert PINNED.match(ref), f"{name}: {ref} is not pinned to a full commit SHA"
        assert COMMENT.match(rest), f"{name}: {ref} lacks a '# vX.Y.Z' comment"


@pytest.mark.parametrize("name", CHECKED)
def test_minimal_permissions(name):
    lines = _lines(name)
    i = lines.index("permissions:")
    assert lines[i + 1] == "  contents: read"
    assert not lines[i + 2].startswith("  "), f"{name}: more permissions than contents: read"


@pytest.mark.parametrize("name", CHECKED)
def test_every_job_has_a_timeout(name):
    jobs = _jobs(_lines(name))
    assert jobs
    for job, body in jobs.items():
        # a number, or a matrix entry's own limit with a numeric default
        limit = r"(\d+|\$\{\{ matrix\.timeout \|\| \d+ \}\})"
        assert any(re.match(rf"^    timeout-minutes: {limit}$", ln) for ln in body), (
            f"{name}: job {job} has no timeout-minutes"
        )


def test_docs_job_installs_from_the_lock_file():
    body = _jobs(_lines("ci.yml"))["docs"]
    runs = [ln for ln in body if "uv run" in ln or "uv sync" in ln]
    assert runs and all("--locked" in ln for ln in runs)


def _ci_uv_versions() -> set[str]:
    out = set()
    for name in CHECKED:
        lines = _lines(name)
        for i, ln in enumerate(lines):
            if "astral-sh/setup-uv@" in ln:
                m = re.match(r'^\s+version: "([^"]+)"$', lines[i + 2])
                assert lines[i + 1].strip() == "with:" and m, f"{name}: setup-uv has no version"
                out.add(m.group(1))
    return out


def test_one_uv_version_for_ci_and_read_the_docs():
    versions = _ci_uv_versions()
    assert len(versions) == 1, versions
    (uv,) = versions
    rtd = (ROOT / ".readthedocs.yaml").read_text(encoding="utf-8")
    assert "uv latest" not in rtd
    assert f"asdf install uv {uv}" in rtd and f"asdf global uv {uv}" in rtd


def test_crosscheck_runs_the_sandbox_card_fidelity_test():
    """The card-line test of the process files needs Docker; crosscheck has the sandbox."""
    lines = _lines("crosscheck.yml")
    runs = [ln for ln in lines if "pytest" in ln]
    assert any(
        "uv run --locked pytest -m sandbox tests/tcad/test_process.py" in ln for ln in runs
    ), runs
    paths = {ln.strip() for ln in lines[: lines.index("  schedule:")]}
    assert {'- "data/process/**"', '- "tests/tcad/**"'} <= paths
    # after the sandbox is set up and the image is pulled
    i = next(i for i, ln in enumerate(lines) if "pytest -m sandbox" in ln)
    assert lines.index("      - name: Pull docker/IMAGE by digest") < i
    assert lines.index("      - run: uv sync --locked") < i


def test_crosscheck_sandbox_check_waits_for_the_slice():
    """The sandbox check polls for the slice (0.5 s, up to 20 s) instead of a fixed sleep."""
    text = "\n".join(_lines("crosscheck.yml"))
    start = text.index("name: Sandbox check")
    step = text[start : text.index("      - name:", start + 1)]
    assert "          sleep 3\n" not in step
    assert "; sleep 30' \\\n" in step  # the container outlives the 20 s wait
    assert "for _ in $(seq 40); do" in step and "sleep 0.5" in step
    assert "systemctl show gf180-tcad.slice -p ActiveState --value" in step
    assert 'compgen -G "$slice/docker-*.scope"' in step
    assert "gf180-tcad.slice is not active 20 s after the container started" in step
    # the assertions stay as strict
    assert "'^slice memory.max=137438953472 memory.swap.max=0 pids.max=32768$'" in step
    assert "'^memory.max=4294967296$'" in step


def test_crosscheck_tcad_job():
    """crosscheck-tcad: submodule checkout, image by digest, temporary tree root, --kind tcad."""
    lines = _lines("crosscheck.yml")
    body = _jobs(lines)["crosscheck-tcad"]
    text = "\n".join(body)
    assert "          submodules: true" in body
    # the images the subset's jobs run in, pulled by digest
    assert "tools/crosscheck-tcad-run tests/crosscheck_tcad_subset.txt \\" in text
    assert "--images" in text and "*@sha256:*" in text and 'docker pull --quiet "$image"' in text
    assert 'echo "OUT=$RUNNER_TEMP/crosscheck-tcad/tcad"' in text
    assert '--out "$OUT"' in text and "--out results" not in text
    assert (
        'verify-subset "$OUT" --kind tcad \\\n'
        "            --against results/MANIFEST.sha256 --prefix tcad/ "
        "--subset tests/crosscheck_tcad_subset.txt"
    ) in text
    # order: uv, then the image, then the jobs, then the comparison
    steps = [ln for ln in body if ln.startswith("      - ")]
    order = [
        "      - run: uv sync --locked",
        "      - name: Pull the TCAD image of the subset's jobs by digest",
        "      - name: Regenerate the TCAD subset (temporary --out tree root, never results/tcad)",
        "      - name: verify-subset --kind tcad against results/MANIFEST.sha256",
    ]
    assert [steps.index(s) for s in order] == sorted(steps.index(s) for s in order)
    paths = {ln.strip() for ln in lines[: lines.index("  schedule:")]}
    assert {
        f'- "{p}"'
        for p in (
            "third_party/**", "data/process/**", "docker/TCAD_IMAGE", "docker/TCAD_DEV_IMAGE",
            "src/gf180tcad/tcad/**", "results/tcad/**", "tests/crosscheck_tcad_subset.txt",
        )
    } <= paths  # fmt: skip


def _ci() -> dict:
    """ci.yml, parsed. PyYAML reads ``on:`` as the boolean key True; nothing here reads it."""
    return yaml.safe_load((WORKFLOWS / "ci.yml").read_text(encoding="utf-8"))


def _pytest_run(job: dict) -> list[str]:
    """The words of ``job``'s one ``uv run pytest`` step."""
    (run,) = [
        st["run"] for st in job["steps"] if str(st.get("run", "")).startswith("uv run pytest")
    ]
    return shlex.split(run)


def _collected(args: list[str]) -> list[str]:
    """The node ids ``pytest -m "not sandbox"`` collects for ``args``."""
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         "-m", "not sandbox", *args],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return [ln for ln in res.stdout.splitlines() if "::" in ln and not ln.startswith(" ")]


def test_docs_tests_and_lint_test_run_the_whole_suite_once():
    """CI splits the non-sandbox suite over lint-test and the docs-tests matrix (issue #267).
    Collected as each job runs it, the selections are the whole suite, each test once: no
    test is dropped and none runs twice. ci.yml is read with a YAML parser (issue #270), so no
    spelling of a key hides a condition, a filter or a matrix dimension: neither job nor any of
    its steps has ``if`` or ``continue-on-error``, no ``env`` at any level sets
    ``PYTEST_ADDOPTS``, the matrix has the one key ``tests``, and each pytest command is the
    expected options followed by its selection."""
    ci = _ci()
    assert "PYTEST_ADDOPTS" not in (ci.get("env") or {})
    jobs = ci["jobs"]
    for name in ("lint-test", "docs-tests"):
        job = jobs[name]
        assert not {"if", "continue-on-error"} & job.keys(), name
        assert "PYTEST_ADDOPTS" not in (job.get("env") or {}), name
        for st in job["steps"]:
            assert not {"if", "continue-on-error"} & st.keys(), (name, st)
            assert "PYTEST_ADDOPTS" not in (st.get("env") or {}), (name, st)
    opts = ["uv", "run", "pytest", "-m", "not sandbox", "-rs", "-v", "--durations=30"]
    lint = _pytest_run(jobs["lint-test"])
    ignored = lint[len(opts) :]
    assert lint[: len(opts)] == opts and ignored, lint
    assert all(w.startswith("--ignore=") for w in ignored), lint
    docs_job = jobs["docs-tests"]
    assert _pytest_run(docs_job) == [*opts, "${{", "matrix.tests", "}}"]
    matrix = docs_job["strategy"]["matrix"]
    assert list(matrix) == ["tests"], f"docs-tests matrix keys other than tests: {list(matrix)}"
    entries = matrix["tests"]
    assert entries and all(isinstance(e, str) for e in entries), entries
    files = {w.split("::")[0] for e in entries for w in e.split() if w.startswith("tests/")}
    assert {w.removeprefix("--ignore=") for w in ignored} == files
    parts = [_collected(ignored)] + [_collected(e.split()) for e in entries]
    together = [n for p in parts for n in p]
    assert len(together) == len(set(together)), "a test runs in two jobs"
    assert sorted(together) == sorted(_collected([])), "the jobs do not cover the suite"


def test_lint_test_lints_with_make_lint():
    """CI lints with the same `make lint` that a contributor runs by hand."""
    body = _jobs(_lines("ci.yml"))["lint-test"]
    assert "      - run: make lint" in body
    assert not [ln for ln in body if "ruff" in ln and "run:" in ln], "ruff outside make lint"


@pytest.mark.parametrize("name", ["ci.yml", "linkcheck.yml", "image.yml"])
def test_superseded_pull_request_runs_are_cancelled_and_others_never(name):
    """Per-ref groups on pull requests; per-commit groups otherwise (no pending run is dropped)."""
    lines = [ln for ln in _lines(name) if not ln.lstrip().startswith("#")]
    i = lines.index("concurrency:")
    prefix = name.removesuffix(".yml")
    assert lines[i + 1 : i + 3] == [
        f"  group: {prefix}-${{{{ github.event_name == 'pull_request' && github.ref || github.sha }}}}",
        "  cancel-in-progress: ${{ github.event_name == 'pull_request' }}",
    ]


def _linkcheck_text() -> str:
    return "\n".join(_lines("linkcheck.yml"))


def test_linkcheck_steps_run_the_tested_script_not_inline_shell():
    """The status handling, the number check and the README/CONTRIBUTING link check live in
    tools/linkcheck_report.py (unit-tested in tests/test_linkcheck_report.py), so the workflow
    carries no jq, gh loop, heredoc or inline python for them (issue #136)."""
    text = _linkcheck_text()
    assert "tools/linkcheck_report.py report --status" in text
    assert "tools/linkcheck_report.py numbers --repo" in text
    assert "tools/linkcheck_report.py fetch-state" in text
    assert "tools/linkcheck_report.py urls README.md CONTRIBUTING.md $STATE_ARGS" in text
    assert "jq " not in text
    assert "gh api" not in text
    assert "<<" not in text and "urllib" not in text
    assert not re.search(r"python -(\s|$)", text, re.MULTILINE)  # a script read from stdin


def test_linkcheck_uploads_the_counts_after_every_step_that_writes_them():
    """The README link check adds its timeouts to the state file, so the upload comes after it."""
    text = _linkcheck_text()
    assert text.index("linkcheck_report.py urls") < text.index("name: linkcheck-timeouts")
    assert text.index("linkcheck_report.py report") < text.index("name: linkcheck-timeouts")


def test_linkcheck_keeps_timeout_counts_only_on_scheduled_runs():
    lines = _lines("linkcheck.yml")
    text = "\n".join(lines)
    # The counts are read, written and uploaded only when the event is "schedule".
    assert "github.event_name == 'schedule' && '--previous " in text
    assert "if: github.event_name == 'schedule'" in text
    assert "if: always() && github.event_name == 'schedule'" in text
    assert "name: linkcheck-timeouts" in text  # tools/linkcheck_report.py ARTIFACT
    # Reading the previous run's artifact needs actions: read, granted to the job only.
    job = "\n".join(_jobs(lines)["linkcheck"])
    assert "      contents: read\n      actions: read\n" in job
    assert "actions: read" not in text.split("jobs:")[0]
