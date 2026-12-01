# SPDX-License-Identifier: Apache-2.0
"""The exact 1D Poisson-Boltzmann low-frequency C-V (gf180tcad.tcad.analytic).

Every hand value uses :data:`gf180tcad.tcad.process.CONSTANTS` on both sides. These tests run
on the host; the TCAD-against-analytic comparison is in tests/tcad/test_moscap1d.py.
"""

import dataclasses
import json
import math
import tomllib
from pathlib import Path

import pytest

from gf180tcad.tcad import analytic, process
from gf180tcad.tcad.moscap1d import stack_of
from gf180tcad.tcad.process import CONSTANTS

C = CONSTANTS
EPS_OX = 3.9
NFET = {"n_cm3": -1.7e17, "t_ox_nm": 15.2, "gate_doping": 1e20}
PFET = {"n_cm3": 1.7e17, "t_ox_nm": 15.6, "gate_doping": -3.6e19}
VG = tuple(round(-5 + 0.05 * i, 10) for i in range(201))


def _cap(case):
    return analytic.moscap(case["n_cm3"], case["t_ox_nm"], case["gate_doping"], eps_ox=EPS_OX)


def test_unit_conversion():
    assert analytic.F_PER_CM2_TO_FF_PER_UM2 == 1e7
    # 1 F/cm^2 = 1e15 fF / 1e8 um^2
    assert analytic.f_per_cm2_to_ff_per_um2(1.0) == 1e15 / 1e8


def test_cox_hand_value():
    cox = analytic.f_per_cm2_to_ff_per_um2(analytic.cox_f_per_cm2(15.2, EPS_OX))
    assert math.isclose(cox, 2.2718, rel_tol=1e-4)
    assert cox == 3.9 * 8.8541878128e-14 / 15.2e-7 * 1e7


@pytest.mark.parametrize(("case", "vfb"), [(NFET, -1.029), (PFET, 1.003)], ids=["nfet", "pfet"])
def test_boltzmann_flat_band(case, vfb):
    cap = _cap(case)
    assert round(cap.vfb_v, 3) == vfb
    ng, nb = abs(case["gate_doping"]), abs(case["n_cm3"])
    # -pol Vt ln(NGATE N / n_i^2) up to the exact (not N >> n_i) neutral densities
    pol = 1 if case["n_cm3"] < 0 else -1
    assert math.isclose(cap.vfb_v, -pol * C.vt_v * math.log(ng * nb / C.n_i_cm3**2), rel_tol=1e-12)


# The flat-band numbers of docs/limitations/index.md (the poly gate is Boltzmann): the
# Boltzmann flat band at the start and the calibrated body doping, the flat band with the gate's
# Fermi level placed by Fermi–Dirac statistics instead (issue #242), and the Fermi–Dirac minus
# Boltzmann gate level in mV. That offset is gf180tcad.explain.idealised.degenerate_offset at
# the gate doping, measured from the band edge with N_c (nfet) or N_v (pfet) of
# data/render/display.toml scaled to the simulations' temperature (dos_at_temperature); it
# moves the flat band away from zero, so it is independent of the body doping. Rounded as the
# page writes them.
CALIBRATION = Path(__file__).resolve().parents[2] / "results" / "tcad" / "calibration"
DISPLAY = Path(__file__).resolve().parents[2] / "data" / "render" / "display.toml"
FLAT_BAND = {
    # device: (Boltzmann start, Boltzmann calibrated, Fermi–Dirac start, offset in mV, DOS key)
    "nfet_05v0": (-1.029, -1.012, -1.060, 30.6, "nc_cm3"),
    "pfet_05v0": (1.003, 1.009, 1.013, 10.5, "nv_cm3"),
}


@pytest.mark.parametrize("device", FLAT_BAND)
def test_flat_band_numbers_of_the_limitations_page(device):
    from gf180tcad.explain import idealised

    want_start, want_cal, want_fd, want_offset_mv, dos_key = FLAT_BAND[device]
    cal = json.loads((CALIBRATION / f"{device}.result.json").read_text("utf-8"))
    base = stack_of(process.load(device))
    pol = 1 if base.polarity == "n" else -1
    dos = idealised.dos_at_temperature(
        tomllib.loads(DISPLAY.read_text("utf-8"))["silicon"][dos_key], C.t_k
    )
    offset = idealised.degenerate_offset(base.ngate_cm3, dos, C.vt_v)
    assert offset > 0  # Fermi–Dirac puts the level further past the band edge than Boltzmann
    assert round(1e3 * offset, 1) == want_offset_mv
    for which, want, fd_want in (
        ("start", want_start, want_fd),
        ("values", want_cal, None),
    ):
        s = dataclasses.replace(base, n_ch_cm3=cal[which]["n_ch_cm3"])
        vfb = analytic.moscap(s.body_net_cm3, s.t_ox_nm, s.gate_net_cm3, eps_ox=s.eps_ox).vfb_v
        assert round(vfb, 3) == want, (which, vfb)
        fd = vfb - pol * offset  # the n+ gate's higher level lowers V_fb; the p+ gate's raises it
        if fd_want is not None:
            assert round(fd, 3) == fd_want, fd
        assert abs(fd) > abs(vfb)
        # V_fb is the body's bulk potential minus the gate's, so the gate term (and the
        # Fermi–Dirac shift of it) is the same at any body doping, as the page says.
        split = (
            analytic.Semiconductor(s.body_net_cm3).bulk_potential_v
            - analytic.Semiconductor(s.gate_net_cm3).bulk_potential_v
        )
        assert math.isclose(vfb, split, rel_tol=1e-12), (which, vfb, split)
    assert cal["start"]["n_ch_cm3"] == 1.7e17


