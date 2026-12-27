<!-- SPDX-License-Identifier: Apache-2.0 -->
# The pfet source/drain peak runs

This directory records how much the pfet Cgg moves when the peak of its source and drain
changes ([issue #203](https://github.com/mithro/gf180-tcad/issues/203), plan
[2026-11-16-2d-edge-poly-bias](../../docs/superpowers/plans/2026-11-16-2d-edge-poly-bias.md)
Task E3c). Each run is the committed calibrated 2D cell at W = 10 µm, with the fitted poly
length bias. Only its peak differs: 5e19, 1e20 or 2e20 cm⁻³. The cells are L = 0.5 µm and L = 2 µm.

| File | What it is |
|---|---|
| [`variant.py`](variant.py) | Builds and sweeps the cell at one peak, in the sandbox. |
| [`run.py`](run.py) | Runs the peaks of one cell one after the other and writes each run's pins. |
| [`record.py`](record.py) | Writes one cell's record from its runs, with what they used. |

## What you need

- A clean checkout: [`run.py`](run.py) returns 2 and runs nothing when `git status` lists a change.
- The docker group and [`tools/sandbox-run`](../../tools/sandbox-run), as for any TCAD job.
- No other 16 GiB sandbox job running: each run is one.
  [Issue #203](https://github.com/mithro/gf180-tcad/issues/203) puts a run of the driver's two
  cases, on the same 21 biases, at about 7.5 hours.
- A work directory outside the repository, for example `~/.cache/gf180-tcad/sd-sensitivity`.

## Steps

1. Run the three peaks of each cell. A peak that finished is skipped, and one that was cut off
   resumes from its saved points:

   ```sh
   uv run --locked python experiments/sd-sensitivity/run.py ~/.cache/gf180-tcad/sd-sensitivity w10p0_l0p50 5e+19 1e+20 2e+20
   uv run --locked python experiments/sd-sensitivity/run.py ~/.cache/gf180-tcad/sd-sensitivity w10p0_l2p00 5e+19 1e+20 2e+20
   ```

2. Write each cell's record, then update the manifest:

   ```sh
   mkdir -p results/sd-sensitivity
   uv run --locked python experiments/sd-sensitivity/record.py ~/.cache/gf180-tcad/sd-sensitivity w10p0_l0p50 results/sd-sensitivity/pfet_05v0-w10p0_l0p50.json
   uv run --locked python experiments/sd-sensitivity/record.py ~/.cache/gf180-tcad/sd-sensitivity w10p0_l2p00 results/sd-sensitivity/pfet_05v0-w10p0_l2p00.json
   make manifest
   ```

3. Commit the two records and the manifest.

## Check

[`run.py`](run.py) prints `rc 0` for each peak, and each run's output is in the log file of its work
directory. [`record.py`](record.py) returns 0 and refuses runs of different commits or images.

## If it fails

- **Return code 2 before anything runs:** a geometry or peak [`run.py`](run.py) does not know, or a changed
  checkout. Each peak is written as [`run.py`](run.py) lists it, for example `5e+19`.
- **"began under other pins":** that peak started at another commit or image. Remove its work
  directory to start it again.
- **A nonzero return code from a run:** the log file in its work directory holds the sandbox job's
  output. Running the same command again resumes the peak from its saved points, also after 137,
  the code of a job stopped for memory.
- **[`record.py`](record.py) refuses runs of different commits or images:** the peaks of one
  record must run at one commit and in one image. Remove the work directories of the peaks from the older commit
  and run them again.
