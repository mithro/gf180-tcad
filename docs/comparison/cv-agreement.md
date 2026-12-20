(cv-agreement)=

# C–V calibration of the TCAD MOS capacitor

This page shows how the simulated {term}`MOS capacitor <MOSCAP>` is fitted to the gate
capacitance of the {term}`PDK`'s {term}`SPICE` model. It then shows how well the fitted values
match at gate lengths not used in the fit.

It is the first use of the
{term}`calibrated parameter budget`. The 1D {term}`TCAD` MOS capacitor is fitted to the
{term}`Cgg`–Vg of the {term}`calibration targets <calibration target>`. It is then fixed and
checked at the {term}`held-out geometries <held-out geometry>`
({repo}`plan <docs/superpowers/plans/2026-10-18-phase2-gplugins-devsim-moscap.md#task-12-calibrate-against-spice-cggvg>`).
The code is {py:mod}`gf180tcad.calibrate.cv`; the results are
{repo}`results/tcad/calibration` and {repo}`results/tcad/validation`.
{numref}`fig-cv-fit` shows the fitted curves at the calibration geometries.

```{figure} /_generated/comparison/cv-fit-light.svg
:name: fig-cv-fit
:figclass: only-light
:alt: Six panels of gate capacitance against voltage, nfet left and pfet right; a dashed line on a solid line inside a grey band, closest on the nfet side.

The gate capacitance {term}`Cgg` against u = polarity × Vg at the three calibration geometries.
The nfet is on the left and the pfet on the right. The solid line is the {term}`SPICE` model at the
{term}`typical corner <TT>`, inside the grey band of its five {term}`corners <corner>`. The dashed line is the fitted
1D stack.
```

```{figure} /_generated/comparison/cv-fit-dark.svg
:figclass: only-dark
:alt: Six panels of gate capacitance against voltage, nfet left and pfet right; a dashed line on a solid line inside a grey band, closest on the nfet side.

The gate capacitance {term}`Cgg` against u = polarity × Vg at the three calibration geometries.
The nfet is on the left and the pfet on the right. The solid line is the {term}`SPICE` model at the
{term}`typical corner <TT>`, inside the grey band of its five {term}`corners <corner>`. The dashed line is the fitted
1D stack.
```

## In plain language

The TCAD gate stack has three free numbers: how thick the oxide looks electrically, how
heavily the silicon under it is doped, and a small offset of the voltage at which the surface
turns from {term}`accumulation` to {term}`depletion`. They are adjusted, within limits fixed beforehand, until
the TCAD gate capacitance matches the {term}`PDK`'s SPICE model at three long, wide-to-short
gate lengths. Then they are fixed, and the TCAD is compared with SPICE at gate lengths it never
saw. The fitted gate lengths are in {numref}`fig-cv-fit` and the unseen ones in
{numref}`fig-cv-validation`.

For the nfet the result is good. In 1D the fixed stack agrees with SPICE at every
geometry, the three it was fitted to and the three it never saw. The 2D check is
{term}`Disagree` at both calibrated cells (below).

For the pfet it is not. One stack cannot
follow the SPICE model's pfet curves. Their accumulation-to-depletion edge moves by more than
half a volt between the longest and the shortest gate. So the pfet is published as
{term}`Disagree` with the reasons below.

## What is fitted

Three {term}`process file` tunables, 3 of the 8 parameters of the
{ref}`parameter budget <parameter-budget>` of each device type. Their start values, bounds and
the sources of the bounds are those of {doc}`process-data` (read with
{py:func}`gf180tcad.tcad.process.load`); the calibration never redefines them and never writes the
process files. The fourth tunable, the 2D poly length bias, is fitted to the 2D cells' edge capacitance, not here
({ref}`moscap2d-edge`, {ref}`process-data-poly-bias`).

- `t_ox_eff_nm`, the {term}`effective oxide thickness`, between TOXE and TOXP plus the
  charge-centroid allowance (it absorbs the quantum-mechanical dark space, which is not
  modelled: classical {term}`drift-diffusion` without a {term}`density-gradient` term);
- `n_ch_cm3`, the uniform body doping, between half the doping K1 implies and 2 × NDEP;
- `dv_fb_v`, a lumped flat-band offset of ±0.2 V, applied as a rigid gate-bias shift. It
  absorbs the {term}`Boltzmann statistics` of the degenerate gate, SPICE's empirical {term}`flat band`
  and any interface charge.

The fitted stack of the nfet is
{numref}`Figure %s of What the calibration changes <fig-calibration-stack>`.

The model is the 1D MOS capacitor ({py:func}`gf180tcad.tcad.moscap1d.simulate`) on its selected
mesh ({ref}`mesh-convergence`), with {term}`poly depletion` simulated in the poly-gate region at the
fixed {term}`NGATE`. Its C per area is turned into a gate capacitance of each geometry by the
fixed {term}`BSIM4` bookkeeping ({py:meth}`gf180tcad.tcad.moscap1d.MoscapCV.area_scaled`): the
capacitance area LeffCV × WeffCV ({term}`DLC`, {term}`DWC`) plus the overlap, fringe and
gate-bulk terms. That bookkeeping is reference-model data, fixed, and not part of the budget.

At {term}`Lmin` it is a large part of Cgg, so Lmin mostly tests the bookkeeping. For the
calibrated nfet in accumulation (u = −5 V) it is 3.97 of 14.36 fF. These values come from
{py:meth}`~gf180tcad.tcad.moscap1d.MoscapCV.area_scaled` on the committed calibrated 1D curve.

The targets are the {term}`TT` {{ ngspice }} {term}`cv` sweeps (1 MHz, Vds = 0) of the three
calibration geometries, W = 10 µm at L = 10 µm, 2 µm and Lmin. {{ Xyce }} has no {term}`C–V` analysis,
so the spec's 0.5 % {term}`engine cross-check` cannot apply to Cgg and ngspice is the only Cgg
reference.

**Guards.** {py:func}`~gf180tcad.calibrate.cv.calibrate_cv` raises
{py:class}`~gf180tcad.calibrate.cv.CalibrationLeak`, before anything is simulated, for a
geometry that is not a calibration geometry, a target that is not the TT ngspice cv sweep of
its geometry, and a parameter that is not a free tunable.
{py:func}`~gf180tcad.calibrate.cv.validate_cv` accepts only the result loaded from the committed
calibration file whose `param_sha256` matches it, and the `validate` command refuses to run
until that file is committed.

**Optimiser.** {{ scipy }} `least_squares` with `method="trf"`, `jac="2-point"`,
`diff_step=1e-4`, `ftol = xtol = gtol = 1e-10`, `max_nfev=200`, `x0` the start values and
`x_scale` the bound widths ({py:data}`~gf180tcad.calibrate.cv.LSQ`): deterministic, with no
restarts, run in the {term}`dev-HEAD TCAD image`. The residuals are the relative Cgg error at every
plateau bias and ΔV_dep/50 mV and ΔV_inv/50 mV, at each calibration geometry. Two details of
scipy's finite differences: the start `t_ox_eff_nm` sits on its lower bound, which `trf` moves
inside by 1e-10 relative; and for a parameter at 0 (`dv_fb_v` at the start) scipy replaces the
relative step by its default absolute step, 1.49e-8 V, on the first Jacobian only. A value
within 1e-3 of a bound, relative to the bound width, is reported as a bound hit.

