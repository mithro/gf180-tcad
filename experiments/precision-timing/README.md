<!-- SPDX-License-Identifier: Apache-2.0 -->
# The time of a QS point in each precision

This directory times the first QS points of the nfet W 10 / L 0.6 µm cell in double and in
extended precision ([issue #78](https://github.com/mithro/gf180-tcad/issues/78)). Its records
are [`results/precision-timing`](../../results/precision-timing). The section on the time of a
QS point in [`docs/limitations/moscap2d.md`](../../docs/limitations/moscap2d.md) quotes them.

| File | What it is |
|---|---|
| [`job.py`](job.py) | Runs the cell's first QS points in the sandbox, held to one precision, and times each. |
| [`run.py`](run.py) | Runs each precision twice, alternating, and writes the records with the commit. |

## What is timed

The job takes the path a 2D job takes, one solve call per point with its state saved. Double precision runs with the fallback to extended precision turned off. The first
point is not timed, as its time also counts the setup. Each run is one host with one CPU.

## Rebuild the records

On a clean checkout, with no other sandbox job running:

```sh
uv run --locked python experiments/precision-timing/run.py ~/.cache/gf180-tcad/precision-timing
make manifest
```
