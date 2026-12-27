<!-- SPDX-License-Identifier: Apache-2.0 -->
# The pfet source/drain peak runs

This directory records how much the pfet Cgg moves when the peak of its source and drain changes
([issue #203](https://github.com/mithro/gf180-tcad/issues/203)). The runs are the 2D test
driver's two source/drain cases in
[`tests/tcad/moscap2d_driver.py`](../../tests/tcad/moscap2d_driver.py). Each solves the cell at
W = 10 µm for the peaks 5e19, 1e20 and 2e20 cm⁻³. Its records are
[`results/sd-peak`](../../results/sd-peak).

| File | What it is |
|---|---|
| [`run.py`](run.py) | Runs each case in the sandbox and writes its record with the commit. |

## Rebuild the records

On a clean checkout, with no other 16 GiB sandbox job running, run the two cases one after the
other, then update the manifest:

```sh
uv run --locked python experiments/sd-peak/run.py ~/.cache/gf180-tcad/sd-peak lmin l2
make manifest
```
