# Reproduce

How to rerun everything in this project. Every simulator invocation runs inside
a {doc}`pinned container image <image>` through a resource-limited {term}`sandbox`
({doc}`sandbox`), so a result can be
regenerated on another machine and compared byte for byte.

Results are produced as files with fixed formatting (shortest round-trip
floats, `\n` line endings, `.` decimal separator, sorted JSON keys, UTF-8, no
timestamps, hostnames or absolute host paths), and the results pages are
generated from those files at documentation build time ({doc}`/results/index`), so they
never show numbers that cannot be reproduced.

(getting-the-source)=

## Getting the source, with its submodule

The {term}`TCAD` code uses the {{ DEVSIM }} plugin of {{ gplugins }} from {{ gplugins_fork }}. The fork
is a [git submodule](https://git-scm.com/book/en/v2/Git-Tools-Submodules),
{repo}`third_party/gplugins <third_party>`, pinned to one commit on the fork's `main` (see
{repo}`.gitmodules`). Clone with
[`git clone --recurse-submodules`](https://git-scm.com/docs/git-clone) so that it is checked out:

```sh
git clone --recurse-submodules https://github.com/mithro/gf180-tcad.git
```

In a clone made without it, and in **every** new
[worktree](https://git-scm.com/docs/git-worktree) (each worktree has its own submodule
checkout, which `git worktree add` leaves empty), run
[`git submodule update --init`](https://git-scm.com/docs/git-submodule) once, and again
whenever a pull of `main` moves the submodule pin:

```sh
git submodule update --init
```

To have `git pull`, `git checkout` and `git switch` update the submodule checkout to the pinned
commit automatically, set
[`submodule.recurse`](https://git-scm.com/docs/git-config#Documentation/git-config.txt-submodulerecurse)
once per clone (worktrees share the setting); the first checkout of a new worktree still needs
`git submodule update --init`:

```sh
git config submodule.recurse true
```

The {term}`SPICE reference <SPICE reference results>` ({ref}`one-command`) does not need the submodule. The TCAD image
({doc}`image`) does not install gplugins: it imports it from the submodule, which
{repo}`tools/sandbox-run` mounts read-only with the rest of the repository at `/work/src`.
Without the checkout, `import gplugins` fails there;
{test}`tests/test_submodule.py::test_plugin_imports_from_submodule` checks that it comes from the
submodule, and {test}`tests/test_submodule.py::test_submodule_pinned_on_fork_main` that the pin
is a commit on the fork's `main`.

(one-command)=

## One command: `make reproduce`

```sh
make reproduce
```

This target of the {repo}`Makefile` regenerates the {term}`SPICE` reference and the gate results in
place, in dependency order ({numref}`fig-reproduce-targets`), and then runs `python -m gf180tcad.manifest verify results/` ({py:mod}`gf180tcad.manifest`).
Each step is a target of its own, which can also be run alone.

The records of the {doc}`junction study </results/hv-junction>` are rebuilt by the commands of
{repo}`experiments/hv-junction/README.md`, not by this target.

```{figure} /_generated/reproduce/reproduce-targets-light.svg
:name: fig-reproduce-targets
:figclass: only-light
:alt: A column of boxes joined by downward arrows: one box per make target in the order make reproduce runs them, each naming the results folders it writes, and a last box with the manifest check.

The targets that `make reproduce` runs, top to bottom, as its recipe in the {repo}`Makefile`
lists them. Each box names the results folders its target writes. The last box is the
{term}`manifest` check.
```

```{figure} /_generated/reproduce/reproduce-targets-dark.svg
:figclass: only-dark
:alt: A column of boxes joined by downward arrows: one box per make target in the order make reproduce runs them, each naming the results folders it writes, and a last box with the manifest check.

The targets that `make reproduce` runs, top to bottom, as its recipe in the {repo}`Makefile`
lists them. Each box names the results folders its target writes. The last box is the
{term}`manifest` check.
```

{numref}`tab-reproduce-target-steps` lists the same targets, what each runs and what it writes.

~~~{table} The targets of make reproduce, what each runs and the folders it writes.
:name: tab-reproduce-target-steps

| target | runs | writes |
|---|---|---|
| `spice-reference` | `python -m gf180tcad spice-reference --engine both --jobs $(JOBS)`: the {term}`SPICE reference <SPICE reference results>` for both engines ({{ ngspice }} and {{ Xyce }}), all {term}`corners <corner>`, both devices and every geometry | {repo}`results/spice` |
| `tcad-meshconv` | `python -m gf180tcad.tcad meshconv --dim 1` for both devices, then `--dim 2 --jobs 1` (one 16 GiB {term}`job` at a time) | {repo}`results/tcad/meshconv` |
| `tcad-start` | `python -m gf180tcad.tcad moscap --params start`: `--dim 1` for both devices, and `--dim 2` for each committed 2D cell (L = 2 µm: see below) | {repo}`results/tcad/moscap1d`, {repo}`results/tcad/moscap2d` |
| `tcad-calibrate` | `python -m gf180tcad.calibrate run` for both devices | {repo}`results/tcad/calibration` |
| `tcad-calibrated` | `python -m gf180tcad.tcad moscap --dim 1 --params calibrated` for both devices, and `--dim 2 --params calibrated` for each committed calibrated 2D cell ({ref}`moscap2d-calibrated`, [issue #35](https://github.com/mithro/gf180-tcad/issues/35)) | {repo}`results/tcad/moscap1d`, {repo}`results/tcad/moscap2d` |
| `tcad-validate` | `python -m gf180tcad.calibrate validate` for both devices, which refuses unless the calibration files are committed and unchanged | {repo}`results/tcad/validation` |
| `tcad-meshes` | `python -m gf180tcad.meshcut cut` for each calibrated 2D cell, from its full mesh in the output cache ({ref}`mesh-artefact`) | {repo}`results/tcad/meshes/stable` |
| `tcad-corners` | `python -m gf180tcad.calibrate.corners run` for both devices at ff, ss, fs and sf, four 2 GiB {term}`jobs <job>` at a time, then `summary` for each device ({ref}`reproduce-corners`) | {repo}`results/tcad/corners` |
~~~

In `tcad-start`, the L = 2 µm cells run `--method qs`, then `--method combine-qs`. Both use the
same `--resume` directory under `~/.cache/gf180-tcad/reproduce-scratch` (`TCAD_SCRATCH=`), so a
cut-off job resumes when the target runs again. The directory is outside the checkout because the
{term}`sandbox` refuses a read-write workdir inside the repository.

In `tcad-calibrated`, the nfet L = 2 µm cell runs the same two steps. Its {term}`QS <C–V>` step trims the heap
after each point and restarts itself before the 16 GiB cap
([issue #233](https://github.com/mithro/gf180-tcad/issues/233)). If it is cut off anyway, rerun that
`--method qs` line alone, on the same `--resume`, until it exits 0.
Then run its `--method combine-qs` line.

It exits non-zero if any job fails or if any file differs from, is missing from, or is not
listed in the {term}`manifest`, {repo}`results/MANIFEST.sha256`. It needs {{ Docker }}, the sandbox
(see {doc}`sandbox`), the pinned images (see {doc}`image`) and the plugin submodule
({ref}`getting-the-source`), so clone with `--recurse-submodules`. The commands are those of
{numref}`tab-results-writers`;
{test}`tests/test_makefile.py::test_reproduce_runs_in_dependency_order` and the other tests of
{repo}`tests/test_makefile.py` parse every command `make -n reproduce` prints with the argument
parser of the command line it calls, and compare the jobs with the committed job directories.

**The expected runtime is hours.** The 120 {term}`SPICE` jobs run with 8 jobs at once by
default. A host with less than 32 GiB of memory should pass `make reproduce JOBS=4`, because
each job is admitted at 4 GiB. With `make reproduce JOBS=16` more run at once, up to the
{ref}`memory admission <reproduce-how-it-works>` limit of 32. The 1D {term}`TCAD` jobs take
minutes. The 2D ones take hours: the 2D {term}`mesh convergence` and every 2D
{term}`MOS capacitor` job run one 16 GiB job at a time, hours each ({doc}`../limitations/moscap2d`),
so the host needs 16 GiB of memory free for the sandbox.

The eight 1D corner fits of `tcad-corners` run four at a time, 2 GiB each, and take under an
hour in all.

**Not run end to end, and the 2D files are not expected to match.** Its TCAD half has not
been run in one go. Its 2D job files were made by older code, and the
L = 2 µm {term}`sweeps <sweep>` were resumed, so a fresh run differs from them; see {ref}`moscap2d-reproduce`.
So the final `manifest verify` of `make reproduce` is expected to exit non-zero as long as these are the
committed 2D results ([issue #35](https://github.com/mithro/gf180-tcad/issues/35)).
`make spice-reference` followed by `python -m gf180tcad.manifest verify results/` checks the SPICE
half alone.

A regenerated {repo}`results` tree that differs from the manifest also fails
{test}`tests/test_manifest.py::test_committed_results_match_the_manifest` in the test suite.
Restore the committed files with `git checkout results/`, and remove added ones with
`git clean -fd results/`. Or keep an intended change as below.

(reproduce-quick)=

**`make reproduce-quick`** runs only the cross-checked TCAD subset,
{repo}`tests/crosscheck_tcad_subset.txt`, as the {ref}`crosscheck-tcad job <cross-host-tcad>`
does. The subset holds the calibrated 1D MOS capacitor jobs and the calibrated mesh artefact
jobs, nfet and pfet. {repo}`tools/crosscheck-tcad-run` writes the jobs into
`tmp/reproduce-quick` (`QUICK_OUT=`). Then
`python -m gf180tcad.manifest verify-subset tmp/reproduce-quick --kind tcad --prefix tcad/`
compares them byte for byte with the manifest.

The tool refuses a `QUICK_OUT` in any folder named results, the home folder or the filesystem root.
Inside a git checkout it takes only a folder under this one's `tmp/`
({py:func}`gf180tcad.scratchpath.unsafe`). The host records' `--scratch` follows the same rule.

A TCAD subset `all` covers the `moscap1d` and `moscap2d` results folders only; a reduced mesh
artefact job is listed on its own line. On {{ repro_tcad_quick_date }} the subset's
{{ repro_tcad_quick_jobs }} jobs ran on the project's machine, an {{ repro_tcad_quick_cpu }}, in
{{ repro_tcad_quick_duration }}. That time includes pulling the meshes from the output cache. All
{{ repro_tcad_quick_files }} files came out byte-identical ({repo}`results/host-tcad-quick.json`).

The pull-request checks run
{test}`tests/test_manifest.py::test_committed_results_match_the_manifest`. It fails when a file
under {repo}`results` differs from its manifest entry, a listed file is absent, or a file is not
listed. After an
intended change to the results, regenerate them and rewrite the manifest with:

```sh
make manifest
```

After a change to the SPICE reference, write its host record again once the manifest is
rewritten and committed. On a clean checkout, this reruns the whole reference into
`tmp/spice-host-rerun` and writes {repo}`results/spice-host.json` only if every file matches:

```sh
uv run --locked python -m gf180tcad.hostrecord --jobs 4
make manifest
```

The record of the reproduce-quick subset is written the same way. It reruns the subset's jobs
into `tmp/tcad-quick-host-rerun` and writes {repo}`results/host-tcad-quick.json`. Write it
again after a restamp or a rerun of those jobs:

```sh
uv run --locked python -m gf180tcad.hostrecord --kind tcad-quick
make manifest
```

The record of the calibration is written the same way. It reruns `make tcad-calibrate`'s two
2 GiB jobs into `tmp/calibration-host-rerun` and writes {repo}`results/host-calibration.json`.
Write it again after a recalibration or a restamp of {repo}`results/tcad/calibration`:

```sh
uv run --locked python -m gf180tcad.hostrecord --kind calibration
make manifest
```

The record of the validation is written the same way. It reruns `make tcad-validate` into
`tmp/validation-host-rerun` and writes {repo}`results/host-validation.json`. Write it again
whenever the files or the {term}`provenance` of {repo}`results/tcad/validation` change:

```sh
uv run --locked python -m gf180tcad.hostrecord --kind validation
make manifest
```

The records of the corner fits and of the 1D mesh convergence are written the same way.
`--kind corners` reruns the eight fits and the two summaries of `make tcad-corners`, one at a
time, and writes {repo}`results/host-corners.json`. `--kind meshconv1d` reruns the 1D half of
`make tcad-meshconv` and writes {repo}`results/host-meshconv1d.json`. Write each again whenever
its folder's files or provenance change:

```sh
uv run --locked python -m gf180tcad.hostrecord --kind corners
uv run --locked python -m gf180tcad.hostrecord --kind meshconv1d
make manifest
```

Each record carries the digest of the manifest entries it matched, so a test fails while it
names older results.

(partial-reference)=

## Running part of the reference

`make reproduce` is a wrapper around the {{ uv }}-run command line of the package
({repo}`src/gf180tcad/__main__.py`, {py:mod}`gf180tcad.reference`):

```sh
uv run --locked python -m gf180tcad spice-reference \
    [--engine ngspice|xyce|both] [--corner C ...] [--device D ...] \
    [--geometry G ...] [--jobs N] --out results/spice
```

`--corner` ({term}`corner`: `typical`, `ff`, `ss`, `fs`, `sf`, that is {term}`TT`, {term}`FF`,
{term}`SS <SS corner>`, {term}`FS` and {term}`SF`), `--device`
({term}`nfet_05v0`, {term}`pfet_05v0`) and `--geometry` (a {term}`geometry id` such as
`w10p0_l0p60`) can be
repeated; the default is all of them, and `--engine` defaults to `both`.
`--geometry` keeps, for each selected device, only the listed geometries that
device has; a geometry that no selected device has is an error. For example,
a single device at one corner:

```sh
uv run --locked python -m gf180tcad spice-reference --engine ngspice \
    --corner typical --device nfet_05v0 --out /tmp/nfet-typical
```

Its jobs are the highlighted squares of {numref}`fig-reference-jobs`.

```{figure} /_generated/reproduce/reference-jobs-light.svg
:name: fig-reference-jobs
:figclass: only-light
:alt: A grid of squares, one per job: columns are the devices and geometries, rows are the engines and corners. The six squares of the row ngspice typical under the nfet columns are highlighted.

Every job of the SPICE reference, one square per job folder under {repo}`results/spice`: a
column per device and geometry, a row per engine and corner. The highlighted squares are the
jobs of the example run below.
```

```{figure} /_generated/reproduce/reference-jobs-dark.svg
:figclass: only-dark
:alt: A grid of squares, one per job: columns are the devices and geometries, rows are the engines and corners. The six squares of the row ngspice typical under the nfet columns are highlighted.

Every job of the SPICE reference, one square per job folder under {repo}`results/spice`: a
column per device and geometry, a row per engine and corner. The highlighted squares are the
jobs of the example run below.
```

`--out` is *replaced* by the jobs that were run, so write a partial run to a
directory of its own, not to {repo}`results/spice`: a filtered run whose `--out` resolves to
the committed {repo}`results/spice` is refused before any job starts
({py:func}`gf180tcad.reference.check_committed_out`). The `--out` directory must not exist, be empty, or
be an earlier reference results folder (one with a {repo}`provenance.json <results/spice/provenance.json>`, see {ref}`results-layout`). Any other directory is refused.

(reproduce-how-it-works)=

How it works:

- **One job** is one engine, corner, device and geometry. It runs entirely
  inside the pinned image as one sandbox container
  (`python -m gf180tcad spice-job ...`). The job checks the image's {term}`PDK`
  against {repo}`docker/base/versions.json`, runs every {term}`sweep` the engine supports,
  extracts the metrics and writes the CSV and JSON files. Every published
  number is computed and formatted by the image's {{ Python }} and {{ numpy }}, never by
  the host's.
- **The host** only schedules the jobs and copies their finished files byte
  for byte. Each job has its own scratch directory outside the repo (under
  `$TMPDIR`). It is deleted when the job succeeds, and kept and named in the
  report when the job fails.
- **No partial results.** The results are assembled in a staging directory
  and swapped into place only when every job succeeded. The swap is an atomic
  exchange, so `--out` is never missing, even if the process is killed. If
  any job fails or the run is interrupted (Ctrl-C), `--out` is left as it
  was, queued jobs are cancelled, the failures are listed and the command
  exits non-zero.
- **Memory admission.** `--jobs N` (default 8) is accepted only if
  N × 4 GiB, the per-job sandbox memory limit, fits the 128 GiB budget of
  {term}`gf180-tcad.slice` ({ref}`sandbox-host-setup`), so at most 32
  ({py:func}`gf180tcad.reference.check_admission`).
- **Progress.** One line per finished job, with done/total, jobs per minute
  and the ETA, so a log file can be followed while it runs.

(results-layout)=

## Layout of {repo}`results/spice`

```text
results/spice/provenance.json
results/spice/<engine>/<corner>/<device>/<geometry_id>/<sweep>.csv
results/spice/<engine>/<corner>/<device>/<geometry_id>/metrics.json
```

Browse it: {repo}`results/spice`.

Three of the sweep files of one geometry are plotted in
{numref}`Figure %s of Results <fig-results-sweeps>`.

- Each sweep file, such as {repo}`idvg_lin.csv <results/spice/ngspice/typical/nfet_05v0/w10p0_l0p60/idvg_lin.csv>`, holds the simulated columns (`vd vg vb id ig ib`, or `vg cgg`
  for `cv`). Its `# key: value` header holds only engine, corner, device,
  {term}`geometry_id`, w_um, l_um, sweep, temp_c and units.
- {repo}`metrics.json <results/spice/ngspice/typical/nfet_05v0/w10p0_l0p60/metrics.json>` holds the same identifying fields plus the extracted metrics
  (definitions in {py:mod}`gf180tcad.metrics`).
- **Xyce has no cv analysis.** Xyce directories therefore have no
  {repo}`cv.csv <results/spice/ngspice/typical/nfet_05v0/w10p0_l0p60/cv.csv>`, and their {repo}`metrics.json <results/spice/xyce/typical/nfet_05v0/w10p0_l0p60/metrics.json>` has no {term}`cgg_inv_ff` or {term}`cgg_acc_ff`.
- {repo}`provenance.json <results/spice/provenance.json>` ({term}`provenance`) holds the
  contents of {repo}`docker/base/versions.json`, the pinned image reference with its
  {term}`digest <manifest digest>` ({repo}`docker/IMAGE`) and
  {term}`generator_sha256`. That is the sha256 over the sorted (path, sha256) pairs
  of the source files of the modules the generator imports, listed explicitly
  in {py:data}`gf180tcad.reference.GENERATOR_MODULES` (a test,
  {test}`tests/test_reference.py::test_generator_modules_match_the_import_graph`, checks the
  list against the import graph), plus {repo}`tools/sandbox-run`, which sets the container's
  thread environment and limits. There is deliberately no git commit and no date, so a
  regeneration on any machine gives the same bytes. A change to one of those
  files changes `generator_sha256`, so the reference has to be regenerated
  (and the manifest updated) together with such a change. Code elsewhere under
  {repo}`src/`, such as later {term}`TCAD` modules, does not affect it.

Generation never compares the two engines. Each engine's results are
published as they are; the ngspice/Xyce cross-check is a separate test
({test}`tests/spice/test_xyce.py::test_engines_agree`), described in
{doc}`../limitations/engine-cross-check`.

(reproduce-corners)=

## The corner fits

A corner fit repeats the {ref}`C–V calibration <cv-agreement>` against one SPICE {term}`corner`
instead of the {term}`typical corner`. Over the corners, each fitted number gets a lowest and a
highest value, and the spread between them (design spec §5.3,
[issue #57](https://github.com/mithro/gf180-tcad/issues/57)). The typical value is the committed
calibration, never refitted.

```{figure} /_generated/explained/corner-cv-light.svg
:figclass: only-light
:name: fig-corner-cv
:alt: Gate capacitance against gate voltage for five model corners: a solid black typical curve, a dashed blue fast curve above it, a dashed orange slow curve below it, a dotted grey fs curve between typical and fast, and a dash-dotted grey sf curve between typical and slow.

The gate capacitance of the {term}`nfet_05v0` at `w10p0_l10p00` in the five SPICE corners
({repo}`results/spice/ngspice`). A corner fit takes one corner's curve as its target, here the
dashed ss or ff curve instead of the solid typical one. The grey fs curve lies between typical
and ff, the sf curve between typical and ss. Their nfet oxide offsets are −0.75 nm and +0.75 nm,
against −1 nm at ff and +1 nm at ss ({repo}`data/pdk_corners.json`).
```

```{figure} /_generated/explained/corner-cv-dark.svg
:figclass: only-dark
:alt: Gate capacitance against gate voltage for five model corners: a solid light typical curve, a dashed blue fast curve above it, a dashed orange slow curve below it, a dotted grey fs curve between typical and fast, and a dash-dotted grey sf curve between typical and slow.

The gate capacitance of the {term}`nfet_05v0` at `w10p0_l10p00` in the five SPICE corners
({repo}`results/spice/ngspice`). A corner fit takes one corner's curve as its target, here the
dashed ss or ff curve instead of the solid typical one. The grey fs curve lies between typical
and ff, the sf curve between typical and ss. Their nfet oxide offsets are −0.75 nm and +0.75 nm,
against −1 nm at ff and +1 nm at ss ({repo}`data/pdk_corners.json`).
```

**What a corner fit changes.** Its targets are the corner's ngspice curves at the three
calibration geometries, as {numref}`fig-corner-cv` shows. Its fixed inputs come from the
corner's section of the {term}`model card`, read into {repo}`data/pdk_corners.json` with each
line number. The file also holds the card's second nfet {term}`bin`, `nfet_06v0.1`, which has
the shortest calibration gate. Its lines for these inputs equal the first bin's. The 1D stack is the same; the residuals and the optimiser settings are the typical
fit's ({py:mod}`gf180tcad.calibrate.corners`).

```{figure} /_generated/explained/corner-area-light.svg
:figclass: only-light
:name: fig-corner-area
:alt: The gate seen from above: a solid drawn outline, a dashed corner outline longer and narrower than it, a filled capacitance area inside the dashed outline, and two thin strips at its left and right ends labelled source overlap and drain overlap, with the lengths L, L plus X_L, L_c, D_L and the widths W, W plus X_W, W_c, D_W dimensioned.

The gate seen from above at a corner $c$, drawn with the signs of the nfet's ss offsets: longer
and narrower. The solid outline is the drawn gate, $L$ by $W$. The dashed outline adds the
corner's $X_{L,c}$ and $X_{W,c}$. The filled middle is the capacitance area, $L_c$ by $W_c$, of
{math:numref}`eq-corner-area`. The two strips at the source and drain ends, $D_L$ long and $W_c$
wide, carry the overlap capacitances of {math:numref}`eq-corner-overlap`.
{{ x_fig_corner_area_scale }}
```

```{figure} /_generated/explained/corner-area-dark.svg
:figclass: only-dark
:alt: The gate seen from above: a solid drawn outline, a dashed corner outline longer and narrower than it, a filled capacitance area inside the dashed outline, and two thin strips at its left and right ends labelled source overlap and drain overlap, with the lengths L, L plus X_L, L_c, D_L and the widths W, W plus X_W, W_c, D_W dimensioned.

The gate seen from above at a corner $c$, drawn with the signs of the nfet's ss offsets: longer
and narrower. The solid outline is the drawn gate, $L$ by $W$. The dashed outline adds the
corner's $X_{L,c}$ and $X_{W,c}$. The filled middle is the capacitance area, $L_c$ by $W_c$, of
{math:numref}`eq-corner-area`. The two strips at the source and drain ends, $D_L$ long and $W_c$
wide, carry the overlap capacitances of {math:numref}`eq-corner-overlap`.
{{ x_fig_corner_area_scale }}
```

The capacitance area uses the corner's length and width offsets, as {math:numref}`eq-corner-area`
gives and {numref}`fig-corner-area` shows:

$$
L_c = L + X_{L,c} - 2 D_L, \qquad W_c = W + X_{W,c} - 2 D_W
$$ (eq-corner-area)

where

- $L_c$, $W_c$ are the capacitance length and width at corner $c$, in µm;
- $L$, $W$ are the drawn gate length and width, in µm;
- $X_{L,c}$, $X_{W,c}$ are the card's {term}`XL` and {term}`XW` at that corner, in µm;
- $D_L$, $D_W$ are the card's {term}`DLC` and {term}`DWC`, in µm.

The four overlap capacitances scale by the corner's factor, as {math:numref}`eq-corner-overlap`
gives. They sit on the source and drain strips of {numref}`fig-corner-area`. The fringe capacitance CF is the {{ BSIM4_site }} default at the corner's oxide thickness TOXE.

$$
C_{o,c} = f_c \, C_o
$$ (eq-corner-overlap)

where

- $C_{o,c}$ is CGSO, CGDO, CGSL or CGDL at corner $c$, in F/m;
- $f_c$ is the corner's overlap factor, dimensionless;
- $C_o$ is the same capacitance at the typical corner, in F/m.

The oxide and flat-band bounds and start values move by the corner's own shift of the same
quantity, as {math:numref}`eq-corner-bounds` gives. The doping bounds stay as at the typical
corner. A fit that stops on its flat-band limit runs again with a wider window
({ref}`limitations-corners-limits`).

$$
t_c = t + \Delta t_c, \qquad V_c = V + \Delta V_c
$$ (eq-corner-bounds)

where

- $t_c$, $t$ are an oxide bound or start value at corner $c$ and at the typical corner, in nm;
- $\Delta t_c$ is the corner's TOXE offset, in nm;
- $V_c$, $V$ are a {term}`flat band` bound or start value at corner $c$ and at the typical corner, in V;
- $\Delta V_c$ is the corner's VTH0 offset, in V.

The typical oxide upper bound is TOXP plus the charge-centroid allowance of the typical fit
({py:func}`~gf180tcad.tcad.process.centroid_allowance_nm`). A corner fit moves that bound by its
TOXE offset and keeps the typical allowance, not recomputed at the corner's TOXP and VTH0.

The flat-band shift is in true-sign gate voltage for both transistors. The pfet card sets no
TOXP, so its TOXP follows TOXE and both oxide bounds move.

**What a fit leaves out.** A 1D C–V fit takes no VSAT, VSAT binning or TOXM line of a corner.
The pfet's PVTH0 binning line is also left out. It moves the SPICE VTH0 of a corner as
{math:numref}`eq-corner-pvth0` gives, a binning term of {{ ngspice }}
([`b4temp.c`](https://sourceforge.net/p/ngspice/ngspice/ci/ngspice-47/tree/src/spicelib/devices/bsim4/b4temp.c), `Inv_LW`):

$$
\Delta V_{\mathrm{th0}} = \frac{\Delta P_{\mathrm{VTH0}}}{L_{\mathrm{eff}} \, W_{\mathrm{eff}}}
$$ (eq-corner-pvth0)

where

- $\Delta V_{\mathrm{th0}}$ is the change of the pfet's VTH0 at the corner, in V;
- $\Delta P_{\mathrm{VTH0}}$ is 8.47 × 10⁻³ times the corner's DVTH0
  ({repo}`data/pdk_corners.json`, row `pvth0`), in V·µm²;
- $L_{\mathrm{eff}}$, $W_{\mathrm{eff}}$ are the effective channel length and width, in µm.

The effective size follows §1.3 of the [BSIM4.5.0 manual](https://web.archive.org/web/20260420023056/https://bsim.berkeley.edu/BSIM4/BSIM450.zip), with the bias terms
off. Its equations 1.3.1 to 1.3.4 become {math:numref}`eq-corner-leff`,
{math:numref}`eq-corner-dl` and {math:numref}`eq-corner-dw` as `b4temp.c` computes them:

$$
L_{\mathrm{eff}} = L + X_L - 2\,d_L, \qquad W_{\mathrm{eff}} = W + X_W - 2\,d_W
$$ (eq-corner-leff)

where

- $L_{\mathrm{eff}}$, $W_{\mathrm{eff}}$ are the effective channel length and width, in m;
- $L$, $W$ are the drawn gate length and width, in m;
- $X_L$, $X_W$ are the corner's {term}`XL` and {term}`XW`, in m;
- $d_L$, $d_W$ are the length and width reductions per side, in m.

$$
d_L = \mathrm{LINT} + \frac{\mathrm{LL}}{(L + X_L)^{\mathrm{LLN}}} + \frac{\mathrm{LW}}{(W + X_W)^{\mathrm{LWN}}}
+ \frac{\mathrm{LWL}}{(L + X_L)^{\mathrm{LLN}} (W + X_W)^{\mathrm{LWN}}}
$$ (eq-corner-dl)

where

- $d_L$ is the length reduction per side, in m;
- $L$, $W$ are the drawn gate length and width, in m;
- $X_L$, $X_W$ are the corner's XL and XW, in m;
- $\mathrm{LINT}$ is the card's length offset ([line 38173](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38173)), in m;
- $\mathrm{LL}$, $\mathrm{LW}$ are its coefficients ([LL](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38174), [LW](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38186)); with
  LLN = LWN = 1, in m²;
- $\mathrm{LWL}$ is its cross coefficient ([line 38187](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38187)), in m³;
- $\mathrm{LLN}$, $\mathrm{LWN}$ are exponents ([LLN](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38175), [LWN](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38188)), dimensionless.

$$
d_W = \mathrm{WINT} + \frac{\mathrm{WL}}{(L + X_L)^{\mathrm{WLN}}} + \frac{\mathrm{WW}}{(W + X_W)^{\mathrm{WWN}}}
+ \frac{\mathrm{WWL}}{(L + X_L)^{\mathrm{WLN}} (W + X_W)^{\mathrm{WWN}}}
$$ (eq-corner-dw)

where

- $d_W$ is the width reduction per side, in m;
- $L$, $W$ are the drawn gate length and width, in m;
- $X_L$, $X_W$ are the corner's XL and XW, in m;
- $\mathrm{WINT}$ is the card's width offset ([line 38278](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38278)), in m;
- $\mathrm{WL}$, $\mathrm{WW}$ are its coefficients ([WL](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38280), [WW](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38288)); with
  WLN = WWN = 1, in m²;
- $\mathrm{WWL}$ is its cross coefficient ([line 38289](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38289)), in m³;
- $\mathrm{WLN}$, $\mathrm{WWN}$ are exponents ([WLN](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38281), [WWN](https://github.com/fossi-foundation/globalfoundries-pdk-libs-gf180mcu_fd_pr/blob/4e132a23aea61dc035b9dbcd5f081dee23a7b691/models/ngspice/sm141064.spice#L38290)), dimensionless.

The function {py:func}`~gf180tcad.calibrate.corners.largest_pvth0_shift` evaluates these at
every fitted corner and calibration gate. The largest shift is at {{ x_corner_pvth0_corner }}
on the W = {{ x_corner_pvth0_w }}, L = {{ x_corner_pvth0_l }} gate. There DVTH0 is
{{ x_corner_pvth0_dvth0 }}, and the reductions are {{ x_corner_pvth0_dl }} and
{{ x_corner_pvth0_dw }}. The effective size is {{ x_corner_pvth0_leff }} by
{{ x_corner_pvth0_weff }}. The PVTH0 change is {{ x_corner_pvth0_dp }}, which moves VTH0 by
{{ x_corner_pvth0_dv }}.

**What the summary reports.** For each fitted number it gives the typical value and the value at
each corner. It names the corners of the lowest and the highest value. The spread is the highest value minus
the lowest. A lowest or highest value on a bound of its fit is reported as
that bound.

For the oxide and the flat band it also sets the fit's shift from the typical value beside the
card's shift, and their difference.

**Run them.** `make -j4 tcad-corners` runs the eight fits, four at a time, then the summary of
each device. Each fit is one {term}`job` of one CPU and 2 GiB in the 1D results image, through
the sandbox ({doc}`sandbox`). One fit and one summary alone:

```sh
uv run --locked python -m gf180tcad.calibrate.corners run --device nfet_05v0 --corner ss --out results/tcad/corners
uv run --locked python -m gf180tcad.calibrate.corners summary --device nfet_05v0 --out results/tcad/corners
```

The fits write a corners folder beside {repo}`results/tcad/calibration`. It holds one result file
per device and corner, a summary file per device and a provenance file.

The job prints the path of its progress log when it starts. The summary needs the four corner
files of the device and runs on the host. Both commands refuse an output folder under
{repo}`results` other than the corners folder.

On {{ repro_corners_date }} the eight fits and both summaries were repeated one after another on
an {{ repro_corners_cpu }}. They took {{ repro_corners_duration }} in all, and all
{{ repro_corners_files }} files came out byte-identical ({repo}`results/host-corners.json`).

(tcad-provenance)=

## Provenance of the TCAD results

The top folder of each set of TCAD results holds one {repo}`provenance.json <results/tcad/moscap1d/provenance.json>`
({py:func}`gf180tcad.tcad.tree_provenance`). It records the images that made it, the plugin
commit and the calibration applied (if any). It also records the entry point that wrote the
folder (`generator`) and a {term}`generator_sha256`.

The hash is **per results folder**
([issue #34](https://github.com/mithro/gf180-tcad/issues/34)). It covers the import closure of
the entry point that writes the folder, one module list per entry point in
{py:data}`gf180tcad.tcad.TCAD_GENERATORS`. It also covers the inputs every entry point shares: the plugin's `gplugins/devsim` files, the {term}`process files <process file>` and
{repo}`tools/sandbox-run`. The closure is the static one, so an import inside a function counts
too ({test}`tests/tcad/test_tcad_provenance.py::test_registry_lists_match_the_import_graph`
runs once per entry point).

The calibration and corner-fit entry points also hash {repo}`data/pdk_elec_spec.json`, whose
{term}`Cox` spec they copy into their results. The map {py:data}`gf180tcad.tcad.TREE_GENERATORS` ties
each results folder to its writer. The test
{test}`tests/tcad/test_tcad_provenance.py::test_committed_tcad_provenance_current` requires every
results folder to name its writer and to carry that writer's current hash.

**The generator registry.** It is a data file, {repo}`src/gf180tcad/generators.json`. It holds
the module lists, each results folder's writer, the images and the calibration folder. At
import, {py:mod}`gf180tcad.tcad` reads it once into the dicts named above.
{numref}`fig-tcad-registry` draws its entry points and results folders.

```{figure} /_generated/reproduce/tcad-registry-light.svg
:name: fig-tcad-registry
:figclass: only-light
:alt: Boxes in two columns. Left, the entry points of the generator registry, each with the number of modules its hash covers. Right, the results folders, each joined by an arrow from the entry point that writes it.

The entry points of {repo}`src/gf180tcad/generators.json` (left), each with the number of
modules in its hash, and the results folders of its `trees` (right). An arrow joins each
folder to its writer.
```

```{figure} /_generated/reproduce/tcad-registry-dark.svg
:figclass: only-dark
:alt: Boxes in two columns. Left, the entry points of the generator registry, each with the number of modules its hash covers. Right, the results folders, each joined by an arrow from the entry point that writes it.

The entry points of {repo}`src/gf180tcad/generators.json` (left), each with the number of
modules in its hash, and the results folders of its `trees` (right). An arrow joins each
folder to its writer.
```


The file is not hashed: it decides what is hashed. A change to its module lists, plugin
exclusions or extra files adds or removes a hashed file, which changes the hash.

A change to its input folders changes the `inputs` that the provenance records. A renamed results folder
changes the manifest. A changed image or calibration folder changes the image digest or the
calibration that {repo}`provenance.json <results/tcad/moscap1d/provenance.json>` records. Its keys are in {numref}`tab-provenance-keys`.

~~~{table} The keys of the provenance record of a TCAD results folder.
:name: tab-provenance-keys

| key | holds |
|---|---|
| `entry_points` | each entry point's sorted module list |
| `trees` | each results folder, by its path under {repo}`results/`, and its writer |
| `images` | each image's pin file and {repo}`versions.json <docker/tcad-dev/versions.json>` |
| `plugin_excludes` | each entry point's plugin files left out of its hash |
| `calibration_dirs` | each backend's calibration folder |
| `extra_files` | each entry point's data files hashed beyond the shared inputs |
| `input_trees` | each results folder's input results folders ({ref}`input results folders <tcad-input-trees>`) |
~~~

Every entry point leaves the plugin's `gplugins/devsim/backends/charon/` out of its hash
({py:data}`gf180tcad.tcad.PLUGIN_EXCLUDES`), and
{test}`tests/tcad/test_tcad_provenance.py::test_excluded_plugin_files_are_not_imported_by_the_hashed_ones`
checks that no hashed plugin file imports it. An entry point, a results folder or an image for
another simulator is a row in the file. Adding one leaves every committed hash as it is.
{test}`tests/tcad/test_tcad_provenance.py::test_registry_trees_cover_every_committed_root`
requires every results folder under {repo}`results/tcad*/ <results/tcad>` to be a row of `trees`.

The registry's entry points:

- {py:mod}`gf180tcad.tcad.__main__` writes the MOS capacitor and mesh-convergence folders;
- {py:mod}`gf180tcad.calibrate.__main__` writes the calibration and validation folders;
- {py:mod}`gf180tcad.calibrate.corners` writes the corner fits ({ref}`reproduce-corners`);
- {py:mod}`gf180tcad.meshcut.__main__` cuts the reduced mesh artefact of a 2D job and writes
  {repo}`results/tcad/meshes/stable`.

A change to a module that a folder's writer never imports therefore leaves the folder's hash alone.
The calibration code ({py:mod}`gf180tcad.calibrate`, {py:mod}`gf180tcad.specwindow`) is not in
the closure of {py:mod}`gf180tcad.tcad.__main__`. The job command line
({py:mod}`gf180tcad.tcad.__main__`) is not in the closure of
{py:mod}`gf180tcad.calibrate.__main__`. A change to a shared module (for example
{py:mod}`gf180tcad.tcad`, {py:mod}`gf180tcad.tcad.moscap1d`) or a shared input still changes
every hash. The results folders, their writers and the commands that regenerate them (then
`make manifest`) are in {numref}`tab-results-writers`.

~~~{table} The TCAD results folders, their writers and the commands that regenerate them.
:name: tab-results-writers

| results folder | written by | regenerate |
|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `python -m gf180tcad.tcad moscap --device D --dim 1 --params start` (and `--params calibrated`) `--out results/tcad/moscap1d` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `python -m gf180tcad.tcad moscap --device D --dim 2 --params start --geometry GID` (and `--params calibrated`) `--out results/tcad/moscap2d` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `python -m gf180tcad.tcad meshconv --device D --dim 1` (and `--dim 2 --jobs 1`) `--out results/tcad/meshconv` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `python -m gf180tcad.calibrate run --device D --out results/tcad/calibration` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `python -m gf180tcad.calibrate validate --device D --out results/tcad/validation` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `python -m gf180tcad.meshcut cut --job results/tcad/moscap2d/D/calibrated/GID --out results/tcad/meshes/stable` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `python -m gf180tcad.calibrate.corners run --device D --corner C --out results/tcad/corners`, then `summary --device D --out results/tcad/corners` |
~~~

The 2D jobs run one 16 GiB job at a time, hours each; the L = 2 µm cells run `--method qs`,
then `--method combine-qs`. The validation is regenerated after the calibration is committed.

(tcad-input-trees)=

**Input results folders** ([issue #188](https://github.com/mithro/gf180-tcad/issues/188)).
Three results folders record their input results folders: the calibration, the validation and
the corner fits. They read the ngspice {term}`SPICE reference <SPICE reference results>`, the selected 1D meshes, the
calibration and the calibrated 2D cells. {numref}`fig-tcad-inputs` draws which folder reads which.

Each of the three records a digest of every input folder, under `inputs` in its
{repo}`provenance.json <results/tcad/calibration/provenance.json>`. The digest is the sha256 of
the folder's lines in the {term}`manifest`, {repo}`results/MANIFEST.sha256`, less its provenance
files ({py:func}`gf180tcad.treedigest.prefix_digest`). Updating an input folder's provenance
leaves the digest alone; a change to its data moves it. The digest covers every file of an
input folder, so a rerun of any SPICE sweep, not only the C–V ones, moves it.

```{figure} /_generated/reproduce/tcad-inputs-light.svg
:name: fig-tcad-inputs
:figclass: only-light
:alt: Boxes in two columns. Left, the input results folders. Right, the calibration, corner-fit and validation folders, each joined by an arrow from every input folder it reads.

The input results folders of the registry's `input_trees` (left) and the results folders made
from them (right). An arrow joins each input folder to every folder that reads it.
```

```{figure} /_generated/reproduce/tcad-inputs-dark.svg
:figclass: only-dark
:alt: Boxes in two columns. Left, the input results folders. Right, the calibration, corner-fit and validation folders, each joined by an arrow from every input folder it reads.

The input results folders of the registry's `input_trees` (left) and the results folders made
from them (right). An arrow joins each input folder to every folder that reads it.
```

The MOS capacitor folders and the mesh artefacts also read committed results, but record no
`inputs`. Each reads one file of each input folder, and records what it took from that file.
{numref}`fig-tcad-tested-inputs` draws these reads. Each job records its mesh spec and the
mesh-convergence file it came from, such as
{repo}`selected.json <results/tcad/meshconv/moscap2d/nfet_05v0/selected.json>`. A job reads only
that selected spec, so a mesh-convergence rerun that selects the same spec gives the same jobs.

Each calibrated job records the sha256 of the calibration file it applied, and so does its
folder's provenance. A calibrated 2D job also records the edge fit it applied.

Three tests check those records against the committed files:
{test}`tests/tcad/test_tcad_provenance.py::test_every_committed_job_used_the_committed_mesh_selection`,
{test}`tests/tcad/test_tcad_provenance.py::test_committed_tree_applied_the_committed_calibration`
and
{test}`tests/tcad/test_tcad_provenance.py::test_every_calibrated_2d_job_used_the_committed_edge_fit`.
Each mesh artefact records its source job and the sha256 of that job's mesh and C–V meta,
checked by {test}`tests/test_meshcut.py::test_committed_artefacts_match_their_jobs`. A job made
from another mesh selection, calibration or edge fit fails a test, so no whole-folder digest is
needed.

```{figure} /_generated/reproduce/tcad-tested-inputs-light.svg
:name: fig-tcad-tested-inputs
:figclass: only-light
:alt: Boxes in two columns. Left, the calibration, edge-fit, mesh-convergence and 2D MOS capacitor folders. Right, the 1D and 2D MOS capacitor folders and the mesh artefacts, each joined by an arrow from every folder it reads one file of.

The results folders that record no `inputs` digest (right) and the input folders each reads one
file of (left). An arrow joins each input folder to every folder that reads it. Tests check
each job's record of what it read.
```

```{figure} /_generated/reproduce/tcad-tested-inputs-dark.svg
:figclass: only-dark
:alt: Boxes in two columns. Left, the calibration, edge-fit, mesh-convergence and 2D MOS capacitor folders. Right, the 1D and 2D MOS capacitor folders and the mesh artefacts, each joined by an arrow from every folder it reads one file of.

The results folders that record no `inputs` digest (right) and the input folders each reads one
file of (left). An arrow joins each input folder to every folder that reads it. Tests check
each job's record of what it read.
```

The test
{test}`tests/tcad/test_tcad_provenance.py::test_committed_trees_record_their_committed_inputs`
requires each recorded digest to match the committed input folder. A regenerated SPICE
reference or calibration fails it until the folders made from it are regenerated.

**Updating the provenance without a rerun.** This applies when a change to a writer's closure
cannot have changed a results folder's data. A rerun of a representative job must give the same
bytes (design spec §9). Then the folder's provenance can be updated to the current hash instead
of rerunning every job:

```sh
uv run --locked python tools/restamp-tcad-provenance results/tcad/<tree>   # --dry-run first
make manifest
```

{repo}`tools/restamp-tcad-provenance` rewrites only `generator` and `generator_sha256`. It takes
the writer from the folder's path under {repo}`results/` (the `trees` of the registry). It refuses
(exit 2, file unchanged) if anything else in the file differs from what the writer would write
now. That covers the plugin commit, an image, the calibration applied, or a `generator` naming
the other entry point. Then the folder has to be regenerated.

It also refuses a folder whose recorded `inputs` differ from the committed input folders. With
`--record-inputs` it writes their current digests instead. Check first that the folder was made
from the input folders as they are committed.

A restamp changes a folder's provenance file, and a host record holds a digest of it. So a
restamp makes the folder's record stale, and its test fails until the record is written again.
The folders with a record are {repo}`results/tcad/moscap1d`, {repo}`results/tcad/meshes/stable`,
{repo}`results/tcad/calibration`, {repo}`results/tcad/validation`, {repo}`results/tcad/corners`
and {repo}`results/tcad/meshconv`
({ref}`how to write them <reproduce-quick>`).

Such an update claims that the data did not change; it does not show it. So every one is
recorded below, with the hash the folder had before. The records before the
backend-seam record predate the design spec §9 rule that a representative job is rerun first.

**Results folders written under the old scheme.** Before [issue #34](https://github.com/mithro/gf180-tcad/issues/34) one hash covered both entry points, and
{repo}`provenance.json <results/tcad/moscap1d/provenance.json>` had no `generator`. A results folder produced that way, for example on a branch that
was started before the per-folder hash and merges after it, fails
{test}`tests/tcad/test_tcad_provenance.py::test_committed_tcad_provenance_current`.
Bring it to the new scheme by rerunning its writer at the merged code, or by updating its
provenance as above (after rebasing onto the per-folder hash) and adding it to the record below.

**Provenance updated to the per-folder hash ([issue #34](https://github.com/mithro/gf180-tcad/issues/34)), not regenerated.** Every results folder's provenance was updated with
{repo}`tools/restamp-tcad-provenance`. It went from the shared hash
`deecaa58fe64357d90ebc9aacf86e2607ece0fb65a1b2ceecf6f209eb4a0afde` to its writer's hash at that
change. The folders {repo}`results/tcad/moscap1d`, {repo}`results/tcad/moscap2d` and
{repo}`results/tcad/meshconv` got `b30e8944b257734e1b6e481e987d441fda3cef7c0010ec97a53e428aa0b7f4d7`
({py:mod}`gf180tcad.tcad.__main__`). The folders {repo}`results/tcad/calibration` and
{repo}`results/tcad/validation` got `5265e5fe223580d9efd878b9ebe33648b21f36dcdbf41ac8c7092f3ce9925950`
({py:mod}`gf180tcad.calibrate.__main__`).

No data file changed. The code that change touched in
the closures is provenance bookkeeping only (the per-entry-point module lists and the
`generator` field in {py:mod}`gf180tcad.tcad`, and the `generator=` argument in both entry
points), nothing that computes a result. No results folder could be regenerated for it: the host's
container budget was taken by another task for hours. The two calibrated 1D jobs, with
{repo}`results/tcad/moscap1d/provenance.json`, are rerun and compared byte for byte by the
`crosscheck-tcad` workflow job ({ref}`cross-host-tcad`), which checks that update on every
change to the TCAD code; the other results folders have no such check.

**Calibrated 2D runs ([issue #35](https://github.com/mithro/gf180-tcad/issues/35)).** Each calibrated 2D cell is one host command:

```
python -m gf180tcad.tcad moscap --device D --dim 2 --params calibrated --geometry GID \
    --out results/tcad/moscap2d --method M --resume DIR
```

It runs alone on the host in a 16 GiB {term}`sandbox` job. The wall time is that command's; the peak memory is the container's {term}`cgroup`
`memory.peak`, sampled every 15 s. The wall times are in {numref}`tab-2d-run-times`.
The peak memory, exit code and finish time of each run are in {numref}`tab-2d-run-memory`.

~~~{table} The wall time of each calibrated 2D run.
:name: tab-2d-run-times

| Device | Geometry | Method | Wall time (s) |
|---|---|---|---|
| `nfet_05v0` | `w10p0_l0p60` | both | 11338 |
| `nfet_05v0` | `w10p0_l0p70` | both | 12584 |
| `nfet_05v0` | `w10p0_l1p00` | both | 15169 |
| `nfet_05v0` | `w10p0_l2p00` | qs | 14755 |
| `nfet_05v0` | `w10p0_l2p00` | combine-qs | 3 |
| `nfet_05v0` | `w1p6_l0p70` | both | 11812 |
| `pfet_05v0` | `w10p0_l0p50` | both | 9701 |
| `pfet_05v0` | `w10p0_l0p70` | both | 11888 |
| `pfet_05v0` | `w10p0_l1p00` | both | 15279 |
| `pfet_05v0` | `w10p0_l2p00` | qs | 14176 |
| `pfet_05v0` | `w10p0_l2p00` | combine-qs | 3 |
| `pfet_05v0` | `w1p6_l0p70` | both | 11602 |
~~~

~~~{table} The peak memory, exit code and finish time of each calibrated 2D run.
:name: tab-2d-run-memory

| Device | Geometry | Peak memory (GiB) | Exit code | Finished (ACDT) |
|---|---|---|---|---|
| `nfet_05v0` | `w10p0_l0p60` | 7.82 | 0 | 2026-10-27 11:31 |
| `nfet_05v0` | `w10p0_l0p70` | 5.93 | 0 | 2026-10-27 15:01 |
| `nfet_05v0` | `w10p0_l1p00` | 6.09 | 0 | 2026-10-27 19:51 |
| `nfet_05v0` | `w10p0_l2p00` | 16.00 | 0 | 2026-10-28 00:32 |
| `nfet_05v0` | `w1p6_l0p70` | 5.54 | 0 | 2026-10-28 18:24 |
| `pfet_05v0` | `w10p0_l0p50` | 7.43 | 0 | 2026-10-28 03:18 |
| `pfet_05v0` | `w10p0_l0p70` | 5.43 | 0 | 2026-10-28 06:38 |
| `pfet_05v0` | `w10p0_l1p00` | 7.75 | 0 | 2026-10-28 10:55 |
| `pfet_05v0` | `w10p0_l2p00` | 9.83 | 0 | 2026-10-28 14:59 |
| `pfet_05v0` | `w1p6_l0p70` | 5.35 | 0 | 2026-10-28 21:45 |
~~~

All of them ran in the {term}`stable TCAD image`, `ghcr.io/mithro/gf180-tcad-tcad@sha256:5d8a681220fed79000f0aeecd0aa979452d919decdd3e7604cc17415a733e9a8`.

**Reduced mesh artefacts.** Each artefact under {repo}`results/tcad/meshes/stable` is one host
command, run alone in the same stable image, one at a time, on 2026-11-03:

```
python -m gf180tcad.meshcut cut --job results/tcad/moscap2d/D/calibrated/GID \
    --out results/tcad/meshes/stable --scratch DIR
```

The command pulls the full mesh from the {ref}`output cache <output-cache>`, then cuts it in a
4 GiB sandbox with one CPU and no network. The wall time is the host command's, pull included. The wall times and exit codes are in
{numref}`tab-mesh-cut-times`.

~~~{table} The wall time and exit code of the cut of each reduced mesh artefact.
:name: tab-mesh-cut-times

| Device | Geometry | Wall time (s) | Exit code |
|---|---|---|---|
| `nfet_05v0` | `w10p0_l0p60` | 24.8 | 0 |
| `nfet_05v0` | `w10p0_l0p70` | 30.0 | 0 |
| `nfet_05v0` | `w10p0_l1p00` | 29.4 | 0 |
| `nfet_05v0` | `w10p0_l2p00` | 39.0 | 0 |
| `nfet_05v0` | `w1p6_l0p70` | 26.3 | 0 |
| `pfet_05v0` | `w10p0_l0p50` | 23.7 | 0 |
| `pfet_05v0` | `w10p0_l0p70` | 26.4 | 0 |
| `pfet_05v0` | `w10p0_l1p00` | 28.2 | 0 |
| `pfet_05v0` | `w10p0_l2p00` | 40.4 | 0 |
| `pfet_05v0` | `w1p6_l0p70` | 28.9 | 0 |
~~~

{ref}`moscap2d-mesh-artefact` gives each artefact's node count and size. The logs of these ten
cuts hold the wall time and the exit code; the peak memory was measured on one cut, below.

(reproduce-meshcut-memory)=

**Memory of a cut.** The nfet `w10p0_l0p60` cut ran once more on 2026-11-03, alone in the same
4 GiB sandbox with one CPU, under `/usr/bin/time -v`. The peak resident memory and the job's
wall time are from `/usr/bin/time -v`; `memory.peak` is the container's {term}`cgroup` peak. The values are in {numref}`tab-mesh-cut-memory`.

~~~{table} The memory and time of one cut, nfet w10p0_l0p60.
:name: tab-mesh-cut-memory

| Quantity | Value |
|---|---|
| Nodes kept | 109188 |
| Triangles kept | 216407 |
| `size_bytes` | 3444020 |
| Wall time of the cut job (s) | 24.69 |
| Wall time of the host command (s) | 25.6 |
| Peak resident memory (kB) | 479624 |
| `memory.peak` (bytes) | 479981568 |
| Exit code | 0 |
~~~

Its `.npz` sha256, node count, triangle count and `size_bytes` equal those in the committed
{repo}`results/tcad/meshes/stable/nfet_05v0/calibrated/w10p0_l0p60/mesh-window.meta.json`.

The nfet jobs ran at gplugins `1c071d0`. The folder's {repo}`provenance.json <results/tcad/moscap2d/provenance.json>` names the later pin, `0715c81`.
The nfet W10/L2 job was committed after the "Restamped without a rerun" list below, so that list does not name it.
The 2D code path is the same at both pins. `DDComponent` moved verbatim, and `sweep_cv` differs only in its docstring.

The `w10p0_l2p00` {term}`QS <C–V>` command ran three times on one `--resume`. The first two attempts reached
the 16 GiB cap after points 67 and 147 and were killed; the third finished ({ref}`moscap2d-l2`).
Its wall time covers all three. The `combine-qs` step took 3 s, less than one memory sample, so it has no memory row.

**Old-scheme provenance from a parallel branch ([issue #35](https://github.com/mithro/gf180-tcad/issues/35)).** The first calibrated 2D job
(nfet, `w10p0_l0p60`) was started before the per-folder hash was merged. Its host process
therefore wrote {repo}`results/tcad/moscap2d/provenance.json <results/tcad/moscap2d/provenance.json>` under
the old scheme, with the shared hash
`c1eab26a2b2785341091e0f1f6fde424a387fecb71b82174955f6f11c8f2c666` and no `generator`. After
merging the per-folder hash, `tools/restamp-tcad-provenance results/tcad/moscap2d` rewrote it to
`b30e8944b257734e1b6e481e987d441fda3cef7c0010ec97a53e428aa0b7f4d7` ({py:mod}`gf180tcad.tcad.__main__`).
The job's data are what the code at the start of the job computed: the merge changed only
provenance bookkeeping in the writer's closure, and the job's sandbox process had imported its
modules before the merge. The `calibration` entry of the file is the writer's own.

**Provenance rewritten without regeneration (Task 12).** Under the old scheme the hash covered
both entry points. A change to a module that a folder's writer never imports still changed that
folder's hash. Task 12 added
{py:mod}`gf180tcad.calibrate` and {py:mod}`gf180tcad.specwindow` to the list, which the 2D MOS
capacitor job imports neither of.

The 2D data were therefore **not** regenerated (hours per job):
{repo}`results/tcad/moscap2d/provenance.json <results/tcad/moscap2d/provenance.json>` was
rewritten from generator `8fd11fb03ced74d0fae78c4a84e9b8974d4beff5d8c75e1b41602657ec6d1326`, the
code that made the committed 2D results (Task 11), to the current hash. The same holds for the
whole {repo}`results/tcad/meshconv` folder. Its {repo}`provenance.json <results/tcad/meshconv/provenance.json>` (1D and 2D) was rewritten, and
its 1D data were last regenerated in 690cf7b. The shared module {py:mod}`gf180tcad.tcad` also
changed since that generator, but only in provenance bookkeeping (the module list,
`VALIDATION_DIR`, `calibrated_devices`), not in anything that computes a result.

The calibration and the validation were rerun at the code they record and compared byte for
byte with the committed files; the 1D {term}`MOS capacitor` results folder is rerun and compared byte for byte
by the sandbox test {test}`tests/tcad/test_moscap1d.py::test_byte_identical`. The 1D
mesh-convergence data were rerun in the sandbox on 2026-10-26 and compared byte for byte with
the committed files by {test}`tests/tcad/test_meshconv.py::test_meshconv_byte_identical`
(passed; the sandbox session of two tests took 3 min 54 s).

That test compares the folder's
{repo}`provenance.json <results/tcad/meshconv/provenance.json>` without its `moscap2d` image, which a 1D rerun cannot know
([issue #36](https://github.com/mithro/gf180-tcad/issues/36)). The 2D mesh-convergence results
had their provenance updated, not rerun, and have no such evidence. With the per-folder hash ([issue #34](https://github.com/mithro/gf180-tcad/issues/34)) such a
calibration-only change no longer touches these results folders.

**Provenance updated for the plugin's backend seam ({term}`Phase 2` Task 15), not regenerated.**
The submodule moved to gplugins [`0715c81`](https://github.com/mithro/gplugins/commit/0715c81c4439533512621a97358d9d779411ebf6),
the merge of [mithro/gplugins#13](https://github.com/mithro/gplugins/pull/13).
That merge moves and adds hashed `gplugins/devsim` files without changing what the solver computes.
Every results folder records `gplugins_commit` `0715c81…` instead of `1c071d0…`.
{repo}`tools/restamp-tcad-provenance` then set each `generator_sha256`.
The hashes before and after are in {numref}`tab-restamp-backend-seam`.

~~~{table} The generator hashes before and after the restamp for the plugin's backend seam.
:name: tab-restamp-backend-seam

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `b30e8944…` | `3f1ac6bd…` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `b30e8944…` | `3f1ac6bd…` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `b30e8944…` | `3f1ac6bd…` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `5265e5fe…` | `51a0a009…` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `5265e5fe…` | `51a0a009…` |
~~~

The representative rerun came first, as design spec §9 requires.
On 2026-10-27, at this pin, `make reproduce-quick` printed
`identical: 5 files of 2 jobs in tmp/reproduce-quick match results/MANIFEST.sha256 under tcad/`.
`make manifest` then left {repo}`results/` unchanged; [a comment on PR #51](https://github.com/mithro/gf180-tcad/pull/51#issuecomment-6439110102) quotes the output.
This reran the two calibrated 1D jobs and compared their files and
{repo}`results/tcad/moscap1d/provenance.json` byte for byte.

**Restamped without a rerun.** These were not rerun:

- the `start` jobs of {repo}`results/tcad/moscap1d`;
- the 1D and 2D mesh convergence in {repo}`results/tcad/meshconv`;
- every job in {repo}`results/tcad/moscap2d`;
- {repo}`results/tcad/calibration` and {repo}`results/tcad/validation`.

The 1D jobs among them build the device through the same code that the gate reran.
On the 2D path, only the file holding `DDComponent` moved, verbatim.
`create_2Duz_simulation` and the solve code of `sweep_cv` did not change.
The result types moved unchanged to [`results.py`](https://github.com/mithro/gplugins/blob/0715c81c4439533512621a97358d9d779411ebf6/gplugins/devsim/results.py).
The package import became lazy, which changes when modules load, not what they compute.

**Generator registry, not regenerated.** The registry moved into a data file.
It moved from {py:mod}`gf180tcad.tcad` into {repo}`src/gf180tcad/generators.json`.
{py:mod}`gf180tcad.calibrate.cv` gained the `simulate_2d` parameter. Both are hashed modules.
The plugin exclusion also takes the
tracked file [`gplugins/devsim/backends/charon/__init__.py`](https://github.com/mithro/gplugins/blob/0715c81c4439533512621a97358d9d779411ebf6/gplugins/devsim/backends/charon/__init__.py) out of both hashes. Nothing that
computes a result changed.

{repo}`tools/restamp-tcad-provenance` then set each `generator_sha256`, starting from the
backend-seam record above. The hashes before and after are in {numref}`tab-restamp-registry`.

~~~{table} The generator hashes before and after the restamp for the generator registry.
:name: tab-restamp-registry

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `3f1ac6bd…` | `bf8f2dcc…` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `3f1ac6bd…` | `bf8f2dcc…` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `3f1ac6bd…` | `bf8f2dcc…` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `51a0a009…` | `c8cf20b5…` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `51a0a009…` | `c8cf20b5…` |
~~~

The full hashes are `bf8f2dcc6ab044aa5044da9b71689b305418f09fee23659097ee04bf32fad72a` and
`c8cf20b562088612489bf71c2f0ea2270c2489c337da4cb0bda3aaad4595daea`.
The `crosscheck-tcad` job on a {{ GitHub_hosted_runner }}
([run 40493834668](https://github.com/mithro/gf180-tcad/actions/runs/40493834668)) reran the
two calibrated 1D jobs at these stamps. It printed
`identical: 5 files of 2 jobs … match results/MANIFEST.sha256 under tcad/`, with
{repo}`results/tcad/moscap1d/provenance.json` among the files. On 2026-10-28, at the same
stamps, a local `make reproduce-quick` reran them and printed the same `identical` line
([its output, quoted on PR #85](https://github.com/mithro/gf180-tcad/pull/85#issuecomment-6444796436)).
The other folders were not rerun, for the reasons listed under the backend-seam record.

**The pfet W10/L0.5 job, restamped after its run.** It ran at gplugins `0715c81`, before the
generator registry merged. Its host process therefore wrote `generator_sha256` `3f1ac6bd…`.
That write added the pfet calibration to {repo}`results/tcad/moscap2d/provenance.json`.
{repo}`tools/restamp-tcad-provenance` then set the hash to `bf8f2dcc…`; nothing else in the file changed.

Between the two hashes, two entries of the hashed file list differ.
{repo}`src/gf180tcad/tcad/__init__.py` changed, and [`gplugins/devsim/backends/charon/__init__.py`](https://github.com/mithro/gplugins/blob/0715c81c4439533512621a97358d9d779411ebf6/gplugins/devsim/backends/charon/__init__.py) left the list.
Every file on the 2D compute path is byte-identical, including all of `gplugins/devsim`.
The representative rerun at `bf8f2dcc…` is the `crosscheck-tcad` run and the `make reproduce-quick` run above.

**These jobs needed no restamp:** pfet W10/L0.7, W10/L1, W10/L2 and W1.6/L0.7, and nfet W1.6/L0.7.
They ran at gplugins `0715c81` and `bf8f2dcc…`.
Those are the stamps the folder already had, so the jobs left
{repo}`results/tcad/moscap2d/provenance.json` unchanged.

**The spec file in the calibration hash ([issue #145](https://github.com/mithro/gf180-tcad/issues/145)).**
Both calibration entry points copy its Cox spec into their results.
Their hashes cover {repo}`data/pdk_elec_spec.json`. The change edits {py:mod}`gf180tcad.tcad`, which every
entry point imports, so every results folder's hash moved. The edits are bookkeeping: the list of
hashed files and the module docstring, nothing that computes a result.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-spec-file`.

~~~{table} The generator hashes before and after the restamp for the spec file in the calibration hash.
:name: tab-restamp-spec-file

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `bf8f2dcc6ab044aa5044da9b71689b305418f09fee23659097ee04bf32fad72a` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `bf8f2dcc6ab044aa5044da9b71689b305418f09fee23659097ee04bf32fad72a` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `bf8f2dcc6ab044aa5044da9b71689b305418f09fee23659097ee04bf32fad72a` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `c8cf20b562088612489bf71c2f0ea2270c2489c337da4cb0bda3aaad4595daea` | `54a408708b36db18c471eda97fa6e1bc6a47a874caf3b261d159b1cef85eb268` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `c8cf20b562088612489bf71c2f0ea2270c2489c337da4cb0bda3aaad4595daea` | `54a408708b36db18c471eda97fa6e1bc6a47a874caf3b261d159b1cef85eb268` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `115cd158dc2676db3d94d30a8f896a4b84846e9416a7a3ecec8f2190bbfaaaa4` | `b3f9f92c1462a3f8e6cc5b75f4261284f408829ab89e5acec7eda7e6dbc6f483` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `cade71acad8a433171828cf0f286cfc06be278bdf03cc51f52a1f6d034633ec7` | `c817a025c70d65accc3df9c8b98b195855cdfbd32113c85d9f97a7a9353c8305` |
~~~

No data changed. The evidence differs by folder:

- The jobs of the `crosscheck-tcad` subset were rerun at the updated hashes on the project's host.
  The `crosscheck-tcad` job of [pull request #187](https://github.com/mithro/gf180-tcad/pull/187)
  reran them too ([run 42518417843](https://github.com/mithro/gf180-tcad/actions/runs/42518417843)).
  They are the two calibrated 1D jobs and the reduced mesh artefacts of the calibrated 2D cells.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- {repo}`results/tcad/calibration`, {repo}`results/tcad/validation` and {repo}`results/tcad/corners`
  were not rerun. The spec file is the only input their hash gained. Every Cox spec they record, ten in
  all, equals the spec the code reads from the file.
- {repo}`results/tcad/moscap2d` and {repo}`results/tcad/meshconv` were not rerun. Their writer's
  hash moved only through the bookkeeping edits.

**Input folders in the provenance ([issue #188](https://github.com/mithro/gf180-tcad/issues/188)).**
The change edits {py:mod}`gf180tcad.tcad` and adds {py:mod}`gf180tcad.treedigest`. Every entry
point imports both, so every results folder's hash moved. The edits record the input folders'
digests and compute nothing that a result holds.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. With `--record-inputs` it also wrote the `inputs` of the calibration, the
validation and the corner fits. The hashes before and after are in
{numref}`tab-restamp-input-folders`.

~~~{table} The generator hashes before and after the restamp for the input folders in the provenance.
:name: tab-restamp-input-folders

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `0c8eeb9e8e9d1d2fec5167919b7135529914f4832b99a0e6accd5a62eb1a0af4` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `54a408708b36db18c471eda97fa6e1bc6a47a874caf3b261d159b1cef85eb268` | `6b1812a9a65a84f9917c24d5230830fa94bc3e46024465181d43eb33a403fbd3` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `54a408708b36db18c471eda97fa6e1bc6a47a874caf3b261d159b1cef85eb268` | `6b1812a9a65a84f9917c24d5230830fa94bc3e46024465181d43eb33a403fbd3` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `b3f9f92c1462a3f8e6cc5b75f4261284f408829ab89e5acec7eda7e6dbc6f483` | `c02af793644ac0df687363c1dc2d7381bd751cd7573dc432df6a4fc2ec12dc75` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `c817a025c70d65accc3df9c8b98b195855cdfbd32113c85d9f97a7a9353c8305` | `716311ee6abc6ba36dcc80423fe504102f64e9c575fb14adb9d177627fe6f998` |
~~~

No data changed. The evidence differs by folder:

- The jobs of the `crosscheck-tcad` subset were rerun at the updated hashes on the project's host.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- The other folders were not rerun. Their writers' hashes moved only through the provenance code.

The recorded `inputs` claim that each folder was made from its input folders as committed. The
git history backs it: no input folder's data changed after the data of a folder made from it,
with one exception. After the calibration, the selected 1D meshes gained fields in
{repo}`results/tcad/meshconv/moscap1d` (commit
[690cf7b](https://github.com/mithro/gf180-tcad/commit/690cf7beba26658e4b6b541925df6ac09fabe6bc)).
That commit only added lines, so the mesh the calibration read is unchanged.

**The 2D poly length bias ([issue #189](https://github.com/mithro/gf180-tcad/issues/189)).**
The change adds `poly_bias_nm` to both process files, at 0. The files give its bounds and a
note on them.
{py:func}`gf180tcad.tcad.stack.build` lengthens the gate by it. It also rewords the `dv_fb_v` note
([issue #96](https://github.com/mithro/gf180-tcad/issues/96)). Every entry point hashes the
process files, so every results folder's hash moved. At δ = 0 the cross-section is the one built before.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-poly-bias`.

~~~{table} The generator hashes before and after the restamp for the 2D poly length bias.
:name: tab-restamp-poly-bias

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `faab4b279fa1ba515d2c6c83295046094511dc5ed0935c8f3d93acd22def49c4` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `6b1812a9a65a84f9917c24d5230830fa94bc3e46024465181d43eb33a403fbd3` | `e4ccecb126be1a092cace06b05893a15c75ed546e9217b60ba28609738578807` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `6b1812a9a65a84f9917c24d5230830fa94bc3e46024465181d43eb33a403fbd3` | `e4ccecb126be1a092cace06b05893a15c75ed546e9217b60ba28609738578807` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `c02af793644ac0df687363c1dc2d7381bd751cd7573dc432df6a4fc2ec12dc75` | `748acf7b51df9ec48f9956660d8a7aa1c2c10f196c6349d68900167265279391` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `716311ee6abc6ba36dcc80423fe504102f64e9c575fb14adb9d177627fe6f998` | `74ac12581ee2c0e69051887b70c88762ac9e2c7c293945f30bf87a09f2f0637e` |
~~~

No data changed. The evidence, all at commit
[0e7a2e3](https://github.com/mithro/gf180-tcad/commit/0e7a2e3f78795014a7055884f41adf97ef60994f):

- The jobs of the `crosscheck-tcad` subset were rerun at the updated hashes on the project's host.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- The 1D sandbox tests passed, among them
  {test}`tests/tcad/test_moscap1d.py::test_poly_bias_is_2d_only`: the 1D C–V is the same at 50 nm as at 0.
- {test}`tests/tcad/test_moscap2d.py::test_dualgate_required` passed. It builds every calibrated
  cell at the upper bound of δ and checks the edge harness against {py:func}`~gf180tcad.tcad.stack.build`.
- The edge-sensitivity records pin the writer's hash, so all 12 variants were rerun with the changed
  {py:func}`~gf180tcad.tcad.stack.build`. Every node count and every Cgg is bit for bit the one
  recorded before. Only `commit` and `generator_sha256` changed in
  {repo}`results/edge-sensitivity/nfet_05v0-w10p0_l0p60.json` and
  {repo}`results/edge-sensitivity/pfet_05v0-w10p0_l0p50.json`.
  {test}`tests/test_edge_sensitivity.py::test_rerun_reproduces_the_record` then passed.
- The other folders were not rerun. Their writers' hashes moved only through the process files
  and the code above, which compute the same at δ = 0.

**The poly length bias fit, dormant ([issue #189](https://github.com/mithro/gf180-tcad/issues/189)).**
The change adds the code that applies a fitted poly length bias δ to the calibrated 2D jobs.
It applies δ only once a fit file is committed, which this change does not do. The modules are
{py:mod}`gf180tcad.tcad.edgefit` and {py:mod}`gf180tcad.calibrate.edge`.

The validation and the mesh artefact jobs check a cell's fit against the committed one. The
change also rewords the `sd_peak_cm3` note of the pfet process file
([issue #203](https://github.com/mithro/gf180-tcad/issues/203)). Every writer's hash moved.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-edge-fit`.

~~~{table} The generator hashes before and after the restamp for the dormant poly length bias fit.
:name: tab-restamp-edge-fit

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `fe26a46d72e53069b41d83134634a58f4773d561f5ad5bdfb1ba01126974ce6d` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `e4ccecb126be1a092cace06b05893a15c75ed546e9217b60ba28609738578807` | `21770cd5fbc277e212064a4236cecf78f942361002691c746b6cae26076be19a` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `e4ccecb126be1a092cace06b05893a15c75ed546e9217b60ba28609738578807` | `21770cd5fbc277e212064a4236cecf78f942361002691c746b6cae26076be19a` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `748acf7b51df9ec48f9956660d8a7aa1c2c10f196c6349d68900167265279391` | `40d410358de4522b86685f14005f84096bf4f3a641879002604b7cd36c7ee6b9` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `74ac12581ee2c0e69051887b70c88762ac9e2c7c293945f30bf87a09f2f0637e` | `e36dfbd2fe7fe3af622f8b7de8ca14d4da733553029ff0b10c9eab57ec0bf33a` |
~~~

No data changed. The evidence ran at commit
[0abab9f](https://github.com/mithro/gf180-tcad/commit/0abab9f6f48b2bf678c7b5bb4d108289af59fbec), the first
restamp. After it, the docstrings of {py:mod}`gf180tcad.tcad.__main__` and
{py:mod}`gf180tcad.tcad.edgefit` changed, which moved the hashes once more. No other file that
a results folder's writer hashes changed.

- The jobs of the `crosscheck-tcad` subset were rerun on the project's host. Their 26 files are
  byte-identical to the committed ones, including {repo}`results/tcad/moscap1d/provenance.json`
  and {repo}`results/tcad/meshes/stable/provenance.json`.
- The 1D sandbox tests passed, 12 of them.
- {test}`tests/test_edge_sensitivity.py::test_rerun_reproduces_the_record` reran the `base` and
  `bias30` variants of both edge-sensitivity records. Every Cgg and node count is the one recorded.
  The records are pinned to the commit they ran at, so they were not rerun in full.
- The other folders were not rerun. No fit file is committed, so every 2D job computes what it
  computed before.

**The poly length bias fit, applied.**
The fit files are in {repo}`results/tcad/edgefit`. They were written by `python -m
gf180tcad.calibrate.edge` at commit
`61cc886`,
from the δ = 0 cells committed there. With a fit committed, every calibrated 2D job applies δ.
No writer's hash moved, so nothing was restamped.

These folders were regenerated with their own commands, in this order:

1. The ten calibrated cells in {repo}`results/tcad/moscap2d`, by the 2D commands of `make
   tcad-calibrated`. Each ran as one 16 GiB job at a time, and each cell was
   committed as it finished.
2. {repo}`results/tcad/validation`, by `make tcad-validate`.
3. {repo}`results/tcad/meshes/stable`, by the `tcad-meshes` commands with `--cache` naming a
   checkout of the output cache that holds the rerun meshes.
4. The 2D mesh-convergence check at the fitted bias, by the commands of
   {repo}`experiments/meshconv-fitted`.
5. The manifest of every results file, by `make manifest`.

**The heap trim and self-restart of the 2D sweeps ([issue #233](https://github.com/mithro/gf180-tcad/issues/233)).**
The change adds {py:mod}`gf180tcad.tcad.jobmem` and calls it from {py:mod}`gf180tcad.tcad.moscap2d` and
{py:mod}`gf180tcad.tcad.__main__`. After each saved point of a 2D sweep it trims the heap and logs the
memory. Near the limit it restarts the job, which resumes from its saved points. None of this computes a result,
but every writer imports the changed modules, so every writer's hash moved.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-jobmem`.

~~~{table} The generator hashes before and after the restamp for the heap trim and self-restart.
:name: tab-restamp-jobmem

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `055faaf25cee53deac4ebb40c1ed78d25c249e0a64c0d2a8f08b1bd6597394c9` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `21770cd5fbc277e212064a4236cecf78f942361002691c746b6cae26076be19a` | `c6e319ebf7f56b6d64a1df8a550319eee1e56339f8f5f4688a8803fab5e1f275` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `21770cd5fbc277e212064a4236cecf78f942361002691c746b6cae26076be19a` | `c6e319ebf7f56b6d64a1df8a550319eee1e56339f8f5f4688a8803fab5e1f275` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `40d410358de4522b86685f14005f84096bf4f3a641879002604b7cd36c7ee6b9` | `f336f869575951203d6e73f9a854335804be346af6b51bbf4f57a36be8afbdd5` |
| {repo}`results/tcad/edgefit` | {py:mod}`gf180tcad.calibrate.edge` | `8d4eb24ef0f20721bf4fff7a34d735ad7904e8b2a99b7621c2a97dba43e0a4ca` | `e953c884898f93004e8257a717d967c00fc7860b1becd1e81e837d3291000989` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `e36dfbd2fe7fe3af622f8b7de8ca14d4da733553029ff0b10c9eab57ec0bf33a` | `7acd88287831c802d73c34c2668426a2c4a5812fe86540da0aa3a375982a0f20` |
~~~

No data changed. The evidence ran at commit `e80e1d5`:

- The jobs of the `crosscheck-tcad` subset were rerun on the project's host by `make reproduce-quick`.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- The cell-mesh record was rewritten by {repo}`tools/gmsh-cell-mesh` (`record`). Only the hashes of the
  modules its probe loads changed; the mesh comparison is the same.
- That subset has no 2D sweep, so no rerun covered the heap trim, which runs only after each
  point of a 2D sweep. `malloc_trim` "attempts to release free memory from the heap"
  ([malloc_trim(3)](https://man7.org/linux/man-pages/man3/malloc_trim.3.html)): memory no object in use holds.
- The other folders were not rerun. A restart resumes from the saved points, as the committed
  L = 2 µm cells were resumed after each kill at the memory cap. How far a resumed point can
  differ from an uninterrupted sweep is issue #234.

**The memory readings logged one by one ([issue #252](https://github.com/mithro/gf180-tcad/issues/252)).**
{py:func}`gf180tcad.tcad.jobmem.after_point` reads the heap trim, the resident memory and the
memory limit each on its own, and counts a file it cannot read as unreadable. The limit is read
on its own; the trim needs the resident memory, so it is unreadable when that is.
It computes no result, but every writer imports the module, so every writer's hash moved.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-jobmem-readings`.

~~~{table} The generator hashes before and after the restamp for the memory readings logged one by one.
:name: tab-restamp-jobmem-readings

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `8526f923a9b02d30160c30f017ea22576c70e8b589829bf0ee839f0ba0bfc284` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `c6e319ebf7f56b6d64a1df8a550319eee1e56339f8f5f4688a8803fab5e1f275` | `ecd5a5e1ad2e4751c2234ae1feb52ac2da86597c22ead27e96a9943637908397` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `c6e319ebf7f56b6d64a1df8a550319eee1e56339f8f5f4688a8803fab5e1f275` | `ecd5a5e1ad2e4751c2234ae1feb52ac2da86597c22ead27e96a9943637908397` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `f336f869575951203d6e73f9a854335804be346af6b51bbf4f57a36be8afbdd5` | `4cdeccd88fa0e996a95ec691dac4aa9095ca6520e8a2e2d22e80ed1777e752ca` |
| {repo}`results/tcad/edgefit` | {py:mod}`gf180tcad.calibrate.edge` | `e953c884898f93004e8257a717d967c00fc7860b1becd1e81e837d3291000989` | `a18a56ee7c9325c0b6403acbba2409721fbfb0482b2e960ff21340d601585f54` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `7acd88287831c802d73c34c2668426a2c4a5812fe86540da0aa3a375982a0f20` | `aa36671ca0c0430f8706eea3684f68fb727c359dc1401f8b66d68920820e72b5` |
~~~

No data changed. The evidence ran at commit `6ec178d`:

- The jobs of the `crosscheck-tcad` subset were rerun on the project's host by `make reproduce-quick`.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- The cell-mesh record was rewritten by {repo}`tools/gmsh-cell-mesh` (`record`). Only the hashes
  of {repo}`src/gf180tcad/tcad/jobmem.py` and {repo}`src/gf180tcad/tcad/__main__.py` changed.
- The other folders were not rerun. The change alters how a job logs and handles an unreadable
  memory file, and nothing a job computes.

**The resume bound in the 2D C-V docstring ([issue #234](https://github.com/mithro/gf180-tcad/issues/234)).**
The docstring of {py:func}`gf180tcad.tcad.moscap2d.simulate` said a resumed QS sweep agrees
with an uninterrupted one within round-off. It states the solver's relative {term}`tolerance` instead
({py:data}`~gf180tcad.tcad.moscap1d.REL_TOL`), as #234 measured. The change is to text only,
but every writer imports the module, so every writer's hash moved.

The folders were not regenerated: {repo}`tools/restamp-tcad-provenance` set each
`generator_sha256`. The hashes before and after are in {numref}`tab-restamp-resume-bound`.

~~~{table} The generator hashes before and after the restamp for the resume bound in the 2D C-V docstring.
:name: tab-restamp-resume-bound

| results folder | writer | before | after |
|---|---|---|---|
| {repo}`results/tcad/moscap1d` | {py:mod}`gf180tcad.tcad.__main__` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` | `d2aff5fd3b2aaba36c7618d935a289ece4afcdae5eb8fb36f5260bbd4a9e264c` |
| {repo}`results/tcad/moscap2d` | {py:mod}`gf180tcad.tcad.__main__` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` | `d2aff5fd3b2aaba36c7618d935a289ece4afcdae5eb8fb36f5260bbd4a9e264c` |
| {repo}`results/tcad/meshconv` | {py:mod}`gf180tcad.tcad.__main__` | `7480a256909697612e88bb358f2f0fcc88bd9c6cb35548aa533d62c7fabea83a` | `d2aff5fd3b2aaba36c7618d935a289ece4afcdae5eb8fb36f5260bbd4a9e264c` |
| {repo}`results/tcad/calibration` | {py:mod}`gf180tcad.calibrate.__main__` | `ecd5a5e1ad2e4751c2234ae1feb52ac2da86597c22ead27e96a9943637908397` | `e5c14ac3f6dc8b66d589c7d6b2ee86b4bc994c92cf15f63bdbda93aa42488baf` |
| {repo}`results/tcad/validation` | {py:mod}`gf180tcad.calibrate.__main__` | `ecd5a5e1ad2e4751c2234ae1feb52ac2da86597c22ead27e96a9943637908397` | `e5c14ac3f6dc8b66d589c7d6b2ee86b4bc994c92cf15f63bdbda93aa42488baf` |
| {repo}`results/tcad/corners` | {py:mod}`gf180tcad.calibrate.corners` | `4cdeccd88fa0e996a95ec691dac4aa9095ca6520e8a2e2d22e80ed1777e752ca` | `989c59e64962e3173f6846f4791441bbad6bb6e06539bb43b4af17bcc50f06fc` |
| {repo}`results/tcad/edgefit` | {py:mod}`gf180tcad.calibrate.edge` | `a18a56ee7c9325c0b6403acbba2409721fbfb0482b2e960ff21340d601585f54` | `ff3ffbbd885a4dcbedd1051a4ba3a4969ff9f65a715cbbf9951fa3c09f9a78e1` |
| {repo}`results/tcad/meshes/stable` | {py:mod}`gf180tcad.meshcut.__main__` | `aa36671ca0c0430f8706eea3684f68fb727c359dc1401f8b66d68920820e72b5` | `db5a60ff1474691a78e7c9c5ed3abf02bcc9fa28993c5448ff7dfc5974c6a7ef` |
~~~

No data changed. The evidence ran at commit `96f4b78`:

- The jobs of the `crosscheck-tcad` subset were rerun on the project's host by `make reproduce-quick`.
  Their 26 files are byte-identical to the committed ones, including
  {repo}`results/tcad/moscap1d/provenance.json` and {repo}`results/tcad/meshes/stable/provenance.json`.
- The cell-mesh record was rewritten by {repo}`tools/gmsh-cell-mesh` (`record`). Only the hash
  of {repo}`src/gf180tcad/tcad/moscap2d.py` changed.
- The other folders were not rerun. The change is to a docstring, and nothing a job computes.

(cross-host-determinism)=

## The same bytes on another computer

The committed reference is generated on the project's own machine. On
{{ repro_spice_host_date }} it was rerun on that machine, an {{ repro_spice_host_cpu }}, with
{{ repro_spice_host_jobs }} jobs at a time in {{ repro_spice_host_duration }}. All
{{ repro_spice_host_files }} files came out byte-identical to the {term}`manifest`
({repo}`results/spice-host.json`). {py:mod}`gf180tcad.hostrecord` ran that rerun and wrote the
record; `make reproduce` never calls it, so a reproducer's run leaves the record alone.

To show that the same bytes come out on a different
host, the `crosscheck` {{ GitHub_Actions }} workflow
({repo}`.github/workflows/crosscheck.yml`) regenerates it on a {{ GitHub_hosted_runner }}
(`ubuntu-latest`) and requires every file to be byte-identical, by sha256, to the
{term}`manifest` {repo}`results/MANIFEST.sha256`. The
runner has a different CPU, kernel and Docker installation, and its CPU model
varies from run to run. The full reference has passed on an AMD EPYC 7763; the only
pass on an AMD EPYC 9V45 was an earlier 8-job subset, before the numpy fix below. There is no {term}`tolerance`: a difference in the last digit of one float
fails it.

**The whole {term}`SPICE reference <SPICE reference results>` is cross-checked on GitHub-hosted runners.** The
{repo}`subset file <tests/crosscheck_subset.txt>` holds the single line `all`. That line stands
for every job of the reference, 120 jobs. They cover both engines, all five corners, both
devices and all six geometries of each.

Each job includes every sweep its engine runs
({term}`idvg_lin`, {term}`idvg_sat`, {term}`idvd`, `ioff` and, for ngspice only, {term}`cv`).
The check covers all 660 CSV and metrics files, the {term}`provenance` file
({repo}`results/spice/provenance.json`) and the {term}`corner envelope`
({repo}`results/spice/envelope.json`).
Nothing of it is checked only locally. The TCAD results are
cross-checked in part ({ref}`cross-host-tcad`).

**What we found and fixed.** The first full cross-check
([run](https://github.com/mithro/gf180-tcad/actions/runs/39115902279), on an
AMD EPYC 7763) failed. Every raw simulator CSV was identical.
Five {repo}`metrics.json <results/spice/ngspice/typical/nfet_05v0/w10p0_l0p60/metrics.json>` files differed in the last digits: {term}`Vt`, {term}`subthreshold slope` and
the {term}`DIBL` derived from them. The cause was numpy's run-time {term}`SIMD dispatch`.
numpy picks a kernel for each operation by CPU feature level, and its
`log10` kernels for AVX-512 and for AVX2 differ by one {term}`ulp` on some inputs.
An earlier EPYC 9V45 runner had AVX-512; the EPYC 7763 has only AVX2.

The sandbox ({repo}`tools/sandbox-run`) now pins numpy to its
baseline ({term}`x86-64-v2`) kernels by disabling every dispatch target with
[`NPY_DISABLE_CPU_FEATURES`](https://numpy.org/doc/stable/reference/simd/build-options.html#runtime-dispatch),
so all such hosts compute the same bits. The
reference was regenerated: no CSV changed, and the largest change to a
published metric was 5.7e-15 relative (51 ulp, in a DIBL value). Commits
[1731912](https://github.com/mithro/gf180-tcad/commit/1731912) (the fix) and
[6205cb9](https://github.com/mithro/gf180-tcad/commit/6205cb9) (the
regenerated results); the cross-check then passed on an AMD EPYC 7763
([run](https://github.com/mithro/gf180-tcad/actions/runs/39116857613)). A
sandbox test ({repo}`tests/sandbox/test_numpy_dispatch.py`) checks that numpy reports no
dispatch target enabled in the container, and that the baseline results equal those with only the AVX-512
targets disabled; the workflow checks the former on the runner too.

The subset file can instead list jobs one per line, as
`<engine>/<corner>/<device>/<geometry_id>`, to cross-check part of the
reference. The corner envelope is then not compared, because it is the
min/max over all five corners and a partial run lacks some of them, so its
envelope always differs from the committed one. The envelope is computed only
by selecting from the metrics floats, and those are compared.

The workflow runs weekly, on demand, and on a pull request that changes one of these:

- the code: the sources, the tools, the {repo}`Makefile`, the project metadata and the lock file;
- the inputs: the image pins, the plugin submodule and the process files;
- the results, either subset file and the TCAD tests;
- the workflow itself.

The steps of its SPICE job, `crosscheck`, are drawn in {numref}`fig-crosscheck-steps`:

```{figure} /_generated/reproduce/crosscheck-steps-light.svg
:name: fig-crosscheck-steps
:figclass: only-light
:alt: A column of boxes joined by downward arrows: the steps of the crosscheck job in order. The last two boxes are dashed.

The steps of the `crosscheck` job of {repo}`.github/workflows/crosscheck.yml`, top to bottom.
A dashed box runs only when a step before it failed.
```

```{figure} /_generated/reproduce/crosscheck-steps-dark.svg
:figclass: only-dark
:alt: A column of boxes joined by downward arrows: the steps of the crosscheck job in order. The last two boxes are dashed.

The steps of the `crosscheck` job of {repo}`.github/workflows/crosscheck.yml`, top to bottom.
A dashed box runs only when a step before it failed.
```


1. Free disk space and pull {repo}`docker/IMAGE` by its {term}`digest <manifest digest>`.
2. Install the sandbox {term}`slice` with `sudo tools/sandbox-setup`
   ({repo}`tools/sandbox-setup`, {ref}`sandbox-host-setup`). Then, while
   one container started by {repo}`tools/sandbox-run` is running, check that the
   container has the limits of a reference job (4 GiB memory, no swap, 1 CPU,
   256 PIDs) and that it runs inside `gf180-tcad.slice` with the slice's
   limits. The same {repo}`tools/sandbox-run` is used as locally; the sandbox is
   never disabled.
3. {repo}`tools/crosscheck-args` turns the subset file into `spice-reference`
   filters (`--engine`, `--corner`, `--device` and `--geometry`).
   The jobs then run with `--jobs 3` (3 × 4 GiB, 1 CPU each, on a 4-CPU,
   16 GiB runner) into a temporary `--out`. They are never written to
   {repo}`results/spice`, because `--out` is replaced by what was run.
4. `python -m gf180tcad.manifest verify-subset <out> --against
   results/MANIFEST.sha256 --prefix spice/ --subset tests/crosscheck_subset.txt`
   ({py:func}`gf180tcad.manifest.verify_subset`) prints one line per difference, as `<reason>: spice/<path>`, and exits
   non-zero if there is any. The reasons are:
   - `changed`: different bytes.
   - `missing`: a committed file of a listed job was not produced, or the
     provenance file (always required) or, for the full reference, the
     envelope.
   - `not in manifest`: a produced file that was never committed.
   - `not in subset`: a produced job that is not listed.
   - `unknown job`: a listed job that has no committed files.

   On success it prints `identical: 662 files of 120 jobs ...`. The output is
   also shown in the run's summary.
5. On failure, an [artefact](https://docs.github.com/en/actions/tutorials/store-and-share-data)
   named `crosscheck-differences` is uploaded. It
   holds the generated and committed copy of each differing file, a
   `diff -u` of each pair, the generator log, the runner and sandbox
   diagnostics, and the scratch directory of any job that failed.

{repo}`provenance.json <results/spice/provenance.json>` is compared. A change to the
generator's sources changes {term}`generator_sha256`, so the cross-check fails until the reference has been
regenerated and the manifest updated, the same as `make reproduce`.

(cross-host-tcad)=

### The TCAD cross-check: `crosscheck-tcad`

A second job of the same workflow, `crosscheck-tcad`, does the same for the {term}`TCAD`
results. It regenerates the jobs of {repo}`tests/crosscheck_tcad_subset.txt` on a
GitHub-hosted runner and requires every file to be byte-identical to the manifest. The jobs are:

- `moscap1d/nfet_05v0/calibrated` and `moscap1d/pfet_05v0/calibrated`: the calibrated 1D
  {term}`MOS capacitor`, rerun with the selected mesh, the SPICE `cv` gate biases and the
  calibrated values;
- `meshes/stable/nfet_05v0/calibrated` and `meshes/stable/pfet_05v0/calibrated`: the reduced
  mesh artefacts, cut again from full meshes pulled from the {ref}`output cache <output-cache>`.

It then rebuilds the two latest-stack plugin-history records,
{repo}`results/plugin-history/latest.json` and {repo}`results/plugin-history/latest-mesh0p5.json`
({ref}`plugin-history-latest`), with {repo}`tools/crosscheck-history-run`. The command
`python -m gf180tcad.manifest verify-files` requires each to equal its manifest entry.

Its steps are drawn in {numref}`fig-crosscheck-tcad-steps`:

```{figure} /_generated/reproduce/crosscheck-tcad-steps-light.svg
:name: fig-crosscheck-tcad-steps
:figclass: only-light
:alt: A column of boxes joined by downward arrows: the steps of the crosscheck-tcad job in order. The last two boxes are dashed.

The steps of the `crosscheck-tcad` job of {repo}`.github/workflows/crosscheck.yml`, top to
bottom. A dashed box runs only when a step before it failed.
```

```{figure} /_generated/reproduce/crosscheck-tcad-steps-dark.svg
:figclass: only-dark
:alt: A column of boxes joined by downward arrows: the steps of the crosscheck-tcad job in order. The last two boxes are dashed.

The steps of the `crosscheck-tcad` job of {repo}`.github/workflows/crosscheck.yml`, top to
bottom. A dashed box runs only when a step before it failed.
```

1. Free disk space, check out with `submodules: true` (the plugin is imported from
   {repo}`third_party/gplugins <third_party>`, and its commit is recorded in the results folder's provenance),
   and install the sandbox slice as above.
2. Pull, by {term}`digest <manifest digest>`, the images the jobs run in; `tools/crosscheck-tcad-run
   --images` prints them. The 1D jobs run in the image of the 1D results
   ({py:data}`gf180tcad.tcad.RESULTS_IMAGE`), the {term}`dev-HEAD TCAD image`
   {repo}`docker/TCAD_DEV_IMAGE`. The artefact jobs run in the image that
   {repo}`results/tcad/meshes/stable/provenance.json` records, the {term}`stable TCAD image`.
3. {repo}`tools/crosscheck-tcad-run` runs each job as the host command that made it, one at a time,
   into a temporary results folder. It refuses an `--out` under {repo}`results`. A 1D job is
   `python -m gf180tcad.tcad moscap --device D --dim 1 --params calibrated --out <out>/moscap1d`
   (2 GiB, 1 CPU). An artefact job is one `python -m gf180tcad.meshcut cut` per committed artefact
   (4 GiB, 1 CPU).
4. The manifest check runs this command:

   ```sh
   python -m gf180tcad.manifest verify-subset <out> --kind tcad --against results/MANIFEST.sha256 \
       --prefix tcad/ --subset tests/crosscheck_tcad_subset.txt
   ```

   TCAD jobs are `<tree>/<device>/<params>`
   paths. Each results folder the jobs name must have its own {repo}`provenance.json <results/tcad/moscap1d/provenance.json>`, and it is compared.
   It holds the calibration file's sha256 for both devices, which is why both are listed. There is no
   envelope.

   On success it prints `identical: 26 files of 4 jobs ...`.
5. {repo}`tools/crosscheck-history-run` rebuilds the latest-stack plugin-history records,
   and `python -m gf180tcad.manifest verify-files` compares them with the manifest. These
   steps run even when the manifest check of step 4 failed. Both records first passed in
   [run 43830781115](https://github.com/mithro/gf180-tcad/actions/runs/43830781115).
6. On failure, the artefact `crosscheck-tcad-differences` holds the generated and committed copy
   of each differing file, their `diff -u`, the logs and the scratch directory of any failed job.

The cross-check first passed with the 1D jobs on an AMD EPYC 7763
([run](https://github.com/mithro/gf180-tcad/actions/runs/40308867413), 2026-10-26). It first
passed with the artefact jobs on an AMD EPYC 9V74
([run](https://github.com/mithro/gf180-tcad/actions/runs/41549254923), 2026-11-03).

**Checked only locally.** GitHub-hosted runners do not cross-check the 1D start values, the
calibration and validation, the mesh convergence or the 2D C–V results. The 2D jobs take
hours at 16 GiB each, more than the runner has. The 1D start-value and calibrated jobs are
rerun byte for byte locally by
{test}`tests/tcad/test_moscap1d.py::test_byte_identical`, and the 1D mesh convergence by
{test}`tests/tcad/test_meshconv.py::test_meshconv_byte_identical`; see {ref}`tcad-provenance`.

## Output cache

Large regenerable files that are not committed, such as the 2D meshes, go into a shared,
content-addressed cache repository. Its tool, {repo}`tools/output-cache`, has a `pull` that fetches one and checks it against
the sha256 the committed results name. It holds the meshes of the calibrated 2D nfet and pfet cells,
W1.6/L0.7 included; {doc}`output-cache` lists them. A mesh goes in with `push` and comes back with
`pull`, as {numref}`Figure %s of The output cache <fig-output-cache-flow>` shows.

(mesh-artefact)=

## Reduced mesh artefact

A mesh figure of a 2D job is drawn from a committed reduced artefact, not from the full mesh.
The command line {py:mod}`gf180tcad.meshcut.__main__` cuts a window around the gate out of the
job's mesh, as {numref}`fig-mesh-window` shows. It writes the window's arrays to
{py:data}`mesh-window.npz <gf180tcad.meshcut.ARTEFACT>` and their record to
{py:data}`mesh-window.meta.json <gf180tcad.meshcut.META>`. Every kept element is an element of
the full mesh, with its node coordinates copied bit for bit.

```{figure} /_generated/explained/mesh-window-light.svg
:name: fig-mesh-window
:figclass: only-light
:alt: Cross-section of the transistor: a gate on a thin oxide in the middle, a source on the left and a drain on the right at the surface, a large body below. A dashed rectangle covers the gate, the gate oxide and a thin strip of silicon under them, and reaches a little past each gate edge into the source and the drain.

The mesh window (dashed) on the 2D cell of the {term}`nfet_05v0` with {term}`geometry id`
`w10p0_l0p60`, cut along the gate's length. {{ x_fig_mesh_window_scale }}
```

```{figure} /_generated/explained/mesh-window-dark.svg
:figclass: only-dark
:alt: Cross-section of the transistor: a gate on a thin oxide in the middle, a source on the left and a drain on the right at the surface, a large body below. A dashed rectangle covers the gate, the gate oxide and a thin strip of silicon under them, and reaches a little past each gate edge into the source and the drain.

The mesh window (dashed) on the 2D cell of the {term}`nfet_05v0` with {term}`geometry id`
`w10p0_l0p60`, cut along the gate's length. {{ x_fig_mesh_window_scale }}
```

The window is set by one rule for every job
({py:func}`gf180tcad.meshcut.window.rule_bounds`). Across the cell it follows
{math:numref}`eq-mesh-window-x`, and in height {math:numref}`eq-mesh-window-y`.

$$
x_\mathrm{min} = x_\mathrm{L} - k_x L, \qquad x_\mathrm{max} = x_\mathrm{R} + k_x L
$$ (eq-mesh-window-x)

where

- $x_\mathrm{min}$ and $x_\mathrm{max}$ are the left and right edges of the window, in µm;
- $x_\mathrm{L}$ and $x_\mathrm{R}$ are the left and right edges of the gate, in µm;
- $L = x_\mathrm{R} - x_\mathrm{L}$ is the gate length, in µm;
- $k_x = 0.25$ is {py:data}`~gf180tcad.meshcut.WINDOW_KX`, the share of a gate length kept on
  each side of the gate, dimensionless.

$$
y_\mathrm{min} = y_\mathrm{s} - d, \qquad y_\mathrm{max} = y_\mathrm{p}
$$ (eq-mesh-window-y)

where

- $y_\mathrm{min}$ and $y_\mathrm{max}$ are the bottom and top of the window, in µm;
- $y_\mathrm{s}$ is the height of the silicon surface, with heights growing upwards, in µm;
- $y_\mathrm{p}$ is the height of the top of the gate polysilicon, in µm;
- $d = 0.1$ is {py:data}`~gf180tcad.meshcut.WINDOW_DEPTH_UM`, the depth kept below the surface,
  in µm.

A triangle of the mesh is kept when its centroid lies inside the window
({py:func}`gf180tcad.meshcut.window.cut`). So the edge of the cut follows the mesh elements.

The artefact has no size cap. `cut` measures the file, records its size in the meta file as
`size_bytes` and prints it
({repo}`design spec §10.1 <docs/superpowers/specs/2026-10-18-gf180-tcad-design.md#101-3d-renders-of-the-simulated-processes>`).
The meta file also records the sha256 of the full mesh, which must equal the job's committed
`mesh_sha256`. The artefacts of the ten calibrated 2D cells are committed, in
{repo}`results/tcad/meshes/stable`; {ref}`moscap2d-mesh-artefact` lists each one's
`size_bytes`. The command for one job:

```sh
uv run --locked python -m gf180tcad.meshcut cut \
  --job results/tcad/moscap2d/<device>/<params>/<gid> --out results/tcad/meshes/<image>
```

## Render manifest

A 3D render records the source, value and scale of every number it draws in its render
manifest ({doc}`render-manifest`).

```{toctree}
:maxdepth: 1

sandbox
image
output-cache
render-manifest
display-values
```
