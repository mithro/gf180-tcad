(moscap2d)=

# The 2D MOS capacitor and the C/Cox > 1 artefact

The 2D {term}`MOSCAP` is the {{ gdsfactory }} cell `nfet(volt="5.0V")` or `pfet(volt="5.0V")`
of the {{ gf180mcu_gdsfactory }}, cut across its gate ({py:mod}`gf180tcad.tcad.stack`). The vertical stack
and the doping come from the {term}`process files <process file>`
({repo}`data/process`), because the {term}`PDK`'s {{ gdsfactory }} layer stack has no {term}`gate oxide` and no
doping. {py:func}`gf180tcad.tcad.moscap2d.simulate` meshes the cross-section with
{{ gplugins_fork }}'s single-threaded {{ meshwell }} path and solves it at every gate bias with {{ DEVSIM }}:
{term}`QS <C–V>` (the counterpart of the {term}`SPICE` {term}`Cgg` of {term}`BSIM4`
`capMod=2`) and 1 MHz AC with every non-gate contact's charge response.

The cell, cut along its length, is drawn in {numref}`Figure %s of Definition of agreement <fig-agreement-cell>`.

## The structure

- **Thick oxide only.** The 5 V devices carry {term}`Dualgate` over the gate.
  {py:func}`~gf180tcad.tcad.stack.build` requires it and raises
  {py:class}`~gf180tcad.tcad.stack.DualgateMissing` otherwise
  ({test}`tests/tcad/test_moscap2d.py::test_dualgate_required`).
- **Cut.** Across the gate (along L) through the middle of the gate width, over the active area.
  The sides of the domain are zero-flux boundaries: the shallow trench isolation is not modelled.