(cv-agreement-metric)=

## The agreement metric

{numref}`fig-cv-metric` marks the regions on one SPICE curve.

```{figure} /_generated/comparison/cv-metric-light.svg
:name: fig-cv-metric
:figclass: only-light
:alt: Gate capacitance against voltage: shaded plateaus at both ends, dotted lines at u_fb and u_t, a dashed level C_mid crossed by the curve at two marked points.

The {term}`SPICE` Cgg of the nfet W10/L10 at the {term}`typical corner <TT>`, with what the metric reads.
The shaded spans are the two plateaus, 1 V beyond u_fb and u_t. The dots are the two crossings of
C_mid, u_dep and u_inv.
```

```{figure} /_generated/comparison/cv-metric-dark.svg
:figclass: only-dark
:alt: Gate capacitance against voltage: shaded plateaus at both ends, dotted lines at u_fb and u_t, a dashed level C_mid crossed by the curve at two marked points.

The {term}`SPICE` Cgg of the nfet W10/L10 at the {term}`typical corner <TT>`, with what the metric reads.
The shaded spans are the two plateaus, 1 V beyond u_fb and u_t. The dots are the two crossings of
C_mid, u_dep and u_inv.
```

All regions are in u = polarity × Vg (u = Vg for the nfet, −Vg for the pfet) and are set by the
SPICE TT curve of each geometry ({py:func}`~gf180tcad.calibrate.cv.regions`):

- u_fb is where SPICE C falls to 0.9 × C_acc, C_acc = C(u = −5 V); u_t is where SPICE C, rising
  from its minimum C_min, reaches (C_min + C_inv)/2, C_inv = C(u = +5 V);
- the **accumulation plateau** is u ≤ u_fb − 1 V and the **{term}`inversion` plateau** u ≥ u_t + 1 V.
  On each, the maximum |ΔCgg|/Cgg_SPICE must be ≤ 5 % (the {ref}`tolerance <tolerances>` of
  the design spec);
- the **mid-capacitance crossings**: each curve, TCAD and SPICE, crosses its own level
  C_mid = (C_min + C_acc)/2 twice, once on the depletion side (u_dep, below the minimum) and
  once on the inversion side (u_inv, above it), linearly interpolated between grid points.
  ΔV_dep = u_dep(TCAD) − u_dep(SPICE) probes the flat band and the doping, ΔV_inv the threshold.
  Each must be ≤ 50 mV. **This {term}`tolerance` is a proposal: no published standard exists.**
  **Interpretation of the plan:** the plan defines C_mid = (C_min + C_acc)/2 from SPICE's own curve
  and records C_min and C_acc of SPICE in `spice_regions`; here each curve, TCAD and SPICE,
  crosses its *own* C_mid, computed from its own minimum and accumulation value. That makes the
  ΔV a shift of the transition, independent of a plateau error (with SPICE's level, a 3 % plateau
  error alone would move the TCAD crossing);
- the **depletion error**, max |ΔC|/C for u_fb − 1 V < u < u_t + 1 V, is reported for every
  geometry but is not a pass/fail metric.

(cv-agreement-deviation)=

### Deviation from the design spec

The {repo}`design spec, section 5.2 <docs/superpowers/specs/2026-10-18-gf180-tcad-design.md#52-technical-definition>`
sets Cgg ≤ 5 % in accumulation, depletion and inversion. Here the depletion-region 5 % is
replaced by the two ΔV crossings, deliberately. In the transition a relative-C metric measures
the slope of the curve, not whether TCAD and SPICE agree. The transition is the steep part
between u_fb and u_t in {numref}`fig-cv-metric`.

For the nfet W10/L10 at TT,
SPICE Cgg rises from 81.84 fF at u = 0.5 V to 143.75 fF at 0.7 V, and its slope reaches
0.513 fF/mV at 0.675 V. There C is 130.9 fF, interpolated between the 0.65 V and 0.7 V points.
So a curve shifted by only 13 mV (5 % of 130.9 fF over 0.513 fF/mV) already fails 5 %. On the
50 mV grid, with linear interpolation, the smallest whole-millivolt rigid shift that fails 5 %
at some bias is 15 mV.

A 15 mV shift is a small fraction of the {term}`corner` spread of the
crossings. For the nfet W10/L10 that spread is 252 mV (u_dep) and 249 mV (u_inv) wide (below). The deviation is
also listed on {ref}`the limitations page <limitations-spec-deviations>`.

(cv-agreement-windows)=

### Verdicts and the "Same process" windows

Each plateau and each crossing gets a {ref}`verdict <agreement-verdicts>`: {term}`Agree` within
the tolerance, else {term}`Same process` inside its window, else {term}`Disagree`; a geometry's
verdict is the worst of its four ({py:func}`~gf180tcad.calibrate.cv.verdicts`).

