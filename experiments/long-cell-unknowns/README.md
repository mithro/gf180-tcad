<!-- SPDX-License-Identifier: Apache-2.0 -->
# The unknowns of the L = 10 µm cell

This directory counts the nodes and unknowns of each device's W 10 / L 10 µm cell
([issue #78](https://github.com/mithro/gf180-tcad/issues/78)). Its records are
[`results/long-cell-unknowns`](../../results/long-cell-unknowns). The L = 10 µm section of
[`docs/limitations/moscap2d.md`](../../docs/limitations/moscap2d.md) quotes them.

| File | What it is |
|---|---|
| [`job.py`](job.py) | Builds the cell in the sandbox as a 2D job does and counts it, without solving. |
| [`run.py`](run.py) | Runs the job for each device and writes the records with the commit. |

## Rebuild the records

On a clean checkout, with no other sandbox job running, run each device's job one after the
other. The second command counts the cell as a 2D job builds it:

```sh
uv run --locked python experiments/long-cell-unknowns/run.py ~/.cache/gf180-tcad/long-cell-unknowns
uv run --locked python experiments/long-cell-unknowns/run.py ~/.cache/gf180-tcad/long-cell-unknowns selected
make manifest
```
