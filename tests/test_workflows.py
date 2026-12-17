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
CHECKED = ("ci.yml", "crosscheck.yml", "linkcheck.yml", "image.yml", "ci-cost.yml")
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
    """The sandbox check first waits for the container to start (its first output line, up to
    600 s, #277), then polls for the slice (0.5 s, up to 20 s) instead of a fixed sleep."""
    text = "\n".join(_lines("crosscheck.yml"))
    start = text.index("name: Sandbox check")
    step = text[start : text.index("      - name:", start + 1)]
    assert "          sleep 3\n" not in step
    assert "; sleep 30' \\\n" in step  # the container outlives the 20 s wait
    assert "for _ in $(seq 40); do" in step and "sleep 0.5" in step
    # the 20 s count starts once the container runs, not when sandbox-run is launched (#277):
    # the start wait's own loop breaks on the container's first line, stops when sandbox-run
    # exits, and sleeps between tries; it comes before the slice poll
    start = step.index("for _ in $(seq 1200); do")
    loop = step[start : step.index("          done\n", start)]
    assert start < step.index("for _ in $(seq 40); do")
    assert (
        "if [ -f \"$LOGS/sandbox-check.txt\" ] && grep -q '^memory.max=' "
        '"$LOGS/sandbox-check.txt"; then break; fi' in loop
    )
    assert '[ -d "/proc/$pid" ] || break' in loop and "sleep 0.5" in loop
    # the wait times and each way it can end are in the log, and sandbox-run's output is printed
    # before its exit status can stop the step
    assert "the sandbox container started $((SECONDS - t0)) s after sandbox-run" in step
    assert "the sandbox container did not start within 600 s" in step
    assert "sandbox-run exited after $((SECONDS - t0)) s before the container printed" in step
    assert "slice poll ended $((SECONDS - t1)) s after the start wait" in step
    # after the loop: started if the marker is there, else still running (timed out) or exited
    assert (
        "          if grep -q '^memory.max=' \"$LOGS/sandbox-check.txt\"; then\n"
        '            echo "the sandbox container started'
    ) in step
    assert (
        '          elif [ -d "/proc/$pid" ]; then\n'
        '            echo "::error::the sandbox container did not start within 600 s"'
    ) in step
    # sandbox-run's output is printed before its exit status stops the step, and a non-zero
    # status does stop it, even when the limits it printed are right
    cat = step.index('cat "$LOGS/sandbox-check.txt"')
    assert step.index('wait "$pid" || rc=$?') < cat
    rc_check = (
        '[ "$rc" = 0 ] || { echo "::error::sandbox-run exited with $rc (its output is above)"; '
        "exit 1; }"
    )
    assert rc_check in step and cat < step.index(rc_check)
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


def _collected(args: list[str]) -> list[str]:
    """The node ids ``pytest -m "not sandbox"`` collects for ``args``."""
    res = subprocess.run(
        [sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider",
         "-m", "not sandbox", *args],
        cwd=ROOT, capture_output=True, text=True, check=True,
    )  # fmt: skip
    return [ln for ln in res.stdout.splitlines() if "::" in ln and not ln.startswith(" ")]


# What the two test jobs and their steps may hold. A key outside these could narrow or skip the
# run unseen (needs, defaults, env on the job or the pytest step, if, continue-on-error,
# working-directory, shell). Widen them only for a key that cannot change which tests run.
# A job env stays out (#272): it reaches the pytest step, and the suite reads more than the
# pytest variables. CI='' makes tests/optional.py and tests/test_io.py skip what they fail on
# CI, and PYTHONOPTIMIZE drops asserts outside test modules.
_TEST_JOB_KEYS = {"name", "runs-on", "timeout-minutes", "permissions", "strategy", "steps"}
_STEP_KEYS = {"name", "id", "uses", "with", "run", "timeout-minutes"}
_PYTEST_STEP_ENV = {"lint-test": {"GH_TOKEN"}, "docs-tests": set()}
_STRATEGY_KEYS = {"fail-fast", "max-parallel", "matrix"}
# A test file or node id: no shell character can follow it into the step's script. A
# parametrize id in [...] may hold / . , + = @ % : ~ - as well; an id with a space or a
# shell-active character cannot be named and is moved with its whole test function (#272).
# [...] is also a bash glob of one character, so a word expands only if the checkout holds a
# file named <file>.py::<func> plus one character; none of the added characters adds another
# kind of expansion, and a word starts with tests/, so ~ never expands (review of #275).
_NODE = re.compile(r"^tests/[\w/.-]+\.py(::[\w.-]+(\[[\w/.,+=@%:~-]*\])?)*$")
_WIDEN = "widen the allowlist in tests/test_workflows.py only for a key that cannot drop tests"