- **Source and drain.** A Gaussian of peak `sd_peak_cm3` at the surface that falls to the body
  doping at the junction depth {term}`XJ`, with a lateral straggle equal to the vertical one (a
  project choice, {py:data}`~gf180tcad.tcad.stack.LATERAL_STRAGGLE_RATIO`) under the poly edge.
  The nfet peak is the {term}`model card`'s {term}`NSD`, 1e20 cm⁻³. The pfet card's NSD (6e16 cm⁻³) is no source/drain
  doping, so the pfet peak, 1e20 cm⁻³, is a `literature` value: Plummer, Deal and Griffin,
  *Silicon VLSI Technology* (Prentice Hall, 2000, [ISBN 0-13-085037-3](https://openlibrary.org/isbn/0130850373)), chapter 2, the CMOS
  flow's p⁺ source/drain implant.
- **Dielectric.** An oxide (the spacer and inter-layer dielectric) fills the domain above the
  silicon outside the gate, so the gate's outer fringe reaches the silicon, as it does on
  silicon and in {term}`BSIM4`'s CF.
- **Contacts.** The gate on top of the poly, the body under the whole body, and the source and
  drain at the cell's contact openings, each its own equation-free electrode, so every other
  outer boundary is zero-flux.
- **Normalisation.** The C per area divides the per-width Cgg by the drawn gate length. {term}`DLC`
  and the BSIM4 parasitics are never applied in 2D: the cross-section has its own overlap and
  fringe.

The parts and their doping are drawn in {numref}`Figure %s of Definition of agreement <fig-agreement-cell>`. The source/drain profile is in {numref}`fig-moscap2d-sd`.

(moscap2d-artefact)=

## The C/Cox > 1 artefact

**The symptom.** At the {{ meshwell }} defaults, an oxide off the 1 nm grid (15.2 nm) gives
C/{term}`Cox` above 1 in {term}`accumulation`. An early {term}`Phase 2` prototype gave 1.0039 at −5 V with a 15.2 nm oxide.
With the same structure at 16 nm it gave 0.9909 (see the
{repo}`Phase 2 plan <docs/superpowers/plans/2026-10-18-phase2-gplugins-devsim-moscap.md#task-11-2d-moscap-from-gdsfactory-geometry-and-the-ccox--1-artefact>`).

In 1D, C/Cox > 1 is impossible and does not occur ({ref}`mesh-convergence`). The diagnosis below
uses the simplest 2D structure that must equal 1D: the nfet stack extruded over 1 µm, with a gate
over the whole domain, no source or drain and zero-flux sides
({py:func}`gf180tcad.tcad.stack.uniform`). Every number is the QS C/Cox at −5 V
(accumulation) and the 2D/1D ratio minus 1 at the worst of five biases (−5, −1, 0.65, +2, +5 V);
the 1D reference is the converged 1D stack, C/Cox = 0.98099. Interfaces at 0.5 nm, grading 1.2.

Each mesh change adds to the ones above it in {numref}`tab-moscap2d-mesh-oxide-15p2nm` and
{numref}`tab-moscap2d-mesh-oxide-16nm`; the last row of each is the vertex-grid fix. These rows use a 2 nm oxide spacing; the 2D start mesh, `DEFAULT_2D`, uses 1 nm (see below).

~~~{table} The uniform stack with a 15.2 nm oxide, one mesh change per row.
:name: tab-moscap2d-mesh-oxide-15p2nm

| Mesh | C/Cox | Worst 2D/1D − 1 (%) |
|---|---|---|
| {{ meshwell }} defaults, oxide spacing 2 nm | **1.00126** | +2.07 |
| distance-field sampling cap lifted | 0.99989 | +1.93 |
| vertex grid 1e-6 µm (the fix) | 0.98666 | +0.58 |
~~~

~~~{table} The uniform stack with a 16 nm oxide, one mesh change per row.
:name: tab-moscap2d-mesh-oxide-16nm

| Mesh | C/Cox | Worst 2D/1D − 1 (%) |
|---|---|---|
| {{ meshwell }} defaults, oxide spacing 2 nm | 0.98765 | +0.66 |
| distance-field sampling cap lifted | 0.98623 | +0.55 |
| vertex grid 1e-6 µm (the fix) | 0.98623 | +0.55 |
~~~

The 16 nm oxide is unchanged by the vertex-grid fix because it lies on the 1 nm grid.

**The cause: meshwell rounds every vertex to 1 nm.** {{ meshwell }}'s `PolySurface` snaps each
vertex to its `point_tolerance`, which defaults to 1e-3 µm, and the plugin's cross-section path
leaves it at the default unless it is passed in. At the default, a 15.2 nm oxide is meshed
**15.0 nm** thick (its nodes span y = 0 to 0.015 µm). That makes {term}`Cox` 1.3 % too large.
It turns the 1D C/Cox of 0.981 into 1.0013 (and, in the prototype, into 1.0039).

The meshed and drawn oxide are compared in {numref}`fig-moscap2d-vertex`.

```{figure} /_generated/limitations/vertex-grid-light.svg
:name: fig-moscap2d-vertex
:figclass: only-light
:alt: Two bars of oxide seen from the side, top few nanometres only. On the left, grey grid lines 1 nm apart and the filled oxide stopping at 15 nm, below a dashed line at 15.2 nm. On the right the filled oxide reaches the dashed line.

The top of the {term}`nfet_05v0` start oxide, 15.2 nm thick in its {term}`process file`, meshed on
the {{ meshwell }} default vertex grid (left) and on the grid of the fix,
{py:data}`gf180tcad.tcad.stack.POINT_TOLERANCE_UM` (right). The dashed line is the drawn thickness,
the fill the meshed oxide.
```

```{figure} /_generated/limitations/vertex-grid-dark.svg
:figclass: only-dark
:alt: Two bars of oxide seen from the side, top few nanometres only. On the left, grey grid lines 1 nm apart and the filled oxide stopping at 15 nm, below a dashed line at 15.2 nm. On the right the filled oxide reaches the dashed line.

The top of the {term}`nfet_05v0` start oxide, 15.2 nm thick in its {term}`process file`, meshed on
the {{ meshwell }} default vertex grid (left) and on the grid of the fix,
{py:data}`gf180tcad.tcad.stack.POINT_TOLERANCE_UM` (right). The dashed line is the drawn thickness,
the fill the meshed oxide.
```


A 16 nm oxide lies on the 1 nm grid, so it is meshed exactly. That is why the two thicknesses disagree:
1.00126 against 0.98765 at the {{ meshwell }} defaults. The fix passes a `point_tolerance` through
the plugin's 2D path ({{ gplugins_fork }} [PR #8](https://github.com/mithro/gplugins/pull/8)); the 2D MOS capacitor
uses 1e-6 µm ({py:data}`gf180tcad.tcad.stack.POINT_TOLERANCE_UM`), so a 15.2 nm oxide is
meshed 15.2 nm thick, and any calibrated thickness within 1e-4 relative.

Every 2D run checks
the meshed geometry against the stack: the oxide, the poly, the body and every electrode. It
raises {py:class}`~gf180tcad.tcad.moscap2d.GeometryError` if it differs
({py:func}`~gf180tcad.tcad.moscap2d.check_geometry`). The source/drain profile is an analytic
function of the node position, and the lateral positions come from the layout (on its own 1 nm
grid), so no other part of the 2D path depends on the vertex grid.

**A smaller cause: meshwell's distance-field sampling.** {{ meshwell }} samples each curve of a
threshold size field at no more than 100 points, so on a 1 µm interface the 0.5 nm size
applies only near samples 10 nm apart: the interface spacing is then up to 2.0 nm (mean 0.9 nm). The
cap is lifted ({py:attr}`MeshSpec.MAX_SAMPLING <gf180tcad.tcad.mesh.MeshSpec.MAX_SAMPLING>`); the
interface spacing is then 0.51 nm everywhere. This is worth 0.14 % at 15.2 nm.

**What it is not.** Four other candidate causes are measured and ruled out:

- *Contact-charge discretisation where the oxide meets the contact.* The poly gate's contact is
  0.2 µm away from the oxide, and the gate charge is the gate contact's charge plus the poly's
  space charge. On the same structure meshed by {{ DEVSIM }}'s own tensor mesher at 0.05 nm,
  2D equals 1D to **2.1e-5** at every bias and the charges balance exactly. With source and drain,
  1 MHz AC gives Cgg = Σ Cxg over the body, source and drain to 2e-11. Not a cause.
- *Side boundaries.* L = 2 µm gives the same C per area as L = 1 µm (−5 V: 0.99988 against
  0.99989 Cox, with the 1 nm vertex grid). Not a cause.
- *Statistics.* Boltzmann in the accumulation layer and the degenerate poly. The 1D stack has the
  same statistics and stays below 1 (0.98099), and the tensor-meshed 2D stack equals it. Not a
  cause.
- *Normalisation area.* The meshed gate length is the drawn one; the error is in the
  thickness the area is multiplied by, Cox(15.2 nm) against a 15.0 nm mesh: the vertex grid
  above.

**The remainder after the fix is discretisation, and it is below the criteria.** With the geometry
exact, the 2D stack is still +0.44 % to +0.58 % above 1D at 0.5 nm. The tensor mesh at the same
0.5 nm interface spacing is +0.07 % to +0.28 %, the 1D-like spacing error; the rest comes from the
coarse triangles in the oxide, whose discrete capacitance is too large when the oxide spacing is
coarser than at its interfaces. The result with the 1 nm vertex grid of the {{ meshwell }} defaults is in
{numref}`tab-moscap2d-oxide-spacing`.

~~~{table} The worst 2D/1D difference at −5 V of each oxide spacing, with the 1 nm vertex grid.
:name: tab-moscap2d-oxide-spacing

| Oxide spacing (nm) | Worst 2D/1D − 1 at −5 V (%) | Minus the 1.3 % vertex-grid error (%) |
|---|---|---|
| 2 | +1.93 | +0.62 |
| 1 | +1.72 | +0.41 |
| 0.5 | +1.64 | +0.33 |
~~~

So the 2D start mesh ({py:attr}`MeshSpec.DEFAULT_2D <gf180tcad.tcad.mesh.MeshSpec.DEFAULT_2D>`) has a
1 nm oxide spacing. Both parts fall under {term}`uniform refinement`, so the 2D mesh-convergence
study sees them ({ref}`mesh-convergence-2d`).

(moscap2d-agreement)=

**The 2D-equals-1D criterion selects the mesh.** The extruded stack at `DEFAULT_2D` itself, the
coarsest level, is within 0.38 % of 1D on both plateaus but +0.55 % at the minimum of the
{term}`C–V` (nfet +0.5 V, pfet −0.5 V), where the {term}`depletion` region sets C. A bisection on the
uniform nfet stack (worst 2D/1D − 1 over −5, 0, +0.5, +1, +5 V) shows that the grading of the
body mesh through the depletion region sets it, not the oxide or the bulk spacing. `DEFAULT_2D`
has 0.5 nm interfaces, a 1 nm oxide spacing, a 100 nm bulk spacing and grading 1.2.
Its variants are in {numref}`tab-moscap2d-variants`.

~~~{table} The node count and worst 2D/1D difference of each variant of `DEFAULT_2D`.
:name: tab-moscap2d-variants

| Variant of `DEFAULT_2D` | Nodes | Worst 2D/1D − 1 |
|---|---|---|
| as it is | 101k | +0.55 % |
| bulk spacing 50 nm | 101k | +0.48 % |
| oxide spacing 0.5 nm | 147k | +0.57 % |
| every spacing × 0.707 (the next refinement level) | 154k | +0.45 % |
| grading 1.1 | 171k | +0.32 % |
~~~

The design spec requires both mesh convergence (less than 1 % on refinement) and, here, 2D = 1D
within 0.5 % ({test}`tests/tcad/test_moscap2d.py::test_2d_equals_1d_without_sd`), so the 2D
mesh-convergence study selects the coarsest level that meets both
({py:data}`gf180tcad.tcad.meshconv.AGREEMENT_1D`, {py:func}`gf180tcad.tcad.meshconv.agreement_1d`).
Its {repo}`selected.json <results/tcad/meshconv/moscap2d/nfet_05v0/selected.json>` and report record both criteria and the level each chooses
({ref}`mesh-convergence-2d`). C/Cox ≤ 1 at ±5 V holds at the selected level
({test}`tests/tcad/test_moscap2d.py::test_c_over_cox_le_1`).

(moscap2d-refine-grading)=

**A uniform refinement in 2D must refine the grading too.** Scaling every spacing by r and
keeping the grading, as the 1D study does, does not refine the 2D body mesh. The {{ meshwell }}
size field of the body grows linearly from the interface, size(d) = h_min + (grading − 1)·d up
to the bulk spacing
({py:meth}`MeshSpec.to_resolution_specs <gf180tcad.tcad.mesh.MeshSpec.to_resolution_specs>`),
so with the grading held fixed, beyond a few nm (the depletion region) every level has the
same size. Only the interfaces are refined. The 2D/1D agreement then converges on the
plateaus but not at the C–V minimum, and at the finest level it gets worse.

{numref}`tab-moscap2d-fixed-grading` gives the uniform nfet stack with the grading held fixed, 2D/1D − 1 by level (these results are not
committed). Levels 0 to 3 have 101k, 154k, 239k and 381k nodes. In the gate-bias column,
−5 V is accumulation, +0.5 V the C–V minimum, +1 V past the minimum and +5 V {term}`inversion`.
The last row is the worst of 21 biases.

~~~{table} The 2D/1D − 1 of the uniform nfet stack by level, with the grading held fixed.
:name: tab-moscap2d-fixed-grading

| Gate bias | Level 0 | Level 1 | Level 2 | Level 3 |
|---|---|---|---|---|
| −5 V | +0.38 % | +0.25 % | +0.18 % | +0.09 % |
| 0 V | +0.52 % | +0.45 % | +0.40 % | +0.46 % |
| +0.5 V | +0.55 % | +0.44 % | +0.40 % | +0.48 % |
| +1 V | −0.05 % | −0.22 % | −0.21 % | −0.41 % |
| +5 V | +0.25 % | +0.18 % | +0.15 % | +0.08 % |
| worst | 0.553 % | 0.463 % | 0.398 % | 0.483 % |
~~~

The pfet's worst values are 0.546, 0.518, 0.446 and 0.734 %. A uniform refinement scales the
size at every point, size_r(d) = r·size(d), so the slope scales as well:
grading' = 1 + (grading − 1)·r. {py:meth}`MeshSpec.scaled <gf180tcad.tcad.mesh.MeshSpec.scaled>`
does this with `refine_grading=True`, and the 2D study uses it
({py:data}`gf180tcad.tcad.meshconv.REFINE_GRADING`). 1D keeps the grading, since there it only
caps the ratio of neighbouring spacings.

The mesh size of both kinds of refinement is in {numref}`Figure %s of Mesh convergence of the TCAD MOS capacitors <fig-meshconv-grading>`.

(moscap2d-solver)=

## Two solver findings of the 2D sweep

- **Double precision and its fallback.** The QS {term}`sweep` runs in double precision
  ({ref}`moscap2d-precision` measures what that saves). The plugin retries a
  solve that fails in double precision in extended precision at the same {term}`tolerances <tolerance>`
  (`precision_fallback`). The 2D results record every such point (`extended_fallback`).
- **A relative criterion that is unreachable at a potential near 0 V.** {{ DEVSIM }}'s relative error is
  |update| / (|ψ| + 1e-10 V) per node, summed over the equations and regions of the device
  ([`src/Equation/Equation.cc`](https://github.com/devsim/devsim/blob/c83824c7a84e3154b690e4d59966a136fb00296f/src/Equation/Equation.cc),
  [`src/Geometry/Region.cc` and `Device.cc`](https://github.com/devsim/devsim/tree/c83824c7a84e3154b690e4d59966a136fb00296f/src/Geometry)
  of DEVSIM 2.11.1). Where the
  potential passes through 0 V in the charge-free dielectric next to the gate, the 1e-10 criterion
  asks for an update below 1e-10·(|ψ| + 1e-10 V), 1e-20 V at ψ = 0. That is beyond the round-off of the linear solve (1.6–1.7e-16 V,
  in double and extended precision alike). At the nfet's −0.6 V point, on three of the four
  refinement levels, {term}`Newton's method <Newton iteration>` stalls there for 45 iterations. The plugin's `roundoff_accept` accepts
  such a solve only under narrow conditions (every potential update ≤ the 1e-12 V `abs_tol` and
  ≤ 32·eps·max|ψ| over the last 10 iterations, a plateau of the relative error, and a node
  with |ψ| small enough to explain it), after solving it again to that round-off state, because
  DEVSIM restores the previous solution of a solve it calls non-converged. Every accepted point is
  recorded. At the nfet level-1 point the accepted update is {{ lim_roundoff_update }} V (the bound
  {{ lim_roundoff_bound }} V), the dielectric's smallest |ψ| is {{ lim_roundoff_min_psi }} V (region
  {{ lim_roundoff_region }} of the {repo}`report <results/tcad/meshconv/moscap2d/nfet_05v0/report.json>`). Cgg there is smooth against its neighbours (second
  difference 1.20e-3 C against 1.19e-3 on the level that needed no acceptance). A ±0.1 mV
  nudge of the gate bias reproduces it within 5e-9, but that check was run on the identical
  {py:mod}`meshconv <gf180tcad.tcad.meshconv>` level-1 {term}`job`, not on the production results
  folder. The production run's acceptances are checked by the second difference alone. The two
  {py:mod}`meshconv <gf180tcad.tcad.meshconv>` level-2 acceptances (at −0.601 V and −0.599 V)
  are unchecked.

The accepted solves of the mesh-convergence study sit where the criterion asks for less than the round-off, as {numref}`fig-moscap2d-roundoff` shows.

```{figure} /_generated/limitations/roundoff-light.svg
:name: fig-moscap2d-roundoff
:figclass: only-light
:alt: A log-log plot: a line rising from 1e-20 V at small potentials, three dots above it at 3e-8 to 3e-7 V of potential and 1.5e-16 V of update, and a dashed level line above the dots.

The potential update the relative criterion asks for at a node, 1e-10 × (|psi| + 1e-10 V), against
the node's potential |psi| (solid). The dots are the three solves of the nfet 2D mesh-convergence
study accepted at round-off, at their smallest |psi| and their update. The dashed line is the
acceptance bound ({repo}`report <results/tcad/meshconv/moscap2d/nfet_05v0/report.json>`).
```

```{figure} /_generated/limitations/roundoff-dark.svg
:figclass: only-dark
:alt: A log-log plot: a line rising from 1e-20 V at small potentials, three dots above it at 3e-8 to 3e-7 V of potential and 1.5e-16 V of update, and a dashed level line above the dots.

The potential update the relative criterion asks for at a node, 1e-10 × (|psi| + 1e-10 V), against
the node's potential |psi| (solid). The dots are the three solves of the nfet 2D mesh-convergence
study accepted at round-off, at their smallest |psi| and their update. The dashed line is the
acceptance bound ({repo}`report <results/tcad/meshconv/moscap2d/nfet_05v0/report.json>`).
```


(moscap2d-precision)=

## The time of a QS point in each precision

The timing runs QS points 1 to {{ lim_prec_last }} of the nfet W 10 / L 0.6 µm cell. It takes the
path a 2D job takes ({repo}`experiments/precision-timing`), with the fallback to extended
precision turned off in double precision. Each precision ran
{{ lim_prec_runs }} times, alternating, on one host with one CPU. Point 1 also counts meshing and
the equilibrium solve, so each run times the {{ lim_prec_points }} points after it.

The median timed point took {{ lim_prec_double_s }} s in double precision and
{{ lim_prec_extended_s }} s in extended precision ({numref}`fig-moscap2d-precision-timing`). The
Cgg per area of every run agrees with the first within {{ lim_prec_diff }}, relative. The records
are {repo}`results/precision-timing`.

```{figure} /_generated/limitations/precision-timing-light.svg
:name: fig-moscap2d-precision-timing
:figclass: only-light
:alt: Line chart of the time per QS point in seconds against the bias point, from point 2 to point 10. Two lines, one per double-precision run, lie flat and low. Two lines, one per extended-precision run, lie flat and higher.

The nfet W 10 / L 0.6 µm cell's QS points 2 to 10: the time each point took, in each timing run.
Solid: the first run of each precision; dashed: the second.
```

```{figure} /_generated/limitations/precision-timing-dark.svg
:figclass: only-dark
:alt: Line chart of the time per QS point in seconds against the bias point, from point 2 to point 10. Two lines, one per double-precision run, lie flat and low. Two lines, one per extended-precision run, lie flat and higher.

The nfet W 10 / L 0.6 µm cell's QS points 2 to 10: the time each point took, in each timing run.
Solid: the first run of each precision; dashed: the second.
```

(moscap2d-sd)=

## The source/drain peak moves the 2D Cgg

The pfet source/drain peak, `sd_peak_cm3` = 1e20 cm⁻³, is a `literature` value, not a card value.
With the junction depth {term}`XJ` fixed, the peak also sets the straggle. At the calibrated
values it is {{ lim_sd_straggle_lo_nm }}, {{ lim_sd_straggle_ref_nm }} and {{ lim_sd_straggle_hi_nm }} nm
for 5e19, 1e20 and 2e20 cm⁻³. The peak and the straggle together set how far the p⁺ edge reaches
under the gate. Fixing XJ is a modelling choice that couples the peak and the straggle.

The three profiles are in {numref}`fig-moscap2d-sd`.

```{figure} /_generated/limitations/sd-profile-light.svg
:name: fig-moscap2d-sd
:figclass: only-light
:alt: Two plots of doping on a log axis. Top: three Gaussian curves against depth that all cross a dashed body-doping line at the same depth, XJ. Bottom: the same three along the surface, falling under the gate and reaching the body doping at slightly different distances.

The {term}`pfet_05v0` source/drain doping at the calibrated values for the peaks 5e19, 1e20 and 2e20
cm⁻³, with {term}`XJ` fixed ({py:func}`gf180tcad.tcad.stack.sd_straggle_um`). Top: against depth
inside the source/drain, away from the gate edge. Bottom: along the surface, the gate edge
at 0, where each is half its peak. The dashed line is the body doping.
```

```{figure} /_generated/limitations/sd-profile-dark.svg
:figclass: only-dark
:alt: Two plots of doping on a log axis. Top: three Gaussian curves against depth that all cross a dashed body-doping line at the same depth, XJ. Bottom: the same three along the surface, falling under the gate and reaching the body doping at slightly different distances.

The {term}`pfet_05v0` source/drain doping at the calibrated values for the peaks 5e19, 1e20 and 2e20
cm⁻³, with {term}`XJ` fixed ({py:func}`gf180tcad.tcad.stack.sd_straggle_um`). Top: against depth
inside the source/drain, away from the gate edge. Bottom: along the surface, the gate edge
at 0, where each is half its peak. The dashed line is the body doping.
```


A factor of two in the peak moves the pfet Cgg most in depletion. The runs are the calibrated
cells at W = 10 µm with the fitted poly length bias, at 21 gate biases
({repo}`results/sd-sensitivity/pfet_05v0-w10p0_l0p50.json`,
{repo}`results/sd-sensitivity/pfet_05v0-w10p0_l2p00.json`).

At {term}`Lmin` (0.5 µm) the peaks 5e19 and 2e20 cm⁻³ against 1e20 cm⁻³ move it by
{{ lim_sd_lmin_lo_worst_pct }} % / {{ lim_sd_lmin_hi_worst_pct }} % at worst. In accumulation they
move it by {{ lim_sd_lmin_lo_acc_pct }} % / {{ lim_sd_lmin_hi_acc_pct }} %, and in inversion by
{{ lim_sd_lmin_lo_inv_pct }} % / {{ lim_sd_lmin_hi_inv_pct }} %. At L = 2 µm the same three changes
are {{ lim_sd_l2_lo_worst_pct }} % / {{ lim_sd_l2_hi_worst_pct }} %,
{{ lim_sd_l2_lo_acc_pct }} % / {{ lim_sd_l2_hi_acc_pct }} % and
{{ lim_sd_l2_lo_inv_pct }} % / {{ lim_sd_l2_hi_inv_pct }} %
([issue #203](https://github.com/mithro/gf180-tcad/issues/203)).

The changes are smaller at L = 2 µm. There the 5e19 change is {{ lim_sd_ratio_acc }} times the
Lmin change in accumulation and {{ lim_sd_ratio_worst }} times the Lmin change at worst. The
length ratio, 0.5 / 2, is {{ lim_sd_ratio_length }}.

The 2D Lmin depletion Cgg therefore carries up to {{ lim_sd_lmin_lo_worst_pct }} % /
{{ lim_sd_lmin_hi_worst_pct }} % from this value. This belongs in the uncertainty list of the
calibration and the comparison (Phase 2 plan:
{repo}`calibration <docs/superpowers/plans/2026-10-18-phase2-gplugins-devsim-moscap.md#task-12-calibrate-against-spice-cggvg>`,
{repo}`results pages <docs/superpowers/plans/2026-10-18-phase2-gplugins-devsim-moscap.md#task-13a-tcad-results-and-docs-pages>`).
The test {test}`tests/test_sd_sensitivity.py::test_sd_numbers_are_the_records` checks these
numbers against the records. The {term}`sandbox` test
{test}`tests/tcad/test_moscap2d.py::test_pfet_sd_rerun_matches_the_record` reruns the cells and
compares them with the records.

(moscap2d-l2)=

## The L = 2 µm cells: QS only, resumed, and their memory growth

- **QS only.** The L = 2 µm cells have no AC result. Their {repo}`folders <results/tcad/moscap2d/nfet_05v0/start/w10p0_l2p00>` hold no {repo}`cgx.csv <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cgx.csv>` like Lmin's. Their AC
  sweep needs the {term}`drift-diffusion` small-signal solve, and that fails in {{ DEVSIM }}'s direct
  solver ({term}`UMFPACK` 5.1, "umfpack numeric failed") at this size, as the L = 10 µm cell's equilibrium
  solve does ({ref}`moscap2d-l10`). The {term}`job` files record it (`ac` is
  {py:data}`~gf180tcad.tcad.moscap2d.AC_INFEASIBLE`, `ac_points` is 0). This is an open
  correctness problem, tracked in [issue #59](https://github.com/mithro/gf180-tcad/issues/59).
- **Resumed after out-of-memory restarts.** The committed start-value L = 2 µm QS sweeps run under a memory
  cap. The service manager restarts a sweep after it is killed, and each restart resumes from the
  last saved point ({py:func}`~gf180tcad.tcad.moscap2d.resume_count`). The job files record
  4 restarts for each device in `resumed`. The nfet restarts after points 57, 97, 136 and 173,
  the pfet after points 34, 73, 113 and 162. The hand-off between points is the saved state. A resumed sweep agrees
  with an uninterrupted one within the solver's relative tolerance
  ({py:data}`~gf180tcad.tcad.moscap1d.REL_TOL`) but is not byte-identical to it.
  The restart counts in these job files were written after the runs, from the progress logs.
- **The calibrated L = 2 µm cells are resumed too.** Each job file's `resumed` is one less than its
  attempts in {numref}`tab-moscap2d-cell-times`. Their progress logs show the nfet restarting
  after points 44, 108 and 171, the pfet after 63, 120 and 189. Each restart followed a kill at
  the 16 GiB cap.
- **The per-point memory growth is freed heap that the allocator kept.** Without a trim, the
  calibrated nfet L = 2 µm sweep grows with every point. With a trim after each point it stays
  flat, with no restart. {numref}`fig-moscap2d-memory-trim` shows both runs
  ([issue #233](https://github.com/mithro/gf180-tcad/issues/233)).
- **A 2D sweep restarts itself before the memory limit.** After every saved point the job
  trims the heap and logs its memory ({py:mod}`gf180tcad.tcad.jobmem`). Past
  {py:data}`~gf180tcad.tcad.jobmem.BUDGET_FRACTION` (75 %) of the limit, after
  growth of {py:data}`~gf180tcad.tcad.jobmem.GROWTH_FRACTION` (20 %) of the limit, it restarts in a fresh
  process. That process resumes at the next point; `resumed` counts each restart.
- **Two runs of one job can restart at different points.** The restart points depend on the
  memory limit (`--mem`) and on the host's allocator. So `resumed` can differ between the runs.
  Their QS values agree within the solver's relative tolerance
  ([issue #234](https://github.com/mithro/gf180-tcad/issues/234)).

The trimmed rerun ran all {{ lim_trim_points }} points of the calibrated nfet L = 2 µm cell in one
process, with {{ lim_trim_restarts }} restarts. After each point's trim the resident memory was
{{ lim_trim_rss_min }} to {{ lim_trim_rss_max }} MiB, and the trim freed {{ lim_trim_freed_mean }} MiB
per point on average. Its capacitances differ from the committed cell's by at most
{{ lim_trim_diff }}, relative, below the solver's relative tolerance
({py:data}`~gf180tcad.tcad.moscap1d.REL_TOL`). The record is
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00.json`, written by
{repo}`experiments/memory-trim/record.py`.

The same sweep without the trim or the self-restart held {{ lim_untrimmed_rss_first }} MiB after
its first point and {{ lim_untrimmed_rss_last }} MiB after point {{ lim_untrimmed_points }}. The
{term}`sandbox` then stopped it at the 16 GiB limit. Over those points, from −5 V to
{{ lim_untrimmed_last_vg }} V, a straight line fitted by least squares rises
{{ lim_untrimmed_growth }} MiB per point. The record is
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed.json`, run by
{repo}`experiments/memory-trim/untrimmed.py`.

The sweep then resumed from its saved state in a fresh process. A fresh process starts with a
fresh heap, so each process's memory is its own and its levels do not carry over. It held
{{ lim_untrimmed1_rss_first }} MiB after point {{ lim_untrimmed1_first }}, and
{{ lim_untrimmed1_rss_last }} MiB after point {{ lim_untrimmed1_last }}
({{ lim_untrimmed1_last_vg }} V). The limit stopped it again there. Over those points the fitted
line rises {{ lim_untrimmed1_growth }} MiB per point.

A second resume finished the sweep. It held {{ lim_untrimmed2_rss_first }} MiB after point
{{ lim_untrimmed2_first }}, and {{ lim_untrimmed2_rss_last }} MiB after point
{{ lim_untrimmed2_last }} ({{ lim_untrimmed2_last_vg }} V). Its line rises
{{ lim_untrimmed2_growth }} MiB per point.

Each later process's line rises faster than the one before. The records of the two resumes are
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed-from98.json` and
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed-from172.json`.

```{figure} /_generated/limitations/memory-trim-light.svg
:name: fig-moscap2d-memory-trim
:figclass: only-light
:alt: Line chart of memory in GiB against the QS bias point. The resident memory after the trim runs flat at about 2.3 GiB from the first point to the last. The memory freed by the trim runs between one and four GiB. Without the trim there are three rising lines, one per process: from near 7.5 GiB to about 16 GiB at point 97, with a few drops of up to about 1 GiB; from near 4 GiB at point 98 to about 16 GiB at point 171; and from near 4 GiB at point 172 to about 10 GiB at point 201. Each later line rises more steeply. A dashed line marks the container limit at sixteen GiB.

The calibrated nfet L = 2 µm cell's QS sweep: the resident memory after each point with the
heap trim and without it, and what the trim freed, against the point. The dashed line is the
16 GiB container limit. The untrimmed sweep ran in three processes: the sandbox stopped the
first two at the limit, and each next one resumed from the saved points.
```

```{figure} /_generated/limitations/memory-trim-dark.svg
:figclass: only-dark
:alt: Line chart of memory in GiB against the QS bias point. The resident memory after the trim runs flat at about 2.3 GiB from the first point to the last. The memory freed by the trim runs between one and four GiB. Without the trim there are three rising lines, one per process: from near 7.5 GiB to about 16 GiB at point 97, with a few drops of up to about 1 GiB; from near 4 GiB at point 98 to about 16 GiB at point 171; and from near 4 GiB at point 172 to about 10 GiB at point 201. Each later line rises more steeply. A dashed line marks the container limit at sixteen GiB.

The calibrated nfet L = 2 µm cell's QS sweep: the resident memory after each point with the
heap trim and without it, and what the trim freed, against the point. The dashed line is the
16 GiB container limit. The untrimmed sweep ran in three processes: the sandbox stopped the
first two at the limit, and each next one resumed from the saved points.
```

The growth rate also differs between runs of the same points. The first earlier attempt above
reached the 16 GiB limit after point 44. This December run held {{ lim_repeat_same_last }} MiB
after point {{ lim_repeat_points }}.

Two repeats of points 1 to
{{ lim_repeat_points }} ran one after the other on the same host (issue #281). The second turned off
transparent huge pages for the job. {numref}`tab-moscap2d-repeat-rss` sets the three runs
side by side.

~~~{table} The untrimmed runs over the same first points, one run per row. Huge pages were on in all but the last.
:name: tab-moscap2d-repeat-rss

| Run | After point 1 (MiB) | After point {{ lim_repeat_points }} (MiB) | Highest (MiB) | Growth (MiB per point) |
|---|---:|---:|---:|---:|
| December run | {{ lim_repeat_same_first }} | {{ lim_repeat_same_last }} | {{ lim_repeat_same_peak }} | {{ lim_repeat_same_growth }} |
| Repeat | {{ lim_repeat_on_first }} | {{ lim_repeat_on_last }} | {{ lim_repeat_on_peak }} | {{ lim_repeat_on_growth }} |
| Repeat, pages off | {{ lim_repeat_off_first }} | {{ lim_repeat_off_last }} | {{ lim_repeat_off_peak }} | {{ lim_repeat_off_growth }} |
~~~

Growth is the slope of a {term}`least-squares fit` over the points. With the same code and
settings, the two runs with huge pages on grew at different rates. Turning huge pages off changed
the rate by less than those two runs differ. These runs do not show what sets the rate.

{numref}`fig-moscap2d-memory-repeats` draws the three runs. The repeats' records are
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00-repeat-thp-on.json` and
{repo}`results/memory-trim/nfet_05v0-w10p0_l2p00-repeat-thp-off.json`.

```{figure} /_generated/limitations/memory-repeats-light.svg
:name: fig-moscap2d-memory-repeats
:figclass: only-light
:alt: Line chart of resident memory in GiB against the QS bias point, points 1 to 45, with three lines. The December run, with huge pages on, dips to about 6.6 GiB at point 2 and rises to about 11.5 GiB, with one drop of about 1.2 GiB at point 30. The repeat with huge pages on climbs to about 8.9 GiB, falls to about 5.6 GiB at point 11, and ends near 8.7 GiB after drops of about 0.5 to 0.7 GiB. The repeat with huge pages off moves between about 6.8 and 9.0 GiB with drops of about 0.5 to 1.6 GiB, and ends near 8.5 GiB. A dashed line marks the container limit at sixteen GiB.

The calibrated nfet L = 2 µm cell's QS sweep without the heap trim, over its first points: the
resident memory after each point in three runs of the same code, and the 16 GiB container limit.
```

```{figure} /_generated/limitations/memory-repeats-dark.svg
:figclass: only-dark
:alt: Line chart of resident memory in GiB against the QS bias point, points 1 to 45, with three lines. The December run, with huge pages on, dips to about 6.6 GiB at point 2 and rises to about 11.5 GiB, with one drop of about 1.2 GiB at point 30. The repeat with huge pages on climbs to about 8.9 GiB, falls to about 5.6 GiB at point 11, and ends near 8.7 GiB after drops of about 0.5 to 0.7 GiB. The repeat with huge pages off moves between about 6.8 and 9.0 GiB with drops of about 0.5 to 1.6 GiB, and ends near 8.5 GiB. A dashed line marks the container limit at sixteen GiB.

The calibrated nfet L = 2 µm cell's QS sweep without the heap trim, over its first points: the
resident memory after each point in three runs of the same code, and the 16 GiB container limit.
```

The start L = 2 µm cells have {{ lim_cell_nfet_start_w10p0_l2p00_nodes }} nodes (nfet) and
{{ lim_cell_pfet_start_w10p0_l2p00_nodes }} (pfet). The calibrated ones have
{{ lim_cell_nfet_calibrated_w10p0_l2p00_nodes }} and {{ lim_cell_pfet_calibrated_w10p0_l2p00_nodes }}.

The resumed start cells are the dotted QS curves of {numref}`fig-moscap2d-ccox`, with no AC points.

(moscap2d-reproduce)=

## `make reproduce` does not reproduce the 2D files

`make reproduce` ({ref}`one-command`) reruns the committed 2D cells with today's code, but the
committed 2D {term}`job` files cannot come out byte for byte:

- **Job files without `ac` and `resumed`.** Older code wrote the job files of the Lmin cells
  (`w10p0_l0p60`, `w10p0_l0p50`). Their {repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.meta.json>` has no `ac` and no `resumed` entry. The current job writes both
  (`"ac": "computed"`, `"resumed": {}`).
- **Resumed sweeps.** The L = 2 µm cells are resumed sweeps, four restarts each
  ({ref}`moscap2d-l2`): `resumed` records
  `{"qs": 4}`. A resumed sweep is not byte-identical to an uninterrupted one.
- **Updated without a rerun.** The {term}`provenance` of the 2D mesh convergence and of
  the 2D jobs records the current generator hash. There is one hash per results folder
  ({ref}`tcad-provenance`, [issue #34](https://github.com/mithro/gf180-tcad/issues/34)). The
  files were not regenerated with that code. So nothing shows that today's code gives their bytes.

So a full `make reproduce` is expected to report at least the four 2D
{repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.meta.json>` files in
`manifest verify`. This holds as long as these are the committed 2D results. Under the same
condition the L = 2 µm {repo}`cv.csv <results/tcad/moscap2d/nfet_05v0/start/w10p0_l2p00/cv.csv>`
is expected there too. A resumed sweep agrees with an uninterrupted one only within the solver
tolerance.

No end-to-end
run of a full `make reproduce` is recorded. All the 1D results are reproduced byte for byte locally, and the calibrated 1D
results on GitHub-hosted runners ({ref}`cross-host-tcad`).

The resumed sweeps are the dotted curves of {numref}`fig-moscap2d-ccox`.

(moscap2d-meshes)=

## The meshes are not committed

Each {term}`job` under {repo}`results/tcad/moscap2d` has a 25–62 MB
{repo}`mesh.msh <.gitignore#L15>` ({{ gmsh }} MSH 2.2). They are
git-ignored ({repo}`results/**/mesh.msh <.gitignore#L15>`) and left out of the {py:mod}`manifest <gf180tcad.manifest>`;
the job's {repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.meta.json>` records the sha256 of the mesh as `mesh_sha256`. The mesh is a function of
the committed cell geometry and the committed
{repo}`selected.json <results/tcad/meshconv/moscap2d/nfet_05v0/selected.json>` of the
{ref}`mesh-convergence study <mesh-convergence>` (nfet; the pfet's is beside it), so it regenerates
byte for byte. Run this in the {term}`TCAD` image (here the nfet at Lmin; for the pfet use the device
{repo}`pfet_05v0 <data/process/pfet_05v0.toml>` and its geometries `w10p0_l0p50` and `w10p0_l2p00`,
for the nfet L = 2 µm the geometry `w10p0_l2p00`):

```
python3 -c "
from gf180tcad.tcad import __main__ as cli, meshconv, moscap2d, stack
device, gid = 'nfet_05v0', 'w10p0_l0p60'
proc, _ = cli.load_params(device, 'start')
xs = stack.build(proc, stack.cell(device, cli.geometry_of(device, gid)), with_sd=True)
dd = moscap2d.build_device(xs, meshconv.selected_spec(device, 2), mesh_file='mesh.msh')
dd.delete_device()
"
```

Its `sha256sum mesh.msh` must equal the `mesh_sha256` in
{repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.meta.json>`
({repo}`tests/tcad/test_moscap2d.py` checks a regenerated mesh placed beside the job's files). A full
rerun of a job with `python -m gf180tcad.tcad moscap --device nfet_05v0 --dim 2 --params start
--geometry w10p0_l0p60 --out <tree root>` writes the mesh too, and the
{py:func}`~gf180tcad.tcad.moscap2d.simulate` it runs takes hours.

The mesh size the selected file sets is in {numref}`Figure %s of Mesh convergence of the TCAD MOS capacitors <fig-meshconv-grading>`. The window a reduced mesh artefact keeps is in {numref}`Figure %s of Reproduce <fig-mesh-window>`.

**Output cache.** Instead of regenerating it, a mesh can be fetched from the shared
{ref}`output cache <output-cache>` ({repo}`tools/output-cache`), keyed by its `mesh_sha256`.
None of the four committed start-value 2D jobs' meshes is in the cache, nor on any disk:
`tools/output-cache status` reports all four as absent. The cache holds the meshes of the
calibrated cells of [issue #35](https://github.com/mithro/gf180-tcad/issues/35), listed on {doc}`/reproduce/output-cache`. Once a mesh is in the cache,
`tools/output-cache pull results/tcad/moscap2d/<device>/<params>/<geometry>/mesh.msh` writes it
into place only if its sha256 matches. The cache is regenerable and holds no provenance; the
committed {repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.meta.json>` stays the truth.

(moscap2d-mesh-artefact)=

## The reduced mesh artefact

The mesh pictures come from a committed reduced mesh artefact per 2D cell, not from the full mesh.
The window rule and the file format are in {ref}`mesh-artefact`. The artefact of the calibrated
nfet at W10/L0.6 is in {numref}`fig-mesh-artefact-l0p60`.

```{figure} /_generated/tcad/nfet_05v0/w10p0_l0p60_mesh_calibrated-light.svg
:name: fig-mesh-artefact-l0p60
:figclass: only-light
:alt: The mesh around the gate of the calibrated nfet W10/L0.6 cell: small triangles, densest in a thin band at the silicon surface under the gate, coloured by region: the gate on top, the gate oxide under it, the insulator beside the gate and the silicon body below.

The committed reduced mesh artefact of the calibrated nfet W10/L0.6 cell, drawn to scale from
{repo}`results/tcad/meshes/stable/nfet_05v0/calibrated/w10p0_l0p60`.
```

```{figure} /_generated/tcad/nfet_05v0/w10p0_l0p60_mesh_calibrated-dark.svg
:figclass: only-dark
:alt: The mesh around the gate of the calibrated nfet W10/L0.6 cell: small triangles, densest in a thin band at the silicon surface under the gate, coloured by region: the gate on top, the gate oxide under it, the insulator beside the gate and the silicon body below.

The committed reduced mesh artefact of the calibrated nfet W10/L0.6 cell, drawn to scale from
{repo}`results/tcad/meshes/stable/nfet_05v0/calibrated/w10p0_l0p60`.
```

Each calibrated 2D cell has one, in {repo}`results/tcad/meshes/stable`. The cuts ran in the
{term}`stable TCAD image`, which made the 2D jobs. Each artefact records the full mesh's sha256,
and it equals the job's committed `mesh_sha256`
({test}`tests/test_meshcut.py::test_committed_artefacts_match_their_jobs`).
The artefacts are in {numref}`tab-moscap2d-artefacts`.

~~~{table} The size of the reduced mesh artefact of each calibrated 2D cell.
:name: tab-moscap2d-artefacts

| Cell | Nodes kept | Triangles kept | Full-mesh triangles | Size (bytes) |
|---|---|---|---|---|
| nfet `w10p0_l0p60` | 109188 | 216407 | 451341 | 3444020 |
| nfet `w10p0_l0p70` | 123989 | 245698 | 490416 | 3928161 |
| nfet `w10p0_l1p00` | 169991 | 336824 | 611577 | 5372303 |
| nfet `w10p0_l2p00` | 316448 | 626859 | 1011620 | 10058583 |
| nfet `w1p6_l0p70` | 123989 | 245698 | 490416 | 3928161 |
| pfet `w10p0_l0p50` | 93543 | 185407 | 410480 | 2943782 |
| pfet `w10p0_l0p70` | 123351 | 244427 | 489146 | 3913892 |
| pfet `w10p0_l1p00` | 168640 | 334122 | 608867 | 5367277 |
| pfet `w10p0_l2p00` | 313845 | 621643 | 1006380 | 10039177 |
| pfet `w1p6_l0p70` | 123351 | 244427 | 489146 | 3913892 |
~~~

The sizes come from each meta file's `size_bytes`. A W1.6/L0.7 cell has the W10/L0.7 mesh,
so its `.npz` has the same bytes. In the two `w10p0_l2p00` cells the window is wider than the
cell. There a quarter of the gate length is 0.5 µm by our arithmetic, more than the source or
the drain is wide. Their widths are in each meta file's `region_bounds_um`.

The 2D start cells have no artefact. Their full meshes are in no cache and on no disk, so
each must be regenerated first ([issue #149](https://github.com/mithro/gf180-tcad/issues/149)).
Their geometry pages say why they have no mesh picture.

**Memory and time of a cut.** The nfet W10/L0.6 cut was measured alone in a 4 GiB
{term}`sandbox` with one CPU. Its peak memory, under an eighth of the limit, and its wall time
are in the {ref}`run record <reproduce-meshcut-memory>`. The 4 GiB limit stays, because the
`w10p0_l2p00` full meshes have more than twice as many triangles. The ten cuts and their exit codes
are on {ref}`tcad-provenance`.

**A regenerated mesh.** {test}`tests/tcad/test_meshcut_job.py::test_regenerated_mesh_sha_reported`
meshed the calibrated nfet W10/L0.6 cell again in the stable image. Its sha256 equals the
committed `mesh_sha256`.

(moscap2d-calibrated)=

## The calibrated 2D cells

The calibrated 2D jobs ({ref}`cv-agreement-validation`, issue #35) run the committed
cells with `--params calibrated`, one 16 GiB {term}`job` at a time. Each cell's poly is longer
by the fitted poly length bias at each gate end ({ref}`moscap2d-edge`).

Two of them are compared with SPICE in {numref}`fig-moscap2d-validation`. Every compared cell's crossing shift and plateau difference is in {numref}`fig-moscap2d-metrics`.

```{figure} /_generated/limitations/twod-validation-light.svg
:name: fig-moscap2d-validation
:figclass: only-light
:alt: Two panels of gate capacitance against voltage, each with a black SPICE curve inside a grey band and a dashed 2D curve. In the nfet panel the 2D curve lies above SPICE on the accumulation plateau and below it on the inversion plateau; in the pfet panel the two nearly meet. In each, a filled dot on a dotted level line sits left of a hollow ring on the SPICE curve.

{term}`Cgg` of the calibrated 2D cells nfet W10/L0.6 (top) and pfet W10/L2 (bottom) against u =
polarity × Vg. The black line is SPICE at the {term}`typical corner`, inside the grey band of its five
{term}`corners <corner>`; the dashed line is the 2D cell. The ring and the dot are the depletion crossings of SPICE
and of the 2D cell at the level C_mid (dotted), labelled with their shift
({repo}`results/tcad/validation`).
```

```{figure} /_generated/limitations/twod-validation-dark.svg
:figclass: only-dark
:alt: Two panels of gate capacitance against voltage, each with a black SPICE curve inside a grey band and a dashed 2D curve. In the nfet panel the 2D curve lies above SPICE on the accumulation plateau and below it on the inversion plateau; in the pfet panel the two nearly meet. In each, a filled dot on a dotted level line sits left of a hollow ring on the SPICE curve.

{term}`Cgg` of the calibrated 2D cells nfet W10/L0.6 (top) and pfet W10/L2 (bottom) against u =
polarity × Vg. The black line is SPICE at the {term}`typical corner`, inside the grey band of its five
{term}`corners <corner>`; the dashed line is the 2D cell. The ring and the dot are the depletion crossings of SPICE
and of the 2D cell at the level C_mid (dotted), labelled with their shift
({repo}`results/tcad/validation`).
```

```{figure} /_generated/limitations/twod-metrics-light.svg
:name: fig-moscap2d-metrics
:figclass: only-light
:alt: Two panels with one column per 2D cell, nfet in blue and pfet in orange. Top: every depletion-crossing shift but one lies below zero, all but two outside a grey band of ±50 mV, four of those markers hollow. Bottom: the nfet accumulation differences lie above zero and its inversion differences below, seven of them outside a grey band of ±5 %, all hollow; every pfet difference lies inside the band.

Every compared calibrated 2D cell ({repo}`results/tcad/validation`). Top: the shift of its depletion
crossing from SPICE's, with the ±50 mV tolerance shaded. Bottom: its largest signed difference from
SPICE on the accumulation (circles) and inversion (squares) plateaus, with the ±5 % tolerance shaded.
A hollow marker is a {term}`Same process` verdict: outside the tolerance, inside the SPICE corner window.
A filled marker outside the band is {term}`Disagree`.
```

```{figure} /_generated/limitations/twod-metrics-dark.svg
:figclass: only-dark
:alt: Two panels with one column per 2D cell, nfet in blue and pfet in orange. Top: every depletion-crossing shift but one lies below zero, all but two outside a grey band of ±50 mV, four of those markers hollow. Bottom: the nfet accumulation differences lie above zero and its inversion differences below, seven of them outside a grey band of ±5 %, all hollow; every pfet difference lies inside the band.

Every compared calibrated 2D cell ({repo}`results/tcad/validation`). Top: the shift of its depletion
crossing from SPICE's, with the ±50 mV tolerance shaded. Bottom: its largest signed difference from
SPICE on the accumulation (circles) and inversion (squares) plateaus, with the ±5 % tolerance shaded.
A hollow marker is a {term}`Same process` verdict: outside the tolerance, inside the SPICE corner window.
A filled marker outside the band is {term}`Disagree`.
```

{numref}`tab-moscap2d-cell-times` gives the node count, the sweep times and the QS attempts of
each committed cell.

~~~{table} The node count, sweep times and QS attempts of each committed calibrated 2D cell.
:name: tab-moscap2d-cell-times

| Cell | Nodes | QS sweep (min) | AC sweep (min) | QS attempts |
|---|---|---|---|---|
| nfet `w10p0_l0p60` | {{ lim_cell_nfet_calibrated_w10p0_l0p60_nodes }} | 101 | 96 | {{ lim_cell_nfet_calibrated_w10p0_l0p60_attempts }} |
| nfet `w10p0_l0p70` | {{ lim_cell_nfet_calibrated_w10p0_l0p70_nodes }} | 119 | 107 | {{ lim_cell_nfet_calibrated_w10p0_l0p70_attempts }} |
| nfet `w10p0_l1p00` | {{ lim_cell_nfet_calibrated_w10p0_l1p00_nodes }} | 146 | 131 | {{ lim_cell_nfet_calibrated_w10p0_l1p00_attempts }} |
| nfet `w10p0_l2p00` | {{ lim_cell_nfet_calibrated_w10p0_l2p00_nodes }} | 259 | none | {{ lim_cell_nfet_calibrated_w10p0_l2p00_attempts }} |
| nfet `w1p6_l0p70` | {{ lim_cell_nfet_calibrated_w1p6_l0p70_nodes }} | 113 | 108 | {{ lim_cell_nfet_calibrated_w1p6_l0p70_attempts }} |
| pfet `w10p0_l0p50` | {{ lim_cell_pfet_calibrated_w10p0_l0p50_nodes }} | 93 | 89 | {{ lim_cell_pfet_calibrated_w10p0_l0p50_attempts }} |
| pfet `w10p0_l0p70` | {{ lim_cell_pfet_calibrated_w10p0_l0p70_nodes }} | 113 | 106 | {{ lim_cell_pfet_calibrated_w10p0_l0p70_attempts }} |
| pfet `w10p0_l1p00` | {{ lim_cell_pfet_calibrated_w10p0_l1p00_nodes }} | 138 | 126 | {{ lim_cell_pfet_calibrated_w10p0_l1p00_attempts }} |
| pfet `w10p0_l2p00` | {{ lim_cell_pfet_calibrated_w10p0_l2p00_nodes }} | 257 | none | {{ lim_cell_pfet_calibrated_w10p0_l2p00_attempts }} |
| pfet `w1p6_l0p70` | {{ lim_cell_pfet_calibrated_w1p6_l0p70_nodes }} | 121 | 106 | {{ lim_cell_pfet_calibrated_w1p6_l0p70_attempts }} |
~~~

The node count is the `node_count` of each cell's
{repo}`cv.meta.json <results/tcad/moscap2d/nfet_05v0/calibrated/w10p0_l0p60/cv.meta.json>`. The
sweep times are the last `elapsed` of each sweep's progress log, meshing included, summed over the
attempts. QS has 201 points and AC 21. The QS attempts are one more than the meta's `resumed`
count.

Neither L = 2 µm cell has an AC sweep ({ref}`moscap2d-l2`).
In each L = 2 µm cell the first three QS attempts reached the 16 GiB cap and were killed.
The fourth resumed at its last saved point and finished.

No job had an extended-precision fallback, and no job accepted a solve at round-off
(`qs_roundoff_accepted` is empty in every meta; {ref}`moscap2d-solver` gives the conditions).

Each meshed oxide is the calibrated value:
16.05 nm for the nfet and 15.721 nm for the pfet. The meshes are not committed ({ref}`moscap2d-meshes`); the output cache
({doc}`/reproduce/output-cache`) holds them under their `mesh_sha256`. The `--resume` scratch
directory of these jobs is outside the checkout, because the {term}`sandbox` refuses one
inside it ([issue #55](https://github.com/mithro/gf180-tcad/issues/55)).

**W1.6/L0.7 adds no 2D information.** The 2D cut has no width dependence.
The function {py:func}`~gf180tcad.tcad.stack.build` cuts the cell along L, through the middle of the gate
width. It keeps only the intervals of the active area, the gate and the contacts
on that line. The width enters only as `w_um`, which scales `cgg_total`.

W1.6/L0.7 therefore gives the per-width solve of W10/L0.7 when the PDK cell has the same
intervals on that line. The committed nfet W1.6/L0.7 job shows it. Its mesh is the W10/L0.7 mesh,
and its `cgg_per_um` equals the W10/L0.7 cell's at all 201 points
({test}`tests/test_calibrate_cv.py::test_w1p6_l0p70_job_equals_the_width_scaled_w10_l0p70_cell`).
Its comparison is the entry `two_d.w1p6_l0p70` of the
{repo}`nfet validation file <results/tcad/validation/nfet_05v0.json>`.
A W-series at fixed L then tests the area scaling and the parasitic model, not the 2D solve.

The nfet W1.6/L0.7 comparison therefore follows from the committed nfet W10/L0.7 cell, and the job's comparison is the same.
The W10/L0.7 `cgg_per_um`
({repo}`cv.csv <results/tcad/moscap2d/nfet_05v0/calibrated/w10p0_l0p70/cv.csv>`) times 1.6 µm
is compared with the {term}`TT` {{ ngspice }} target by {py:func}`~gf180tcad.calibrate.cv.compare`.
For the nfet W1.6/L0.7 the result is {term}`Disagree`
({test}`tests/test_calibrate_cv.py::test_w1p6_l0p70_two_d_from_the_w10_l0p70_cell`), as
{numref}`tab-moscap2d-nfet-narrow` shows. Its inversion crossing is {term}`Agree`.

~~~{table} The comparison of the nfet W1.6/L0.7 cell with SPICE.
:name: tab-moscap2d-nfet-narrow

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_nfet_w1p6_l0p70_acc_pct }} | {{ lim_v2d_nfet_w1p6_l0p70_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_nfet_w1p6_l0p70_inv_pct }} | {{ lim_v2d_nfet_w1p6_l0p70_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_nfet_w1p6_l0p70_dv_dep_mv }} | {{ lim_v2d_nfet_w1p6_l0p70_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_nfet_w1p6_l0p70_dv_inv_mv }} | {{ lim_v2d_nfet_w1p6_l0p70_dv_inv_verdict }} |
~~~

The pfet W1.6/L0.7 job is committed. Its mesh is the pfet W10/L0.7 mesh, and its `cgg_per_um` equals that
cell's at all 201 points
({test}`tests/test_calibrate_cv.py::test_pfet_w1p6_l0p70_job_equals_the_width_scaled_w10_l0p70_cell`).
Its comparison is {term}`Same process`
({test}`tests/test_calibrate_cv.py::test_pfet_w1p6_l0p70_two_d`), as
{numref}`tab-moscap2d-pfet-narrow` shows.

~~~{table} The comparison of the pfet W1.6/L0.7 cell with SPICE.
:name: tab-moscap2d-pfet-narrow

| Check | 2D | Verdict |
|---|---|---|
| Accumulation plateau (%) | {{ lim_v2d_pfet_w1p6_l0p70_acc_pct }} | {{ lim_v2d_pfet_w1p6_l0p70_plateau_acc_verdict }} |
| Inversion plateau (%) | {{ lim_v2d_pfet_w1p6_l0p70_inv_pct }} | {{ lim_v2d_pfet_w1p6_l0p70_plateau_inv_verdict }} |
| Depletion crossing shift (mV) | {{ lim_v2d_pfet_w1p6_l0p70_dv_dep_mv }} | {{ lim_v2d_pfet_w1p6_l0p70_dv_dep_verdict }} |
| Inversion crossing shift (mV) | {{ lim_v2d_pfet_w1p6_l0p70_dv_inv_mv }} | {{ lim_v2d_pfet_w1p6_l0p70_dv_inv_verdict }} |
~~~

(moscap2d-edge)=

## What the 2D edge needs

At the drawn poly length, δ = 0, the calibrated 2D cells have less edge capacitance than
{term}`SPICE` on both plateaus. The edge-sensitivity harness ({repo}`experiments/edge-sensitivity`)
changes one feature of a δ = 0 cell's cross-section. It then solves {term}`QS <C–V>` at u = −5 V
and +5 V, the two plateaus. Its base variant reproduces the δ = 0 cell's Cgg to 1e-9
({test}`tests/test_edge_sensitivity.py::test_record_base_is_the_committed_cell`). That cell is the
one the fit read, at the fit's commit.

Each variant's gain over the base is in {numref}`fig-moscap2d-edge`, in fF/µm of Cgg per unit width:

- **Contact plugs.** Source and drain electrodes {{ lim_edge_plug_um }} µm tall change Cgg by
  {{ lim_edge_plugs_acc }} and {{ lim_edge_plugs_inv }}. That height is the contact's in the PDK's
  [3D layer stack](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pv/blob/035e6d1f4bf0acfb60606b056e7d2159cba30fef/klayout/d25/gf180mcu.lyd25#L41).
- **A longer poly.** Poly and gate oxide 30 nm longer at each end add {{ lim_edge_bias30_acc }}
  and {{ lim_edge_bias30_inv }}. The source/drain stays aligned to them. The gain is linear in
  the added length.
- **An extension under a longer poly.** The poly is {{ lim_edge_ldd_bias_nm }} nm longer at each
  end. A {{ lim_edge_ldd_spacer_nm }} nm spacer moves the heavy source/drain out. An {term}`LDD`
  of 1e18 to 2e19 cm⁻³ adds {{ lim_edge_ldd_acc }} at −5 V and {{ lim_edge_ldd_inv }} at +5 V.

Two of the four extensions are 100 nm deep. The other two are 60 nm deep, with a lateral
straggle of 0.2 times their vertical one. No variant adds as much as 0.001 fF/µm more at +5 V than at −5 V. The targets ask for
{{ lim_edge_nfet_target_step }} fF/µm (nfet) and {{ lim_edge_pfet_target_step }} fF/µm (pfet) more there.
The card's bias-dependent overlap (CGSL with CKAPPA) therefore has no counterpart in these cross-sections.

```{figure} /_generated/limitations/edge-sensitivity-light.svg
:name: fig-moscap2d-edge
:figclass: only-light
:alt: Two panels, nfet and pfet, each plotting a point's gain at +5 V against its gain at −5 V. A diagonal line of equal gain runs from the origin. The longer-poly circles lie on it, the contact-plug triangle sits just below the origin, and the nfet's extension squares lie just below the line. A star marks the target, off the line for the nfet, near it for the pfet, and an open ring on the line marks the fitted bias.

Each variant's gain in Cgg per unit width over the δ = 0 cell, at u = +5 V against u = −5 V, where u = polarity × Vg: nfet W10/L0.6 (left) and pfet W10/L0.5 (right). The diagonal is equal gain on both plateaus. The star is the target, SPICE minus the δ = 0 cells' 2D edge, frozen in the fit ({repo}`results/tcad/edgefit`); the open ring is the fitted bias δ ({repo}`records <results/edge-sensitivity>`).
```

```{figure} /_generated/limitations/edge-sensitivity-dark.svg
:figclass: only-dark
:alt: Two panels, nfet and pfet, each plotting a point's gain at +5 V against its gain at −5 V. A diagonal line of equal gain runs from the origin. The longer-poly circles lie on it, the contact-plug triangle sits just below the origin, and the nfet's extension squares lie just below the line. A star marks the target, off the line for the nfet, near it for the pfet, and an open ring on the line marks the fitted bias.

Each variant's gain in Cgg per unit width over the δ = 0 cell, at u = +5 V against u = −5 V, where u = polarity × Vg: nfet W10/L0.6 (left) and pfet W10/L0.5 (right). The diagonal is equal gain on both plateaus. The star is the target, SPICE minus the δ = 0 cells' 2D edge, frozen in the fit ({repo}`results/tcad/edgefit`); the open ring is the fitted bias δ ({repo}`records <results/edge-sensitivity>`).
```

The best single change is a poly length bias δ at each end, fitted to both plateaus at once,
{math:numref}`eq-moscap2d-edge-bias`:

$$
s \, \delta = \tfrac{1}{2} \left( t_{-5} + t_{+5} \right)
$$ (eq-moscap2d-edge-bias)

where

- $s$ is the gain per nm of δ, the least-squares slope through the origin of the
  longer-poly variants at both plateaus, in fF/(µm·nm);
- $\delta$ is the poly length bias at each gate end, in nm;
- $t_{-5}$ and $t_{+5}$ are the targets: the 2D edge's shortfall against SPICE at u = −5 V and
  +5 V, in fF/µm.

The fit leaves equal and opposite misses, target minus $s\,\delta$, at the two plateaus
({test}`tests/test_edge_sensitivity.py::test_edge_fit_is_the_least_squares_bias`). A negative
miss is a plateau the fit overfills. The misses are in {numref}`tab-moscap2d-edge-fit`.

~~~{table} The edge-fit slope, bias and plateau misses of each device.
:name: tab-moscap2d-edge-fit

| Device | s (fF/(µm·nm)) | δ (nm) | Miss at −5 V (fF/µm) | Miss at +5 V (fF/µm) |
|---|---|---|---|---|
| nfet | {{ lim_edge_nfet_slope }} | {{ lim_edge_nfet_delta }} | {{ lim_edge_nfet_miss_acc }} | {{ lim_edge_nfet_miss_inv }} |
| pfet | {{ lim_edge_pfet_slope }} | {{ lim_edge_pfet_delta }} | {{ lim_edge_pfet_miss_acc }} | {{ lim_edge_pfet_miss_inv }} |
~~~

The fit is frozen in {repo}`results/tcad/edgefit`, with every input it used
({py:mod}`gf180tcad.calibrate.edge`). The calibrated 2D cells are solved at δ rounded to the 1 nm layout
grid. That is {{ lim_edge_nfet_applied }} nm (nfet) and {{ lim_edge_pfet_applied }} nm (pfet). Each
plateau's miss is tagged `spice-fit`: the card's bias-dependent overlap.

**The cells rerun at the fitted bias.** Each rerun W = 10 µm cell gains s δ at both plateaus,
as {numref}`fig-moscap2d-edge-rerun` shows. That is {{ lim_edge_nfet_want }} fF/µm (nfet) and
{{ lim_edge_pfet_want }} fF/µm (pfet). The largest miss is
{{ lim_edge_nfet_rerun_miss }} fF/µm (nfet) and {{ lim_edge_pfet_rerun_miss }} fF/µm (pfet).
{test}`tests/test_edge_fit_rerun.py::test_each_rerun_cell_gains_slope_times_delta` checks it.

The record measured the gain at one length only, so this also shows that the gain does not
depend on L.

```{figure} /_generated/limitations/edge-rerun-light.svg
:name: fig-moscap2d-edge-rerun
:figclass: only-light
:alt: Two panels, nfet and pfet, of each rerun cell's gain against its gate length. A horizontal line marks slope times delta. Circles and squares for the two plateaus lie on or next to it, inside two shaded tolerance bands that widen with length.

Each rerun W = 10 µm cell's gain in Cgg per unit width over its δ = 0 value, at u = −5 V (circles)
and +5 V (squares), against the drawn gate length: nfet (left) and pfet (right). The line is
s δ; each band is its tolerance $t$ at that plateau ({repo}`results/tcad/edgefit`,
{repo}`results/tcad/moscap2d`).
```

```{figure} /_generated/limitations/edge-rerun-dark.svg
:figclass: only-dark
:alt: Two panels, nfet and pfet, of each rerun cell's gain against its gate length. A horizontal line marks slope times delta. Circles and squares for the two plateaus lie on or next to it, inside two shaded tolerance bands that widen with length.

Each rerun W = 10 µm cell's gain in Cgg per unit width over its δ = 0 value, at u = −5 V (circles)
and +5 V (squares), against the drawn gate length: nfet (left) and pfet (right). The line is
s δ; each band is its tolerance $t$ at that plateau ({repo}`results/tcad/edgefit`,
{repo}`results/tcad/moscap2d`).
```

A cell's tolerance at a plateau is {math:numref}`eq-moscap2d-edge-tol`:

$$
t = 0.01\,C + q
$$ (eq-moscap2d-edge-tol)

where

- $t$ is the tolerance on the cell's gain, in fF/µm;
- $0.01$ is the 2D mesh criterion, 1 % ({py:data}`gf180tcad.tcad.meshconv.CRITERION`), dimensionless;
- $C$ is the rerun cell's Cgg per unit width at that plateau, in fF/µm;
- $q$ is the record's bound on the gain's departure from s δ: {{ lim_edge_nfet_nonlin }} (nfet)
  and {{ lim_edge_pfet_nonlin }} (pfet), in fF/µm.

The bound $q$ comes from the quadratic through the base, `bias30` and `bias60` of the record.

The smallest tolerance is {{ lim_edge_nfet_rerun_tol }} fF/µm (nfet) and
{{ lim_edge_pfet_rerun_tol }} fF/µm (pfet).

The edge split of the rerun cells leaves at each plateau the gap the fit predicted, its miss at
the applied δ ({test}`tests/test_edge_fit_rerun.py::test_live_edge_gap_is_the_frozen_residual`).
The difference is held to {math:numref}`eq-moscap2d-edge-gap`:

$$
\left| g - m \right| \le W \, t_{\max} + 0.02 \, s \, \delta
$$ (eq-moscap2d-edge-gap)

where

- $g$ is the live gap, SPICE minus 2D $C_{\mathrm{edge}}$ ({ref}`cv-agreement-edge`), in fF/µm;
- $m$ is the fit's miss at the applied δ, in fF/µm;
- $W$ is the sum of the absolute weights of the four gate lengths in the least-squares
  intercept, dimensionless;
- $t_{\max}$ is the largest per-cell tolerance at that plateau, in fF/µm;
- $0.02$ is the record's linearity, `bias60` gaining twice what `bias30` does within 2 %, dimensionless;
- $s$ is the slope of {math:numref}`eq-moscap2d-edge-bias`, in fF/(µm·nm);
- $\delta$ is the applied bias at each gate end, in nm.

The sum $W$ is {{ lim_edge_nfet_weights }} (nfet) and {{ lim_edge_pfet_weights }} (pfet).

{numref}`tab-moscap2d-edge-gap` gives each plateau's gap, its difference from the fit's miss,
and the bound. The W10/L2 cell sets the bound. Its 1 % of Cgg is the largest per-cell
tolerance, and Σ|wᵢ| times it is most of the bound.

~~~{table} The live edge gap of the rerun cells against the fit's miss.
:name: tab-moscap2d-edge-gap

| Device | u (V) | Gap g (fF/µm) | abs(g − m) (fF/µm) | Bound (fF/µm) |
|---|---|---|---|---|
| nfet | −5 | {{ lim_edge_nfet_gap_acc }} | {{ lim_edge_nfet_gap_off_acc }} | {{ lim_edge_nfet_gap_bound_acc }} |
| nfet | +5 | {{ lim_edge_nfet_gap_inv }} | {{ lim_edge_nfet_gap_off_inv }} | {{ lim_edge_nfet_gap_bound_inv }} |
| pfet | −5 | {{ lim_edge_pfet_gap_acc }} | {{ lim_edge_pfet_gap_off_acc }} | {{ lim_edge_pfet_gap_bound_acc }} |
| pfet | +5 | {{ lim_edge_pfet_gap_inv }} | {{ lim_edge_pfet_gap_off_inv }} | {{ lim_edge_pfet_gap_bound_inv }} |
~~~

(moscap2d-depletion)=

## What moves the depletion crossing

The calibrated {term}`nfet_05v0` W10/L0.6 cell crosses its depletion midpoint
{{ lim_dshift_committed_dep_mv }} mV from SPICE TT, a Disagree ({ref}`cv-agreement-validation`). The study in
{repo}`experiments/depletion-shift <experiments/depletion-shift/README.md>` sweeps that cell
over the whole bias grid. Four sweeps remove the fitted poly length bias
({ref}`moscap2d-edge`), the source and drain, or both. Without the source and drain the cell
has neither their doping nor their contacts.
{numref}`fig-moscap2d-depletion-shift` shows the four curves.

```{figure} /_generated/limitations/depletion-shift-light.svg
:name: fig-moscap2d-depletion-shift
:figclass: only-light
:alt: Five capacitance curves against gate bias. The two cells with a source and drain and the dotted SPICE curve have a shallow minimum; the two cells without them dip much lower. A vertical line and a dot mark each curve's depletion crossing: those of the cells with a source and drain lie left of SPICE's, the others right of it.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell against u in each variant, and of SPICE TT (dotted). Coloured: with the source and drain; grey: without. Solid: with the fitted poly length bias; dashed: without. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-shift-dark.svg
:figclass: only-dark
:alt: Five capacitance curves against gate bias. The two cells with a source and drain and the dotted SPICE curve have a shallow minimum; the two cells without them dip much lower. A vertical line and a dot mark each curve's depletion crossing: those of the cells with a source and drain lie left of SPICE's, the others right of it.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell against u in each variant, and of SPICE TT (dotted). Coloured: with the source and drain; grey: without. Solid: with the fitted poly length bias; dashed: without. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

{numref}`tab-moscap2d-dshift` gives each variant's crossing shifts from SPICE TT. The
records of the cells are in {repo}`results/depletion-shift`.

~~~{table} The crossing shifts from SPICE TT of the nfet W10/L0.6 cell in each variant.
:name: tab-moscap2d-dshift

| Variant | Bias (nm) | Source/drain | Depletion (mV) | Inversion (mV) |
|---|---|---|---|---|
| Committed cell | {{ lim_dshift_bias_nm }} | yes | {{ lim_dshift_committed_dep_mv }} | {{ lim_dshift_committed_inv_mv }} |
| No poly bias | 0 | yes | {{ lim_dshift_nobias_dep_mv }} | {{ lim_dshift_nobias_inv_mv }} |
| No source/drain | {{ lim_dshift_bias_nm }} | no | {{ lim_dshift_nosd_dep_mv }} | {{ lim_dshift_nosd_inv_mv }} |
| Neither | 0 | no | {{ lim_dshift_bare_dep_mv }} | {{ lim_dshift_bare_inv_mv }} |
~~~

The source and drain carry the depletion shift. The bias moves the crossing by
{{ lim_dshift_bias_nosd_mv }} mV without them and by {{ lim_dshift_bias_mv }} mV with them.
Adding them moves it by {{ lim_dshift_sd_nobias_mv }} mV without the bias and by
{{ lim_dshift_sd_mv }} mV with it. Without them, the cell's depletion shift lies within the
{{ lim_dshift_tol_mv }} mV tolerance of the depletion check.

The source and drain also change the curve's minimum. Without the bias, the least Cgg is
{{ lim_dshift_bare_c_min }} fF without them and {{ lim_dshift_nobias_c_min }} fF with them. With the
bias it is {{ lim_dshift_nosd_c_min }} fF and {{ lim_dshift_committed_c_min }} fF. SPICE's is
{{ lim_dshift_spice_c_min }} fF.

The depletion crossing lies halfway between the curve's minimum and its value at u = −5 V. A
change of the minimum therefore moves the crossing. This study does not separate that
from a change of the curve's slope.

Two more sweeps of the cell at the drawn poly length keep one part of the source and drain.
One keeps the doping without the contacts, so the doped regions float. The other keeps the
contacts on the undoped body. {numref}`fig-moscap2d-dsplit` shows them with the cells that have
both parts and neither, and {numref}`tab-moscap2d-dsplit-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-split-light.svg
:name: fig-moscap2d-dsplit
:figclass: only-light
:alt: Five capacitance curves against gate bias, in two close pairs and a dotted SPICE curve. The two cells with source/drain doping have a shallow minimum and cross left of SPICE; the two without it dip much lower and cross right of it. Within each pair the curves nearly coincide.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell at the drawn poly length against u, with the source/drain doping and contacts, either or neither, and of SPICE TT (dotted). Coloured: with the doping; grey: without. Solid: with the contacts; dashed: without. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. Within each pair the crossings lie within 1 mV, so their lines coincide.
```

```{figure} /_generated/limitations/depletion-split-dark.svg
:figclass: only-dark
:alt: Five capacitance curves against gate bias, in two close pairs and a dotted SPICE curve. The two cells with source/drain doping have a shallow minimum and cross left of SPICE; the two without it dip much lower and cross right of it. Within each pair the curves nearly coincide.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell at the drawn poly length against u, with the source/drain doping and contacts, either or neither, and of SPICE TT (dotted). Coloured: with the doping; grey: without. Solid: with the contacts; dashed: without. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. Within each pair the crossings lie within 1 mV, so their lines coincide.
```

~~~{table} The crossing shifts from SPICE TT of the nfet W10/L0.6 cell at the drawn poly length, with each source/drain part.
:name: tab-moscap2d-dsplit-shifts

| Cell | Doping | Contacts | Depletion (mV) | Inversion (mV) |
|---|---|---|---|---|
| Both parts | yes | yes | {{ lim_dshift_nobias_dep_mv }} | {{ lim_dshift_nobias_inv_mv }} |
| Doping only | yes | no | {{ lim_dshift_float_dep_mv }} | {{ lim_dshift_float_inv_mv }} |
| Contacts only | no | yes | {{ lim_dshift_contacts_dep_mv }} | {{ lim_dshift_contacts_inv_mv }} |
| Neither | no | no | {{ lim_dshift_bare_dep_mv }} | {{ lim_dshift_bare_inv_mv }} |
~~~

The source/drain doping carries the shift. Floating, it moves the crossing by
{{ lim_dshift_doping_float_mv }} mV. The contacts move it by {{ lim_dshift_contacts_doped_mv }} mV
with the doping and by {{ lim_dshift_contacts_undoped_mv }} mV without it. The least Cgg is
{{ lim_dshift_float_c_min }} fF with the doping only and {{ lim_dshift_contacts_c_min }} fF with the
contacts only.

Six more sweeps of the cell at the drawn poly length keep both source/drain parts and change one
property of their doping. They halve or double the peak, or scale the junction depth by 0.75 or
1.25. Or they halve or double how far the doping reaches under the gate, its lateral
straggle. The peak and depth changes hold that lateral straggle, in µm, at the unchanged cell's.
{numref}`fig-moscap2d-ddoping` shows how far each change moves the depletion crossing, and
{numref}`tab-moscap2d-doping-shifts` gives each change's shifts.

```{figure} /_generated/limitations/depletion-doping-light.svg
:name: fig-moscap2d-ddoping
:figclass: only-light
:alt: Seven horizontal bars of how far the depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W10/L0.6 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured by the property changed: the peak, the junction depth, and the reach under the gate. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W10/L0.6 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured by the property changed: the peak, the junction depth, and the reach under the gate. Muted: the move of removing the source and drain.
```

~~~{table} The nfet W10/L0.6 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_doping_peak_half_dep_mv }} | {{ lim_dshift_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_doping_peak_double_dep_mv }} | {{ lim_dshift_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_doping_depth_shallow_dep_mv }} | {{ lim_dshift_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_doping_depth_deep_dep_mv }} | {{ lim_dshift_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_doping_reach_half_dep_mv }} | {{ lim_dshift_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_doping_reach_double_dep_mv }} | {{ lim_dshift_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving the
reach moves it by {{ lim_dshift_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_doping_peak_half_move_mv }} and {{ lim_dshift_doping_peak_double_move_mv }} mV. The depth
changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_doping_depth_shallow_move_mv }} and {{ lim_dshift_doping_depth_deep_move_mv }} mV.
Removing the source and drain moves it by {{ lim_dshift_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach` shows the curves of the reach changes. With half the reach the
curve dips deeper, towards the cell without a source and drain. With twice the reach it dips less.
The dip, Cgg at u = −5 V less the least Cgg, is {{ lim_dshift_dip_reach_double_ff }} fF at twice the
reach. It is {{ lim_dshift_dip_nobias_ff }} fF as committed and {{ lim_dshift_dip_reach_half_ff }} fF at
half the reach.

```{figure} /_generated/limitations/depletion-reach-light.svg
:name: fig-moscap2d-dreach
:figclass: only-light
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The cell with half the reach dips deeper than the unchanged cell, towards the cell without a source and drain. The cell with twice the reach dips less.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The cell with half the reach dips deeper than the unchanged cell, towards the cell without a source and drain. The cell with twice the reach dips less.

Cgg of the {term}`nfet_05v0` W10/L0.6 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These changed profiles ran on the mesh selected for the unchanged cell. To check that mesh for
them, each ran again on the next finer level of the mesh-convergence study, with the unchanged
cell as the reference. {numref}`fig-moscap2d-dmesh` shows each change, finer less selected.
The unchanged cell's own crossing moves by {{ lim_dshift_finer_nobias_mv }} mV. Each move
changes by at most {{ lim_dshift_finer_max_mv }} mV.

```{figure} /_generated/limitations/depletion-mesh-light.svg
:name: fig-moscap2d-dmesh
:figclass: only-light
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, peak ×0.5, junction depth ×0.75 and junction depth ×1.25. Bars to the left show peak ×2, half the reach, twice the reach and no source and drain.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`nfet_05v0` W10/L0.6 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

```{figure} /_generated/limitations/depletion-mesh-dark.svg
:figclass: only-dark
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, peak ×0.5, junction depth ×0.75 and junction depth ×1.25. Bars to the left show peak ×2, half the reach, twice the reach and no source and drain.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`nfet_05v0` W10/L0.6 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

{numref}`fig-moscap2d-dmesh-cgg` shows the Cgg difference between the two meshes at each
gate bias, measured as the mesh-convergence study measures it. It is at most
{{ lim_dshift_finer_c_pct }} %, under the study's criterion of
{{ lim_dshift_finer_criterion_pct }} %.

```{figure} /_generated/limitations/depletion-mesh-cgg-light.svg
:name: fig-moscap2d-dmesh-cgg
:figclass: only-light
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against gate bias. All are below 0.2 percent, under a dashed line at the 1 percent criterion. The curve without a source and drain has two broad humps near −0.45 V and +0.45 V and a narrow peak near +0.7 V. Most curves dip sharply near +0.6 V, and the reach ×0.5 and no-source/drain differences change sign there. The reach ×2 curve stays flat there.

|C_selected / C_finer − 1| of the {term}`nfet_05v0` W10/L0.6 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

```{figure} /_generated/limitations/depletion-mesh-cgg-dark.svg
:figclass: only-dark
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against gate bias. All are below 0.2 percent, under a dashed line at the 1 percent criterion. The curve without a source and drain has two broad humps near −0.45 V and +0.45 V and a narrow peak near +0.7 V. Most curves dip sharply near +0.6 V, and the reach ×0.5 and no-source/drain differences change sign there. The reach ×2 curve stays flat there.

|C_selected / C_finer − 1| of the {term}`nfet_05v0` W10/L0.6 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

The {term}`pfet_05v0` W10/L0.7 cell, with the verdict {{ lim_v2d_pfet_w10p0_l0p70_dv_dep_verdict }} on its depletion crossing, is swept the same way in four
variants. One is the committed cell. The others are at the drawn poly length, with both
source/drain parts, with the doping only, and with neither. {numref}`fig-moscap2d-dpfet` shows them, and
{numref}`tab-moscap2d-dpfet-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-pfet-light.svg
:name: fig-moscap2d-dpfet
:figclass: only-light
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The three cells with source/drain doping have a shallow minimum and cross left of SPICE; the cell without it dips lower and crosses right of it. The doping-only and no-bias curves nearly coincide.

Cgg of the {term}`pfet_05v0` W10/L0.7 cell against u in four variants, and of SPICE TT (dotted). Coloured: with the source/drain doping; grey: without. Solid: the committed cell; dashed: at the drawn poly length; dotted coloured: at the drawn length with the doping only. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. The doping-only and no-bias crossings lie within 1 mV, so their lines coincide.
```

```{figure} /_generated/limitations/depletion-pfet-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The three cells with source/drain doping have a shallow minimum and cross left of SPICE; the cell without it dips lower and crosses right of it. The doping-only and no-bias curves nearly coincide.

Cgg of the {term}`pfet_05v0` W10/L0.7 cell against u in four variants, and of SPICE TT (dotted). Coloured: with the source/drain doping; grey: without. Solid: the committed cell; dashed: at the drawn poly length; dotted coloured: at the drawn length with the doping only. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. The doping-only and no-bias crossings lie within 1 mV, so their lines coincide.
```

~~~{table} The crossing shifts from SPICE TT of the pfet W10/L0.7 cell in each variant.
:name: tab-moscap2d-dpfet-shifts

| Variant | Bias (nm) | Doping | Contacts | Depletion (mV) |
|---|---|---|---|---|
| Committed cell | {{ lim_dshift_pfet_bias_nm }} | yes | yes | {{ lim_dshift_pfet_committed_dep_mv }} |
| No poly bias | 0 | yes | yes | {{ lim_dshift_pfet_nobias_dep_mv }} |
| Doping only | 0 | yes | no | {{ lim_dshift_pfet_float_dep_mv }} |
| Neither | 0 | no | no | {{ lim_dshift_pfet_bare_dep_mv }} |
~~~

At the drawn poly length the pfet source/drain moves the crossing by
{{ lim_dshift_pfet_sd_nobias_mv }} mV, and the floating doping alone by
{{ lim_dshift_pfet_doping_float_mv }} mV. The contacts move it by
{{ lim_dshift_pfet_contacts_doped_mv }} mV, and the bias by {{ lim_dshift_pfet_bias_mv }} mV with the
source and drain.
Without the source, the drain and the bias, the pfet cell crosses
{{ lim_dshift_pfet_bare_dep_mv }} mV from SPICE. The depletion check's tolerance is
{{ lim_dshift_tol_mv }} mV.

The inversion shifts of the pfet variants are {{ lim_dshift_pfet_committed_inv_mv }},
{{ lim_dshift_pfet_nobias_inv_mv }}, {{ lim_dshift_pfet_float_inv_mv }} and
{{ lim_dshift_pfet_bare_inv_mv }} mV, in the order of {numref}`tab-moscap2d-dpfet-shifts`. Their least Cgg is
{{ lim_dshift_pfet_committed_c_min }}, {{ lim_dshift_pfet_nobias_c_min }},
{{ lim_dshift_pfet_float_c_min }} and {{ lim_dshift_pfet_bare_c_min }} fF, and SPICE's is
{{ lim_dshift_pfet_spice_c_min }} fF.

The pfet cell is swept with the same six doping changes as the nfet W10/L0.6 cell. Each keeps
both source/drain parts at the drawn poly length. {numref}`fig-moscap2d-ddoping-pfet` shows how far each
moves the crossing, and {numref}`tab-moscap2d-pfet-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-pfet-light.svg
:name: fig-moscap2d-ddoping-pfet
:figclass: only-light
:alt: Seven horizontal bars of how far the pfet cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`pfet_05v0` W10/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-pfet-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the pfet cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`pfet_05v0` W10/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The pfet W10/L0.7 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-pfet-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_pfet_doping_peak_half_dep_mv }} | {{ lim_dshift_pfet_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_pfet_doping_peak_double_dep_mv }} | {{ lim_dshift_pfet_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_pfet_doping_depth_shallow_dep_mv }} | {{ lim_dshift_pfet_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_pfet_doping_depth_deep_dep_mv }} | {{ lim_dshift_pfet_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_pfet_doping_reach_half_dep_mv }} | {{ lim_dshift_pfet_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_pfet_doping_reach_double_dep_mv }} | {{ lim_dshift_pfet_doping_reach_double_move_mv }} |
~~~

As in the nfet cell, the crossing is most sensitive to the reach under the gate. Halving the
reach moves it by {{ lim_dshift_pfet_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_pfet_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_pfet_doping_peak_half_move_mv }} and {{ lim_dshift_pfet_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_pfet_doping_depth_shallow_move_mv }} and
{{ lim_dshift_pfet_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_pfet_doping_bare_move_mv }} mV.

These pfet runs use the pfet's selected mesh. Each ran again on the next finer level of the
mesh-convergence study, as the nfet W10/L0.6 cell's did. {numref}`fig-moscap2d-dmesh-pfet`
shows each change, finer less selected. The unchanged cell's own crossing moves by
{{ lim_dshift_pfet_finer_nobias_mv }} mV. Each move changes by at most
{{ lim_dshift_pfet_finer_max_mv }} mV.

```{figure} /_generated/limitations/depletion-mesh-pfet-light.svg
:name: fig-moscap2d-dmesh-pfet
:figclass: only-light
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, peak ×0.5, junction depth ×0.75 and twice the reach. Bars to the left show peak ×2, junction depth ×1.25, half the reach and no source and drain. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`pfet_05v0` W10/L0.7 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

```{figure} /_generated/limitations/depletion-mesh-pfet-dark.svg
:figclass: only-dark
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, peak ×0.5, junction depth ×0.75 and twice the reach. Bars to the left show peak ×2, junction depth ×1.25, half the reach and no source and drain. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`pfet_05v0` W10/L0.7 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

{numref}`fig-moscap2d-dmesh-cgg-pfet` shows the pfet cell's Cgg difference between the two
meshes at each gate bias. It is at most {{ lim_dshift_pfet_finer_c_pct }} %, under the study's
criterion of {{ lim_dshift_finer_criterion_pct }} %.

```{figure} /_generated/limitations/depletion-mesh-cgg-pfet-light.svg
:name: fig-moscap2d-dmesh-cgg-pfet
:figclass: only-light
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.11 percent, under a dashed line at the 1 percent criterion. Every curve but the one for twice the reach dips sharply between u = +0.65 V and +1.05 V, where its difference changes sign. The curve for twice the reach stays above 0.045 percent.

|C_selected / C_finer − 1| of the {term}`pfet_05v0` W10/L0.7 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-pfet`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

```{figure} /_generated/limitations/depletion-mesh-cgg-pfet-dark.svg
:figclass: only-dark
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.11 percent, under a dashed line at the 1 percent criterion. Every curve but the one for twice the reach dips sharply between u = +0.65 V and +1.05 V, where its difference changes sign. The curve for twice the reach stays above 0.045 percent.

|C_selected / C_finer − 1| of the {term}`pfet_05v0` W10/L0.7 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-pfet`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

The {term}`nfet_05v0` W10/L0.7 cell has a gate 0.1 µm longer than the W10/L0.6 cell's. Its verdict on its
depletion crossing is {{ lim_v2d_nfet_w10p0_l0p70_dv_dep_verdict }}.

Four variants of it are swept. One is the committed cell. The others are at the drawn poly length, with both source/drain
parts, with the doping only, and with neither. {numref}`fig-moscap2d-dnfet07` shows them, and {numref}`tab-moscap2d-dnfet07-shifts` gives
their shifts.

```{figure} /_generated/limitations/depletion-nfet07-light.svg
:name: fig-moscap2d-dnfet07
:figclass: only-light
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The three cells with source/drain doping have a shallow minimum and cross left of SPICE; the cell without it dips lower and crosses right of it. The doping-only and no-bias curves nearly coincide.

Cgg of the {term}`nfet_05v0` W10/L0.7 cell against u in four variants, and of SPICE TT (dotted). Coloured: with the source/drain doping; grey: without. Solid: the committed cell; dashed: at the drawn poly length; dotted coloured: at the drawn length with the doping only. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. The doping-only and no-bias crossings lie within 1 mV, so their lines coincide.
```

```{figure} /_generated/limitations/depletion-nfet07-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against gate bias and a dotted SPICE curve. The three cells with source/drain doping have a shallow minimum and cross left of SPICE; the cell without it dips lower and crosses right of it. The doping-only and no-bias curves nearly coincide.

Cgg of the {term}`nfet_05v0` W10/L0.7 cell against u in four variants, and of SPICE TT (dotted). Coloured: with the source/drain doping; grey: without. Solid: the committed cell; dashed: at the drawn poly length; dotted coloured: at the drawn length with the doping only. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level. The doping-only and no-bias crossings lie within 1 mV, so their lines coincide.
```

~~~{table} The crossing shifts from SPICE TT of the nfet W10/L0.7 cell in each variant.
:name: tab-moscap2d-dnfet07-shifts

| Variant | Bias (nm) | Doping | Contacts | Depletion (mV) |
|---|---|---|---|---|
| Committed cell | {{ lim_dshift_nfet07_bias_nm }} | yes | yes | {{ lim_dshift_nfet07_committed_dep_mv }} |
| No poly bias | 0 | yes | yes | {{ lim_dshift_nfet07_nobias_dep_mv }} |
| Doping only | 0 | yes | no | {{ lim_dshift_nfet07_float_dep_mv }} |
| Neither | 0 | no | no | {{ lim_dshift_nfet07_bare_dep_mv }} |
~~~

At the drawn poly length the source and drain move this cell's crossing by
{{ lim_dshift_nfet07_sd_nobias_mv }} mV. The floating doping alone moves it by
{{ lim_dshift_nfet07_doping_float_mv }} mV, and the contacts by
{{ lim_dshift_nfet07_contacts_doped_mv }} mV. With the source and drain, the bias moves it by
{{ lim_dshift_nfet07_bias_mv }} mV.

The inversion shifts of these variants are {{ lim_dshift_nfet07_committed_inv_mv }},
{{ lim_dshift_nfet07_nobias_inv_mv }}, {{ lim_dshift_nfet07_float_inv_mv }} and
{{ lim_dshift_nfet07_bare_inv_mv }} mV, in the order of {numref}`tab-moscap2d-dnfet07-shifts`.
Their least Cgg is {{ lim_dshift_nfet07_committed_c_min }}, {{ lim_dshift_nfet07_nobias_c_min }},
{{ lim_dshift_nfet07_float_c_min }} and {{ lim_dshift_nfet07_bare_c_min }} fF. SPICE's is
{{ lim_dshift_nfet07_spice_c_min }} fF.

This cell is swept with the same six doping changes as the other two cells. Each keeps both
source/drain parts at the drawn poly length. {numref}`fig-moscap2d-ddoping-nfet07` shows how far
each moves the crossing, and {numref}`tab-moscap2d-nfet07-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-nfet07-light.svg
:name: fig-moscap2d-ddoping-nfet07
:figclass: only-light
:alt: Seven horizontal bars of how far the nfet W10/L0.7 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W10/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-nfet07-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the nfet W10/L0.7 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W10/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The nfet W10/L0.7 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-nfet07-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_nfet07_doping_peak_half_dep_mv }} | {{ lim_dshift_nfet07_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_nfet07_doping_peak_double_dep_mv }} | {{ lim_dshift_nfet07_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_nfet07_doping_depth_shallow_dep_mv }} | {{ lim_dshift_nfet07_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_nfet07_doping_depth_deep_dep_mv }} | {{ lim_dshift_nfet07_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_nfet07_doping_reach_half_dep_mv }} | {{ lim_dshift_nfet07_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_nfet07_doping_reach_double_dep_mv }} | {{ lim_dshift_nfet07_doping_reach_double_move_mv }} |
~~~

As in the other two cells, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_nfet07_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_nfet07_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_nfet07_doping_peak_half_move_mv }} and {{ lim_dshift_nfet07_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_nfet07_doping_depth_shallow_move_mv }} and
{{ lim_dshift_nfet07_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_nfet07_doping_bare_move_mv }} mV.

These runs use the nfet's selected mesh. Each ran again on the next finer level of the
mesh-convergence study, as the other two cells' did. {numref}`fig-moscap2d-dmesh-nfet07` shows
each change, finer less selected. The unchanged cell's own crossing moves by
{{ lim_dshift_nfet07_finer_nobias_mv }} mV. Each move changes by at most
{{ lim_dshift_nfet07_finer_max_mv }} mV.

```{figure} /_generated/limitations/depletion-mesh-nfet07-light.svg
:name: fig-moscap2d-dmesh-nfet07
:figclass: only-light
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, half the reach, twice the reach and no source and drain. Bars to the left show peak ×0.5, peak ×2, junction depth ×0.75 and junction depth ×1.25. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`nfet_05v0` W10/L0.7 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

```{figure} /_generated/limitations/depletion-mesh-nfet07-dark.svg
:figclass: only-dark
:alt: Eight horizontal bars around a zero line, each under one millivolt. Bars to the right show the unchanged cell's crossing, half the reach, twice the reach and no source and drain. Bars to the left show peak ×0.5, peak ×2, junction depth ×0.75 and junction depth ×1.25. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`nfet_05v0` W10/L0.7 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

{numref}`fig-moscap2d-dmesh-cgg-nfet07` shows this cell's Cgg difference between the two
meshes at each gate bias. It is at most {{ lim_dshift_nfet07_finer_c_pct }} %, under the study's
criterion of {{ lim_dshift_finer_criterion_pct }} %.

```{figure} /_generated/limitations/depletion-mesh-cgg-nfet07-light.svg
:name: fig-moscap2d-dmesh-cgg-nfet07
:figclass: only-light
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.18 percent, under a dashed line at the 1 percent criterion. Most curves dip sharply between u = +0.55 V and +0.85 V. The curve for twice the reach stays above 0.042 percent.

|C_selected / C_finer − 1| of the {term}`nfet_05v0` W10/L0.7 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-nfet07`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

```{figure} /_generated/limitations/depletion-mesh-cgg-nfet07-dark.svg
:figclass: only-dark
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.18 percent, under a dashed line at the 1 percent criterion. Most curves dip sharply between u = +0.55 V and +0.85 V. The curve for twice the reach stays above 0.042 percent.

|C_selected / C_finer − 1| of the {term}`nfet_05v0` W10/L0.7 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-nfet07`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

The {term}`pfet_05v0` W10/L0.5 cell's depletion crossing lies {{ lim_dshift_pfet05_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_pfet_w10p0_l0p50_dv_dep_verdict }}. It is
swept in three variants. One is the committed cell. The others are at the drawn poly length, with
both source/drain parts and with neither. {numref}`fig-moscap2d-dpfet05` shows them.
```{figure} /_generated/limitations/depletion-pfet05-light.svg
:name: fig-moscap2d-dpfet05
:figclass: only-light
:alt: Four capacitance curves of the pfet W10/L0.5 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L0.5 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-pfet05-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the pfet W10/L0.5 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L0.5 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_pfet05_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_pfet05_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_pfet05_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_pfet05_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_pfet05_committed_inv_mv }},
{{ lim_dshift_pfet05_nobias_inv_mv }} and {{ lim_dshift_pfet05_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_pfet05_committed_c_min }},
{{ lim_dshift_pfet05_nobias_c_min }} and {{ lim_dshift_pfet05_bare_c_min }} fF. SPICE's is
{{ lim_dshift_pfet05_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_pfet05_bias_nm }} nm.

The cell is swept with the same six doping changes as the other cells.
{numref}`fig-moscap2d-ddoping-pfet05` shows how far each moves the crossing, and
{numref}`tab-moscap2d-pfet05-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-pfet05-light.svg
:name: fig-moscap2d-ddoping-pfet05
:figclass: only-light
:alt: Seven horizontal bars of how far the pfet W10/L0.5 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5, peak ×2, junction depth ×0.75 and junction depth ×1.25. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`pfet_05v0` W10/L0.5 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-pfet05-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the pfet W10/L0.5 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5, peak ×2, junction depth ×0.75 and junction depth ×1.25. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`pfet_05v0` W10/L0.5 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The pfet W10/L0.5 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-pfet05-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_pfet05_doping_peak_half_dep_mv }} | {{ lim_dshift_pfet05_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_pfet05_doping_peak_double_dep_mv }} | {{ lim_dshift_pfet05_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_pfet05_doping_depth_shallow_dep_mv }} | {{ lim_dshift_pfet05_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_pfet05_doping_depth_deep_dep_mv }} | {{ lim_dshift_pfet05_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_pfet05_doping_reach_half_dep_mv }} | {{ lim_dshift_pfet05_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_pfet05_doping_reach_double_dep_mv }} | {{ lim_dshift_pfet05_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_pfet05_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_pfet05_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_pfet05_doping_peak_half_move_mv }} and {{ lim_dshift_pfet05_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_pfet05_doping_depth_shallow_move_mv }} and
{{ lim_dshift_pfet05_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_pfet05_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-pfet05` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach it is {{ lim_dshift_pfet05_dip_reach_half_ff }} fF
deep, at u = {{ lim_dshift_pfet05_dip_reach_half_u_v }} V. With the reach as committed it is
{{ lim_dshift_pfet05_dip_nobias_ff }} fF, at u = {{ lim_dshift_pfet05_dip_nobias_u_v }} V. With twice the
reach the curve has a different shape, with a dip of {{ lim_dshift_pfet05_dip_reach_double_ff }} fF at
u = {{ lim_dshift_pfet05_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-pfet05-light.svg
:name: fig-moscap2d-dreach-pfet05
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = −2.20 V and crosses near u = −2.7 V.

Cgg of the {term}`pfet_05v0` W10/L0.5 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-pfet05-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = −2.20 V and crosses near u = −2.7 V.

Cgg of the {term}`pfet_05v0` W10/L0.5 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the pfet's selected mesh. Each ran again on the next finer level of the
mesh-convergence study, as the first three cells' did. {numref}`fig-moscap2d-dmesh-pfet05` shows
each change, finer less selected. The unchanged cell's own crossing moves by
{{ lim_dshift_pfet05_finer_nobias_mv }} mV. Each move changes by at most
{{ lim_dshift_pfet05_finer_max_mv }} mV.

```{figure} /_generated/limitations/depletion-mesh-pfet05-light.svg
:name: fig-moscap2d-dmesh-pfet05
:figclass: only-light
:alt: Eight horizontal bars around a zero line, each under two millivolts. Bars to the right show the unchanged cell's crossing, peak ×2 and twice the reach. Bars to the left show peak ×0.5, junction depth ×0.75, junction depth ×1.25, half the reach and no source and drain. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`pfet_05v0` W10/L0.5 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

```{figure} /_generated/limitations/depletion-mesh-pfet05-dark.svg
:figclass: only-dark
:alt: Eight horizontal bars around a zero line, each under two millivolts. Bars to the right show the unchanged cell's crossing, peak ×2 and twice the reach. Bars to the left show peak ×0.5, junction depth ×0.75, junction depth ×1.25, half the reach and no source and drain. Hairline bars are shown by their values.

Each run's change on the next finer level of the mesh-convergence study, the finer value less the selected one. Top: the unchanged {term}`pfet_05v0` W10/L0.5 cell's depletion crossing. Below: each change's move of the crossing from it. Coloured as in {numref}`fig-moscap2d-ddoping`.
```

{numref}`fig-moscap2d-dmesh-cgg-pfet05` shows this cell's Cgg difference between the two
meshes at each gate bias. It is at most {{ lim_dshift_pfet05_finer_c_pct }} %, under the study's
criterion of {{ lim_dshift_finer_criterion_pct }} %.

```{figure} /_generated/limitations/depletion-mesh-cgg-pfet05-light.svg
:name: fig-moscap2d-dmesh-cgg-pfet05
:figclass: only-light
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.37 percent, under a dashed line at the 1 percent criterion.

|C_selected / C_finer − 1| of the {term}`pfet_05v0` W10/L0.5 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-pfet05`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

```{figure} /_generated/limitations/depletion-mesh-cgg-pfet05-dark.svg
:figclass: only-dark
:alt: Eight curves on a log axis of the capacitance difference between the two meshes against u, polarity times gate bias. All are below 0.37 percent, under a dashed line at the 1 percent criterion.

|C_selected / C_finer − 1| of the {term}`pfet_05v0` W10/L0.5 cell against u, one curve per run, coloured as its bar in {numref}`fig-moscap2d-dmesh-pfet05`. C_selected and C_finer are Cgg (fF) on the selected and the finer mesh. Dashed curves: factors below 1. Dashed line: the mesh-convergence study's criterion.
```

The {term}`nfet_05v0` W10/L1.0 cell's depletion crossing lies {{ lim_dshift_nfet10_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_nfet_w10p0_l1p00_dv_dep_verdict }}. It is swept in
the same three variants. {numref}`fig-moscap2d-dnfet10` shows them.

```{figure} /_generated/limitations/depletion-nfet10-light.svg
:name: fig-moscap2d-dnfet10
:figclass: only-light
:alt: Four capacitance curves of the nfet W10/L1.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W10/L1.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-nfet10-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the nfet W10/L1.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W10/L1.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_nfet10_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_nfet10_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_nfet10_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_nfet10_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_nfet10_committed_inv_mv }},
{{ lim_dshift_nfet10_nobias_inv_mv }} and {{ lim_dshift_nfet10_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_nfet10_committed_c_min }},
{{ lim_dshift_nfet10_nobias_c_min }} and {{ lim_dshift_nfet10_bare_c_min }} fF. SPICE's is
{{ lim_dshift_nfet10_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_nfet10_bias_nm }} nm.

The six doping changes move the crossing as {numref}`fig-moscap2d-ddoping-nfet10` shows, and
{numref}`tab-moscap2d-nfet10-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-nfet10-light.svg
:name: fig-moscap2d-ddoping-nfet10
:figclass: only-light
:alt: Seven horizontal bars of how far the nfet W10/L1.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`nfet_05v0` W10/L1.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-nfet10-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the nfet W10/L1.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`nfet_05v0` W10/L1.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The nfet W10/L1.0 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-nfet10-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_nfet10_doping_peak_half_dep_mv }} | {{ lim_dshift_nfet10_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_nfet10_doping_peak_double_dep_mv }} | {{ lim_dshift_nfet10_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_nfet10_doping_depth_shallow_dep_mv }} | {{ lim_dshift_nfet10_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_nfet10_doping_depth_deep_dep_mv }} | {{ lim_dshift_nfet10_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_nfet10_doping_reach_half_dep_mv }} | {{ lim_dshift_nfet10_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_nfet10_doping_reach_double_dep_mv }} | {{ lim_dshift_nfet10_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_nfet10_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_nfet10_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_nfet10_doping_peak_half_move_mv }} and {{ lim_dshift_nfet10_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_nfet10_doping_depth_shallow_move_mv }} and
{{ lim_dshift_nfet10_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_nfet10_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-nfet10` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach the dip is {{ lim_dshift_nfet10_dip_reach_half_ff }} fF deep, at u = {{ lim_dshift_nfet10_dip_reach_half_u_v }} V.
With the reach as committed it is {{ lim_dshift_nfet10_dip_nobias_ff }} fF, at
u = {{ lim_dshift_nfet10_dip_nobias_u_v }} V. With twice the reach it is
{{ lim_dshift_nfet10_dip_reach_double_ff }} fF, at u = {{ lim_dshift_nfet10_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-nfet10-light.svg
:name: fig-moscap2d-dreach-nfet10
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = 0.00 V and crosses near u = −1.0 V.

Cgg of the {term}`nfet_05v0` W10/L1.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-nfet10-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = 0.00 V and crosses near u = −1.0 V.

Cgg of the {term}`nfet_05v0` W10/L1.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the nfet's selected mesh. No run on a finer mesh checks this cell's changes.

The {term}`pfet_05v0` W10/L1.0 cell's depletion crossing lies {{ lim_dshift_pfet10_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_pfet_w10p0_l1p00_dv_dep_verdict }}. It is swept in
the same three variants. {numref}`fig-moscap2d-dpfet10` shows them.

```{figure} /_generated/limitations/depletion-pfet10-light.svg
:name: fig-moscap2d-dpfet10
:figclass: only-light
:alt: Four capacitance curves of the pfet W10/L1.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L1.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-pfet10-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the pfet W10/L1.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L1.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_pfet10_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_pfet10_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_pfet10_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_pfet10_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_pfet10_committed_inv_mv }},
{{ lim_dshift_pfet10_nobias_inv_mv }} and {{ lim_dshift_pfet10_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_pfet10_committed_c_min }},
{{ lim_dshift_pfet10_nobias_c_min }} and {{ lim_dshift_pfet10_bare_c_min }} fF. SPICE's is
{{ lim_dshift_pfet10_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_pfet10_bias_nm }} nm.

The six doping changes move the crossing as {numref}`fig-moscap2d-ddoping-pfet10` shows, and
{numref}`tab-moscap2d-pfet10-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-pfet10-light.svg
:name: fig-moscap2d-ddoping-pfet10
:figclass: only-light
:alt: Seven horizontal bars of how far the pfet W10/L1.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`pfet_05v0` W10/L1.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-pfet10-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the pfet W10/L1.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`pfet_05v0` W10/L1.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The pfet W10/L1.0 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-pfet10-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_pfet10_doping_peak_half_dep_mv }} | {{ lim_dshift_pfet10_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_pfet10_doping_peak_double_dep_mv }} | {{ lim_dshift_pfet10_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_pfet10_doping_depth_shallow_dep_mv }} | {{ lim_dshift_pfet10_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_pfet10_doping_depth_deep_dep_mv }} | {{ lim_dshift_pfet10_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_pfet10_doping_reach_half_dep_mv }} | {{ lim_dshift_pfet10_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_pfet10_doping_reach_double_dep_mv }} | {{ lim_dshift_pfet10_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_pfet10_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_pfet10_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_pfet10_doping_peak_half_move_mv }} and {{ lim_dshift_pfet10_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_pfet10_doping_depth_shallow_move_mv }} and
{{ lim_dshift_pfet10_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_pfet10_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-pfet10` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach the dip is {{ lim_dshift_pfet10_dip_reach_half_ff }} fF deep, at u = {{ lim_dshift_pfet10_dip_reach_half_u_v }} V.
With the reach as committed it is {{ lim_dshift_pfet10_dip_nobias_ff }} fF, at
u = {{ lim_dshift_pfet10_dip_nobias_u_v }} V. With twice the reach it is
{{ lim_dshift_pfet10_dip_reach_double_ff }} fF, at u = {{ lim_dshift_pfet10_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-pfet10-light.svg
:name: fig-moscap2d-dreach-pfet10
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.15 V and crosses near u = −1.1 V.

Cgg of the {term}`pfet_05v0` W10/L1.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-pfet10-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.15 V and crosses near u = −1.1 V.

Cgg of the {term}`pfet_05v0` W10/L1.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the pfet's selected mesh. No run on a finer mesh checks this cell's changes.

The {term}`nfet_05v0` W10/L2.0 cell's depletion crossing lies {{ lim_dshift_nfet20_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_nfet_w10p0_l2p00_dv_dep_verdict }}. It is swept in
the same three variants. {numref}`fig-moscap2d-dnfet20` shows them.

```{figure} /_generated/limitations/depletion-nfet20-light.svg
:name: fig-moscap2d-dnfet20
:figclass: only-light
:alt: Four capacitance curves of the nfet W10/L2.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W10/L2.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-nfet20-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the nfet W10/L2.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W10/L2.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_nfet20_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_nfet20_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_nfet20_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_nfet20_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_nfet20_committed_inv_mv }},
{{ lim_dshift_nfet20_nobias_inv_mv }} and {{ lim_dshift_nfet20_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_nfet20_committed_c_min }},
{{ lim_dshift_nfet20_nobias_c_min }} and {{ lim_dshift_nfet20_bare_c_min }} fF. SPICE's is
{{ lim_dshift_nfet20_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_nfet20_bias_nm }} nm.

The six doping changes move the crossing as {numref}`fig-moscap2d-ddoping-nfet20` shows, and
{numref}`tab-moscap2d-nfet20-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-nfet20-light.svg
:name: fig-moscap2d-ddoping-nfet20
:figclass: only-light
:alt: Seven horizontal bars of how far the nfet W10/L2.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`nfet_05v0` W10/L2.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-nfet20-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the nfet W10/L2.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`nfet_05v0` W10/L2.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The nfet W10/L2.0 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-nfet20-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_nfet20_doping_peak_half_dep_mv }} | {{ lim_dshift_nfet20_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_nfet20_doping_peak_double_dep_mv }} | {{ lim_dshift_nfet20_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_nfet20_doping_depth_shallow_dep_mv }} | {{ lim_dshift_nfet20_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_nfet20_doping_depth_deep_dep_mv }} | {{ lim_dshift_nfet20_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_nfet20_doping_reach_half_dep_mv }} | {{ lim_dshift_nfet20_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_nfet20_doping_reach_double_dep_mv }} | {{ lim_dshift_nfet20_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_nfet20_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_nfet20_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_nfet20_doping_peak_half_move_mv }} and {{ lim_dshift_nfet20_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_nfet20_doping_depth_shallow_move_mv }} and
{{ lim_dshift_nfet20_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_nfet20_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-nfet20` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach the dip is {{ lim_dshift_nfet20_dip_reach_half_ff }} fF deep, at u = {{ lim_dshift_nfet20_dip_reach_half_u_v }} V.
With the reach as committed it is {{ lim_dshift_nfet20_dip_nobias_ff }} fF, at
u = {{ lim_dshift_nfet20_dip_nobias_u_v }} V. With twice the reach it is
{{ lim_dshift_nfet20_dip_reach_double_ff }} fF, at u = {{ lim_dshift_nfet20_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-nfet20-light.svg
:name: fig-moscap2d-dreach-nfet20
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.35 V and crosses near u = −0.8 V.

Cgg of the {term}`nfet_05v0` W10/L2.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-nfet20-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.35 V and crosses near u = −0.8 V.

Cgg of the {term}`nfet_05v0` W10/L2.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the nfet's selected mesh. No run on a finer mesh checks this cell's changes.

The {term}`pfet_05v0` W10/L2.0 cell's depletion crossing lies {{ lim_dshift_pfet20_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_pfet_w10p0_l2p00_dv_dep_verdict }}. It is swept in
the same three variants. {numref}`fig-moscap2d-dpfet20` shows them.

```{figure} /_generated/limitations/depletion-pfet20-light.svg
:name: fig-moscap2d-dpfet20
:figclass: only-light
:alt: Four capacitance curves of the pfet W10/L2.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L2.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-pfet20-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the pfet W10/L2.0 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`pfet_05v0` W10/L2.0 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_pfet20_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_pfet20_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_pfet20_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_pfet20_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_pfet20_committed_inv_mv }},
{{ lim_dshift_pfet20_nobias_inv_mv }} and {{ lim_dshift_pfet20_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_pfet20_committed_c_min }},
{{ lim_dshift_pfet20_nobias_c_min }} and {{ lim_dshift_pfet20_bare_c_min }} fF. SPICE's is
{{ lim_dshift_pfet20_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_pfet20_bias_nm }} nm.

The six doping changes move the crossing as {numref}`fig-moscap2d-ddoping-pfet20` shows, and
{numref}`tab-moscap2d-pfet20-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-pfet20-light.svg
:name: fig-moscap2d-ddoping-pfet20
:figclass: only-light
:alt: Seven horizontal bars of how far the pfet W10/L2.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`pfet_05v0` W10/L2.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-pfet20-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the pfet W10/L2.0 cell's depletion crossing moves. Bars to the right show peak ×2, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×0.5, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×2. No source and drain is the longest, and that bar is muted.

How far each change of the {term}`pfet_05v0` W10/L2.0 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The pfet W10/L2.0 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-pfet20-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_pfet20_doping_peak_half_dep_mv }} | {{ lim_dshift_pfet20_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_pfet20_doping_peak_double_dep_mv }} | {{ lim_dshift_pfet20_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_pfet20_doping_depth_shallow_dep_mv }} | {{ lim_dshift_pfet20_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_pfet20_doping_depth_deep_dep_mv }} | {{ lim_dshift_pfet20_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_pfet20_doping_reach_half_dep_mv }} | {{ lim_dshift_pfet20_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_pfet20_doping_reach_double_dep_mv }} | {{ lim_dshift_pfet20_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_pfet20_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_pfet20_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_pfet20_doping_peak_half_move_mv }} and {{ lim_dshift_pfet20_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_pfet20_doping_depth_shallow_move_mv }} and
{{ lim_dshift_pfet20_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_pfet20_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-pfet20` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach the dip is {{ lim_dshift_pfet20_dip_reach_half_ff }} fF deep, at u = {{ lim_dshift_pfet20_dip_reach_half_u_v }} V.
With the reach as committed it is {{ lim_dshift_pfet20_dip_nobias_ff }} fF, at
u = {{ lim_dshift_pfet20_dip_nobias_u_v }} V. With twice the reach it is
{{ lim_dshift_pfet20_dip_reach_double_ff }} fF, at u = {{ lim_dshift_pfet20_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-pfet20-light.svg
:name: fig-moscap2d-dreach-pfet20
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.55 V and crosses near u = −0.9 V.

Cgg of the {term}`pfet_05v0` W10/L2.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-pfet20-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = +0.55 V and crosses near u = −0.9 V.

Cgg of the {term}`pfet_05v0` W10/L2.0 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the pfet's selected mesh. No run on a finer mesh checks this cell's changes.

The {term}`nfet_05v0` W1.6/L0.7 cell's depletion crossing lies {{ lim_dshift_nfet16_committed_dep_mv }} mV
from SPICE TT, and its verdict on it is {{ lim_v2d_nfet_w1p6_l0p70_dv_dep_verdict }}. It is swept in
the same three variants. {numref}`fig-moscap2d-dnfet16` shows them.

Its 2D solve is the W10/L0.7 cell's, scaled by width ({ref}`moscap2d-calibrated`). Each of its
runs crosses where that cell's run does, and each doping change moves it as far as
{numref}`fig-moscap2d-ddoping-nfet07` shows. Only the SPICE target differs.

```{figure} /_generated/limitations/depletion-nfet16-light.svg
:name: fig-moscap2d-dnfet16
:figclass: only-light
:alt: Four capacitance curves of the nfet W1.6/L0.7 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W1.6/L0.7 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-nfet16-dark.svg
:figclass: only-dark
:alt: Four capacitance curves of the nfet W1.6/L0.7 cell against u, each with a vertical line at its depletion crossing. SPICE TT is dotted and the committed cell solid. The cell at the drawn poly length is dashed, and the cell without a source and drain muted dashed.

Cgg of the {term}`nfet_05v0` W1.6/L0.7 cell against u in three variants, and of SPICE TT (dotted). Solid: the committed cell; dashed: at the drawn poly length; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

At the drawn poly length the cell crosses {{ lim_dshift_nfet16_nobias_dep_mv }} mV from SPICE.
There the source and drain move its crossing by {{ lim_dshift_nfet16_sd_nobias_mv }} mV. With the
source and drain, the bias moves it by {{ lim_dshift_nfet16_bias_mv }} mV. Without the source, the
drain and the bias, the cell crosses {{ lim_dshift_nfet16_bare_dep_mv }} mV from SPICE.

The inversion shifts of these variants are {{ lim_dshift_nfet16_committed_inv_mv }},
{{ lim_dshift_nfet16_nobias_inv_mv }} and {{ lim_dshift_nfet16_bare_inv_mv }} mV, in the order
committed, drawn poly length and neither. Their least Cgg is {{ lim_dshift_nfet16_committed_c_min }},
{{ lim_dshift_nfet16_nobias_c_min }} and {{ lim_dshift_nfet16_bare_c_min }} fF. SPICE's is
{{ lim_dshift_nfet16_spice_c_min }} fF, and the fitted poly bias is {{ lim_dshift_nfet16_bias_nm }} nm.

The six doping changes move the crossing as {numref}`fig-moscap2d-ddoping-nfet16` shows, and
{numref}`tab-moscap2d-nfet16-doping-shifts` gives their shifts.

```{figure} /_generated/limitations/depletion-doping-nfet16-light.svg
:name: fig-moscap2d-ddoping-nfet16
:figclass: only-light
:alt: Seven horizontal bars of how far the nfet W1.6/L0.7 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W1.6/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

```{figure} /_generated/limitations/depletion-doping-nfet16-dark.svg
:figclass: only-dark
:alt: Seven horizontal bars of how far the nfet W1.6/L0.7 cell's depletion crossing moves. Bars to the right show peak ×0.5, junction depth ×0.75, half the reach and no source and drain. Bars to the left show peak ×2, junction depth ×1.25 and twice the reach. Bars too short to see at this scale show peak ×0.5 and peak ×2. Twice the reach is the longest, and the no source and drain bar is muted.

How far each change of the {term}`nfet_05v0` W1.6/L0.7 cell's source/drain doping moves its depletion crossing, at the drawn poly length. Coloured as in {numref}`fig-moscap2d-ddoping`. Muted: the move of removing the source and drain.
```

~~~{table} The nfet W1.6/L0.7 cell's depletion shift with each source/drain doping change, and the change's move.
:name: tab-moscap2d-nfet16-doping-shifts

| Change | Depletion (mV) | Move (mV) |
|---|---|---|
| Peak ×0.5 | {{ lim_dshift_nfet16_doping_peak_half_dep_mv }} | {{ lim_dshift_nfet16_doping_peak_half_move_mv }} |
| Peak ×2 | {{ lim_dshift_nfet16_doping_peak_double_dep_mv }} | {{ lim_dshift_nfet16_doping_peak_double_move_mv }} |
| Depth ×0.75 | {{ lim_dshift_nfet16_doping_depth_shallow_dep_mv }} | {{ lim_dshift_nfet16_doping_depth_shallow_move_mv }} |
| Depth ×1.25 | {{ lim_dshift_nfet16_doping_depth_deep_dep_mv }} | {{ lim_dshift_nfet16_doping_depth_deep_move_mv }} |
| Reach ×0.5 | {{ lim_dshift_nfet16_doping_reach_half_dep_mv }} | {{ lim_dshift_nfet16_doping_reach_half_move_mv }} |
| Reach ×2 | {{ lim_dshift_nfet16_doping_reach_double_dep_mv }} | {{ lim_dshift_nfet16_doping_reach_double_move_mv }} |
~~~

Of the three properties, the crossing is most sensitive to the reach under the gate. Halving
the reach moves it by {{ lim_dshift_nfet16_doping_reach_half_move_mv }} mV, and doubling it by
{{ lim_dshift_nfet16_doping_reach_double_move_mv }} mV. The peak changes move it by
{{ lim_dshift_nfet16_doping_peak_half_move_mv }} and {{ lim_dshift_nfet16_doping_peak_double_move_mv }} mV.
The depth changes, by the smaller factors 0.75 and 1.25, move it by
{{ lim_dshift_nfet16_doping_depth_shallow_move_mv }} and
{{ lim_dshift_nfet16_doping_depth_deep_move_mv }} mV. Removing the source and drain moves it by
{{ lim_dshift_nfet16_doping_bare_move_mv }} mV.

{numref}`fig-moscap2d-dreach-nfet16` shows the curves of the reach changes. The dip is Cgg at
u = −5 V less the least Cgg. With half the reach the dip is {{ lim_dshift_nfet16_dip_reach_half_ff }} fF deep, at u = {{ lim_dshift_nfet16_dip_reach_half_u_v }} V.
With the reach as committed it is {{ lim_dshift_nfet16_dip_nobias_ff }} fF, at
u = {{ lim_dshift_nfet16_dip_nobias_u_v }} V. With twice the reach it is
{{ lim_dshift_nfet16_dip_reach_double_ff }} fF, at u = {{ lim_dshift_nfet16_dip_reach_double_u_v }} V.

```{figure} /_generated/limitations/depletion-reach-nfet16-light.svg
:name: fig-moscap2d-dreach-nfet16
:figclass: only-light
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = −0.40 V and crosses near u = −1.3 V.

Cgg of the {term}`nfet_05v0` W1.6/L0.7 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

```{figure} /_generated/limitations/depletion-reach-nfet16-dark.svg
:figclass: only-dark
:alt: Four capacitance curves against u, polarity times gate bias, and a dotted SPICE curve. Half the reach dips deeper than the committed reach, towards the curve without a source and drain. Twice the reach has its least Cgg near u = −0.40 V and crosses near u = −1.3 V.

Cgg of the {term}`nfet_05v0` W1.6/L0.7 cell at the drawn poly length against u, and of SPICE TT (dotted). Its source/drain reaches under the gate as committed, half as far and twice as far, or is left out. Solid: as committed; dashed: half; dotted coloured: twice; grey: no source and drain. Each vertical line marks that curve's depletion crossing, and each dot its midpoint level.
```

These runs use the nfet's selected mesh. It is the W10/L0.7 mesh, and the nfet W10/L0.7 cell's
finer-mesh check covers every run but the committed one ({numref}`fig-moscap2d-dmesh-nfet07`).

The {term}`pfet_05v0` W1.6/L0.7 cell has no sweep of its own. Its 2D solve is the pfet W10/L0.7
cell's, scaled by width ({ref}`moscap2d-calibrated`), so that cell's sweep covers it.

(moscap2d-l10)=

## The 2D cell at L = 10 µm: the equilibrium solve fails

The L = 10 µm cell has no 2D result. {numref}`tab-moscap2d-long-cell` gives its size as a 2D
job builds it, and at `DEFAULT_2D`, where the 2D mesh-convergence study starts. The counts come
from the built cell without solving ({repo}`results/long-cell-unknowns`). The nodes
include the electrodes, which carry no unknowns. The {term}`drift-diffusion` unknowns add
{term}`electrons <electron>` and {term}`holes <hole>` in the silicon to the Poisson unknowns.

~~~{table} The L = 10 µm cell, one device and mesh per row.
:name: tab-moscap2d-long-cell

| Device | Mesh | Nodes | Poisson unknowns | Drift-diffusion unknowns |
|---|---|---:|---:|---:|
| nfet | 2D job | {{ lim_long_nfet_selected_nodes }} | {{ lim_long_nfet_selected_poisson }} | {{ lim_long_nfet_selected_dd }} |
| pfet | 2D job | {{ lim_long_pfet_selected_nodes }} | {{ lim_long_pfet_selected_poisson }} | {{ lim_long_pfet_selected_dd }} |
| nfet | `DEFAULT_2D` | {{ lim_long_nfet_default_nodes }} | {{ lim_long_nfet_default_poisson }} | {{ lim_long_nfet_default_dd }} |
| pfet | `DEFAULT_2D` | {{ lim_long_pfet_default_nodes }} | {{ lim_long_pfet_default_poisson }} | {{ lim_long_pfet_default_dd }} |
~~~

The equilibrium drift-diffusion solve that sets up every 2D device fails on the cell
([issue #58](https://github.com/mithro/gf180-tcad/issues/58)). It fails inside {{ DEVSIM }}'s
direct solver ({term}`UMFPACK` 5.1: "umfpack numeric failed").

This is an open correctness
problem, tracked in the same issue. Its long-channel
C per area is covered by the 2D-equals-1D check and by the 1D MOS capacitor. The directions to
test (another direct or an iterative solver, a symmetric half domain) are on the issue.

## C/Cox > 1 that is physics: the fringe

Per drawn area, the PDK cell's C/Cox does exceed 1, and should. At the nfet {term}`Lmin`
(0.6 µm) without source or drain, C/Cox at −5 V and +5 V is 1.108 and 1.092 with the spacer
and inter-layer dielectric, and 0.987 and 0.977 when that dielectric is replaced by zero-flux
boundaries. The difference, 0.121 Cox at −5 V and 0.115 Cox at +5 V, is the outer fringe.
It runs from the poly sidewalls to the silicon outside the gate.

The committed cells with source and drain lie above 1 at Lmin in {numref}`fig-moscap2d-ccox`.

```{figure} /_generated/limitations/c-over-cox-light.svg
:name: fig-moscap2d-ccox
:figclass: only-light
:alt: Two panels, nfet and pfet, of C/Cox against gate voltage. A solid 1D curve stays below the line at 1. A dashed Lmin curve with dots on it rises above 1 on both plateaus. A dotted L = 2 µm curve without dots lies near 1.

C/{term}`Cox` at the start values against u = polarity × Vg, nfet above and pfet below: the 1D stack
(solid), the 2D cell at {term}`Lmin` (dashed, with its 1 MHz AC points) and the 2D cell at L = 2 µm
({term}`QS <C–V>` only, dotted), each per drawn gate area ({repo}`results/tcad/moscap2d`). Cox is
that of the 15.2 nm (nfet) or 15.6 nm (pfet) oxide.
```

```{figure} /_generated/limitations/c-over-cox-dark.svg
:figclass: only-dark
:alt: Two panels, nfet and pfet, of C/Cox against gate voltage. A solid 1D curve stays below the line at 1. A dashed Lmin curve with dots on it rises above 1 on both plateaus. A dotted L = 2 µm curve without dots lies near 1.

C/{term}`Cox` at the start values against u = polarity × Vg, nfet above and pfet below: the 1D stack
(solid), the 2D cell at {term}`Lmin` (dashed, with its 1 MHz AC points) and the 2D cell at L = 2 µm
({term}`QS <C–V>` only, dotted), each per drawn gate area ({repo}`results/tcad/moscap2d`). Cox is
that of the 15.2 nm (nfet) or 15.6 nm (pfet) oxide.
```


BSIM4's CF of 0.0727 fF/µm per side would add
2 × 0.0727 / (0.6 µm × 2.272 fF/µm²) = 0.107 Cox. With source and drain, their doping that
reaches under the gate edges adds the overlap. C/Cox per drawn area of the start cell at Lmin
({repo}`cv.csv <results/tcad/moscap2d/nfet_05v0/start/w10p0_l0p60/cv.csv>`) is then {{ lim_ccox_acc }}
(accumulation) and {{ lim_ccox_inv }} (inversion). {test}`tests/tcad/test_moscap2d.py::test_c_over_cox_le_1` therefore
checks C/Cox ≤ 1 where the gate oxide is the only path, and the fringe is reported, not tested.

## Limitations

- **The shallow trench isolation, spacers and {term}`LDD` are not modelled.** The domain ends at the
  active area with zero-flux sides; the spacer and inter-layer dielectric is one oxide.
- **The source/drain lateral straggle is a project choice** (equal to the vertical one). Its
  effect on the overlap capacitance is visible at Lmin.
- **The remaining discretisation bias** of the triangle mesh (a few 0.1 %) is below the 1 %
  mesh-convergence criterion and the 0.5 % 2D-equals-1D check, and far below the 5 %
  agreement criterion ({ref}`mesh-convergence-2d`).
- **No 2D result at L = 10 µm** ({ref}`moscap2d-l10`), and **no AC result at L = 2 µm**
  ({ref}`moscap2d-l2`).
- **Few calibrated 2D cells** ({ref}`moscap2d-calibrated`, [issue #35](https://github.com/mithro/gf180-tcad/issues/35)).
  They are the nfet W10/L0.6, W10/L0.7, W10/L1, W10/L2 and W1.6/L0.7.
  The pfet cells are W10/L0.5, W10/L0.7, W10/L1, W10/L2 and W1.6/L0.7.
- **The pfet source/drain peak is uncertain** and matters at the gate edges, most at Lmin ({ref}`moscap2d-sd`).

The modelled cell is in {numref}`Figure %s of Definition of agreement <fig-agreement-cell>`. Its fringe and plateaus are in {numref}`fig-moscap2d-ccox`.