- A **plateau**'s window, at each plateau bias, is the {term}`combined range` of two intervals.
  One is the five-corner {term}`corner envelope` of Cgg
  ({py:func}`~gf180tcad.calibrate.cv.envelope_cv`, pure min/max of the committed
  {repo}`cv.csv <results/spice/ngspice/typical/nfet_05v0/w10p0_l10p00/cv.csv>` files).
  The other is the public 6 V {term}`Cox` spec, 1.8 / 2.3 / 2.8 fF/µm². Its source is the
  [GF180MCU PDK electrical specs, 5.3 Gate oxide capacitance](https://gf180mcu-pdk.readthedocs.io/en/latest/analog/spice/elec_specs/elec_specs_5_3.html),
  rows "COX (Poly) 6V", entered in {repo}`data/pdk_elec_spec.json`. The spec is mapped to Cgg
  by the same bookkeeping as the model: Cox_min/max × LeffCV × WeffCV plus the parasitic term.
  In 2D the factor is the drawn W × L. {py:func}`gf180tcad.specwindow.window` forms the combined range and says which
  side sets it.
  The plateau is "Same process" when the TCAD Cgg is inside the window at every plateau bias.
- A **crossing**'s window is the min–max of that crossing voltage over the five corners at the
  same geometry ({py:func}`~gf180tcad.calibrate.cv.crossing_window`); no spec publishes one.

The corner envelope of Cgg is the grey band of {numref}`fig-cv-fit`.

The Cox spec is per area and has no geometry, so the SPICE {doc}`pdk-spec-check` lists it as
"TCAD only". The TCAD compares it with the 1D C per area on both plateaus and with the oxide's
own Cox (`cox_check` in the result files).

(cv-agreement-results)=

## Results

Fitted values, from {repo}`results/tcad/calibration/nfet_05v0.json` and
{repo}`results/tcad/calibration/pfet_05v0.json`; the full results (residuals, regions,
windows) are beside them in {repo}`nfet_05v0.result.json <results/tcad/calibration/nfet_05v0.result.json>`
and {repo}`pfet_05v0.result.json <results/tcad/calibration/pfet_05v0.result.json>`. Budget used:
3 of 8 per device type in this fit; the 2D poly length bias is the fourth. The curves behind the rows below are in {numref}`fig-cv-fit` and
{numref}`fig-cv-validation`. No value is within 1e-3 of a bound. The pfet `dv_fb_v`, +187.2 mV,
is the nearest: 13 mV inside the +200 mV bound (93.6 % of the way from 0 to it), not a bound hit by the
1e-3 rule but close to one.

{numref}`tab-cv-fit-nfet` gives the fitted values of {term}`nfet_05v0`, and {numref}`tab-cv-fit-pfet`
those of {term}`pfet_05v0`.

~~~{table} The fitted values and bounds of the nfet_05v0 calibration.
:name: tab-cv-fit-nfet

| Parameter | Unit | Fitted | Lower bound | Upper bound |
|---|---|---|---|---|
| `t_ox_eff_nm` | nm | 16.050 | 15.2 | 16.95 |
| `n_ch_cm3` | cm⁻³ | 8.813e16 | 6.30e16 | 3.4e17 |
| `dv_fb_v` | mV | +98.7 | −200 | +200 |
~~~

~~~{table} The fitted values and bounds of the pfet_05v0 calibration.
:name: tab-cv-fit-pfet

| Parameter | Unit | Fitted | Lower bound | Upper bound |
|---|---|---|---|---|
| `t_ox_eff_nm` | nm | 15.721 | 15.6 | 16.39 |
| `n_ch_cm3` | cm⁻³ | 2.147e17 | 6.78e16 | 3.4e17 |
| `dv_fb_v` | mV | +187.2 | −200 | +200 |
~~~

{numref}`tab-cv-fit-stop` gives how the optimiser stopped.

~~~{table} How the optimiser stopped for each device.
:name: tab-cv-fit-stop

| Device | Stop criterion | Evaluations |
|---|---|---|
| {term}`nfet_05v0` | xtol reached | 15 |
| {term}`pfet_05v0` | ftol reached | 11 |
~~~

"Evaluations" is scipy's `nfev`, the residual evaluations of the optimiser's steps. It leaves
out the finite-difference Jacobians (`njev`: 8 for the nfet and 11 for the pfet, each 3
evaluations). So the 1D {{ DEVSIM }} sweeps number `nfev` + 3 × `njev`: 15 + 3 × 8 = 39 (nfet)
and 11 + 3 × 11 = 44 (pfet). The {term}`job`'s progress log counts every one; the
command line {py:mod}`gf180tcad.calibrate.__main__` writes it.

The `t_ox_eff_nm` upper bounds are TOXP plus the charge-centroid allowance Δ: 0.95 nm for the
nfet and 0.79 nm for the pfet, the maximum over both plateaus of the BSIM4 charge-thickness
centroid X_DC times {term}`EPSROX`/ε_si (X_DC = 2.841 nm and 2.361 nm at the plateau edges); the
calculation is on {doc}`process-data` ("The charge-centroid allowance Δ"). The fitted nfet oxide,
16.05 nm, is TOXP plus 0.05 nm; the pfet's, 15.72 nm, is TOXE plus 0.12 nm. With them the oxide's own
Cox is 2.151 and 2.197 fF/µm², and the 1D C per area at u = −5 / +5 V is 2.112 / 2.097 (nfet) and
2.149 / 2.089 fF/µm² (pfet): all inside the public 1.8–2.8 fF/µm² spec.

Per geometry, calibration and validation (held-out) together, the plateau errors, the
crossing shifts ΔV_dep and ΔV_inv, the depletion error (reported only) and the geometry's
verdict. The validation rows are {repo}`results/tcad/validation/nfet_05v0.json` and
{repo}`results/tcad/validation/pfet_05v0.json` (1D, fixed calibrated values). Accumulation and
inversion are the largest plateau errors and Depletion the depletion error, all as
|ΔCgg|/Cgg_SPICE.

{numref}`tab-cv-nfet-verdicts` gives the role and verdict of each nfet_05v0 geometry,
{numref}`tab-cv-nfet-errors` its plateau and depletion errors and {numref}`tab-cv-nfet-shifts` its
crossing shifts.

~~~{table} The role and verdict of each nfet_05v0 geometry.
:name: tab-cv-nfet-verdicts

| W (µm) | L (µm) | Role | Verdict |
|---|---|---|---|
| 10 | 10 | calibration | Agree |
| 10 | 2 | calibration | Agree |
| 10 | 1 | validation | Agree |
| 10 | 0.7 | validation | Agree |
| 10 | 0.6 | calibration | Agree |
| 1.6 | 0.7 | validation | Agree |
~~~

~~~{table} The plateau and depletion errors of each nfet_05v0 geometry.
:name: tab-cv-nfet-errors

| W (µm) | L (µm) | Accumulation (%) | Inversion (%) | Depletion (%) |
|---|---|---|---|---|
| 10 | 10 | 0.67 | 0.63 | 12.9 |
| 10 | 2 | 0.59 | 0.57 | 6.7 |
| 10 | 1 | 0.83 | 0.50 | 7.8 |
| 10 | 0.7 | 0.75 | 0.44 | 6.4 |
| 10 | 0.6 | 0.85 | 0.41 | 5.4 |
| 1.6 | 0.7 | 0.75 | 0.44 | 5.9 |
~~~

~~~{table} The crossing shifts of each nfet_05v0 geometry.
:name: tab-cv-nfet-shifts

| W (µm) | L (µm) | ΔV_dep (mV) | ΔV_inv (mV) |
|---|---|---|---|
| 10 | 10 | +27.9 | +20.2 |
| 10 | 2 | +0.7 | -6.5 |
| 10 | 1 | -27.3 | -31.7 |
| 10 | 0.7 | -31.5 | -30.5 |
| 10 | 0.6 | -22.0 | -18.0 |
| 1.6 | 0.7 | -22.9 | -22.9 |
~~~

{numref}`tab-cv-pfet-verdicts` gives the role and verdict of each pfet_05v0 geometry,
{numref}`tab-cv-pfet-errors` its plateau and depletion errors and {numref}`tab-cv-pfet-shifts` its
crossing shifts.

~~~{table} The role and verdict of each pfet_05v0 geometry.
:name: tab-cv-pfet-verdicts

| W (µm) | L (µm) | Role | Verdict |
|---|---|---|---|
| 10 | 10 | calibration | Disagree |
| 10 | 2 | calibration | Same process |
| 10 | 1 | validation | Agree |
| 10 | 0.7 | validation | Same process |
| 10 | 0.5 | calibration | Disagree |
| 1.6 | 0.7 | validation | Same process |
~~~

~~~{table} The plateau and depletion errors of each pfet_05v0 geometry.
:name: tab-cv-pfet-errors

| W (µm) | L (µm) | Accumulation (%) | Inversion (%) | Depletion (%) |
|---|---|---|---|---|
| 10 | 10 | 4.22 | 0.27 | 29.6 |
| 10 | 2 | 3.73 | 0.57 | 24.4 |
| 10 | 1 | 3.76 | 1.38 | 17.9 |
| 10 | 0.7 | 4.31 | 2.30 | 15.0 |
| 10 | 0.5 | 5.64 | 3.81 | 18.1 |
| 1.6 | 0.7 | 6.12 | 4.12 | 12.9 |
~~~

~~~{table} The crossing shifts of each pfet_05v0 geometry.
:name: tab-cv-pfet-shifts

| W (µm) | L (µm) | ΔV_dep (mV) | ΔV_inv (mV) |
|---|---|---|---|
| 10 | 10 | -218.1 | -11.5 |
| 10 | 2 | -128.3 | -4.2 |
| 10 | 1 | -0.2 | +8.0 |
| 10 | 0.7 | +123.8 | +19.9 |
| 10 | 0.5 | +308.6 | +40.7 |
| 1.6 | 0.7 | +131.8 | +31.8 |
~~~

Every plateau window is set by the Cox spec side of the combined range (`source` "spec" at every
plateau bias). The 1.8–2.8 fF/µm² spec is far wider than the corner envelope. So on the plateaus
"Same process" says only that the C per area is inside the PDK's 6 V oxide-capacitance spec. The crossing windows are
the corners' own; for the nfet W10/L10 they are −0.870 to −0.618 V (u_dep) and +0.576 to
+0.825 V (u_inv).

**The geometries that dominate.** For the nfet no geometry dominates: the largest residuals
are the L = 10 µm crossings (+28 and +20 mV) and the Lmin accumulation plateau (0.85 %). For the
pfet the depletion-side crossings dominate the cost (31.85 of the final 32.38; each ΔV enters
as ΔV/50 mV): Lmin (+309 mV) and L = 10 µm (−218 mV), pulling in opposite directions.

(cv-agreement-mismatch)=

## Mismatch analysis (pfet)

{ref}`Mismatch taxonomy <mismatch-taxonomy>` tags: `spice-fit` and `doping`.
{numref}`fig-cv-pfet-edge` shows the edge moving with gate length.

```{figure} /_generated/comparison/pfet-edge-light.svg
:name: fig-cv-pfet-edge
:figclass: only-light
:alt: Normalised capacitance against voltage for five gate lengths: solid lines fall at voltages that spread with length, dashed lines bunch together.

The pfet's depletion edge at the five W = 10 µm gate lengths, each curve divided by its own value at
u = −5 V. Solid lines are {term}`SPICE` at the {term}`typical corner <TT>`, with u_dep marked. Dashed lines are the
fitted 1D stack.
```

```{figure} /_generated/comparison/pfet-edge-dark.svg
:figclass: only-dark
:alt: Normalised capacitance against voltage for five gate lengths: solid lines fall at voltages that spread with length, dashed lines bunch together.

The pfet's depletion edge at the five W = 10 µm gate lengths, each curve divided by its own value at
u = −5 V. Solid lines are {term}`SPICE` at the {term}`typical corner <TT>`, with u_dep marked. Dashed lines are the
fitted 1D stack.
```

- *Plain language.* In the SPICE model the pfet's accumulation-to-depletion edge moves with
  gate length: on the TT curves it is at u_dep = −0.590 V for L = 10 µm, −0.688 V for 2 µm,
  −0.827 V for 1 µm, −0.961 V for 0.7 µm and −1.160 V for Lmin (0.5 µm), a spread of 0.57 V. The
  nfet's moves by 41 mV (−0.719 to −0.760 V). The 1D TCAD stack has one flat band for every
  length, so its own crossing moves only through the length-independent overlap terms
  (−0.808 V at L = 10 µm to −0.851 V at Lmin). The best compromise misses the long and the short
  gate in opposite directions, and agrees near L = 1 µm (ΔV_dep −0.2 mV).
- *Technical note.* The corner windows do not cover the spread either: at L = 10 µm the
  five corners span −0.718 to −0.464 V and the TCAD crossing is −0.808 V; at Lmin they span −1.360
  to −0.949 V and the TCAD is at −0.851 V. A length-dependent flat band in the C–V of a
  {term}`BSIM4` {term}`card` is a property of the fitted model (`spice-fit`): in `capMod=2` the C–V flat
  band is computed from the threshold-voltage model, so the card's length dependence of {term}`Vt`
  carries into Cgg. This is a hypothesis, not checked here against the card's equations term by
  term. Physically, a length-dependent flat band and depletion edge in a real pfet points at
  a non-uniform channel (`doping`): pockets or a lateral well profile, which a uniform 1D body
  cannot represent and which would cost parameters of the budget in a 2D stack
  ({ref}`parameter budget <parameter-budget>`). The other pfet residuals are smaller: the
  accumulation plateau is 3.7–6.1 % low at every length (the fit trades it against the
  crossings), and the inversion plateau and crossing agree everywhere.
- The budget is not raised: the best fit is published as it is, with its verdicts.

(cv-agreement-validation)=

## Validation

The validation ({py:func}`~gf180tcad.calibrate.cv.validate_cv`) ran after the calibration was
committed, on the committed file. It records that file's sha256 and `param_sha256`. This order
is the evidence that the held-out geometries were not in the fit.
Results at 1.6/0.7 are tagged in advance with the causes `geometry-2d` and `spice-fit`, and at
Lmin with `spice-fit`. The 1D curves at the held-out geometries are in
{numref}`fig-cv-validation`.

```{figure} /_generated/comparison/cv-validation-light.svg
:name: fig-cv-validation
:figclass: only-light
:alt: Six panels of gate capacitance against voltage at the held-out geometries; a dashed line on a solid line inside a grey band in each.

The same curves as {numref}`fig-cv-fit` at the three {term}`held-out geometries <held-out geometry>`, with the
fitted values of the calibration. None of these geometries was in the fit.
```

```{figure} /_generated/comparison/cv-validation-dark.svg
:figclass: only-dark
:alt: Six panels of gate capacitance against voltage at the held-out geometries; a dashed line on a solid line inside a grey band in each.

The same curves as {numref}`fig-cv-fit` at the three {term}`held-out geometries <held-out geometry>`, with the
fitted values of the calibration. None of these geometries was in the fit.
```

- **1D, held-out geometries** (W10/L0.7, W10/L1, W1.6/L0.7): the rows marked "validation" above.
  nfet: {term}`Agree` at all three. pfet: {term}`Agree` at L = 1 µm and {term}`Same process` at
  L = 0.7 µm and 1.6/0.7, both from the depletion-side crossing (+124 and +132 mV, inside the
  corner window) and, at 1.6/0.7, the accumulation plateau (6.12 %).

**2D: {term}`Disagree` at {{ lim_v2d_disagree_count }} cells:** {{ lim_v2d_disagree_cells }}.
All {{ lim_v2d_disagree_count }} fail on the depletion crossing alone ([issue #108](https://github.com/mithro/gf180-tcad/issues/108)). The
{repo}`nfet validation file <results/tcad/validation/nfet_05v0.json>` compares each calibrated 2D
cell with the TT ngspice Cgg. Of the other nfet cells, {{ lim_v2d_nfet_others }}.

The
{repo}`pfet validation file <results/tcad/validation/pfet_05v0.json>` does the same for the pfet
cells. Of the other pfet cells, {{ lim_v2d_pfet_others }}.

A cell is one 2D {term}`job` with source and drain, QS, on the selected 2D mesh and the SPICE
grid ({ref}`moscap2d-calibrated`). Its poly is longer by the fitted poly length bias at each
gate end ({ref}`moscap2d-edge`). The committed nfet cells are W10/L0.6, W10/L0.7,
W10/L1, W10/L2 and W1.6/L0.7. The pfet cells are W10/L0.5, W10/L0.7, W10/L1, W10/L2 and W1.6/L0.7 ({ref}`moscap2d-calibrated`). The other geometries are "not run" ([issue #35](https://github.com/mithro/gf180-tcad/issues/35)).

A plateau row is its worst difference from SPICE. The W10/L0.6 cell, a calibration geometry of the 1D
fit, is in {numref}`tab-cv-2d-nfet-l0p6`.

~~~{table} The 2D checks of the nfet W10/L0.6 cell.
:name: tab-cv-2d-nfet-l0p6

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_nfet_w10p0_l0p60_acc_pct }} | {{ lim_v2d_nfet_w10p0_l0p60_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_nfet_w10p0_l0p60_inv_pct }} | {{ lim_v2d_nfet_w10p0_l0p60_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l0p60_dv_dep_mv }} | {{ lim_v2d_nfet_w10p0_l0p60_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l0p60_dv_inv_mv }} | {{ lim_v2d_nfet_w10p0_l0p60_dv_inv_verdict }} |
~~~

The W10/L0.7 cell is in {numref}`tab-cv-2d-nfet-l0p7`.

~~~{table} The 2D checks of the nfet W10/L0.7 cell.
:name: tab-cv-2d-nfet-l0p7

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_nfet_w10p0_l0p70_acc_pct }} | {{ lim_v2d_nfet_w10p0_l0p70_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_nfet_w10p0_l0p70_inv_pct }} | {{ lim_v2d_nfet_w10p0_l0p70_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l0p70_dv_dep_mv }} | {{ lim_v2d_nfet_w10p0_l0p70_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l0p70_dv_inv_mv }} | {{ lim_v2d_nfet_w10p0_l0p70_dv_inv_verdict }} |
~~~

The W10/L1 cell is in {numref}`tab-cv-2d-nfet-l1`.

~~~{table} The 2D checks of the nfet W10/L1 cell.
:name: tab-cv-2d-nfet-l1

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_nfet_w10p0_l1p00_acc_pct }} | {{ lim_v2d_nfet_w10p0_l1p00_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_nfet_w10p0_l1p00_inv_pct }} | {{ lim_v2d_nfet_w10p0_l1p00_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l1p00_dv_dep_mv }} | {{ lim_v2d_nfet_w10p0_l1p00_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l1p00_dv_inv_mv }} | {{ lim_v2d_nfet_w10p0_l1p00_dv_inv_verdict }} |
~~~