def _selection(words: list[str]) -> list[str]:
    """``words`` checked to be ``--ignore=<file>``, ``--deselect <node id>`` or a node id, each
    a plain path (:data:`_NODE`); returned as given."""
    i = 0
    while i < len(words):
        w = words[i]
        if w == "--deselect":
            assert i + 1 < len(words) and _NODE.match(words[i + 1]), words
            i += 2
            continue
        assert _NODE.match(w.removeprefix("--ignore=")), (w, words)
        i += 1
    return words


def test_docs_tests_and_lint_test_run_the_whole_suite_once():
    """CI splits the non-sandbox suite over lint-test and the docs-tests matrix (issue #267).
    Collected as each job runs it, the selections are the whole suite, each test once: no
    test is dropped and none runs twice. ci.yml is read with a YAML parser (issue #270), so no
    spelling of a key hides anything, and the two jobs are held to an allowlist: job keys of
    :data:`_TEST_JOB_KEYS`, steps of :data:`_STEP_KEYS` (the pytest step may add ``env`` with
    GH_TOKEN only), no workflow ``defaults`` or ``env``, no PYTEST_ADDOPTS, PYTEST_PLUGINS or
    GITHUB_ENV anywhere in the file, exactly one pytest step in each of the two jobs and none
    elsewhere, the matrix key ``tests`` alone, and every selection word a plain test path,
    ``--ignore=`` or ``--deselect`` (:func:`_selection`), each ``--deselect`` naming a test
    that exists.

    Out of reach of this check: what ``make lint`` runs, a conftest.py that reads the CI
    environment, the code of any action a step ``uses``, and a deliberately disguised reference
    to GITHUB_ENV."""
    text = (WORKFLOWS / "ci.yml").read_text(encoding="utf-8")
    for word in ("PYTEST_ADDOPTS", "PYTEST_PLUGINS", "GITHUB_ENV"):
        assert word not in text, word
    ci = _ci()
    assert not {"defaults", "env"} & ci.keys(), list(ci)
    jobs = ci["jobs"]
    # Any run line that mentions pytest counts, even an echo: a stricter match would miss a
    # pytest invoked another way (python -m pytest, a script), which would run tests twice (#272).
    runs_pytest = {
        name: [st for st in job.get("steps", []) if "pytest" in str(st.get("run", ""))]
        for name, job in jobs.items()
    }
    assert {n: len(v) for n, v in runs_pytest.items() if v} == {"lint-test": 1, "docs-tests": 1}
    for name in ("lint-test", "docs-tests"):
        job = jobs[name]
        assert job.keys() <= _TEST_JOB_KEYS, (name, sorted(job.keys() - _TEST_JOB_KEYS), _WIDEN)
        for st in job["steps"]:
            extra = st.keys() - _STEP_KEYS
            if st in runs_pytest[name]:
                assert not extra - {"env"}, (name, sorted(extra), _WIDEN)
                assert set(st.get("env") or {}) == _PYTEST_STEP_ENV[name], (name, st)
            else:
                assert not extra - {"env"}, (name, sorted(extra), _WIDEN)
    assert "strategy" not in jobs["lint-test"]
    opts = ["uv", "run", "pytest", "-m", "not sandbox", "-rs", "-v", "--durations=30"]
    lint = shlex.split(runs_pytest["lint-test"][0]["run"])
    assert lint[: len(opts)] == opts, lint
    lint_sel = _selection(lint[len(opts) :])
    assert lint_sel, lint
    docs_job = jobs["docs-tests"]
    assert shlex.split(runs_pytest["docs-tests"][0]["run"]) == [*opts, "${{", "matrix.tests", "}}"]
    assert docs_job["strategy"].keys() <= _STRATEGY_KEYS, (docs_job["strategy"], _WIDEN)
    matrix = docs_job["strategy"]["matrix"]
    assert list(matrix) == ["tests"], f"docs-tests matrix keys other than tests: {list(matrix)}"
    entries = matrix["tests"]
    assert entries and all(isinstance(e, str) for e in entries), entries
    selections = [lint_sel] + [_selection(e.split()) for e in entries]
    full = _collected([])
    for sel in selections:  # a --deselect of a test that does not exist hides a typo
        for i, w in enumerate(sel):
            if w == "--deselect":
                assert sel[i + 1] in full, f"--deselect of no test: {sel[i + 1]}"
    parts = [_collected(sel) for sel in selections]
    together = [n for p in parts for n in p]
    assert len(together) == len(set(together)), "a test runs in two jobs"
    assert sorted(together) == sorted(full), "the jobs do not cover the suite"


def test_test_jobs_time_out_at_25_minutes():
    """lint-test and docs-tests stop at 25 minutes, twice their longest measured runs (issue
    #267), so the limit does not drift back to the 60 it was while the suite was split."""
    jobs = _ci()["jobs"]
    assert {n: jobs[n]["timeout-minutes"] for n in ("lint-test", "docs-tests")} == {
        "lint-test": 25,
        "docs-tests": 25,
    }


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
