<!-- SPDX-License-Identifier: Apache-2.0 -->
# The 2D memory with the heap trim

This directory records the rerun that settled
[issue #233](https://github.com/mithro/gf180-tcad/issues/233). It reran the calibrated nfet
L = 2 µm cell with the heap trimmed after every point
([`src/gf180tcad/tcad/jobmem.py`](../../src/gf180tcad/tcad/jobmem.py)). Its record is
[`results/memory-trim/nfet_05v0-w10p0_l2p00.json`](../../results/memory-trim/nfet_05v0-w10p0_l2p00.json),
and the write-up, with the figure of the record, is the L = 2 µm section of
[`docs/limitations/moscap2d.md`](../../docs/limitations/moscap2d.md).

It also records the same cell run without the trim or the self-restart
([issue #261](https://github.com/mithro/gf180-tcad/issues/261)), until the sandbox stopped it at
its memory limit. That record is
[`results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed.json`](../../results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed.json).

| File | What it is |
|---|---|
| [`record.py`](record.py) | Writes the record from the per-point readings and the job directory, and copies the job's curve beside it. |
| [`untrimmed.py`](untrimmed.py) | Runs the cell's QS steps in the sandbox with no trim and no restart. |
| [`untrimmed_site/sitecustomize.py`](untrimmed_site/sitecustomize.py) | Turns the trim and the restart off in the sandboxed job when [`untrimmed.py`](untrimmed.py) asks. |
| [`untrimmed_record.py`](untrimmed_record.py) | Writes the untrimmed record from the run's progress log. |
| [`../../tests/test_memory_trim_site.py`](../../tests/test_memory_trim_site.py) | Tests the switches of [`untrimmed_site/sitecustomize.py`](untrimmed_site/sitecustomize.py). |

## Rebuild the record

Run the cell's two steps, as `make tcad-calibrated` does, with scratch directories outside the
repository. Run one 16 GiB job and nothing else beside it.

```sh
uv run --locked python -m gf180tcad.tcad moscap --device nfet_05v0 --dim 2 --params calibrated \
    --geometry w10p0_l2p00 --method qs --resume ~/.cache/gf180-tcad/memory-trim/scratch \
    --out ~/.cache/gf180-tcad/memory-trim/out
grep "memory after point" ~/.cache/gf180-tcad/memory-trim/scratch/progress_qs.log \
    | sed -E 's/.*point ([0-9]+): rss ([0-9]+) MiB, trim freed ([0-9]+) MiB.*/\1 \2 \3/' \
    > ~/.cache/gf180-tcad/memory-trim/points.txt
uv run --locked python -m gf180tcad.tcad moscap --device nfet_05v0 --dim 2 --params calibrated \
    --geometry w10p0_l2p00 --method combine-qs --resume ~/.cache/gf180-tcad/memory-trim/scratch \
    --out ~/.cache/gf180-tcad/memory-trim/out
uv run --locked python experiments/memory-trim/record.py ~/.cache/gf180-tcad/memory-trim/points.txt \
    ~/.cache/gf180-tcad/memory-trim/out/nfet_05v0/calibrated/w10p0_l2p00 "$(git rev-parse HEAD)" \
    results/memory-trim/nfet_05v0-w10p0_l2p00.json
make manifest
```

Take the readings before `combine-qs`: that step removes the scratch directory, progress log
included. The committed record ran at the commit it names.

## Check

- [`record.py`](record.py) prints `wrote results/memory-trim/nfet_05v0-w10p0_l2p00.json: 201 points`,
  one per QS point. Beside the record it writes the job's C-V data as
  [`nfet_05v0-w10p0_l2p00.cv.csv`](../../results/memory-trim/nfet_05v0-w10p0_l2p00.cv.csv).
- The readings file holds one `<point> <rss MiB> <freed MiB>` line per point. A point the job
  logged as `rss unavailable` or `trim unavailable` stops [`record.py`](record.py) with that
  line's number: that run has no reading to record.

## Rebuild the untrimmed record

On a clean checkout, with no other sandbox job running:

```sh
uv run --locked python experiments/memory-trim/untrimmed.py ~/.cache/gf180-tcad/untrimmed
uv run --locked python experiments/memory-trim/untrimmed_record.py \
    ~/.cache/gf180-tcad/untrimmed/progress_qs.log "$(git rev-parse HEAD)" 137 \
    results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed.json
make manifest
```

[`untrimmed.py`](untrimmed.py) prints the exit status the sandbox gave the job. Pass that status
as the third argument. 137 is a kill: at the memory limit when the log's last reading is next
to it. The committed run reached point 97 after 8,506 s.

## Rebuild the later segments

A run that the limit stopped keeps its saved points in its scratch directory. Copy that
directory and run the same runner on the copy: the job resumes at the next point in a fresh
process. Record that segment with the same record script, giving its first point as the fifth
argument:

```sh
cp -a ~/.cache/gf180-tcad/untrimmed ~/.cache/gf180-tcad/untrimmed-from98
uv run --locked python experiments/memory-trim/untrimmed.py ~/.cache/gf180-tcad/untrimmed-from98
uv run --locked python experiments/memory-trim/untrimmed_record.py \
    ~/.cache/gf180-tcad/untrimmed-from98/progress_qs.log "$(git rev-parse HEAD)" 137 \
    results/memory-trim/nfet_05v0-w10p0_l2p00-untrimmed-from98.json 98
make manifest
```

Repeat from that copy for the next segment, with its own first point and exit status. The two
committed resumed segments start at points 98 and 172. The one from 98 stopped at the limit
(exit 137). The one from 172 finished all the points (exit 0).

## Rebuild the repeats of the first points

Two more untrimmed runs repeat points 1 to 45 ([issue #281](https://github.com/mithro/gf180-tcad/issues/281)).
The second turns transparent huge pages off for the job (`--no-thp`). Both stop after point 45
(`--stop-after 45`). Run them one after the other, on a clean checkout, with no other sandbox job
running:

```sh
uv run --locked python experiments/memory-trim/untrimmed.py ~/.cache/gf180-tcad/repeat-on --stop-after 45
uv run --locked python experiments/memory-trim/untrimmed.py ~/.cache/gf180-tcad/repeat-off --no-thp --stop-after 45
uv run --locked python experiments/memory-trim/untrimmed_record.py \
    ~/.cache/gf180-tcad/repeat-on/progress_qs.log "$(git rev-parse HEAD)" 0 \
    results/memory-trim/nfet_05v0-w10p0_l2p00-repeat-thp-on.json --stop-after 45
uv run --locked python experiments/memory-trim/untrimmed_record.py \
    ~/.cache/gf180-tcad/repeat-off/progress_qs.log "$(git rev-parse HEAD)" 0 \
    results/memory-trim/nfet_05v0-w10p0_l2p00-repeat-thp-off.json --stop-after 45 --no-thp
make manifest
```

Each run prints `the sweep finished (rc 0)` after point 45. The committed repeats ran at the
commit they name; the page that compares them is the L = 2 µm section of
[`docs/limitations/moscap2d.md`](../../docs/limitations/moscap2d.md).
