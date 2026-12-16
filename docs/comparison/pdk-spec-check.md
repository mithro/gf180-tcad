# PDK spec check

This page checks the {term}`SPICE reference <SPICE reference results>` against the {term}`PDK`'s
own public electrical specification. It also defines the {term}`"Same process" window` used in
{doc}`agreement` ({ref}`same-process-window`).

(pdk-source)=

## Source

The spec values are copied as published from
[section "3.0 Medium Voltage Devices (5V)" of the {term}`GF180MCU` PDK documentation](https://gf180mcu-pdk.readthedocs.io/en/latest/analog/spice/elec_specs/elec_specs_3.html)
(public page, retrieved 2026-10-18), into {repo}`data/pdk_elec_spec.json`. Only this public
page is used. The page is built from a
[table of the PDK repository](https://github.com/fossi-foundation/gf180mcu-pdk/blob/25ed9c64b64b8e1b93cc4d2d5cade4cd82383a9a/docs/analog/spice/elec_specs/tables_clear/3_Medium_Voltage_Devices5v.csv),
which the file also records, at a fixed commit. The devices are NE2 ({term}`nfet_05v0`, W/L 10/0.6) and PE2 ({term}`pfet_05v0`,
W/L 10/0.5). Our values are the {{ ngspice }} {term}`TT` (typical, 25 C) results in
{repo}`results/spice/ngspice/typical`.

The page publishes pfet currents and voltages with their sign (PE2 {term}`Idsat`
-280/-240/-200 uA/um). Our `vt_*` metrics ({py:mod}`gf180tcad.metrics`) are signed by
polarity, so {term}`VT0` is compared as published. Every other metric is a magnitude, so the
pfet spec is compared as its absolute value (Idsat 200 to 280 uA/um). One-sided limits become
an interval from 0 (a magnitude cannot be negative): {term}`Ioff` `<= 10` pA/um is `[0, 10]`
for both devices.

(pdk-definition-notes)=

## Definition notes

- **VT0.** The page only says "Linear {term}`threshold voltage <Vt>`" and gives no bias or current
  criterion. It is compared with {term}`vt_lin_maxgm` (Vds = 0.1 V, linear extrapolation at
  maximum {term}`gm`). That is the textbook linear Vt and the closest of our metrics.
- **VT0, constant current.** The
  constant-current {term}`vt_lin_cc` (100 nA * W/L) differs from `vt_lin_maxgm` by 25 mV (n) and 58 mV (p).
  But it is also inside the {term}`spec window`.
- **Idsat.** |Vds| = |Vgs| = 5 V on the page; ours is |Id|/W at |Vgs| = |Vds| = 5 V, |Vbs| = 0.
  Same definition.
- **Ioff.** |Vds| = 5.5 V at 25 C on the page; ours is Id/W at Vgs = 0, Vds = 5.5 V, 25 C. Same
  definition.
- **{term}`BVDSS`** (n: min 8.5, typ 11; p: typ -10.5, max -8.5 V) is published. A
  transistor's breakdown is not simulated, so it is not compared. See
  {doc}`/results/hv-junction` for the other breakdown study.

(pdk-tt-against-spec)=

## TT against the spec

All six compared values are inside the published spec window. NE2 is W/L 10/0.6 µm and PE2
is W/L 10/0.5 µm. {numref}`tab-spec-published` gives the spec as published.

~~~{table} The published spec of the NE2 and PE2 devices.
:name: tab-spec-published

| Device | Parameter | Spec min | Spec typ | Spec max |
|---|---|---|---|---|
| NE2 `nfet_05v0` | VT0 (V) | 0.58 | 0.70 | 0.82 |
| NE2 `nfet_05v0` | Idsat (uA/um) | 400 | 500 | 600 |
| NE2 `nfet_05v0` | Ioff (pA/um) | none | 1 | 10 |
| PE2 `pfet_05v0` | VT0 (V) | -0.96 | -0.83 | -0.70 |
| PE2 `pfet_05v0` | Idsat (uA/um) | -280 | -240 | -200 |
| PE2 `pfet_05v0` | Ioff (pA/um) | -10 | -1 | none |
~~~

{numref}`tab-spec-our-tt` gives our TT values, and whether the window is applied to the signed
value or to the magnitude.

~~~{table} Our TT values and how each is compared with the spec.
:name: tab-spec-our-tt

| Device | Parameter | Our metric | Our TT value | Compared as |
|---|---|---|---|---|
| NE2 `nfet_05v0` | VT0 (V) | `vt_lin_maxgm` | 0.7184 | signed value |
| NE2 `nfet_05v0` | Idsat (uA/um) | `idsat_ua_per_um` | 500.25 | signed value |
| NE2 `nfet_05v0` | Ioff (pA/um) | `ioff_pa_per_um` | 0.6303 | signed value |
| PE2 `pfet_05v0` | VT0 (V) | `vt_lin_maxgm` | -0.8421 | signed value |
| PE2 `pfet_05v0` | Idsat (uA/um) | `idsat_ua_per_um` | 234.78 | magnitude |
| PE2 `pfet_05v0` | Ioff (pA/um) | `ioff_pa_per_um` | 0.6963 | magnitude |
~~~

{numref}`tab-spec-windows` gives the window each is checked against; every value is inside its
window.

~~~{table} The window each TT value is checked against.
:name: tab-spec-windows

| Device | Parameter | Window min | Window max |
|---|---|---|---|
| NE2 `nfet_05v0` | VT0 (V) | 0.58 | 0.82 |
| NE2 `nfet_05v0` | Idsat (uA/um) | 400 | 600 |
| NE2 `nfet_05v0` | Ioff (pA/um) | 0 | 10 |
| PE2 `pfet_05v0` | VT0 (V) | -0.96 | -0.70 |
| PE2 `pfet_05v0` | Idsat (uA/um) | 200 | 280 |
| PE2 `pfet_05v0` | Ioff (pA/um) | 0 | 10 |
~~~

The NE2 values agree with the typical column to within 3 % (VT0 0.718 vs 0.70 V, Idsat 500.3
vs 500 uA/um). Ioff is below the typical 1 pA/um for both devices, well inside the limit.

(pdk-same-process-window)=

## The "Same process" window

For each metric the "Same process" window covers both

1. the PDK spec min-max (above), and
2. the {term}`corner envelope`: the min and max of the metric over the TT, {term}`FF`,
   {term}`SS <SS corner>`, {term}`FS` and {term}`SF` {term}`corners <corner>`. It is taken per engine,
   device and geometry, and published as {repo}`results/spice/envelope.json` (only for entries
   where all five corners were generated).

The window is their {term}`combined range`: the lowest lower bound and the highest upper bound.
When one interval contains the other, this is the wider one. Otherwise (partial overlap or
disjoint) it keeps both the TT value and the published typical inside the window.

The function
{py:func}`gf180tcad.specwindow.window` returns the window with a flag saying which one sets it
(what the page shows). The flag is `"spec"`, `"envelope"` or `"hull"` (the combined range of
both). An open side of a one-sided spec stays
open. The envelope is generated by `python -m gf180tcad spice-reference`
({ref}`partial-reference`) itself, so `make reproduce` ({repo}`Makefile`, {ref}`one-command`)
regenerates it.
