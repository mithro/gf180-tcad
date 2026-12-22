<!-- SPDX-License-Identifier: Apache-2.0 -->
# Depletion shift: what moves a calibrated 2D cell's depletion crossing

This directory runs the study of
[issue #108](https://github.com/mithro/gf180-tcad/issues/108). A calibrated 2D MOS capacitor
cell crosses its depletion midpoint at a more negative gate bias than the 1D stack and the SPICE
model do. Each run sweeps one variant of the cell QS over the whole gate-bias grid, as a 2D
job does. Four variants remove the fitted poly length bias, the source and drain, or both.

Two splits at the drawn poly length keep one part of the source and drain. The `float` split keeps
the doping without the contacts, and `contacts` keeps the contacts without the doping.

Six doping changes at the drawn poly length keep both parts and change one property of the
source/drain profile. The peak is halved or doubled, or the junction depth scaled by 0.75 or 1.25.
Or the lateral straggle, how far the doping reaches under the gate, is halved or doubled.
The peak and depth changes hold that lateral straggle, in µm, at the unchanged cell's.

A variant named `<variant>@finer` sweeps that variant on the next finer level of the
mesh-convergence study. The selected mesh was chosen for the unchanged profile. Comparing
the two levels checks it for the changed ones.

| File | What it is |
|---|---|
| [`variant.py`](variant.py) | One variant's cross-section and QS sweep. It runs inside the sandbox. Its docstring lists the variants. |
| [`split.py`](split.py) | One split's cross-section and QS sweep. It runs inside the sandbox. Its docstring lists the splits. |
| [`doping.py`](doping.py) | One doping change's cross-section and QS sweep. It runs inside the sandbox. Its docstring lists the changes. |
| [`finer.py`](finer.py) | Sweeps a variant of the three scripts above on the next finer mesh level. It runs inside the sandbox. |
| [`run.py`](run.py) | Runs variants one after the other through [`tools/sandbox-run`](../../tools/sandbox-run) (16 GiB, one CPU). It refuses uncommitted changes and writes each run's pins. |
| [`record.py`](record.py) | Writes one cell's record: each variant's crossings and their shifts from the SPICE TT curve, from the validation's own comparison. |

## Rebuild a record

```sh
uv run --locked python experiments/depletion-shift/run.py \
    ~/.cache/gf180-tcad/depletion-shift nfet_05v0 w10p0_l0p60 nosd+nobias nobias nosd committed float contacts \
    peak-half peak-double depth-shallow depth-deep reach-half reach-double \
    nobias@finer peak-half@finer peak-double@finer depth-shallow@finer depth-deep@finer \
    reach-half@finer reach-double@finer nosd+nobias@finer
uv run --locked python experiments/depletion-shift/record.py \
    ~/.cache/gf180-tcad/depletion-shift nfet_05v0 w10p0_l0p60 results/depletion-shift/nfet_05v0-w10p0_l0p60.json
uv run --locked python experiments/depletion-shift/run.py \
    ~/.cache/gf180-tcad/depletion-shift pfet_05v0 w10p0_l0p70 nosd+nobias nobias committed float
uv run --locked python experiments/depletion-shift/record.py \
    ~/.cache/gf180-tcad/depletion-shift pfet_05v0 w10p0_l0p70 results/depletion-shift/pfet_05v0-w10p0_l0p70.json
uv run --locked python experiments/depletion-shift/run.py \
    ~/.cache/gf180-tcad/depletion-shift nfet_05v0 w10p0_l0p70 nosd+nobias nobias committed float
uv run --locked python experiments/depletion-shift/record.py \
    ~/.cache/gf180-tcad/depletion-shift nfet_05v0 w10p0_l0p70 results/depletion-shift/nfet_05v0-w10p0_l0p70.json
make manifest
```

The work directory must be outside the repository, because the sandbox refuses the repository. A
variant whose `result.json` exists is skipped, and a cut-off variant resumes from its saved
points under the same pins. Each variant writes its log to `<workdir>/<device>/<gid>/<variant>/variant.log`.