W10/L2 is a calibration geometry of the 1D fit, run with QS only ({ref}`moscap2d-l2`).
The 1D fit is {term}`Agree` on all four checks there, so this cell is no held-out evidence.
It tests the 2D cross-section's own edge, overlap and fringe capacitance at a fitted geometry.
Its plateau gap is the cells' edge capacitance ({ref}`cv-agreement-edge`), not the fit. The cell is in
{numref}`tab-cv-2d-nfet-l2`.

~~~{table} The 2D checks of the nfet W10/L2 cell.
:name: tab-cv-2d-nfet-l2

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_nfet_w10p0_l2p00_acc_pct }} | {{ lim_v2d_nfet_w10p0_l2p00_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_nfet_w10p0_l2p00_inv_pct }} | {{ lim_v2d_nfet_w10p0_l2p00_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l2p00_dv_dep_mv }} | {{ lim_v2d_nfet_w10p0_l2p00_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_nfet_w10p0_l2p00_dv_inv_mv }} | {{ lim_v2d_nfet_w10p0_l2p00_dv_inv_verdict }} |
~~~

The nfet 2D Cgg lies above SPICE on the accumulation plateau and below it on the inversion
plateau, as {numref}`tab-cv-2d-plateaus` shows. The gap shrinks as the gate gets longer. It is
the residual of the fitted poly length bias at each plateau ({ref}`cv-agreement-edge`).