@pytest.mark.parametrize("case", [NFET, PFET], ids=["nfet", "pfet"])
def test_flat_band_is_the_debye_series(case):
    cap = _cap(case)
    p = cap.solve(cap.vfb_v)
    assert abs(p.psi_s) < 1e-12 and abs(p.psi_g) < 1e-12
    eps = C.eps_si * C.eps0_f_per_cm
    want = analytic.series(
        cap.cox_f_per_cm2, eps / cap.body.debye_length_cm, eps / cap.gate.debye_length_cm
    )
    assert math.isclose(p.c_f_per_cm2, want, rel_tol=1e-9)


def test_debye_length_hand_value():
    s = analytic.Semiconductor(-1.7e17)
    want = math.sqrt(C.eps_si * C.eps0_f_per_cm * C.vt_v / (C.q_c * 1.7e17))
    assert math.isclose(s.debye_length_cm, want, rel_tol=1e-12)  # n0 = n_i^2/N is negligible


@pytest.mark.parametrize("case", [NFET, PFET], ids=["nfet", "pfet"])
def test_capacitance_is_dq_dvg(case):
    """The series formula equals the numerical derivative of the solved gate charge."""
    cap = _cap(case)
    h = 1e-5
    for vg in (-5.0, -2.0, -1.2, -0.5, 0.0, 0.4, 1.0, 2.0, 5.0):
        qp = -cap.solve(vg + h).q_body_c_per_cm2
        qm = -cap.solve(vg - h).q_body_c_per_cm2
        assert math.isclose(cap.solve(vg).c_f_per_cm2, (qp - qm) / (2 * h), rel_tol=1e-6), vg


@pytest.mark.parametrize("case", [NFET, PFET], ids=["nfet", "pfet"])
def test_solved_to_1e12(case):
    cap = _cap(case)
    for vg in VG:
        p = cap.solve(vg)
        v, psi_g, q = cap.vg_of(p.psi_s)
        assert abs(v - vg) <= 1e-12 * max(1.0, abs(vg))
        # charge neutrality: the gate holds minus the body's charge
        assert math.isclose(cap.gate.charge(psi_g), -q, rel_tol=1e-12, abs_tol=1e-30)


def test_charge_function_series_matches_closed_form():
    s = analytic.Semiconductor(-1.7e17)
    for u in (9.99e-4, 1.001e-3, -9.99e-4, -1.001e-3):
        psi = u * C.vt_v
        assert math.isclose(s.charge(psi), s.charge(psi * (1 + 1e-9)), rel_tol=1e-6)
    assert s.charge(0.0) == 0.0
    assert s.charge(-0.1) > 0 > s.charge(0.1)  # p-body: holes accumulate at psi < 0


def test_potential_of_charge_inverts_charge():
    g = analytic.Semiconductor(1e20)
    for psi in (-0.3, -0.01, 1e-6, 0.02, 0.2):
        assert math.isclose(g.potential_of_charge(g.charge(psi)), psi, rel_tol=1e-9)


def test_mirror_symmetry():
    """n-body/p+ gate at vg equals p-body/n+ gate at -vg (same |N|, NGATE and t_ox)."""
    a = analytic.lf_cv_uniform(-1.7e17, 15.2, 1e20, VG, eps_ox=EPS_OX)
    b = analytic.lf_cv_uniform(1.7e17, 15.2, -1e20, [-v for v in VG], eps_ox=EPS_OX)
    for ca, cb in zip(a, b, strict=True):
        assert math.isclose(ca, cb, rel_tol=1e-12)


@pytest.mark.parametrize("case", [NFET, PFET], ids=["nfet", "pfet"])
def test_lf_curve_shape(case):
    cox = analytic.f_per_cm2_to_ff_per_um2(analytic.cox_f_per_cm2(case["t_ox_nm"], EPS_OX))
    c = analytic.lf_cv_uniform(
        case["n_cm3"], case["t_ox_nm"], case["gate_doping"], VG, eps_ox=EPS_OX
    )
    assert all(0 < x < cox for x in c)
    i = min(range(len(c)), key=c.__getitem__)
    # the LF minimum lies between flat band and strong inversion, and both ends recover
    assert 0.3 * cox < c[i] < 0.5 * cox
    assert c[0] > 0.94 * cox and c[-1] > 0.94 * cox


def test_lf_cv_uniform_returns_ff_per_um2():
    cap = _cap(NFET)
    (c,) = analytic.lf_cv_uniform(-1.7e17, 15.2, 1e20, [1.0], eps_ox=EPS_OX)
    assert c == analytic.f_per_cm2_to_ff_per_um2(cap.solve(1.0).c_f_per_cm2)


def test_potential_of_charge_checks_its_residual(monkeypatch):
    """A root that does not satisfy the tolerance raises instead of being returned."""
    g = analytic.Semiconductor(1e20)
    monkeypatch.setattr(analytic, "_root", lambda f, df, ftol: 0.123)
    with pytest.raises(ArithmeticError, match="residual"):
        g.potential_of_charge(g.charge(0.01))
