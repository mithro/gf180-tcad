<!-- SPDX-License-Identifier: Apache-2.0 -->
# High-voltage junctions: breakdown of well edges

<!-- figure-ok: the results page draws the simulated section, this file lists scripts -->

This directory predicts the reverse breakdown voltage of gf180mcu well-to-substrate junction
edges. The structures are those of a test die of the
[evampire](https://github.com/mithro/evampire) project; [`structures.json`](structures.json) is
that project's structure list. Each structure is solved in DEVSIM on a 2D cross-section, as a
straight edge and as a round corner. The breakdown voltage is the bias at which the electron
ionisation integral along a field line reaches 1. The records are in
[`results/hv-junction/`](../../results/hv-junction), and the write-up is
[`docs/results/hv-junction.md`](../../docs/results/hv-junction.md).

| File | What it is |
|---|---|
| [`structures.json`](structures.json) | The drawn structures, exported by evampire's layout generator. |
| [`hvsite.py`](hvsite.py) | Turns one structure and one process assumption into the parameters of its cross-section. It holds the doping family. |
| [`predict.py`](predict.py) | Writes the case sets `main`, `family`, `rest`, `record` and `p5`. |
| [`cases.py`](cases.py) | The bare-edge and calibration sections that the check cases build on. |
| [`checks.py`](checks.py) | Writes the check cases, runs the 1D diodes and writes the diode record. |
| [`structure.py`](structure.py), [`dd.py`](dd.py) | The DEVSIM mesh, doping and drift-diffusion set-up. They run inside the sandbox. |
| [`sweep.py`](sweep.py) | The reverse sweep of one case. It runs inside the sandbox. |
| [`fieldline.py`](fieldline.py), [`ionize.py`](ionize.py) | The field-line trace and the ionisation integral (numpy and scipy only). |
| [`profile1d.py`](profile1d.py) | Sheet resistance and capacitance of a well profile, for the doping anchors. |
| [`diode1d.py`](diode1d.py) | Three abrupt 1D diodes. It runs inside the sandbox. |
| [`capacitance.py`](capacitance.py) | Writes the N-well's capacitance under the two deep-layer assumptions, against the published model (host, numpy). |
| [`edgecap.py`](edgecap.py) | Writes the perimeter capacitance of the N-well and deep N-well edges under each process assumption, against the published diode models (host, numpy and scipy). |
| [`verify.py`](verify.py) | Reruns recorded cases and compares them with the records. |
| [`run.py`](run.py) | Runs one script through [`tools/sandbox-run`](../../tools/sandbox-run) (8 GiB, one CPU) and gives a run's pins. |
| [`batch.py`](batch.py) | Runs a case set, one container per case, and writes each case's pins. |
| [`record.py`](record.py) | Writes a record from a batch's run directories. |
| [`charon_mesh.py`](charon_mesh.py), [`charon_deck.py`](charon_deck.py), [`charon_run.py`](charon_run.py), [`charon_field.py`](charon_field.py) | The Charon cross-check: DEVSIM's nodes as an Exodus mesh, the decks, the sweep and its post-processing. |
| [`charon_batch.py`](charon_batch.py), [`charon_record.py`](charon_record.py) | Run named cases on Charon, and write their record. |
| [`charon_defaults.py`](charon_defaults.py), [`charon_diode_ref.py`](charon_diode_ref.py) | Development checks of the Charon set-up. No record holds their results. |
| [`fit.py`](fit.py) | Development script (scipy on the host) that fitted the deep parts of the doping family to the published capacitance models, the N-well with the deep P layer under it. No record holds its results. |

The tests are [`tests/test_hv_junction.py`](../../tests/test_hv_junction.py). The figures and
the page's numbers are in
[`src/gf180tcad/hvjunction_figures.py`](../../src/gf180tcad/hvjunction_figures.py).

## Rebuild a record

<!-- figure-ok: this section lists the commands that write the records -->

The work directory must be outside the repository, because the sandbox refuses the repository.
[`batch.py`](batch.py) refuses a checkout with uncommitted changes under this directory,
[`docker/`](../../docker) or [`tools/`](../../tools). A case that has its result file is skipped,
so a cut-off batch resumes. The batch writes a log in the work directory, with one line per
finished case and an ETA. Each case has its own log in its own folder.

```sh
W=~/.cache/gf180-tcad/hv-junction

# main: every structure under AL, AD, BL, BD and BLq, the NAT structures under AnL and AnD
uv run --locked python experiments/hv-junction/predict.py $W/main-cases.json main
uv run --locked python experiments/hv-junction/batch.py $W/main $W/main-cases.json --jobs 40
uv run --locked python experiments/hv-junction/record.py $W/main $W/main-cases.json \
    results/hv-junction/main.json --allow-missing

# rest: the cases of main that the records named lack or hold with older parameters.
# Name every record written so far; write each round to a new record (rest, rest2, rest3 ...).
uv run --locked python experiments/hv-junction/predict.py $W/rest-cases.json rest \
    results/hv-junction/main.json results/hv-junction/rest.json \
    results/hv-junction/rest2.json results/hv-junction/rest3.json
uv run --locked python experiments/hv-junction/batch.py $W/rest $W/rest-cases.json --jobs 40
uv run --locked python experiments/hv-junction/record.py $W/rest $W/rest-cases.json \
    results/hv-junction/rest.json --allow-missing

# mem: cases that ran out of memory at 8 GiB, rerun with more (a case file of those cases)
uv run --locked python experiments/hv-junction/batch.py $W/mem $W/mem-cases.json --jobs 8 --mem 24g
uv run --locked python experiments/hv-junction/record.py $W/mem $W/mem-cases.json \
    results/hv-junction/mem.json --allow-missing

# any other record: those of its cases whose parameters are still the present ones, from the
# record itself (annulus here). 128-bit cases ("extended" in the case file; all of annulus128)
# need --mem 24g. A record whose rows are all superseded gives no case.
uv run --locked python experiments/hv-junction/predict.py $W/annulus-cases.json record \
    results/hv-junction/annulus.json
uv run --locked python experiments/hv-junction/batch.py $W/annulus $W/annulus-cases.json \
    --jobs 36 --dedupe
uv run --locked python experiments/hv-junction/record.py $W/annulus $W/annulus-cases.json \
    results/hv-junction/annulus.json --allow-missing

# family: the key structures under the lighter and heavier substrate and a higher oxide charge
uv run --locked python experiments/hv-junction/predict.py $W/family-cases.json family
uv run --locked python experiments/hv-junction/batch.py $W/family $W/family-cases.json --jobs 40
uv run --locked python experiments/hv-junction/record.py $W/family $W/family-cases.json \
    results/hv-junction/family.json --allow-missing

# p5: each ring-sense structure with its first ring held at 0 V
uv run --locked python experiments/hv-junction/predict.py $W/p5-cases.json p5
uv run --locked python experiments/hv-junction/batch.py $W/p5 $W/p5-cases.json --jobs 18
uv run --locked python experiments/hv-junction/record.py $W/p5 $W/p5-cases.json \
    results/hv-junction/p5.json --allow-missing

# checks: precision, bias step and mesh (15 cases), then the three 1D diodes
uv run --locked python experiments/hv-junction/checks.py cases $W/checks-cases.json
uv run --locked python experiments/hv-junction/batch.py $W/checks $W/checks-cases.json --jobs 8
uv run --locked python experiments/hv-junction/record.py $W/checks $W/checks-cases.json \
    results/hv-junction/checks.json
uv run --locked python experiments/hv-junction/checks.py diodes $W/diodes
uv run --locked python experiments/hv-junction/checks.py record $W/diodes \
    results/hv-junction/diodes.json

# capacitance: the N-well's area capacitance with and without the deep P layer (host, a second)
uv run --locked python experiments/hv-junction/capacitance.py results/hv-junction/capacitance.json

# edgecap: the perimeter capacitance of the well edges (host, 16 processes, about four minutes)
uv run --locked python experiments/hv-junction/edgecap.py results/hv-junction/edgecap.json

# charon: cases of main on Charon (16 GiB each), compared with the committed DEVSIM record
uv run --locked python experiments/hv-junction/charon_batch.py $W/charon2 $W/main-cases.json \
    'NP4|BL|edge' 'NT20|BD|edge'
uv run --locked python experiments/hv-junction/charon_record.py $W/charon2 \
    results/hv-junction/charon.json HEAD:results/hv-junction/main.json \
    'NP4|BL|edge' 'NT20|BD|edge'
```

After a record is added or replaced, or [`structures.json`](structures.json),
[`hvsite.py`](hvsite.py) or [`predict.py`](predict.py) changes:

```sh
uv run --locked --group docs python -m gf180tcad.hvjunction_figures tables
make manifest
uv run --locked pytest tests/test_hv_junction.py tests/test_manifest.py
uv run --locked --group docs sphinx-build -W -b html docs docs/_build
```

The first command rewrites the result tables of the docs page: one row per structure of
[`structures.json`](structures.json), one column per process. It changes the page only when
the structures or the processes changed. The numbers of the page and its figures are read from
the records at docs build time. Nothing is typed by hand from a record. The tests pick up each
record that exists.

A record is the record of what ran at its commit. Each row holds the hash of its parameters.
The page, the figures and the tests read a row only when that hash is the one
[`predict.py`](predict.py) gives now. A case without such a row prints as a dash. So a change of
the structures or the process never leaves a superseded number on the page. The dashes show
what a `rest` round has to cover.

A case takes the row of the last prediction record that holds it. The records, in that order:

1. `main`, `rest`, `rest2`, `rest3`, `mem`, `gaps`, `sharp` and `rest5`;
2. `ring128` (multi-ring cases in 128-bit floats);
3. `big`, `bigx`, `big2` and `swap` (the structures the half-slot die adds);
4. `family` and `family3` (the family's sharp corners in 128-bit floats);
5. `annulus` and `annulus128` (every corner section and every deep N-well);
6. `annulus128b` (the corner of NR5_1p4 under BLq, run to breakdown).

A further record needs its name added to `PREDICTION_RECORDS` in
[`src/gf180tcad/hvjunction_figures.py`](../../src/gf180tcad/hvjunction_figures.py) and in
[`tests/test_hv_junction.py`](../../tests/test_hv_junction.py).

The records `p5`, `p5b`, `p5c`, `p5d` and `p5e` are their own set, read in that order. Their cases
carry the names of ordinary cases with other parameters. They are never merged with the others
and have their own tables. The first Charon record,
[`charon-firstpass.json`](../../results/hv-junction/charon-firstpass.json), holds six sections of
the first doping family. It compares them with the main record of commit 1b6e59f, whose checkout
makes its cases.

A record also keeps the rows that a later change of the parameters superseded. The script
[`predict.py`](predict.py) at the record's commits gives their parameters. The corner rows and
the deep N-well rows of every record before `annulus` are superseded. The deep N-wells had a
mesh too coarse for their junction. The corners were solved with DEVSIM's own cylindrical node
volumes, which are too large near the axis ([`structure.py`](structure.py), `annular_volumes`).
Equal sections differed by up to 1.2 V among them.

With `--dedupe`, [`batch.py`](batch.py) runs cases with equal parameters once and copies the
result. The pins of each copy in the work directory name the case that ran. A record does not
repeat that name.

## Check a rerun against the records

<!-- figure-ok: this section describes a command and its printed output -->

[`verify.py`](verify.py) reruns recorded cases in the sandbox and compares each with its row in
the last prediction record that holds it:

```sh
# named cases
uv run --locked python experiments/hv-junction/verify.py $W/verify 'NT20|BL|edge' 'NW0|BD|edge'
# eight cases drawn at random from those that take minutes (no rings, double precision)
uv run --locked python experiments/hv-junction/verify.py $W/verify --sample 8 --seed 1
```

It prints one line per case. The exit status is 0 when every breakdown voltage agrees within
`--tol` (0.1 V unless given). It is 1 when one differs or a rerun fails. It is 2 when a named
case is not in the records with its present parameters. The output reads:

```text
ok       DT20|BL|edge (annulus): rerun 31.6060 V, record 31.6060 V, difference +0.0000 V; bias points equal
ok       NT20|AL|edge (main): rerun 17.7446 V, record 17.7428 V, difference +0.0018 V; bias points differ
```

The tolerance was set after a first pass at 0.05 V, in which one case of `main` was 0.067 V
away. `--sample` draws from the cases that take minutes unless `--slow` is given, so the ring
cases and the 128-bit cases are not spot-checked by default. A stored result in the work
directory is compared without a rerun, and one made with other parameters is refused.

A case of a record made with the present sweep code reproduces exactly, with equal bias
points. The record `main` was run with an earlier voltage ramp. Its cases visit other bias
points, and the breakdown voltage, interpolated between them, differs by up to 0.09 V in the
straight edges tried. The sandbox test of [`tests/test_hv_junction.py`](../../tests/test_hv_junction.py)
(`pytest -m sandbox`) reruns one case to 1e-6 V. The same file's other tests check that every
number and table of the docs page is the records' own.

## Run times

<!-- figure-ok: this section lists how long the batches took -->

The times are those of the first `main` batch (478 cases at commit 48c2657, a coarser mesh for
the abutting junctions than now). On this project's host (88 logical CPUs, 40 jobs at once) it
took 10.9 hours. A case took 8.2 minutes at the median (493 s), and nine in ten took under
22 minutes. The shortest took 2 minutes. The slow cases are the floating rings in bare
substrate (P-well assumption B). The eight slowest took 4.3 to 9.5 hours each: cases of NR3W3,
NR3M1, NR4S, NR5_1p4 and NR5_2.

Of the check cases, the 0.1 µm bare edge took 9 minutes and the 0.05 µm one 30 minutes in the
development runs. A 0.025 µm mesh took 2.2 hours and is not among the check cases.

## What is pinned

<!-- figure-ok: this section lists the files and hashes a record holds -->

Each run writes its pins beside its result. They hold the commit and whether the checkout had
uncommitted changes. They hold the image by digest
([`docker/TCAD_DEV_IMAGE`](../../docker/TCAD_DEV_IMAGE), or
[`docker/CHARON_IMAGE`](../../docker/CHARON_IMAGE) for a Charon run). They also hold the sha256
of every tracked file of this directory.

A record of [`record.py`](record.py) holds the image and the sha256 of the five modules that
every run must share ([`dd.py`](dd.py), [`fieldline.py`](fieldline.py), [`ionize.py`](ionize.py),
[`structure.py`](structure.py), [`sweep.py`](sweep.py)). It also lists every commit its runs
were made at, so a batch restarted after an unrelated commit is accepted. It refuses runs from a checkout with uncommitted changes. It holds the sha256 of
each case's parameters.

A Charon record adds the Charon image, and each case's commit and Charon module hashes. It
names the DEVSIM record it compares with by commit, path and sha256. The
diode record of [`checks.py`](checks.py) holds one run's full pins.

The tests check a record's pins against the files at each of its commits. Those commits must
stay ancestors of the branch, so never rebase a branch that holds a record.

Not pinned:

- the evampire commit that [`structures.json`](structures.json) was exported from; the file
  itself is hashed;
- the case file given to [`batch.py`](batch.py); a record holds each case's parameter hash, and
  the tests rebuild the case sets from [`predict.py`](predict.py) and [`checks.py`](checks.py);
- the host and its CPU;
- a commit made while a batch runs. [`batch.py`](batch.py) takes the pins when it starts and
  writes a warning line to its log if the checkout differs when it ends.

The development runs made before [`run.py`](run.py) wrote pins (the first bare edges, the calibration
sets of [`cases.py`](cases.py), the first Charon runs) are in no record. The check cases
replace them.
