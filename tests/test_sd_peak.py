# SPDX-License-Identifier: Apache-2.0
"""The source/drain peak recorder of issue #203 (experiments/sd-peak/run.py), without the
sandbox: its cases are the 2D test driver's, and it refuses a checkout with changes."""

import ast
import importlib.util
import subprocess

from gf180tcad.sandbox import REPO_ROOT

HERE = REPO_ROOT / "experiments" / "sd-peak"


def _run_module():
    spec = importlib.util.spec_from_file_location("sd_peak_run", HERE / "run.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _driver_cases() -> set[str]:
    """The keys of the driver's CASES literal, read without importing the driver (it needs the
    TCAD image's packages)."""
    tree = ast.parse((REPO_ROOT / "tests" / "tcad" / "moscap2d_driver.py").read_text("utf-8"))
    for node in tree.body:
        if isinstance(node, ast.Assign) and [t.id for t in node.targets] == ["CASES"]:
            return {k.value for k in node.value.keys if isinstance(k, ast.Constant)}
    raise AssertionError("no CASES in the driver")


def test_cases_are_the_drivers_source_drain_cases():
    run = _run_module()
    assert run.DRIVER == "tests/tcad/moscap2d_driver.py"
    assert set(run.CASES.values()) == {c for c in _driver_cases() if c.startswith("sd_")}
    assert set(run.CASES.values()) == {"sd_pfet_05v0_lmin", "sd_pfet_05v0_l2"}


def test_refuses_a_checkout_with_changes(tmp_path, monkeypatch, capsys):
    """With an uncommitted change it returns 2 and runs nothing."""
    run = _run_module()
    calls = []
    monkeypatch.setattr(run.sandbox, "run", lambda *a, **k: calls.append(a))
    real = subprocess.run

    def fake(cmd, **kw):
        if cmd[-2:] == ["status", "--porcelain"]:
            return subprocess.CompletedProcess(cmd, 0, " M tests/test_sd_peak.py\n", "")
        return real(cmd, **kw)

    monkeypatch.setattr(run.subprocess, "run", fake)
    assert run.main(tmp_path, ["lmin"]) == 2
    assert calls == []
    assert "uncommitted changes" in capsys.readouterr().err