**The pfet cell, W10/L0.5.** It is a calibration geometry, and the 1D fit is {term}`Disagree` there,
on the depletion crossing ({repo}`pfet calibration file <results/tcad/calibration/pfet_05v0.result.json>`).
So the 2D cell is no held-out evidence. Its checks are in {numref}`tab-cv-2d-pfet-l0p5`.

~~~{table} The 2D checks of the pfet W10/L0.5 cell.
:name: tab-cv-2d-pfet-l0p5

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_pfet_w10p0_l0p50_acc_pct }} | {{ lim_v2d_pfet_w10p0_l0p50_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_pfet_w10p0_l0p50_inv_pct }} | {{ lim_v2d_pfet_w10p0_l0p50_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l0p50_dv_dep_mv }} | {{ lim_v2d_pfet_w10p0_l0p50_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l0p50_dv_inv_mv }} | {{ lim_v2d_pfet_w10p0_l0p50_dv_inv_verdict }} |
~~~

**The pfet cell, W10/L0.7.** It is a {term}`held-out geometry`; the 1D validation there is {term}`Same process`,
on the depletion crossing. The 2D checks are in {numref}`tab-cv-2d-pfet-l0p7`.

~~~{table} The 2D checks of the pfet W10/L0.7 cell.
:name: tab-cv-2d-pfet-l0p7

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_pfet_w10p0_l0p70_acc_pct }} | {{ lim_v2d_pfet_w10p0_l0p70_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_pfet_w10p0_l0p70_inv_pct }} | {{ lim_v2d_pfet_w10p0_l0p70_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l0p70_dv_dep_mv }} | {{ lim_v2d_pfet_w10p0_l0p70_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l0p70_dv_inv_mv }} | {{ lim_v2d_pfet_w10p0_l0p70_dv_inv_verdict }} |
~~~

Both plateaus agree closer in 2D than in 1D ({numref}`tab-cv-pfet-errors`). The 2D depletion
crossing lies below SPICE's, where the 1D one lies above it.
No start-value pfet cell exists at L = 0.7 µm.

