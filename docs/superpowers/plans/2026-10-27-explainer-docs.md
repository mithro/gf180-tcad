# How it works: the explainer documentation section — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a fifth documentation section, `docs/explained/`, that explains in plain words how the parts of a semiconductor device work (silicon and carriers, bands, the pn junction, the transistor's parts, the MOS capacitor, the MOSFET), grounded in this repo's committed artefacts: every number on a page comes from a committed file by substitution, or is a textbook value labelled and cited as such, or is an idealised example labelled as such and computed by the docs build from stated inputs. Every figure is generated at docs build time from committed files by one figure module, in a light and a dark twin. The pages embed the 3D renders of the renders plan as they land, with a generated plain diagram until then. Each task ends in a reviewed, merged PR that leaves `main` standing on its own.

**Owner's words** (spec §16, 2026-10-27): "Add to the spec that there should be a section of the documentation which is designed to be a general explaination how the various parts of semiconductors work using the references / assets from the repo to ground things in the real world."

**Architecture:** One new host-side package, `src/gf180tcad/explain/`, imported only by `docs/conf.py`, `gf180tcad.docgen` and the tests, never by a generator module. (1) `explain/numbers.py`: a registry of named numbers, each read from a committed file (JSON key path, TOML key, CSV column with a row selector, the `metrics.json` of a device and geometry) or from `data/explain/textbook.toml` (textbook values, each with its citation), optionally passed through one formula: a shared one from `gf180tcad.derive` (the renders' formula module, for example the Boltzmann densities), or an idealised-example formula from the closed table `explain/idealised.py` (mass action, Boltzmann Fermi level, built-in potential, depletion width, flat-band and threshold voltage of the idealised stack), and formatted with a stated number of significant digits and a unit. `substitutions()` returns `{"x_<name>": "<value> <unit>"}`, which `docs/conf.py` merges into `myst_substitutions` at configuration time (this is the "docgen substitution" of spec §10.2, done when `docs/conf.py` is read rather than in `docgen.generate()` at `builder-inited`, because MyST reads `myst_substitutions` from the configuration; docgen writes the figures), so a page writes `{{ x_n_ch_nfet_cal }}` and the build prints the committed value. (2) `explain/figures.py`: every explainer figure, drawn with the existing deterministic SVG settings of `gf180tcad.plots` (fixed hash salt, text as text, no date), sized for a phone, and written twice (light and dark palette) into `docs/_generated/explained/` by `docgen.generate()` at `builder-inited`, like the results pages. Data readers are shared with docgen: Task E2 moves the 1D and SPICE curve readers from private `docgen` helpers into `gf180tcad.explain.data`, which docgen then imports; nothing is copied. (3) `explain/model.py`: one source model of the device drawn on every page (the 1D stack and the 2D cell: poly, oxide, body, source and drain, junction depth, with their dimensions and doping), re-drawn per page with that page's part highlighted and the rest muted, and an exaggeration statement generated from its scale factors. The model is built **only from committed files and docs-group imports**: `cv.meta.json` (`l_um`, `geometry.w_um`, `meshed_t_ox_nm`, `contacts`), the process file (`param.xj_um`, `param.sd_peak_cm3`, `param.ngate_cm3`), the 1D meta's `stack` and the constants `gf180tcad.tcad.moscap1d.POLY_UM` and `BODY_UM` (`moscap1d`, `analytic`, `mesh`, `calibration` and `process` import only the standard library and `gf180tcad` at top level). It never calls `gf180tcad.tcad.stack.cell`, which needs `gf180mcu.cells`, `shapely`, `gplugins.devsim.doping` and `gdsfactory` (`stack.py` lines 174–363), none of which is in the `docs` dependency group (`pyproject.toml` lines 27–33) that Read the Docs (`.readthedocs.yaml`, `--only-group docs`) and CI (`ci.yml` line 58) install. The lateral extent of the drawn source and drain is a `STYLE` quantity, named in the generated exaggeration statement ("source and drain width drawn, not to scale"), until the renders plan's Task R0 commits a reduced mesh window for the job, whose region outlines the model then reads instead. Nothing generated is committed; the docs build stays offline and deterministic.

**Tech Stack:** the existing docs stack (Sphinx with `-W`, MyST with `dollarmath` and `substitution`, Furo, matplotlib through `gf180tcad.plots`, numpy, pytest); the vendored `tools/measure_docs.py` and `tools/docs_lint.py`; headless Chrome for the 400 px screenshots (`CONTRIBUTING.md`, PR checklist). No new dependency, no simulator, no Docker.

**Spec:** `docs/superpowers/specs/2026-10-18-gf180-tcad-design.md`. Read §10 (all of it: §10.1 for the renders, §10.2 is the requirements list of this plan, §10.3 the writing rules) and §16 before any task. Tracking issue: [#46](https://github.com/mithro/gf180-tcad/issues/46). Embeds the renders of [#43](https://github.com/mithro/gf180-tcad/issues/43) (`docs/superpowers/plans/2026-10-27-renders-pipeline.md`, Task R3) and the mesh figure of [#39](https://github.com/mithro/gf180-tcad/issues/39) (renders plan Task R0). The MOSFET tier takes its TCAD results from Phase 3 ([#68](https://github.com/mithro/gf180-tcad/issues/68)).

**Rule books:** the user's skills `docs-writing` (`writing-docs`, 1.0.0) and `writing-sourced-docs` (`writing-sourced-documentation`, 1.0.0), installed from `mithro-local`. Every implementer reads both `SKILL.md` files, `docs-writing`'s `references/page-types.md` (explanation), `references/pictures.md`, `references/style.md`, `references/review.md` and its template `assets/templates/explanation.md`, and `writing-sourced-docs`' `references/figures.md`, before writing a page. Where they conflict, spec §10.3's house decisions settle it.

**Repo facts this plan binds to** (read 2026-10-27 on `main` `e7a9c6c`):

- Docs tree: `docs/index.md` toctree `reproduce/index, results/index, comparison/index, limitations/index, roadmap, glossary, api/index`; its text says "The documentation has four sections, plus a glossary and the API reference." Generated pages go to the git-ignored `docs/_generated/` from `docgen.generate()` at `builder-inited` (`docs/conf.py`). `myst_substitutions` holds only the tool links of `_TOOLS` today. `docs/conf.py` puts `src/` on `sys.path`, so it can import `gf180tcad.explain` at configuration time.
- `docs/limitations/literature.md` cites one textbook, Sze and Ng, *Physics of Semiconductor Devices*, 3rd ed., Wiley, 2006, `doi:10.1002/0470068329` (anchor `lit-sze`), for ch. 1 (carrier statistics), ch. 2 (the pn junction) and ch. 3 (contacts). The Tsividis entry (`lit-tsividis`) is the 1994 JSSC paper on model benchmark tests, not the textbook. No Pierret and no MOS-device textbook is cited.
- Process data: `data/process/{nfet,pfet}_05v0.toml` (`[param.*]` with `value` and `unit`, and `source` for card values or `start_source` and `bounds_source` for the three tunables; for the nfet `toxe_nm` 15.2, `toxp_nm` 16.0, `ndep_cm3` 1.7e17, `ngate_cm3` 1e20, `xj_um` 0.15, `sd_peak_cm3` 1e20, `epsrox` 3.9, `vth0_v`, `k1_sqrt_v`, `dlc_nm`, and the tunables `t_ox_eff_nm`, `n_ch_cm3`, `dv_fb_v` with `bounds` and `bounds_source`).
- 1D TCAD: `results/tcad/moscap1d/<device>/{start,calibrated}/per_area.{csv,meta.json}`; the meta has `constants` (`n_i_cm3` 8.265841554853887e9 at `t_k` 298.15, `n_i300_cm3` 9.65e9, `vt_v`, `eps_si` 11.7, `eps0_f_per_cm`, `q_c`, mobilities) and `stack` (`poly_um` 0.2, `t_ox_nm`, `body_um` 1.0, `n_ch_cm3`, `ngate_cm3`, `eps_ox`, `polarity`); the nfet calibrated stack has `t_ox_nm` 16.050483616382458 and `n_ch_cm3` 8.813323306821749e16.
- 2D TCAD: `results/tcad/moscap2d/<device>/{start,calibrated}/<gid>/{cv.csv,cgx.csv,cv.meta.json}` (`l_um`, `meshed_t_ox_nm`, `node_count`, `mesh_sha256`, `contacts`, `ac_freq_hz`); the stack docstring (`src/gf180tcad/tcad/stack.py` lines 20–26) states that the pfet body is the n-well and that spacers and LDD are not modelled.
- Calibration: `results/tcad/calibration/<device>.{json,result.json}` (`bounds`, `optimiser`, `cox_check`, `per_geometry.<gid>.verdicts`); validation: `results/tcad/validation/<device>.json`; agreement page `docs/comparison/cv-agreement.md` (anchors `cv-agreement`, `cv-agreement-results`, `cv-agreement-mismatch`, `cv-agreement-validation`). In 1D the nfet is Agree at every geometry and the pfet is Disagree; both calibrated 2D nfet cells are Disagree (`docs/index.md` Status).
- SPICE: `results/spice/<engine>/<corner>/<device>/<gid>/{cv,idvd,idvg_lin,idvg_sat,ioff}.csv` and `metrics.json` (`metrics.vt_lin_maxgm`, `body_effect_v`, `dibl_mv_per_v`, `ss_mv_per_dec`, `idsat_ua_per_um`, `ioff_pa_per_um`, `cgg_acc_ff`, `cgg_inv_ff`); six nfet geometries (`w10p0_l0p60` to `w10p0_l10p00`, `w1p6_l0p70`); `results/spice/envelope.json`.
- Glossary (`docs/glossary.md`, `{glossary}` with `:sorted:`) already defines: threshold voltage (Vt), Vt roll-off, body effect, DIBL, subthreshold slope, Idsat, Ioff, Cgg, C–V, quasi-static (QS), HF C–V, Cox, effective oxide thickness, poly depletion, MOSCAP, depletion width, built-in potential, depletion approximation, Boltzmann statistics, drift-diffusion, LDD, S/D, STI, NGATE, XJ, NSD. It lacks: electron, hole, dopant, donor, acceptor, intrinsic carrier density, majority and minority carrier, conduction band, valence band, band gap, Fermi level, pn junction, well, gate oxide, polysilicon, accumulation, depletion (the C–V region), inversion, flat band, channel, saturation.
- Tests that already apply to every page under `docs/` outside `docs/superpowers/` and `docs/api/`: `tests/test_doc_style.py` (one value per cell and 25 words, history phrases, `test_no_hedge_words`, glossary entries at most 80 words, every `{term}` defined), `tests/test_doc_measure.py` (the two vendored tools; global counts held as a ceiling in `tests/doc_measure_baseline.json`; table cells at zero), `tests/test_doc_links.py` (first mention of a tool linked, every reference a link), `tests/test_doc_numbers.py` (hand-written numbers matched to the SPICE results by a `CASES` table and `rounds_to`), `tests/test_docgen.py::test_svg_deterministic` and `::test_docs_build_offline`. Sphinx runs with `-W` in CI (`.github/workflows/ci.yml` line 58); `docs/_ext/repo_roles.py` fails the build on a `{repo}` path that does not exist.
- The generator registry: `src/gf180tcad/generators.json` (Charon plan Task B0, PR #85) holds the entry points, trees and images as data. `gf180tcad.docgen` is not a generator module and is in no hashed closure (renders plan, Task R0 "Provenance impact").

## Global Constraints

All Phase 2 Global Constraints apply where they touch the docs (licences, git rules, public data, documentation links, host budget). In addition:

- **Every number from a committed file, mechanically.** A number on an explainer page enters by `{{ x_<name> }}` substitution from `gf180tcad.explain.numbers`. The registry entry names its kind: `committed` (a file under `data/` or `results/`, read by key), `textbook` (`data/explain/textbook.toml`, one entry per value with `source` naming a `literature.md` anchor and the chapter, section or table, and `unit`), or `idealised` (a formula from `explain/idealised.py` over named inputs, each itself a registry entry). The page sentence says which kind it is: "this repo's calibrated nfet body doping", "the textbook value ([Sze and Ng](…), ch. 1)", "an idealised abrupt junction with this repo's doping". A hand-typed number is allowed only where substitution cannot reach (a figure caption written by the figure module counts as substituted) and is then listed in `tests/test_doc_numbers.py` `CASES` with its source. `tests/test_explained.py::test_no_bare_numbers` fails on any digit on an explainer page outside: math, code spans, roles and their targets, substitutions, link targets and link text of citations (`[Sze and Ng](…)`, "ch. 4", "§10.2"), issue and PR numbers (`#46`), and a fixed list of proper names held in the test (`GF180MCU`, "5 V transistor" as the device's name, `nfet_05v0`, `pfet_05v0`, `SiO₂`, "1D", "2D", "3D", "Tier 1" to "Tier 3", "BSIM4", the geometry ids). The per-line `<!-- number-ok: reason -->` opt-out exists for the rare remaining case and the reviewer reads every one. `::test_non_committed_values_are_labelled`: a sentence carrying a substitution of kind `textbook` contains a link to a `literature.md` anchor (`lit-*`), and one of kind `idealised` contains the word "idealised"; `substitutions()` also offers `x_<name>_label` ("textbook value", "idealised example") for pages that want the label written by the registry.
- **Every figure from a committed file, mechanically.** No figure is hand-drawn, and no number is typed into `explain/figures.py` or `explain/model.py` except styling (sizes, colours, line widths, label offsets) kept in one `STYLE` table at the top of `explain/figures.py`, and the 0, 1, 2, −1 of indexing. `tests/test_explained.py::test_figure_code_has_no_numeric_literals` (an AST scan, as the renders plan's `test_scene_builders_have_no_numeric_literals`) enforces it. A figure's data come from registry entries or from the shared data readers, so a figure and the sentence beside it can never disagree.
- **The exception: cited schematics of textbook structures** (issue #129, PR #153). The owner's rule of 2026-11-03 asks for a figure of every described item, and a few described items have no committed data that could back a drawing. Such a figure is a schematic. It reads no data file and draws a structure from a cited textbook. Its caption cites the source and says "Not to scale", or carries a generated exaggeration statement naming each drawn size. Every number in it is a `STYLE` entry, so `test_figure_code_has_no_numeric_literals` still holds. Three figures use the exception:
  - `silicon-bonds` and `silicon-dopants`: the flat bond picture of Sze and Ng, ch. 1. Tests count its electrons, holes and ions.
  - `ldd-cell`: the spacers and lightly doped drain of Taur and Ning, which the simulated cell does not have, drawn on the committed cell. The drawn sizes are `STYLE["ldd_drawn_um"]`.
- **One source model, many views.** The device diagram on every page is `explain.model.device(device, params, geometry)` drawn by `figures.cross_section(model, highlight=<part>)` or `figures.stack_1d(model, highlight=<part>)`. A page about one part highlights that part and mutes the rest (docs-writing, pictures rule 3); a crop carries the whole cell as an inset (rule 4). A fix to the model fixes every page.
- **Exaggeration is data.** A diagram not to scale carries its scale factors in `explain.model`, and the statement ("oxide thickness ×40, not to scale") is generated from them into the figure and its caption, as spec §10.1 requires of the renders. One factor per drawn quantity, the same for both devices and every geometry (spec §10.1 camera conventions): read from `render/style.toml` `[scales]` once the renders plan's Task R2b commits it, and until then from `STYLE`, which E4 then reduces to a read of `[scales]`. Never a factor computed per device.
- **Light and dark are one figure.** Each figure is written as `<name>-light.svg` and `<name>-dark.svg` from one palette table (Okabe–Ito categories, cividis for magnitudes, a diverging map for signed quantities, the renders' material colours once `render/style.toml` exists), and embedded with the `{image}` directive twice, classes `only-light` and `only-dark` (Furo shows the one that matches the reader's theme). The reader never chooses between links.
- **Phone first.** Explainer figures are 6.4 × 4.8 in with 12 pt text. `gf180tcad.plots.figure_svg` is fixed at 10 × 4 in today (`plots.py` lines 37 and 94), so E0 adds a `size` parameter whose default keeps every existing generated SVG byte-identical. An SVG is scaled to the content width, so at 400 px the text is 12 pt × 400 / (6.4 × 72 pt) ≈ 10.4 px high, independent of dpi; `tests/test_explained.py::test_figures_legible_at_400px` computes that from `STYLE` and requires at least 9 px. Tables follow spec §10.3 (one value per cell, at most 5 columns of numbers or 3 with prose) and are checked at 400 px by screenshot.
- **One page type per page.** Every page in `docs/explained/` is an explanation (noun title, the one question in the opening sentences, at most seven headings, no numbered steps, a diagram where it replaces the longest paragraph, and each concept in plain words first, then its equation as `$$` display math with the literature reference, as spec §10.2 requires), except `docs/explained/index.md`, a landing page (one line per page). A page that starts to instruct links a how-to in `docs/reproduce/` instead.
- **Figures, equations and file links.** The rules of spec §10.3, owner 2026-11-03: a named, captioned `{figure}` cited with `{numref}` for every described situation; every equation as `$$ … $$ (eq-name)` with a `where` list giving each symbol and its unit; every file a `{repo}` link. `uv run --no-project python -I tools/docs_lint.py --no-front-matter --rules all <page>` checks a page, and `tests/doc_rules_baseline.json` may only fall. The explainer pages have no finding and no opt-out ([#129](https://github.com/mithro/gf180-tcad/issues/129)).
- **Present state, no hedges, no future.** Spec §10.3: no hedge word, no "not yet", no history phrase, no promise. A missing render is not mentioned; the page shows the plain diagram. A missing TCAD MOSFET result is stated as the present state in one sentence linking the roadmap, never as "coming".
- **Honest about the gap** (spec §10.2). Each page ends with a section "Where this repo's results differ" that links the results and limitations pages of the same device and states, with its evidence, where the simple picture and the simulated or SPICE result differ.
- **No provenance change.** `gf180tcad.explain` is imported by no module in any hashed closure (`tests/test_explained.py::test_explain_in_no_generator_closure`: the TCAD entry points, `gf180tcad.reference.GENERATOR_MODULES` and the render closure); no committed tree is restamped; `tests/tcad/test_tcad_provenance.py::test_committed_tcad_provenance_current` and `tests/test_results_provenance.py` stay green. A reader moved out of `gf180tcad.docgen` goes to `gf180tcad.explain.data`, never into a hashed module (`gf180tcad.io`, `gf180tcad.metrics`, `gf180tcad.devices` or any other name in those closures), because moving code into a hashed module changes its hash and restamps its trees. `gf180tcad.quantity` is in the render closure only (Decisions); no SPICE or TCAD closure imports it.
- **Logs.** Every long command writes complete stdout and stderr to a file under the worktree's `tmp/`, with `set -o pipefail`; implementers report exit codes and log paths. Pytest runs as `uv run --locked pytest -rs -v -m "not sandbox" …`. Pushes run in the background with no timeout, never with `--no-verify`. The pre-push hook's steps are in {repo}`CONTRIBUTING.md <CONTRIBUTING.md#development>`.

## Decisions

**Decision: figures and numbers are built, not committed.** The explainer's figures and substituted numbers are computed at docs build time from committed files, as the generated results pages are (spec §10: "Results pages are generated from the hashed result files"). A committed SVG or number table would need a staleness test and a regeneration rule; a built one cannot be stale. `test_svg_deterministic` is extended to the explainer figures (two fresh processes, identical bytes), so a build is reproducible. Renders are the exception, because they cannot be made at build time (Blender, hours): they are committed by the renders plan with their manifests and only embedded here.

**Decision: how the explainer is registered, and why no generator section is needed.** The renders plan adds a top-level `renders` section to `generators.json` (renders plan, Task R2b) because renders are committed artefacts with a `provenance.json`, read only by `gf180tcad.render.provenance` and never by `gf180tcad.tcad.generator_files()`. The explainer commits no generated artefact, so it has no tree, no `provenance.json` and no `generators.json` entry, exactly as `gf180tcad.docgen` has none. If a later task commits an explainer artefact (for example an idealised-example data file too slow to compute at build time), it follows the `renders` precedent: a separate top-level `explained` section (`module_list`, `extra_files`, `tree: "explained"`), read only by `gf180tcad.explain`, never in `entry_points` or `trees`, with a test that it changes no TCAD hash (`test_explained_section_changes_no_tcad_hash`) and a regeneration test that rewrites the artefact byte for byte. No task of this plan needs it.

**Decision: textbook constants have one home.** The renders plan's Task R1a creates `data/render/display.toml` for display-only physical values (the silicon band gap, the Si/SiO₂ band offsets), each with a literature source. The explainer needs the same band gap. Whichever task lands first creates the value; the explainer reads `silicon.band_gap_ev` and the offsets from `data/render/display.toml` when that file exists, and holds in `data/explain/textbook.toml` only values the renders do not use (effective densities of states, the electron affinity if a page uses it). `tests/test_explained.py::test_no_textbook_value_twice` fails when a key is defined in both files. If R1a has not merged when Task E2 needs the band gap, E2 creates `data/render/display.toml` in R1a's schema (`[silicon] band_gap_ev`, `source`, `display_only` statement) and comments on #43 so R1a builds on it.

**Decision: one reader module, `gf180tcad.quantity`.** The readers (JSON key path, CSV column with a row selector, TOML key, `canonical_sha256`) live in `src/gf180tcad/quantity.py` (standard library and numpy only, no `bpy`, no `gf180tcad.tcad` import), used by both `gf180tcad.explain.numbers` and `gf180tcad.render.manifest`. This PR edits the renders plan's Task R1a to say so, and adds `gf180tcad.quantity` to the render generator's shared module list (`generators.json` `the `shared_modules` key of the `renders` section of `generators.json``, renders plan Task R2b), so a reader change re-hashes every render, as it should. Whichever of E0 and R1a starts first creates the module; the other extends it. Never two reader implementations.

**Decision: formulas in two modules, for a stated reason.** The renders' formulas live in `gf180tcad.derive` (renders plan Task R1a, as edited by this PR), which is in every render's generator hash. The explainer imports the formulas it shares with the renders (the Boltzmann densities, the band edges, the oxide capacitance `oxide_capacitance`) from there and defines none of them again. Its idealised-example formulas (mass action, Boltzmann Fermi level, built-in potential, depletion width, flat-band and threshold voltage) live in `gf180tcad.explain.idealised`, outside the render hash. The reason: a formula added to `gf180tcad.derive` changes every committed render's generator hash and stales every render (renders plan Task R4: 1–3 h of render time per device), for a formula no render uses. `tests/test_explained.py::test_no_formula_twice` fails when a function name or docstring equation appears in both modules.

**Decision: the reader.** The named reader of every explainer page is a newcomer: someone who knows basic circuits (Ohm's law, a capacitor, a transistor used as a switch) and high-school physics, has never studied semiconductor physics, and has followed a link to this project, often on a phone. They want to understand what the repo simulates well enough to read a results page. The opening sentences of each page name this reader and the one question; the pages assume nothing beyond the earlier pages of the section, which each page links where it builds on them.

**Decision: no front matter.** The site's house decision is no front matter (`tools/docs_lint.py --no-front-matter` in `tests/test_doc_measure.py` and `CONTRIBUTING.md`). The explainer pages follow it; each page's type and reader are stated in its scope sentences and in the PR body.

**Decision: textbooks added to the literature page.** Tier 2 and 3 need a MOS-device textbook beside Sze and Ng. Task E0 Step 1 adds them to `docs/limitations/literature.md` under a new heading "Textbooks for the explainer pages", each only after its record is fetched (publisher page or Crossref by DOI or ISBN) and its chapter titles are read from the table of contents of the edition cited. Candidates, all **to be fetched before use**: Tsividis and McAndrew, *Operation and Modeling of the MOS Transistor*, 3rd ed., Oxford University Press; Pierret, *Semiconductor Device Fundamentals*, the 1996 Addison-Wesley edition; Taur and Ning, *Fundamentals of Modern VLSI Devices*, 3rd ed., Cambridge University Press. The same holds for every chapter of Sze and Ng that `literature.md` does not list (it cites ch. 1, 2 and 3; the pages also need ch. 4, the MIS capacitor, and ch. 6, the MOSFET): fetched and checked against the 3rd edition's table of contents before a page cites it. A candidate whose record cannot be fetched is not cited, and the page that needed it cites Sze and Ng's chapter on the same topic or leaves the value out and files an issue.

**Decision: Tier 3 is written now.** The MOSFET pages are written from the committed SPICE reference, which exists for every geometry, and are extended with the TCAD results as the MOSFET phases commit them, through the hook of Task E5. Spec §10.2 lists the MOSFET tier "with the MOSFET phases"; the plan reads that as "extended with", not "waits for" (open question 3).

## Page list

Every page lives in `docs/explained/`, is an explanation, and opens with the device diagram from the one source model, its subject highlighted. "Drawn from" is the set of committed files the page's numbers and figures come from; the page names them in its sentences with `{repo}` links (the build fails on a missing path) and `tests/test_explained.py::test_sources_exist` checks the registry's paths on the host.

### Tier 1: basics

| Page | Question |
|---|---|
| `silicon-and-carriers.md` | What are electrons, holes and dopants, and how many are in this process's silicon? |
| `bands-and-fermi-level.md` | How does a band diagram show where the carriers are? |
| `pn-junction.md` | Why does a depletion region form where n-type meets p-type silicon? |
| `transistor-parts.md` | What are the well, source, drain and gate of a GF180MCU 5 V transistor? |
| `oxide-and-poly.md` | What are the gate oxide and the poly-silicon gate, and why do their properties matter? |

- **Silicon, doping and carriers.** Sources: Sze and Ng ch. 1 (carrier statistics, mass action), cited as textbook. Numbers: the committed intrinsic density `constants.n_i_cm3` at `constants.t_k` and `constants.n_i300_cm3` (`per_area.meta.json`); the body doping start `param.ndep_cm3` and calibrated `stack.n_ch_cm3`; gate doping `param.ngate_cm3`; source and drain peak `param.sd_peak_cm3`; the minority density in the body by mass action (idealised, `idealised.mass_action`). Figure: net doping against depth through the 1D stack (poly, oxide, body) on a log axis with the intrinsic density as a line, from the committed stack, drawn with the existing `plots.Panel` log axis. Grounding asset: the committed 1D stack; R1 (renders plan) later replaces the stack diagram with its poster still. Gap section: the TCAD uses Boltzmann statistics with a constant intrinsic density (the committed constants), and the gate at 10²⁰ cm⁻³ is degenerate. The page gives the size of the Boltzmann error there as a substituted idealised value, `idealised.degenerate_offset` (the Fermi-level difference between Fermi–Dirac and Boltzmann statistics at `param.ngate_cm3`, with the effective density of states and band gap from the textbook file; 31 mV at 10²⁰ cm⁻³ with N_c = 2.8 × 10¹⁹ cm⁻³ and V_t at 298.15 K, the Fermi–Dirac minus the Boltzmann Fermi level at the same N_c, worked by hand in the test; the route through the committed n_i and E_g = 1.12 eV gives 27.9 mV. The page prints it only once #88 confirms N_c), and links the tunable that absorbs it, `param.dv_fb_v`. The process file's note is not quoted: its wording carries a banned hedge word.
- **Energy bands and the Fermi level.** Sources: Sze and Ng ch. 1 (textbook). Numbers: band gap (textbook, `data/render/display.toml`), the Fermi level of the body and of the gate relative to the intrinsic level by `idealised.boltzmann_fermi` from the committed dopings and `constants.vt_v` (idealised, labelled). Figure: two flat band diagrams side by side, the n⁺ poly gate and the p body of the nfet, with the Fermi level drawn at the computed position. Grounding asset: R1's band diagram frame at flat band once committed; the plain diagram until then. Gap section: Boltzmann statistics place the gate Fermi level inside the conduction band at 10²⁰ cm⁻³; the page states that this is where the simple formula stops holding, with the substituted `idealised.degenerate_offset` as the evidence. It also states the band-gap mismatch the renders plan records (Task R1a): the drawings use the textbook 1.12 eV at 300 K, while the simulation's intrinsic-density scaling (`src/gf180tcad/tcad/process.py` line 170) implies ≈ 1.16 eV; both are substituted, the second as an idealised value from the scaling constant.
- **The pn junction and its depletion region.** Sources: Sze and Ng ch. 2 (built-in potential, depletion approximation), Shockley 1949 (`lit-shockley`) for the diode law. Numbers: built-in potential and zero-bias depletion width of an idealised abrupt junction with this repo's source/drain peak and body doping (`idealised.built_in_potential`, `idealised.depletion_width`, labelled idealised); the junction depth `param.xj_um`. Figure: the abrupt-junction charge, field and potential panels, computed from those inputs. Grounding asset: the 2D cell's source/body junction in `figures.cross_section(highlight="junction")`; R2 later. Gap section: the 2D cell's source and drain are an analytic profile with a lateral straggle (`stack.py` docstring), not an abrupt step.
- **The parts of a transistor.** An orientation explanation (docs-writing, page types): the whole cell first, then one section per part. Numbers: drawn gate length and width of a committed 2D cell (`cv.meta.json` `l_um`, `geometry.w_um`), `meshed_t_ox_nm`, `poly_um`, `xj_um`, `node_count`. Figure: the master cross-section with numbered callouts equal to the page's sections (gate, oxide, source, drain, body or n-well, contacts from `cv.meta.json` `contacts`), from the one model; once renders plan Task R0 commits a mesh window, the mesh figure of that job beside it. Grounding asset: the calibrated nfet `w10p0_l0p70` cell; R2 later. A public photo of a GF180MCU die or cross-section with a stated licence is searched for in Task E2 (docs-writing, pictures rule 3); if none is found, the plain diagram ships and the wanted photo is listed in the PR body and filed as an issue. A section "Lightly doped drain" explains what an LDD is for (a lower-doped extension that lowers the field at the drain edge; Sze and Ng ch. 6, to be fetched before use) and grounds it in the card's bias-dependent overlap capacitances `param.cgsl_f_per_m` and `param.cgdl_f_per_m` (the process file's notes: "bias-dependent gate-source overlap (LDD) capacitance per width"). Gap section: the 2D cell has no spacers and no LDD (`stack.py` line 26) and no shallow trench isolation (lines 38–39: its sides are zero-flux boundaries); the pfet's body is the n-well, uniformly doped.
- **Gate oxide and poly-silicon.** Sources: Sze and Ng ch. 4 (the MIS capacitor; to be fetched before use), the BSIM4 manual (`lit-bsim4`) for TOXE, TOXP and NGATE. Numbers: `param.epsrox`, `param.toxe_nm`, `param.toxp_nm`, the calibrated `stack.t_ox_nm`, `param.ngate_cm3`, `stack.poly_um`, and the oxide capacitance per area `derive.oxide_capacitance` checked against the calibration result's `cox_check`. Figure: the 1D stack with oxide and poly highlighted, exaggeration statement generated. Gap section: the calibrated oxide is thicker than TOXE; the page says what that thickness stands for (the charge-centroid allowance of `[centroid_allowance]` and poly depletion) and links the calibration page.

### Tier 2: the MOS capacitor

| Page | Question |
|---|---|
| `mos-capacitor.md` | What is a MOS capacitor, and why does this project simulate it first? |
| `accumulation-depletion-inversion.md` | What happens under the gate as the gate voltage sweeps? |
| `cv-curve.md` | What sets each part of the C–V curve? |
| `calibration.md` | What does the calibration change, and what does it leave alone? |

- **The MOS capacitor.** Numbers: the committed 1D stack (`per_area.meta.json` `stack.*`), the oxide capacitance per area (`cox_check.c_ox_ff_per_um2` of the calibration result, and `derive.oxide_capacitance` from the stack as a cross-check printed beside it), the SPICE Cgg plateaus `metrics.cgg_acc_ff` and `metrics.cgg_inv_ff`. Figure: the calibrated nfet 1D C–V (`per_area.csv`) against the SPICE Cgg–Vg, read by the readers docgen already uses (no copy). Grounding asset: the committed calibrated 1D curves; R1 poster later.
- **Accumulation, depletion and inversion.** Numbers: flat-band and threshold voltages of the idealised stack (`idealised.flat_band`, `idealised.threshold`, labelled idealised, from the committed `n_ch_cm3`, `t_ox_nm`, `ngate_cm3`), and the voltages where the committed curve crosses each region (from the calibration result's `tcad_crossings` and `spice_regions`). Figure: the committed calibrated C–V with the three regions shaded at those crossings, plus one band-diagram panel per region of the idealised stack (depletion approximation). Grounding asset: renders plan R1 (the C–V sweep animation with band bending), embedded with its poster when committed; this page is its home. Gap section: the idealised panels use the depletion approximation; the TCAD solves Poisson–Boltzmann (`per_area.meta.json` `method` is `"qs"`, the quasi-static Poisson–Boltzmann solve of `src/gf180tcad/tcad/moscap1d.py` line 17), and R1's profiles (renders plan Task R1b) show the solved bands.
- **What sets each part of the C–V curve.** Numbers: start and calibrated tunables (`t_ox_eff_nm`, `n_ch_cm3`, `dv_fb_v`) from the process file and `calibration/<device>.json`; the plateau errors from the calibration result. Figure: start and calibrated curves against SPICE, each part (accumulation plateau, depletion slope, inversion plateau, position on the voltage axis) labelled with the parameter that sets it. Sources: Sze and Ng ch. 4 and the MOS textbook added in E0 (quasi-static and high-frequency curves; both to be fetched before use). Gap section: the TCAD curve is quasi-static and the SPICE curve is BSIM4's charge model at the sweep's frequency; the pfet 1D curve is Disagree (`cv-agreement-mismatch`), with the cause and evidence stated there.
- **What the calibration changes.** Numbers: bounds, start and final values of the three tunables (`calibration/<device>.result.json` `bounds`, `optimiser.x0`; `calibration/<device>.json`), the evaluation count `nfev`, the verdicts per geometry. Tables, one row per tunable, generated by `explain` from the result file and included from `docs/_generated/explained/`: "Start and final" (tunable, unit, start, final) and "Bounds" (tunable, unit, lower, upper). Figure: renders plan R3 when committed; until then the start and final curves of the previous page, reused. Gap section: calibration fits three of the eight budgeted parameters in 1D; the 2D validation cells are Disagree (`cv-agreement-validation`).

### Tier 3: the MOSFET

| Page | Question |
|---|---|
| `channel-and-threshold.md` | How does the gate make a channel, and what is the threshold voltage? |
| `body-effect.md` | Why does the body voltage move the threshold? |
| `short-channel-effects.md` | Why do short transistors leak more and turn on earlier? |
| `saturation.md` | Why does the drain current stop growing with drain voltage? |

These pages are grounded in the committed SPICE reference, which exists for every geometry, and gain the TCAD MOSFET results when Phase 3 commits them (the hook in Task E5).

- **The channel and the threshold voltage.** Numbers: `metrics.vt_lin_maxgm`, `vt_lin_cc`, `ss_mv_per_dec` of the nfet and pfet Lmin geometries; `param.vth0_v` of the card. Figure: `idvg_lin.csv` on linear and log axes for one geometry with the max-gm threshold marked. Sources: Sze and Ng ch. 6 and the MOS textbook (both to be fetched before use).
- **The body effect.** Numbers: `metrics.body_effect_v`; `param.k1_sqrt_v`. Figure: `idvg_lin.csv` rows at each committed `vb`.
- **Short-channel effects.** Numbers: `metrics.vt_lin_maxgm` and `dibl_mv_per_v` across the five `W10` geometries (`w10p0_l0p60`, `w10p0_l0p70`, `w10p0_l1p00`, `w10p0_l2p00`, `w10p0_l10p00`; `w1p6_l0p70` has a different width and is left out of the L trend). Figure: Vt against L and DIBL against L from the five `W10` `metrics.json` files, with the five-corner envelope from `results/spice/envelope.json`.
- **Saturation.** Numbers: `metrics.idsat_ua_per_um`, `gds_at_5v_s`. Figure: `idvd.csv` for the committed `vg` steps. Sources: Caughey and Thomas (`lit-caughey`) for velocity saturation.
- Gap sections: the curves are the PDK's SPICE models; the repo's TCAD MOSFET has no committed result, stated once per page with a link to the roadmap and #68.

### Glossary integration

- Each concept is defined once, in `docs/glossary.md`, in plain words, at most 80 words (`test_glossary_definitions_short`), the first sentence spelling out an acronym, ending with a link to the explainer section that explains it (the authoritative plain-words statement). A term already in the glossary (the list in the repo facts) is reused, not redefined; where its definition is written for an expert (for example "poly depletion"), the explainer task adds a plain first sentence and keeps the rest, as a content change labelled as such.
- Each page links a glossary term with `{term}` on its first prose use, never in a heading, a table header, a quotation or link text (writing-sourced-docs, links and terms). `test_every_term_is_defined` already fails on an undefined `{term}`; Sphinx `-W` fails on a duplicate glossary entry.
- No invented terms (spec §16, directive 5): every new entry is standard in the field and cites the textbook section it comes from, or describes in ordinary words a thing this repo does.

## Open questions for the owner

1. **Placement.** The plan puts "How it works" first in the top-level toctree, before Reproduce, because it is the one section that needs no prior knowledge. The alternative is last, before the roadmap. Default if no answer: first.
2. **The reader.** The plan writes for someone who knows basic circuits and no semiconductor physics (Decisions). If the intended reader is a chip designer who knows the transistor from the circuit side, Tier 1 shrinks to two pages. Default if no answer: the newcomer.
3. **Tier 3 timing.** The plan writes the MOSFET pages now from the SPICE reference and extends them with each MOSFET phase's results (Decisions). The alternative is to write them only when Phase 3 commits its first result. Default if no answer: now.

## Review Focus

- **Docs updated in the same PR (2026-10-27).** Every review checks that the PR updated the pages it affects (`docs/index.md` sections sentence and toctree, README Status if it lists sections, this plan's checkboxes, the glossary, the roadmap line, the limitations index if a gap moved) at the same time; a PR whose docs lag is "needs fixes" (`CONTRIBUTING.md`, PR checklist).
- **Review by use, first.** The dispatcher (not the author) writes the brief from docs-writing `references/review.md`: "Review `docs/explained/<pages>` as a newcomer who knows basic circuits and no semiconductor physics, reading on a phone." The reviewer is given the 400 px light and dark screenshots of every page (headless Chrome, `CONTRIBUTING.md`) and the SVGs, and reads the section from its landing page with nothing but the rendered pages. It returns one row per section: could I follow it from the figure and the paragraph beside it? what did I guess? what did I look for and not find? which word did I not know? Every stop is a finding.
- **Audit, second** (writing-sourced-docs review protocol). At least three numbers per page traced from the rendered value to the registry entry and its committed file or textbook entry; every "idealised" value recomputed by hand from its stated inputs; every figure described in words before it is judged (does the highlight sit on the page's subject? is the look-alike muted? does the exaggeration statement match the model's factors?); every claim marked committed file, textbook (with chapter) or without a source. Findings as `file:line — severity — what is wrong — what the source says`.
- **Hunt for shortcuts**, in so many words: a number typed by hand; a figure narrated in the text; the same overview reused without its part highlighted; a hedge or future promise; a term not in the glossary; a textbook value presented as this repo's; an idealised value presented as a result; a figure with no dark twin; a table that scrolls at 400 px.
- **No provenance moved.** `git diff --stat` touches no `results/**` and no hashed `src/gf180tcad/tcad/**`; `test_committed_tcad_provenance_current` green.

---

### Task E0: the section, the number registry, the figure module and the first page

**Context.** One PR: the section skeleton, the machinery and the first page, so the section never exists empty (docs-writing: "Do not build empty sections for types that have no pages yet"). The first page is `silicon-and-carriers.md`, the easiest and most visible: textbook statements plus committed dopings and one figure drawn with the existing `plots.Panel` log axis.

**Files:**
- `docs/explained/index.md` (landing: one line per page, "[Silicon, doping and carriers](silicon-and-carriers.md): what electrons, holes and dopants are, with this process's numbers"), `docs/explained/silicon-and-carriers.md`;
- `docs/index.md` (toctree gains `explained/index` as its first entry; "four sections" becomes "five sections", with one line naming the explainer section), README.md if it lists the sections;
- `src/gf180tcad/explain/__init__.py`, `numbers.py` (`Number(name, kind, source, key, unit, digits, formula=None, inputs=())`, `REGISTRY`, `value(name)`, `substitutions()`), `idealised.py` (closed table, pure numpy, each function with a docstring naming its textbook equation: `mass_action`, `boltzmann_fermi`; later tasks add `built_in_potential`, `depletion_width`, `flat_band`, `threshold`), `model.py` (`device(device, params, geometry=None) -> Device`, reading the 1D stack now and the 2D cell from E1), `figures.py` (`STYLE`, `PALETTES = {"light": …, "dark": …}`, `doping_profile(model)`, `write_all(out_dir)` writing every figure in both palettes), `src/gf180tcad/quantity.py` (the readers, see Decisions; extended rather than created if R1a has merged first);
- `src/gf180tcad/docgen.py` (`generate()` calls `explain.figures.write_all(out / "explained")`; nothing else changes in E0), `src/gf180tcad/plots.py` (the `size` parameter of `figure_svg`, default unchanged; the existing generated tree is built before and after and diffed, empty);
- `docs/conf.py` (after the `sys.path.insert(0, str(_root / "src"))` of line 206, which puts `src/` on the path: `myst_substitutions.update(explain.numbers.substitutions())`; a key clash with `_TOOLS` raises);
- `data/explain/textbook.toml` (only values a page of E0 needs, each with `source`, `unit`);
- `docs/limitations/literature.md` (the textbook heading, Decisions);
- `docs/glossary.md` (electron, hole, dopant, donor, acceptor, intrinsic carrier density, majority carrier, minority carrier: each at most 80 words, plain words first, ending "See {ref}`<explainer anchor>`");
- `tests/test_explained.py`: `::test_substitutions_defined` (every `{{ x_* }}` on a page is in the registry), `::test_every_registered_number_is_used`, `::test_sources_exist`, `::test_textbook_entries_cite_literature` (every `source` names an anchor that exists in `literature.md`), `::test_no_textbook_value_twice`, `::test_derive_against_hand_values` (each formula against a value worked by hand in the test's docstring), `::test_no_bare_numbers` (with a positive control), `::test_figure_code_has_no_numeric_literals`, `::test_figures_have_dark_twins` (every `-light.svg` has a `-dark.svg` and every page embeds both), `::test_figures_legible_at_400px`, `::test_explained_pages_meet_every_cap` (`tools/measure_docs.py` and `tools/docs_lint.py --no-front-matter` report nothing for `docs/explained/**`, apart from the two finding kinds the house decision on citations does not count), `::test_explained_pages_are_explanations` (each page has at most seven `##` headings, no numbered list at line start, a "Where this repo's results differ" heading, and opens with a figure), `::test_explain_in_no_generator_closure` (no module in any hashed closure imports `gf180tcad.explain`: the TCAD entry points of `gf180tcad.tcad` (and `generators.json` once Charon B0 lands), the SPICE reference's `gf180tcad.reference.GENERATOR_MODULES` (`reference.py` lines 77–94: `gf180tcad`, `io`, `metrics`, `devices`, `layout`, `sandbox`, `specwindow`, `pdk`, `reference`, `spice.*`), and the render closure (`the `shared_modules` key of the `renders` section of `generators.json`` and the scene modules, once R2b lands)), `::test_no_formula_twice`, `::test_landing_lists_every_page` (the landing page and the toctree name every file in `docs/explained/`), `::test_explain_runs_with_the_docs_group_only` (in a fresh subprocess, `sys.modules` entries for `gdsfactory`, `gplugins`, `shapely`, `gf180mcu` and `devsim` set to `None` before the import, so any import of them raises; then `import gf180tcad.explain` and `explain.figures.write_all(tmp_path)` must succeed);
- `tests/test_docgen.py::test_svg_deterministic` (extended to one explainer figure, both palettes), `::test_docs_build_offline` (unchanged; covers the new section).

- [x] **Step 1: Verify the sources.** Fetch the Sze and Ng table of contents for the 3rd edition and record the chapter numbers and titles the pages cite (ch. 1, 2, 4, 6); fetch each candidate MOS textbook's publisher or Crossref record and table of contents; add the verified ones to `literature.md` with descriptive inline links (no footnotes). Log every fetch (URL, HTTP status, date) in the PR body.
- [x] **Step 2: Write the tests first.** Run `uv run --locked pytest -rs -v -m "not sandbox" -p no:cacheprovider tests/test_explained.py > tmp/e0-tests-red.log 2>&1`; they FAIL. Commit.
- [x] **Step 3: Implement** `quantity`, `numbers`, `idealised`, `model`, `figures`; the `plots.figure_svg` size parameter with its byte-identity proof (`tmp/e0-generated-before/`, `tmp/e0-generated-after/`, `diff -r` logged to `tmp/e0-generated-diff.log`, empty). Commit per module; push after each few.
- [x] **Step 4: Write the page** from `assets/templates/explanation.md`: the scope sentences (question, reader, what it leaves out: bands, which the next page covers), the stack figure with the body highlighted, sections "Atoms and bonds" (no numbers), "Electrons and holes", "Dopants", "How many carriers", "Where this repo's results differ". Every number by substitution. Run `uv run --no-project python -I tools/measure_docs.py docs/explained/*.md` and `uv run --no-project python -I tools/docs_lint.py --no-front-matter docs/explained/*.md`, logs in `tmp/`; fix every finding.
- [x] **Step 5: Build and look.** `uv run --locked --group docs sphinx-build -W -b html docs tmp/docs-html > tmp/e0-sphinx.log 2>&1`; screenshots at 400 px and 1280 px, light and dark (Furo's theme switch, or `prefers-color-scheme` by Chrome's `--force-dark-mode`), under `tmp/shots/`; attach to the PR.
- [x] **Step 6: Full test run** (`uv run --locked pytest -rs -v -m "not sandbox" -p no:cacheprovider > tmp/e0-tests.log 2>&1`), lower `tests/doc_measure_baseline.json` if counts fell. PR; review by use, then audit; fix; merge.

**Provenance impact.** None: no file under `results/` or `src/gf180tcad/tcad/` changes; `gf180tcad.explain` and `gf180tcad.quantity` are in no closure (tested). **Host:** host only, no Docker. **Calendar:** 1.5–2 days.

**As built (E0, PR for branch `task/p5-e0-explainer-base`).**

- Sources: Sze and Ng's chapter titles (ch. 1, 2, 4, 6, appendices G and H) and Taur and Ning's
  3rd edition (doi:10.1017/9781108847087, its chapter titles) were read from Crossref and added
  to `literature.md` (anchor `lit-taur`). Tsividis and McAndrew and Pierret returned no Crossref
  record and are not cited.
- `gf180tcad.quantity` is used as merged in PR #89 (the TOML and JSON selectors); E0 needed no
  new reader, so the module is unchanged.
- `plots.figure_svg` is unchanged: the figure labels its regions on the plot, which
  `plots.Panel` cannot draw, so `explain.figures` draws with `plots.RC` and `plots.METADATA`
  directly. The before/after `docs/_generated` diff is empty (`tmp/e0-generated-diff.log`).
- `data/explain/textbook.toml` is not created: E0 prints no textbook value. N_c is in
  `data/render/display.toml` and stays off the page until #88 confirms it. `numbers.citation`
  reads either file's `sources` table (tested with an entry of the test's own).
- `idealised.degenerate_offset` lands in E0 with its hand-value test. It measures both Fermi
  levels from the conduction-band edge with N_c only: 31 mV at 10²⁰ cm⁻³ and V_t at 298.15 K.
  The plan's earlier "≈ 37 mV" is not reproduced; the route through the committed n_i and
  E_g = 1.12 eV gives 27.9 mV (PR #95 review). The page prints it since #98 (below), and
  the process-file note's "about 40 mV" is #96.
- The page prints `constants.n_i300_cm3` with its two sources on the literature page (#97). It
  leaves out every fact without a checked source (#99).
- #99, sourced parts: silicon's atom density, from the Ioffe archive's basic parameters. Also
  the resistivity against doping, from Wikipedia "Electron mobility" and its majority-carrier fit.
  Wikipedia cites the fit's 10¹⁸ cm⁻³-and-up range to Anderson and Anderson 2005, and its
  parameters to Caughey and Thomas. Both are entries of
  [`data/explain/textbook.toml`](../../../data/explain/textbook.toml), used on the silicon page.
  Pure silicon's resistivity uses the simulations' committed n_i and constant mobilities.
  The page says the TCAD mobility has no doping dependence (review of #228).
  The public GF180MCU PDK documents name no dopant species, so the page names none (#99 comment).
- Glossary entries "gate oxide", "poly-silicon" and "n-well" land in E0 (planned for E1),
  because the first page uses them. The gate, the body, the source and the drain get one plain
  clause on the page instead: as glossary terms the link checkers would match every use of
  these common words site-wide ("Source:" on every API page).
- Unit conversions in `explain/model.py` sit in a `UNITS` table, which the number-literal scan
  exempts beside `STYLE`. The oxide is drawn ×5 (`STYLE["scales"]`).
- The HTML link checker blanks the journal name "Electron Devices" before matching terms, so
  the glossary term "electron" is not read in "IEEE Trans. Electron Devices".
- The figure shows no distance ticks left of the silicon surface, where the drawing is stretched.
- Decisions left open by the plan took its defaults: the section is first in the toctree, the
  reader is the newcomer, and Tier 3 is to be written from SPICE.

### Task E1: the rest of Tier 1

**Files:** `docs/explained/{bands-and-fermi-level,pn-junction,transistor-parts,oxide-and-poly}.md`; `explain/idealised.py` (`built_in_potential`, `depletion_width`, `degenerate_offset`; the oxide capacitance C_ox = ε_ox·ε_0/t_ox is `gf180tcad.derive.oxide_capacitance`, added by renders Task R1a, and E1 imports it from there, because `test_no_formula_twice` fails on a second copy), `explain/model.py` (the 2D cell from `cv.meta.json`, the process file and `moscap1d.POLY_UM`/`BODY_UM` only, as the Architecture says; never `gf180tcad.tcad.stack`), `explain/figures.py` (`band_flat`, `junction_panels`, `cross_section`); `data/render/display.toml` or `data/explain/textbook.toml` (band gap, per Decisions); `docs/glossary.md` (conduction band, valence band, band gap, Fermi level, pn junction, well, gate oxide, polysilicon); `docs/explained/index.md`; `tests/test_explained.py` (the new derive hand values; `::test_cross_section_matches_cell`, every drawn dimension equals the model's before its stated scale factor).

- [x] **Step 1:** tests first (FAIL), then `idealised` and figures, committed per function.
- [x] **Step 2:** the photo search for `transistor-parts.md` (public GF180MCU die photos or cross-sections with a stated licence; record URL, licence, date in the PR body). Use one only with a licence that allows it; otherwise list it as a wanted photo in the PR body and file an issue.
- [x] **Step 3:** the four pages, each with its highlighted view of the one model; lint, measure, build, screenshots as in E0.
- [ ] **Step 4:** PR (one PR, or two if the review is long: bands and junction, then parts and oxide); review by use, audit; merge. (As built: three PRs, #101, #103 and the E1b-2 PR.)

E1 ships in two PRs. E1a (branch `task/p5-e1-explainer-oxide`) is `oxide-and-poly.md` with
the PR #95 re-review nits; E1b is the other three pages, with Steps 1–4 above for them.

- [x] **E1a Step 1:** tests first (red commits `1df9d80`, `31a16ca`), then the registry entries
  and `figures.stack_1d`, committed per unit.
- [x] **E1a Step 2:** `docs/explained/oxide-and-poly.md`, opening with the stack view (gate and
  oxide highlighted, body muted); lint, measure, build, screenshots as in E0.
- [x] **E1a Step 3:** PR #101; review by use, audit; merged (`12c9cc4`).

**As built (E1a).**

- C_ox is `gf180tcad.derive.oxide_capacitance`, registered as two `idealised` entries (TOXE and
  the calibrated thickness). A test holds the calibrated one equal to the calibration result's
  `cox_check.c_ox_ff_per_um2`, which the page also prints, with the PDK range from the same file.
- `explain.idealised` is unchanged: the oxide page needs no formula of its own.
- `figures.stack_1d(model, highlight, palette)` draws the stack as labelled layers with no
  distance axis, because the oxide is stretched (×5, `STYLE["scales"]`); each layer prints its
  true thickness. `figures._edges` became the public `stack_extents`, which the test checks
  against the model's thicknesses and scales.
- No glossary entry is added. TOXE, TOXP and the charge centroid get a plain clause on the page:
  as glossary terms the link checker would demand a link on the six other pages that name them.
  The gate oxide and poly-silicon entries now point to the new page.
- `format_value` prints a pure number (EPSROX) with no trailing space.
- The silicon page's nits: five parts; the gate-voltage shift printed as `x_dv_fb_nfet_cal`; the
  captions say the values are fitted to the SPICE model.

E1b ships in two PRs as well. E1b-1 (branch `task/p5-e1b-explainer-pages`) is
`bands-and-fermi-level.md`; E1b-2 is `pn-junction.md` and `transistor-parts.md`, which share the
2D cell of the model and the photo search of Step 2.

- [x] **E1b-1 Step 1:** tests first (red commit `e716ddc`), then the registry entries,
  `figures.band_levels`, `figures.band_flat` and the `bands-stack` view, committed per unit.
- [x] **E1b-1 Step 2:** `docs/explained/bands-and-fermi-level.md`, opening with the stack view
  (gate and body highlighted, oxide muted), then the flat band diagram; the four glossary terms;
  lint, measure, build, screenshots as in E0.
- [ ] **E1b-1 Step 3:** PR; review by use, audit; merge.
- [x] **E1b-2 Step 1:** tests first (red commit `b3f4890`), then `idealised.built_in_potential`,
  `depletion_width` and `abrupt_junction`, `model.cell`, `figures.cell_extents`, `cross_section`
  and `junction_panels`, committed per unit.
- [x] **E1b-2 Step 2:** the photo search (below); the PDK's plan-view drawing is used, and the
  wanted photo is #104.
- [x] **E1b-2 Step 3:** `pn-junction.md` (opening with the cell, its junctions highlighted) and
  `transistor-parts.md` (opening with the labelled cell); the glossary term; lint, measure, build,
  screenshots.
- [ ] **E1b-2 Step 4:** PR; review by use, audit; merge.

**As built (E1b-1).**

- The band gap has its one home in `data/render/display.toml` (`silicon.band_gap_ev`). Its source
  now names the Ioffe archive page that was read (new literature entry `lit-ioffe`, an archived
  copy of 2026-10-09: "Energy gap 1.12 eV" at 300 K) beside Sze and Ng's appendix G, which #88
  has not confirmed. No page uses N_c or N_v.
- `explain.idealised` is unchanged. Both Fermi levels are `boltzmann_fermi` entries; the body's
  is printed as a distance below the middle of the gap (`factor` −1).
- `figures.band_flat` places zero at the middle of the gap, taken as the intrinsic level, and the
  band edges at ±E_g/2. The page states that the intrinsic level lies close to the middle
  (Sze and Ng ch. 1).
- The plan's second band-gap value (≈ 1.16 eV implied by the n_i scaling of
  `gf180tcad.tcad.process.Constants`) is left out: its activation temperature is a code constant,
  not a committed data file, so no registry entry can read it, and its source (Misiakos and
  Tsamakis 1993) is not on the literature page. #97 settles it. The page says the simulations read
  n_i and no band gap.
- #98: the gap section prints `idealised.degenerate_offset` at the nfet gate doping
  (`degenerate_gate_nfet`), with N_c scaled from its 300 K display value to the committed
  temperature by `idealised.dos_at_temperature` (`nc_si_tcad`), and draws it against the
  electron density (`silicon-degenerate`).
- New glossary terms make their first uses elsewhere links: the Boltzmann statistics entry, the
  limitations item on the poly gate, the render manifest page and the `gf180tcad.derive` module
  docstring (a docstring change; no render is committed, so nothing is restamped).
- The two "300 K" mentions carry `number-ok` (the temperature of the cited value).
- Review of #103: Boltzmann statistics get the plain clause of Sze and Ng ch. 1 (holds while the
  Fermi level stays several times a carrier's heat energy from the band edges); the flat-band
  caption names the card's gate doping, the fitted body doping and the idealised level; a
  highlighted silicon layer of `stack_1d` takes its majority carrier's colour.

**As built (E1b-2).**

- `model.cell(device, params, geometry, *, scales, drawn)` reads the committed `cv.meta.json`
  (gate length and width, `meshed_t_ox_nm`, `sd_peak_cm3`, the calibrated `n_ch_cm3`, `contacts`),
  the process file (`xj_um`, `ngate_cm3`) and the 1D meta's `stack` (`poly_um`, `body_um`, the same
  values as `moscap1d.POLY_UM` and `BODY_UM`, read from a committed file instead of imported).
  No `gf180tcad.explain` module imports `gf180tcad.tcad`
  (`test_explain_imports_nothing_from_tcad`; both review mutations in `model.py` fail it).
- The lateral width of the source and drain has no committed source until renders Task R0: it is
  `STYLE["drawn_um"]`, and `model.exaggeration(scales, drawn)` names it ("Source and drain width
  chosen for the drawing, not to scale"), and the cell captions call it a project choice. The callouts are labels on the parts (pictures rule 6), not numbers,
  because a digit in a heading fails `test_no_bare_numbers`.
- `idealised.abrupt_junction` gives the charge, field and potential of the depletion
  approximation; `junction_panels` draws them on a log charge axis, where the n side's charge,
  a layer 0.1 nm thin, is a vertical line at the junction, drawn wider than the junction line
  and above it. The axis label names its sides (source < 0 < body). `vt_tcad`, `eps_si_tcad`, `q_tcad` and
  `eps0_tcad` are committed constants, inputs of `vbi_nfet` and `w_dep_nfet`.
- Photo search (2026-10-28): the Crowd Supply die photo of a GF180MCU shuttle chip states no
  licence, and its Silicon Prawn page answers 403. No cross-section photo turned up. The page uses
  the design manual's PMOS matched-pair drawing (`google/gf180mcu-pdk` at `de3240d7`,
  Apache-2.0), committed with its source, author and licence beside it
  (`docs/explained/images/*.licence.txt`). The wanted photo was #104.
- Die photo (#104, 2026-11-03): the owner confirmed the Silicon Prawn images and the die photos
  in the wafer.space Crowd Supply updates are CC BY. [`transistor-parts.md`](../../explained/transistor-parts.md) shows the OpenFASoC
  `mpw18h1` analog front-end die from the Crowd Supply OpenFASoC update
  ([`gf180mcu-afe-die-photo.jpg`](../../explained/images/gf180mcu-afe-die-photo.jpg), 1265 x 741 px, copied unchanged) below the cross-section,
  with [its licence note](../../explained/images/gf180mcu-afe-die-photo.jpg.licence.txt). The page cites it with `{numref}`; [`docs/_ext/theme_figures.py`](../../_ext/theme_figures.py) (#140) numbers the figures. Silicon Prawn still answered 403 (Cloudflare challenge), so the caption
  links it as the full-resolution source and credits wafer.space. No readable source names the
  photographer (the update, its source post, the tapeout README); recording the name from the
  Silicon Prawn page is #122. A photo has no dark twin: it reads the same on both themes.
  `test_every_copied_image_has_a_licence_note` and `test_every_copied_image_is_on_a_page` ([`tests/test_explained.py`](../../../tests/test_explained.py)) hold
  [`docs/explained/images/`](../../explained/images) to its notes. The chip is from the efabless `mpw18h1` shuttle (the
  Silicon Prawn path), not from a wafer.space run, so the caption does not say it is.
- The glossary gains "pn junction" only. "Well" is not an entry: the link checkers would demand a
  link at every use of the common word, so the pages use the existing `n-well` and name the
  PDK's LVPWELL layer. "Gate oxide" and "poly-silicon" landed in E0 (#99 comment).
- The LDD section states only what the BSIM4.5.0 manual (§7.1, §7.5.2) and the card give: the
  bias-dependent overlap capacitance with the lightly doped region, CGDL. What an LDD is for is
  left out (#99 comment).
- Taur and Ning is cited by chapter number (ch. 2, 4 and 5), read from the Crossref chapter
  records (`10.1017/9781108847087.005`, `.007`, `.008`).

**Exit criteria.** The four pages are on `main` and in the landing page and toctree; every number on them is a substitution (`test_no_bare_numbers` green); each opens with its highlighted view of the one model, in both themes; the eight new glossary terms are defined and linked on first use; the docs tools report nothing for `docs/explained/**`; the photo search result (used, or filed as a wanted photo with its issue number) is in the PR body; the review by use has no open stop.

**Provenance impact.** None (as E0). **Calendar:** 2–3 days.

### Task E2: Tier 2, the MOS capacitor

**Files:** `src/gf180tcad/docgen.py` and `src/gf180tcad/explain/data.py` (the 1D and SPICE curve readers that docgen's `_tcad_total` and `_spice_cv` use move to `gf180tcad.explain.data`, with docgen importing them: never into a hashed module (Global Constraints, "No provenance change"); a refactor that changes no generated byte, proven by building `docs/_generated/` before and after and diffing the trees, `tmp/e2-generated-diff.log` empty); `docs/explained/{mos-capacitor,accumulation-depletion-inversion,cv-curve,calibration}.md`; `explain/idealised.py` (`flat_band`, `threshold`), `explain/figures.py` (`cv_regions`, `cv_parts`, `band_regimes`), `explain/numbers.py` (entries reading `calibration/<device>.result.json` and `.json`, `per_area.csv`, `metrics.json`); `docs/glossary.md` (accumulation, depletion, inversion, flat band); `tests/test_explained.py::test_regions_follow_the_committed_crossings` (the shaded region edges equal the result file's values), `::test_calibration_table_from_result_file`.

- [ ] **Step 1:** tests first; implementation; pages; lint, measure, build, screenshots.
- [ ] **Step 2:** the gap sections link `cv-agreement-mismatch` and `cv-agreement-validation` and state the pfet 1D and 2D nfet verdicts as the committed result files give them, read by substitution so a new verdict changes the sentence (a verdict substitution reads `verdicts` from the result or validation file, never a typed word).
- [ ] **Step 3:** PR; review by use, audit; merge.

E2 ships one page per PR. E2a (branch `task/p5-e2-explainer`) is `mos-capacitor.md` with the
docgen reader move and the verdict words; E2b to E2d are the other three pages.

- [x] **E2a Step 1:** tests first (red commit `763ac3d`); `explain.data`, the docgen import, the
  registry entries and words, the `moscap-cell` and `moscap-cv` figures; the page; lint, measure,
  build, screenshots.
- [x] **E2a Step 2:** the gap section states the 1D nfet and pfet verdicts by substitution and
  every committed 2D verdict in a generated table, linking `cv-agreement-windows`,
  `cv-agreement-mismatch`, `cv-agreement-validation` and `cv-agreement-metric`.
- [x] **E2a Step 3:** PR #115; review by use, audit; merged (97d743a).
- [x] **E2b Step 1:** tests first (red commit `9067d6b`); the idealised formulas, the registry
  entries and words, the `cv-regions` and `band-regimes` figures; the page
  `accumulation-depletion-inversion.md`; the four glossary entries with first-use links across
  the site; lint, measure, build, screenshots.
- [x] **E2b Step 2:** the gap section states the crossing verdicts at `w10p0_l10p00`, the pfet 1D
  verdict and the 2D Disagree clause by substitution, linking `cv-agreement-metric`,
  `cv-agreement-mismatch` and `cv-agreement-validation`.
- [x] **E2b Step 3:** PR #117; review by use, audit; merged (1c06186).
- [x] **E2c Step 1:** tests first (red commit `d6a0893`); the registry entries (start values
  from the result file's `start`, the fit's crossing shifts and depletion error at
  `w10p0_l10p00`), the `cv-parts` figure; the page `cv-curve.md`; the landing page's tier
  headings; lint, measure, build, screenshots.
- [x] **E2c Step 2:** the gap section states the 1D nfet and pfet verdicts and the 2D Disagree
  clause by substitution, linking `cv-agreement-deviation`, `cv-agreement-mismatch` and
  `cv-agreement-validation`.
- [x] **E2c Step 3:** PR #118; review by use, audit; merged (73abcf3).
- [x] **E2d Step 1:** tests first (red commit `467cb69`); the fit, limit-kind, corner-spread and
  fit-verdict tables and the bound-hit sentence in `explain.numbers`, the budget and evaluation
  counts, the `calibration-limits` figure; the page `calibration.md`; the glossary entry
  "least-squares fit"; lint, measure, build, screenshots.
- [x] **E2d Step 2:** the gap section states every fit geometry's verdict in a generated table,
  the pfet 1D verdict and the 2D Disagree clause by substitution, linking `cv-agreement-mismatch`
  and `cv-agreement-validation`.
- [ ] **E2d Step 3:** PR; review by use, audit; merge.

**As built (E2a).**

- `gf180tcad.explain.data` holds `u_sorted`, `spice_columns`, `spice_cv`, `read_moscap` and
  `tcad_cgg`; docgen imports the first four names in place of its `_cols` and `_u_sorted` and its
  inline cv conversion. `docs/_generated/` built before and after is byte-identical
  (`tmp/e2-generated-diff.log` empty).
- Import guard (coordinator's decision, 2026-11-02): `explain.data` alone may import
  `gf180tcad.tcad.moscap1d` and `gf180tcad.tcad.process`, both standard-library only, for the 1D
  curve and the BSIM4 bookkeeping. `model.py`, `figures.py` and every other explain module import
  nothing from `gf180tcad.tcad`, and `tcad.stack` is forbidden everywhere.
  `test_explain_imports_nothing_from_tcad` is that allow-list (`TCAD_ALLOWED`), with positive
  controls for a forbidden module in `data.py` and an allowed reader elsewhere.
- The 1D verdicts are `numbers.WORDS` entries, read by key from the calibration result files
  (`numbers.word(name, root)`). A test edits a copy of the pfet result file and sees the
  page's sentence change.
- Review of PR #115: the 2D verdicts are `x_two_d_table`, every `two_d` entry with a verdict in
  `results/tcad/validation/*.json` (`numbers.two_d_cells`), and `x_two_d_disagree`, the checks
  the Disagree cells fail on, read from their `verdicts` (the `causes` lists do not name the
  check). Tests: every committed 2D verdict is a row; a new cell in a copied file adds one.
  Counts (`x_corner_count`, `x_fit_length_count`) come from `devices.CORNERS` and the result
  file. The C–V band has its own opaque colour per palette (`band`).
- The C–V figure is the nfet at `w10p0_l10p00`, the longest calibration gate, so the per-area
  stack dominates: the SPICE typical curve, the band of all the corners and the calibrated 1D
  curve through the card's overlap terms. The page cites BSIM4 §7.1 for the separate effective
  length and width of the capacitance model and for the overlap capacitance.
- No glossary entry is added: the page avoids the region names (accumulation, depletion,
  inversion, flat band), which land with `accumulation-depletion-inversion.md`. The MOSCAP entry
  points to the new page.

**As built (E2b).**

- `explain.idealised` gains `bulk_potential` (ψ_B), `flat_band` (the negated
  `built_in_potential` of the gate and body dopings), `threshold` (onset of strong inversion,
  ψ_s = 2ψ_B), `depletion_depth` and `surface_bending` (the depletion approximation under the
  oxide), all Sze and Ng ch. 4. The page prints V_FB and V_T of the calibrated nfet stack as
  idealised values; ψ_B equals the bands page's `fermi_body_nfet` (tested).
- The region shading is the calibration's own marks on the SPICE typical curve,
  `spice_regions.u_fb` and `u_t` of the nfet result file at `w10p0_l10p00`, read by the
  registry (`u_fb_l10`, `u_t_l10`); `test_regions_follow_the_committed_crossings` reads the
  spans of the drawn figure, and a second test moves the values and sees the spans move. The
  fixed fraction of u_fb is not printed: it is a code constant, linked as
  `calibrate.cv.FB_FRACTION`.
- The band panels show accumulation, flat band, depletion (surface at the middle of the gap,
  ψ_s = ψ_B) and inversion (ψ_s = 2ψ_B). The accumulation panel keeps the bands flat and draws
  the extra holes as a sheet of no thickness, a drawing choice outside the depletion
  approximation (which covers depletion and inversion only); the page says so and links the
  "differs" section, where the simulation's bands bend up a little. The hole and electron sheets
  are circles edged in the text colour beyond their band edge, so at 400 px the accumulation
  panel differs from the flat-band panel (`test_band_regimes_sheets_stand_apart_from_the_band_edges`).
- The idealised flat band, −V_t·ln(N_gate·N_A/n_i²), is the non-degenerate (Boltzmann) gate form,
  the same counting as the simulation; the page says so and links `explained-bands-differs`.
- `numbers.CHECKS`: both crossing checks are of one level definition, (C_min + C_acc)/2, which
  each curve, SPICE or simulated, takes from its own minimum and accumulation flat part
  (`calibrate.cv.crossings`); the page names it the halfway level and says each curve crosses its
  own. The start of inversion, (C_min + C_inv)/2 of the SPICE curve, is described without the
  word "halfway", so the two levels (both at the same voltage here) are not read as one. The
  words of `dv_dep` and `dv_inv` ("halfway-level crossing") differ only in their sides. `test_check_words_name_both_signs`
  now reads, for each device, the sign of u where each check is measured in the committed result
  file times the polarity, with a swapped-pair positive control. The MOS capacitor page links
  the dip and the halfway level.
- Glossary: accumulation, depletion, inversion, flat band. Their first uses are linked across
  the docs, in README.md (a glossary URL) and in docgen's check labels and Cox sentence.
- API pages: `docs/_ext/api_links.py` links the first use in the rendered docstrings, in page
  order (a `doctree-read` pass). No page has a sentence that only carries a link. The
  `explain.figures`, `tcad.process` and `meshcut.__main__` pages lost theirs. The `REGIMES`
  comment says "holes" again.

**As built (E2c).**

- The figure `cv-parts` is the nfet at `w10p0_l10p00`, the regions page's geometry: the SPICE
  typical curve, and the committed 1D curves at `start` and `calibrated` through the BSIM4
  bookkeeping (`figures.cv_curves`, the readers of `explain.data`). The labels
  (`figures.CV_PARTS`) name the oxide thickness at both flat parts (with the gate doping at the
  inversion one, poly depletion), the body doping at the dip, pointing at the result file's
  `spice_regions.u_min` and `c_min`, and the voltage shift on an arrow centred on the SPICE
  curve's falling-side crossing, `spice_regions.u_dep`, with one head towards more positive
  gate voltage (review of #118; tested). The arrow's length is a drawing choice (the fitted
  shift is about one per cent of the axis); the caption and page say so.
- The start values are the result file's `start` table, tested equal to the process file's
  values; the fitted ones are its `values`, tested equal to the calibration file. The page
  prints the idealised Cox of the start and fitted thickness, the plateau errors, the
  crossing shifts (simulated minus SPICE) and the depletion error, which enters no verdict.
- Review of #118: the page prints the SPICE minimum and says the fitted dip is deeper and the
  start dip shallower (tested from the committed curves); the sentences on how each curve is
  made sit in the fit section, with no quasi-static contrast (BSIM4's AC non-quasi-static model
  is off unless the card sets ACNQSMOD, manual ch. 8 and appendix A, and the card is not read
  here). Numbers broke from their units at 400 px on every explainer page; fixed site-wide in
  the PR for issue #119: {repo}`src/gf180tcad/explain/numbers.py` `format_value` joins value and unit with U+00A0 and puts
  U+2060 after the slash of a compound unit, and the Sphinx extension {repo}`docs/_ext/unit_join.py`
  does the same for values typed by hand and for the generated result pages.
- Shortcut sweep: the card's ACNQSMOD and TRNQSMOD in both nfet bins (`nfet_06v0.0`, lines
  37060 and 37316; `nfet_06v0.1`, lines 37398 and 37654; all 0) are read from
  `data/explain/model_card.toml`, registry entries
  `acnqsmod_nfet` and `trnqsmod_nfet`; a sandbox test checks each line in the image's card.
  The page now says, by substitution, that the SPICE capacitance is quasi-static (manual
  §8.1 and appendix A).
- The SPICE curve is described as the equations of BSIM4's capacitance model (manual ch. 7);
  the frequency of the `cv` sweep is not printed, since no committed data file holds it.
- The landing page now has one heading per tier, so each list stays within seven items;
  `test_landing_lists_every_page` allows the three tier headings.
- No glossary entry is added: the page uses existing terms only.

**As built (E2d).**

- The plan's "Start and final" and "Bounds" tables are one generated table per transistor,
  `numbers.fit_table` (number, lower limit, start, fitted, upper limit), read from `bounds`,
  `start` and `values` of the result file; a test edits a copy and sees the table change.
  `numbers.shortest` prints each value with the fewest digits that keep it (the figures' `_short`
  now calls it, one copy of the rule).
- Where each start and limit comes from is a generated table of the process files' `start_kind`
  and `bounds_kind` in plain words (`numbers.KIND_WORDS`); it refuses when the nfet and pfet kinds
  differ, since one row then cannot show both.
- The figure is a new one, `calibration-limits`, in place of a reuse of `cv-parts`: each fitted
  number of both transistors on its own true axis (doping on a log axis), a bar between the
  limits, the start and the fitted value. A test reads the drawn lines back against the result
  files and checks that no limit mark is clipped.
- Corner bounds and spread (spec §5.3): no corner fit is committed (issue #57), so the page says
  it shows no bound of a fitted number and links #57. It shows the spread of the target instead,
  `numbers.corner_table`: typical, lowest, highest and spread over the corners of the SPICE flat
  parts (`metrics.json` of each corner, equal to `envelope.json`, tested) and halfway-level
  crossings (the result file's corner windows) of the nfet at `w10p0_l10p00`.
- Counts by substitution: the parameter budget and the part each fit uses (`budget`,
  `budget_used`, the same in both result files or a ValueError) and scipy's evaluation counts
  (`optimiser.nfev`; the page says they leave out the slope solves, as the scipy 1.18.0 manual
  states; 1.18.1, the version in the TCAD image, has no published manual).
- Owner rules of 2026-11-03 (a marked figure for every description, equations explained, every
  file a link): each section has a named figure referred to with `{numref}`: the opening
  `calibration-stack` (the 1D stack, the fitted oxide and body highlighted), `calibration-limits`,
  the reused `moscap-cell` for what stays fixed, `calibration-compare` (the flat parts the fit
  compares, shaded from the result file's residual voltages, and both curves' crossings),
  the reused `moscap-cv` for the corner band, and `calibration-pfet` (the pfet at its shortest and
  longest fit gates, on the true gate voltage). The site's `docs/_ext/theme_figures.py` (PR
  #140) merges each light/dark pair into one numbered figure, so each light twin carries the
  `:name:` and its dark twin follows it with the same caption. The cost equation is three
  labelled display blocks (`eq-calibration-cost`, `-rc`, `-gap`) in the spec §10.3 house form,
  each cited with `{math:numref}` and followed by a "where" list of every symbol and its unit; a
  test checks the committed cost is half the sum of the squared committed residuals.
- The fit verdicts per gate length are a generated table of `per_geometry` of both result files.
  Tests also pin two sentences of the page to the data: the 2D cells reuse the 1D fit
  (validation `values` equal calibration `values`) and the crossing residuals are the gaps over
  the tolerance.

**Exit criteria.** The four pages are on `main` and linked from the landing page; the docgen reader move left `docs/_generated/` byte-identical (log in the PR); the region shading and the calibration tables are read from the result files (tests green); the verdict sentences change when a result file's verdict changes (a test edits a copy of the file and sees the sentence change); the four new glossary terms are defined; the docs tools report nothing for `docs/explained/**`; the review by use has no open stop.

**Provenance impact.** None. **Calendar:** 2–3 days.

### Task E3: Tier 3, the MOSFET from the SPICE reference

**Files:** `docs/explained/{channel-and-threshold,body-effect,short-channel-effects,saturation}.md`; `explain/figures.py` (`idvg_with_vt`, `idvg_vb_family`, `vt_dibl_against_l`, `idvd_family`), `explain/numbers.py` (`metrics.json` entries); `docs/glossary.md` (channel, saturation); `tests/test_explained.py::test_vt_against_l_from_every_geometry` (one point per committed `W10` geometry, none typed).

- [ ] **Step 1:** tests first; implementation; pages; lint, measure, build, screenshots.
- [ ] **Step 2:** PR; review by use, audit; merge.

**Exit criteria.** The four pages are on `main` and linked from the landing page; every SPICE figure and number comes from the committed `results/spice/**` files by registry or reader (tests green); each page states the present state of the TCAD MOSFET in one sentence linking the roadmap and #68; the two new glossary terms are defined; the docs tools report nothing for `docs/explained/**`; the review by use has no open stop.

**Provenance impact.** None. **Calendar:** 2 days. Needs only E0 (it may run in parallel with E1 and E2, in its own worktree, if the figure module's interfaces are merged).

### Task E4: embed the renders as they land

One small PR per render, opened by the renders plan's Task R3 PR that commits it or right after it merges:

| Page | Embeds | Kind |
|---|---|---|
| `accumulation-depletion-inversion.md` | R1 | animation |
| `bands-and-fermi-level.md` | R1 | poster still |
| `mos-capacitor.md` | R1 | poster still |
| `transistor-parts.md` | R2 | still |
| `transistor-parts.md` | R0 | mesh window |
| `pn-junction.md` | R2 | still |
| `calibration.md` | R3 | animation |
| `channel-and-threshold.md` | R4 | still |
| `saturation.md` | R4 | still |

**Files:** the pages; `tests/test_explained.py::test_render_paths_exist` (every embedded `results/renders/**` path exists and is in `results/MANIFEST.sha256`). The render's scale statement is shown from its committed `<render>.render.json` `exaggeration` list by substitution, never retyped. The plain diagram stays beside the render where it shows a part the render does not.

- [ ] **Step 1 (per render):** embed; build; screenshots; PR; review by use of the changed page; merge.

**Provenance impact.** None (only reads committed renders). **Calendar:** 0.5 day per render.

### Task E5: the Phase 3 hook

**Files:** `tests/test_explained.py`:
- `NOT_MOSFET`, an explicit allowlist of the directory names under the TCAD result roots that hold no MOSFET result, each with its reason: `calibration`, `meshconv`, `moscap1d`, `moscap2d`, `validation` (on `main`: MOS capacitor trees); `corners`, `corners-mc` (Phase 2 Task 16, the bounds and spread of §5.3, MOS capacitor inputs); `meshes`, `profiles1d`, `calibration-history` (renders plan Tasks R0, R1b, R1c); `explain` (Charon plan Task G, `results/tcad-charon/explain`: MOS capacitor jobs identical to the committed ones with one Charon-only model switched on, used to explain mismatches). The roots are `results/tcad/` and the Charon plan's `results/tcad-charon/` and `results/tcad-compare/` (Task C), whose subdirectories carry the same job-kind names and are checked against the same list.
- `::test_mosfet_pages_name_every_mosfet_tree`: for every directory directly under each existing root (`results/tcad*/`, glob), a name in `NOT_MOSFET` passes; any other name passes only if every Tier 3 page (`channel-and-threshold.md`, `body-effect.md`, `short-channel-effects.md`, `saturation.md`) contains a `{repo}` link to that directory or a path under it. Otherwise it fails with the message "results/<root>/<name> is not in NOT_MOSFET and is not linked from <pages>: add the TCAD overlay and gap section to the explainer pages (plan E5), or add the name to NOT_MOSFET with its reason". So the Phase 3 PR that commits the first MOSFET tree fails CI until it updates the explainer, and a new non-MOSFET tree needs one reasoned line.
- `::test_positive_control_fake_mosfet_tree_fails`: the check function run against a temporary root holding `results/tcad/mosfet2d/` and the real pages must fail, naming `mosfet2d`; run against the same root plus a page copy linking `results/tcad/mosfet2d` from all four pages, it must pass.

A comment on #68 names the test and the four pages.

- [ ] **Step 1:** test with positive control; comment on #68; PR inside E3's PR or on its own; merge.

**Provenance impact.** None. **Calendar:** 0.5 day.

### Task E6: review of the whole section as the reader, and closing #46

- [ ] **Step 1:** once E0–E3 are merged, one review of the whole section (docs-writing, review.md "The whole deliverable, as the reader"): a subagent that wrote none of it reads the rendered section from the landing page at 400 px as the newcomer, and reports structural findings with their cost (a page too long, a tier in the wrong order, a missing concept). Each finding fixed or filed.
- [ ] **Step 2:** close #46 when the three tiers are merged, R1–R3 are embedded (E4), and E5's hook is on `main`, with a comment linking the section and naming what Phase 3 adds through the hook.

**Calendar:** 0.5–1 day, plus the fixes.

---

## Order of work and estimates

| Task | Needs | PRs, min | PRs, max | Days, low | Days, high |
|---|---|---|---|---|---|
| E0 | nothing | 1 | 1 | 1.5 | 2 |
| E1 | E0 | 1 | 2 | 2 | 3 |
| E2 | E1 | 1 | 1 | 2 | 3 |
| E3 | E0 | 1 | 1 | 2 | 2 |
| E5 | E3 | 0 | 1 | 0.5 | 0.5 |
| E4 | R3 of the render | 1 | 1 | 0.5 | 0.5 |
| E6 | E0–E5 | 1 | 1 | 0.5 | 1 |

E0 is the skeleton, the machinery and the first page; E1 the rest of Tier 1; E2 Tier 2, which needs E1's model for the stack views; E3 Tier 3 from the SPICE reference; E5 the Phase 3 hook, which may ship inside E3's PR (no PR of its own); E4 one PR per render, after the renders plan's Task R3 commits it (and R0 for the mesh window), the days per render; E6 the whole-section review once R1–R3 are embedded, and closing #46.

Total 9–12 working days of writing, independent of the simulators: no task runs Docker or a solver. E0 first; E1, E2 and E3 in that order, with E3 able to run beside E1 and E2.

## Risks, each with what settles it

- **MyST substitutions in tables and captions.** MyST replaces `{{ }}` in inline text; a substitution inside a figure caption or a table cell may render differently. *Settled by* E0 Step 5 (one table and one caption with substitutions, checked in the HTML). *Mitigation:* the figure module writes captions with the value already in them; a table is generated by `explain` and included with `{include}` from `docs/_generated/explained/`.
- **Furo's `only-light` / `only-dark` classes.** *Settled by* the E0 screenshots in both themes. *Mitigation:* SVGs styled with CSS custom properties that follow the theme, one file per figure.
- **The no-bare-numbers test is too strict.** Equations, chapter numbers and device names carry digits. *Settled by* E0's positive and negative controls. *Mitigation:* the exclusion list in Global Constraints and the per-line `number-ok` opt-out with a reason, read by the reviewer.
- **A textbook cannot be verified.** *Mitigation:* Decisions (cite Sze and Ng, or leave the value out and file an issue).
- **The docgen refactor changes a generated byte.** *Settled by* the before/after tree diff of E2 (and of E0 for the `plots.figure_svg` size parameter). *Mitigation:* none needed if empty; otherwise the refactor is reverted to an import of the private helpers.
- **Render plan slips.** Pages ship with plain diagrams; E4 waits without blocking any other task.

## Phase exit

- [ ] `docs/explained/` holds the landing page and the thirteen explanation pages of the three tiers, each reviewed by use as the newcomer and audited, at zero findings of the two docs tools (`test_explained_pages_meet_every_cap`).
- [ ] Every number on those pages comes from the registry or is listed in `tests/test_doc_numbers.py` (`test_no_bare_numbers` green), and every figure is built from committed files in a light and a dark twin, byte-deterministic. The exceptions are the cited schematics listed under the exception above (`silicon-bonds`, `silicon-dopants`, `ldd-cell`), which are also deterministic twins.
- [ ] Every new term is in the glossary once, at most 80 words, linked on first use per page.
- [ ] Renders R1–R3 and the mesh window are embedded where the table of Task E4 places them.
- [ ] The Phase 3 hook test is on `main` and #68 names it; #46 is closed with a comment linking the section.