**The pfet cell, W10/L1.** It is a {term}`held-out geometry`, and the 1D validation there is {term}`Agree` on all four checks.
Its 2D checks are in {numref}`tab-cv-2d-pfet-l1`.

~~~{table} The 2D checks of the pfet W10/L1 cell.
:name: tab-cv-2d-pfet-l1

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_pfet_w10p0_l1p00_acc_pct }} | {{ lim_v2d_pfet_w10p0_l1p00_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_pfet_w10p0_l1p00_inv_pct }} | {{ lim_v2d_pfet_w10p0_l1p00_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l1p00_dv_dep_mv }} | {{ lim_v2d_pfet_w10p0_l1p00_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l1p00_dv_inv_mv }} | {{ lim_v2d_pfet_w10p0_l1p00_dv_inv_verdict }} |
~~~

**The pfet cell, W10/L2.** It is a calibration geometry, run with QS only ({ref}`moscap2d-l2`).
The 1D fit there is {term}`Same process`, on the depletion crossing ({{ lim_v2d_pfet_w10p0_l2p00_1d_dv_dep_mv }} mV).
Its 2D checks are in {numref}`tab-cv-2d-pfet-l2`.

~~~{table} The 2D checks of the pfet W10/L2 cell.
:name: tab-cv-2d-pfet-l2

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_pfet_w10p0_l2p00_acc_pct }} | {{ lim_v2d_pfet_w10p0_l2p00_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_pfet_w10p0_l2p00_inv_pct }} | {{ lim_v2d_pfet_w10p0_l2p00_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l2p00_dv_dep_mv }} | {{ lim_v2d_pfet_w10p0_l2p00_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_pfet_w10p0_l2p00_dv_inv_mv }} | {{ lim_v2d_pfet_w10p0_l2p00_dv_inv_verdict }} |
~~~

At W10/L0.7 and W10/L1 the 2D depletion crossing lies below the 1D one at the same values. {numref}`tab-cv-2d-crossings` gives them. That 2D-only
shift shrinks with L. But the SPICE pfet edge moves faster with L than the 2D crossing, and the corner
envelope narrows ([issue #108](https://github.com/mithro/gf180-tcad/issues/108)). At nfet
W10/L0.6, nfet W10/L0.7 and pfet W10/L0.7 the source/drain doping carries the shift
({ref}`moscap2d-depletion`).

At pfet W10/L1 the 2D crossing lies inside the corner envelope, near its ff end. The 1D crossing
there is at SPICE's, so the whole shift is one that only the 2D cell has.

At pfet W10/L2 the 2D crossing lies past the ff end, and the 1D crossing lies inside it. So a 2D-only shift larger
than that margin moves the crossing out of the envelope, and W10/L2 is Disagree.

~~~{table} The depletion crossings of the calibrated 2D cells beside SPICE and the 1D stack at the same values.
:name: tab-cv-2d-crossings

| Cell | SPICE (V) | 2D (V) | 1D (V) | 2D-only shift (mV) |
|---|---|---|---|---|
| nfet W10/L0.7 | {{ lim_v2d_nfet_w10p0_l0p70_spice_u_dep }} | {{ lim_v2d_nfet_w10p0_l0p70_u_dep }} | {{ lim_v2d_nfet_w10p0_l0p70_u_dep_1d }} | {{ lim_v2d_nfet_w10p0_l0p70_only_2d_mv }} |
| nfet W10/L1 | {{ lim_v2d_nfet_w10p0_l1p00_spice_u_dep }} | {{ lim_v2d_nfet_w10p0_l1p00_u_dep }} | {{ lim_v2d_nfet_w10p0_l1p00_u_dep_1d }} | {{ lim_v2d_nfet_w10p0_l1p00_only_2d_mv }} |
| pfet W10/L0.7 | {{ lim_v2d_pfet_w10p0_l0p70_spice_u_dep }} | {{ lim_v2d_pfet_w10p0_l0p70_u_dep }} | {{ lim_v2d_pfet_w10p0_l0p70_u_dep_1d }} | {{ lim_v2d_pfet_w10p0_l0p70_only_2d_mv }} |
| pfet W10/L1 | {{ lim_v2d_pfet_w10p0_l1p00_spice_u_dep }} | {{ lim_v2d_pfet_w10p0_l1p00_u_dep }} | {{ lim_v2d_pfet_w10p0_l1p00_u_dep_1d }} | {{ lim_v2d_pfet_w10p0_l1p00_only_2d_mv }} |
| pfet W10/L2 | {{ lim_v2d_pfet_w10p0_l2p00_spice_u_dep }} | {{ lim_v2d_pfet_w10p0_l2p00_u_dep }} | {{ lim_v2d_pfet_w10p0_l2p00_u_dep_1d }} | {{ lim_v2d_pfet_w10p0_l2p00_only_2d_mv }} |
~~~

{numref}`tab-cv-2d-envelopes` gives the SPICE corner envelope of each of these crossings.

~~~{table} The SPICE corner envelope of the depletion crossing at the same cells.
:name: tab-cv-2d-envelopes

| Cell | ff end (V) | ss end (V) |
|---|---|---|
| nfet W10/L0.7 | {{ lim_v2d_nfet_w10p0_l0p70_env_lo }} | {{ lim_v2d_nfet_w10p0_l0p70_env_hi }} |
| nfet W10/L1 | {{ lim_v2d_nfet_w10p0_l1p00_env_lo }} | {{ lim_v2d_nfet_w10p0_l1p00_env_hi }} |
| pfet W10/L0.7 | {{ lim_v2d_pfet_w10p0_l0p70_env_lo }} | {{ lim_v2d_pfet_w10p0_l0p70_env_hi }} |
| pfet W10/L1 | {{ lim_v2d_pfet_w10p0_l1p00_env_lo }} | {{ lim_v2d_pfet_w10p0_l1p00_env_hi }} |
| pfet W10/L2 | {{ lim_v2d_pfet_w10p0_l2p00_env_lo }} | {{ lim_v2d_pfet_w10p0_l2p00_env_hi }} |
~~~

The crossings are u = polarity × Vg. The 2D crossing and SPICE's are the `tcad_crossings` and
`spice_regions` of each validation file. The pfet W10/L2 1D crossing is the
{repo}`pfet calibration file <results/tcad/calibration/pfet_05v0.result.json>`'s.

**The plateaus.** {numref}`tab-cv-2d-plateaus` gives each cell's Cgg at u = −5 V and +5 V
beside SPICE's plateau level there. The 2D values are each cell's
{repo}`cv.csv <results/tcad/moscap2d/pfet_05v0/calibrated/w10p0_l0p50/cv.csv>`, and SPICE's the
`spice_regions` of the validation file.

~~~{table} The Cgg of each calibrated 2D cell at u = −5 V (accumulation) and +5 V (inversion), beside SPICE's plateau level.
:name: tab-cv-2d-plateaus

| Cell | 2D at −5 V (fF) | SPICE at −5 V (fF) | 2D at +5 V (fF) | SPICE at +5 V (fF) |
|---|---|---|---|---|
| nfet W10/L0.6 | {{ lim_v2d_nfet_w10p0_l0p60_cgg_acc }} | {{ lim_v2d_nfet_w10p0_l0p60_spice_acc }} | {{ lim_v2d_nfet_w10p0_l0p60_cgg_inv }} | {{ lim_v2d_nfet_w10p0_l0p60_spice_inv }} |
| nfet W10/L0.7 | {{ lim_v2d_nfet_w10p0_l0p70_cgg_acc }} | {{ lim_v2d_nfet_w10p0_l0p70_spice_acc }} | {{ lim_v2d_nfet_w10p0_l0p70_cgg_inv }} | {{ lim_v2d_nfet_w10p0_l0p70_spice_inv }} |
| nfet W10/L1 | {{ lim_v2d_nfet_w10p0_l1p00_cgg_acc }} | {{ lim_v2d_nfet_w10p0_l1p00_spice_acc }} | {{ lim_v2d_nfet_w10p0_l1p00_cgg_inv }} | {{ lim_v2d_nfet_w10p0_l1p00_spice_inv }} |
| nfet W10/L2 | {{ lim_v2d_nfet_w10p0_l2p00_cgg_acc }} | {{ lim_v2d_nfet_w10p0_l2p00_spice_acc }} | {{ lim_v2d_nfet_w10p0_l2p00_cgg_inv }} | {{ lim_v2d_nfet_w10p0_l2p00_spice_inv }} |
| nfet W1.6/L0.7 | {{ lim_v2d_nfet_w1p6_l0p70_cgg_acc }} | {{ lim_v2d_nfet_w1p6_l0p70_spice_acc }} | {{ lim_v2d_nfet_w1p6_l0p70_cgg_inv }} | {{ lim_v2d_nfet_w1p6_l0p70_spice_inv }} |
| pfet W10/L0.5 | {{ lim_v2d_pfet_w10p0_l0p50_cgg_acc }} | {{ lim_v2d_pfet_w10p0_l0p50_spice_acc }} | {{ lim_v2d_pfet_w10p0_l0p50_cgg_inv }} | {{ lim_v2d_pfet_w10p0_l0p50_spice_inv }} |
| pfet W10/L0.7 | {{ lim_v2d_pfet_w10p0_l0p70_cgg_acc }} | {{ lim_v2d_pfet_w10p0_l0p70_spice_acc }} | {{ lim_v2d_pfet_w10p0_l0p70_cgg_inv }} | {{ lim_v2d_pfet_w10p0_l0p70_spice_inv }} |
| pfet W10/L1 | {{ lim_v2d_pfet_w10p0_l1p00_cgg_acc }} | {{ lim_v2d_pfet_w10p0_l1p00_spice_acc }} | {{ lim_v2d_pfet_w10p0_l1p00_cgg_inv }} | {{ lim_v2d_pfet_w10p0_l1p00_spice_inv }} |
| pfet W10/L2 | {{ lim_v2d_pfet_w10p0_l2p00_cgg_acc }} | {{ lim_v2d_pfet_w10p0_l2p00_spice_acc }} | {{ lim_v2d_pfet_w10p0_l2p00_cgg_inv }} | {{ lim_v2d_pfet_w10p0_l2p00_spice_inv }} |
| pfet W1.6/L0.7 | {{ lim_v2d_pfet_w1p6_l0p70_cgg_acc }} | {{ lim_v2d_pfet_w1p6_l0p70_spice_acc }} | {{ lim_v2d_pfet_w1p6_l0p70_cgg_inv }} | {{ lim_v2d_pfet_w1p6_l0p70_spice_inv }} |
~~~

(cv-agreement-edge)=

### The 2D cells' edge capacitance

A gate's capacitance per unit width is
a straight line in its length, {math:numref}`eq-cv-edge`:

$$
\frac{C_{\mathrm{gg}}}{W} = C_{\mathrm{edge}} + C_{\mathrm{area}}\,L
$$ (eq-cv-edge)

where

- $C_{\mathrm{gg}}$ is the gate capacitance, in fF;
- $W$ is the drawn gate width, in µm;
- $L$ is the drawn gate length, in µm;
- $C_{\mathrm{edge}}$ is the overlap and fringe at both gate edges per unit width, in fF/µm;
- $C_{\mathrm{area}}$ is the capacitance per unit gate area, in fF/µm².

At each gate bias, the line is fitted through the W = 10 µm cells that have a 2D cell
({py:func}`~gf180tcad.comparison_figures.edge_split`). Their lengths are 0.6, 0.7, 1 and 2 µm
(nfet) and 0.5, 0.7, 1 and 2 µm (pfet). The same fit runs through the SPICE curves at the
{term}`typical corner <TT>`. {numref}`fig-cv-edge` draws both lines. It adds the card's
{term}`BSIM4` extrinsic terms (overlaps, fringe, gate-bulk), fitted the same way.

```{figure} /_generated/comparison/edge-capacitance-light.svg
:name: fig-cv-edge
:figclass: only-light
:alt: Four panels against u. Top, edge capacitance per width: the dashed 2D line lies above the solid SPICE line at u = −5 V and below it at +5 V. The pfet's SPICE line dips below zero near u = −1 V. Bottom, capacitance per area: the nfet's two lines nearly coincide. The pfet's lines part near the dip, where the SPICE line has a narrow peak and a lower minimum.

The edge capacitance per width (top) and the capacitance per area (bottom) of each device
against u: SPICE at the {term}`typical corner <TT>` (solid), the calibrated 2D cells (dashed) and
the card's BSIM4 extrinsic terms (dotted, top). Each value is the line through the W = 10 µm
cells at one bias.
```

```{figure} /_generated/comparison/edge-capacitance-dark.svg
:figclass: only-dark
:alt: Four panels against u. Top, edge capacitance per width: the dashed 2D line lies above the solid SPICE line at u = −5 V and below it at +5 V. The pfet's SPICE line dips below zero near u = −1 V. Bottom, capacitance per area: the nfet's two lines nearly coincide. The pfet's lines part near the dip, where the SPICE line has a narrow peak and a lower minimum.

The edge capacitance per width (top) and the capacitance per area (bottom) of each device
against u: SPICE at the {term}`typical corner <TT>` (solid), the calibrated 2D cells (dashed) and
the card's BSIM4 extrinsic terms (dotted, top). Each value is the line through the W = 10 µm
cells at one bias.
```

{numref}`tab-cv-edge-per-width` gives the edge capacitance per width on both plateaus:
accumulation at u = −5 V, inversion at u = +5 V.

~~~{table} The edge capacitance per width of each device on each plateau.
:name: tab-cv-edge-per-width

| device | side | SPICE C_edge (fF/µm) | 2D C_edge (fF/µm) | BSIM4 extrinsic (fF/µm) |
|---|---|---|---|---|
| nfet | accumulation | 0.170 | 0.279 | 0.397 |
| nfet | inversion | 0.420 | 0.312 | 0.645 |
| pfet | accumulation | 0.332 | 0.364 | 0.313 |
| pfet | inversion | 0.424 | 0.389 | 0.400 |
~~~

{numref}`tab-cv-edge-per-area` gives the capacitance per area of the same lines.

~~~{table} The capacitance per area of each device on each plateau.
:name: tab-cv-edge-per-area

| device | side | SPICE C_area (fF/µm²) | 2D C_area (fF/µm²) |
|---|---|---|---|
| nfet | accumulation | 2.106 | 2.116 |
| nfet | inversion | 2.083 | 2.100 |
| pfet | accumulation | 2.174 | 2.153 |
| pfet | inversion | 2.044 | 2.092 |
~~~

The capacitance per area agrees within {{ lim_split_area_max }} % on both plateaus of both devices. The 2D cells
are solved with the fitted poly length bias ({ref}`moscap2d-edge`). SPICE minus the
2D edge is {{ lim_split_gap_min }} to
{{ lim_split_gap_max }} fF/µm. The 2D edge is larger at accumulation and smaller at inversion.

At nfet
W10/L0.6 and u = +5 V, SPICE's line gives {{ lim_split_nfet_spice }} fF.
The 2D line gives {{ lim_split_nfet_two_d }} fF there.

The per-area difference grows with L, and in three of the four cases it works against the edge.
At pfet W10/L2 and u = +5 V, the edge part of the gap is {{ lim_split_pfet_edge }} fF.
The per-area part is {{ lim_split_pfet_area }} fF.

For the nfet, the SPICE edge is the card's extrinsic terms less 2·DLC·$C_{\mathrm{area}}$,
to within {{ lim_split_nfet_check }} fF/µm. The card's DLC, {{ lim_split_dlc_nm }} nm ({repo}`data/process/nfet_05v0.toml`),
shortens the length that BSIM4 multiplies by $C_{\mathrm{area}}$. So the nfet's SPICE edge is
the card's overlap and fringe terms.

For the pfet the same check misses. Its SPICE edge exceeds the card's terms less
2·DLC·$C_{\mathrm{area}}$ by {{ lim_split_pfet_acc }} fF/µm at accumulation.
At inversion it exceeds them by {{ lim_split_pfet_inv }} fF/µm. Its SPICE plateaus also lie off
their line by up to {{ lim_split_pfet_rms }} fF/µm rms. The nfet's lie off by {{ lim_split_nfet_rms }} fF/µm.

Which pfet card terms add this length-dependent part is
[issue #194](https://github.com/mithro/gf180-tcad/issues/194).

The 2D edge on the inversion side, {{ lim_split_nfet_2d_inv }} fF/µm, includes the fitted bias at both gate ends.
The card's outer fringe CF is
{{ lim_split_cf }} fF/µm per edge. The 2D cross-section has no lightly doped
extension and no spacer ({py:mod}`gf180tcad.tcad.stack`).

It was tried with
contact plugs, a longer poly and extensions. None adds as much as 0.001 fF/µm more at +5 V than
at −5 V ({ref}`moscap2d-edge`, [issue #189](https://github.com/mithro/gf180-tcad/issues/189)).
The nfet needs {{ lim_edge_nfet_target_step }} fF/µm more there. So the fitted bias leaves
the step between the plateaus as its residual, tagged `spice-fit`: the card's bias-dependent
overlap (CGSL with CKAPPA).

L = 10 µm does not solve in 2D ({doc}`/limitations/moscap2d`). This deviates from the plan
in one respect. The plan has {py:func}`~gf180tcad.calibrate.cv.validate_cv` call
`moscap2d.simulate` itself. It reads the committed calibrated 2D results instead, so each
multi-hour 2D sweep runs once and serves both the results folder and the validation.

(cv-agreement-corners)=

## Corner bounds

The corner fits repeat this calibration against each of the other four SPICE
{term}`corners <corner>`. Each takes its corner's {term}`model card` offsets of {term}`XL`, {term}`XW` and the
overlap capacitances as fixed inputs. Its TOXE and VTH0 offsets move the start value and limits
of two numbers that stay fitted ({ref}`reproduce-corners`).

{numref}`tab-cv-agreement-nfet-05v0-corner-bounds` and {numref}`tab-cv-agreement-pfet-05v0-corner-bounds`
give each fitted number's lowest and highest value over the corners, beside the typical fit. The same bounds are drawn in
{numref}`Figure %s of What the calibration changes <fig-calibration-bounds>`. What the corner fits cannot see is on {doc}`/limitations/corners`.

**nfet_05v0**

```{include} /_generated/tcad/nfet_05v0/corners.inc.md
```

**pfet_05v0**

```{include} /_generated/tcad/pfet_05v0/corners.inc.md
```

## Reproduce

```
uv run --locked python -m gf180tcad.calibrate run --device nfet_05v0 --out results/tcad/calibration
uv run --locked python -m gf180tcad.calibrate validate --device nfet_05v0 --out results/tcad/validation
```

and the same for `pfet_05v0`. Each `run` is one {term}`sandbox` job of 1 CPU and 2 GiB. A second
run gives byte-identical files
({test}`tests/test_calibrate_cv.py::test_calibration_reproduces_the_committed_files`).

On {{ repro_calib_date }} both calibration runs were repeated on the project's machine, an
{{ repro_calib_cpu }}. The nfet took {{ repro_calib_nfet_duration }} and the pfet
{{ repro_calib_pfet_duration }}, and all {{ repro_calib_files }} files came out byte-identical
({repo}`results/host-calibration.json`). To write that record again after a recalibration or a
restamp, run
`uv run --locked python -m gf180tcad.hostrecord --kind calibration` on a clean checkout, then
`make manifest`.

Each `validate` also gives byte-identical files on a second run
({test}`tests/test_calibrate_cv.py::test_validation_reproduces_the_committed_files`). On
{{ repro_valid_date }} both validation runs were repeated on an {{ repro_valid_cpu }}. The nfet took
{{ repro_valid_nfet_duration }} and the pfet {{ repro_valid_pfet_duration }}. All
{{ repro_valid_files }} files came out byte-identical ({repo}`results/host-validation.json`).
When the validation files or their {term}`provenance` change, write that record again with
`uv run --locked python -m gf180tcad.hostrecord --kind validation` on a clean checkout, then
`make manifest`.

Each device has two result files. The calibration file of {py:mod}`gf180tcad.tcad.calibration`,
such as {repo}`nfet_05v0.json <results/tcad/calibration/nfet_05v0.json>`, is unchanged, so that
`--params calibrated` reads it. Everything else is in the second file, such as
{repo}`nfet_05v0.result.json <results/tcad/calibration/nfet_05v0.result.json>`, which records the
first file's sha256.
