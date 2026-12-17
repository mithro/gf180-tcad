# Contributing to gf180-tcad

Everything written here is licensed [Apache-2.0](LICENSE), except the patches in
[docker/charon-libs/patches/](docker/charon-libs/patches/). They change upstream source code,
so each keeps the licence of the files it changes and carries it as its first line. A
[Charon](https://charon.sandia.gov/) patch has `# SPDX-License-Identifier: GPL-3.0-or-later`.
A [Trilinos](https://github.com/trilinos/Trilinos) patch has
`# SPDX-License-Identifier: BSD-3-Clause`
([docker/charon-libs/README.md](docker/charon-libs/README.md)). Other new source files carry the header
`# SPDX-License-Identifier: Apache-2.0`
([SPDX license identifiers](https://spdx.dev/learn/handling-license-info/)).

## Git rules

- One branch and one [worktree](https://git-scm.com/docs/git-worktree) per task, under
  `../gf180-tcad-worktrees/<branch>`. After
  [`git worktree add`](https://git-scm.com/docs/git-worktree), run
  [`git submodule update --init`](https://git-scm.com/docs/git-submodule) in the new worktree
  (and clone with [`git clone --recurse-submodules`](https://git-scm.com/docs/git-clone)), so that
  the [`third_party/gplugins`](https://github.com/mithro/gplugins)
  submodule is checked out. See
  [Getting the source](https://gf180-tcad.readthedocs.io/en/latest/reproduce/index.html#getting-the-source).
- Small logical commits.
- Never commit on `main`.
- Open the PR inside [`mithro/gf180-tcad`](https://github.com/mithro/gf180-tcad) (always pass
  `--repo mithro/gf180-tcad`).
- Every PR is reviewed, and findings are fixed, before merge.
- Merge with [`gh pr merge --merge`](https://cli.github.com/manual/gh_pr_merge) (a real merge
  commit). No squash or rebase merges.
  Rebasing a branch while you are still working on it is fine, unless a results record pins one
  of its commits. Then merge `main` in: a rebase drops the pinned commit, which
  [`tests/test_edge_sensitivity.py`](tests/test_edge_sensitivity.py) checks.
- `main` is the latest stable state.

## Review process

Every PR is reviewed by an independent review agent (a separate subagent that did not
write the change). Its findings are fixed before merge. The project owner spot-checks
PRs but is not a merge blocker.

## PR checklist

- The documentation is updated in the same PR as the change, never later. The author updates
  every status page the change affects. The first is the [status page](docs/limitations/status.md).
  Then come the "Where it stands" lists of [docs/index.md](docs/index.md) and [README.md](README.md),
  and the task checkboxes of the plan in [docs/superpowers/plans](docs/superpowers/plans).
- The two "Where it stands"
  lists give the same overview, and a checkbox is ticked with the PR number and merge date. The
  author also updates the [limitations index](docs/limitations/index.md) and the results and
  comparison pages whose content the change alters.
- The test [`tests/test_docs_status.py`](tests/test_docs_status.py)
  catches two narrow cases: a top-level results tree the status page does not name, and known
  stale phrases. Passing it says nothing about whether the pages are current.
- Every review checks that those pages were updated correctly at the same time. A PR whose
  documentation lags behind the change is "needs fixes", like any other finding.

How docs pages are written and checked:

- Docs pages follow the writing rules of the [design spec, section 10.3](docs/superpowers/specs/2026-10-18-gf180-tcad-design.md).
  Those rules are the user's `writing-sourced-docs` and `docs-writing` skills, from the user's
  [mithro/dot-claude](https://github.com/mithro/dot-claude) repository. `docs-writing` is on its
  `docs-writing-skill` branch.
- A reader page states only what a source backs, with the source
  linked in the sentence. It carries no hedge or unknown word (`not yet`, `unverified`, `not public`,
  `probably`, `likely`, `about` before a number and the others listed in section 10.3). An
  unsourced statement is removed and filed as an issue.
- Before handing a page over, run
  `uv run --no-project python -I tools/measure_docs.py <page>` ([`tools/measure_docs.py`](tools/measure_docs.py)), `uv run --no-project python -I tools/docs_lint.py --no-front-matter <page>` ([`tools/docs_lint.py`](tools/docs_lint.py)) and the docs tests
  ([`tests/test_doc_style.py`](tests/test_doc_style.py),
  [`tests/test_doc_measure.py`](tests/test_doc_measure.py)); a PR that fixes pages lowers
  [`tests/doc_measure_baseline.json`](tests/doc_measure_baseline.json) with
  `uv run --locked python tests/test_doc_measure.py --write-baseline`.
- Three more rules hold on every reader page, set by the owner on 2026-11-03 (spec section 10.3):
  - A section may describe a physical thing: a cross section, a band diagram, a curve, a
    process step, a stack or a mesh. It then shows that thing in a figure. The figure has a
    caption and a `:name:`, and the text cites it with `{numref}`.
  - Of a light/dark pair, the light twin carries the `:name:`; the dark twin follows it with
    the same caption. A `:name:` on the dark twin fails the build, because the merge drops
    that twin.
  - Every figure and table has a `:name:`, and its label is its identifier. A figure's label
    starts `fig-`, a table's `tab-`. The caption and every `{numref}` show the label without
    that prefix, never a running number: `tab-poe-pairs` reads "Table poe-pairs". So adding a
    figure renumbers nothing, and an identifier quoted in an issue stays valid.
  - [`docs/_ext/stable_ids.py`](docs/_ext/stable_ids.py) shows the labels. A numbered item
    with no `:name:`, or two labels that give one identifier, fails the `-W` build. That
    holds across kinds: `fig-x` and `tab-x` would read "Figure x" and "Table x". A
    table that goes with a figure takes a suffix, such as `tab-meshconv-1d-levels`.
  - Choose a label that reads well to a reader, such as `tab-cv-nfet-verdicts`, not `tab-1` or
    `fig-new-plot2`. A renamed label fails the build at every `{numref}` to the old one.
  - Never write "Figure 3" or "Table 12" by hand: no such number exists. The NUMBER-REF check
    of [`tools/docs_lint.py`](tools/docs_lint.py) flags one. Another document's table, as in
    "Table 2-1 of the user manual", is allowed.
  - A `{numref}` to another page's figure or table names that page in its link text, written
    as `Figure %s of <title> <fig-name>` inside the role.
  - Every table is a `{table}` directive with a caption and a `:name:` starting `tab-`.
    The text cites it with `{numref}`, never by where it sits on the page. A table generated by
    [`src/gf180tcad/docgen.py`](src/gf180tcad/docgen.py) gets both from `docgen._table`.
  - The TABLE-REF check of [`tools/docs_lint.py`](tools/docs_lint.py) `--rules all` flags a
    table named by its place, order, count or parts (`the table below`, `the second table`,
    `the two tables`, `the last column of the table`). A table followed by "of", as in
    `the second table of the user manual`, is another document's and is allowed. The house-rule
    baseline of [`tests/test_doc_style.py`](tests/test_doc_style.py) fails when one appears.
  - After each HTML build, [`docs/_ext/html_checks.py`](docs/_ext/html_checks.py) reads the
    whole site. A numbered figure or table that no link cites is a warning. So is a figure
    or table with no caption, an image without alt text, or an error box. `sphinx-build -W`
    then fails, in CI and on [Read the Docs](https://about.readthedocs.com/).
  - A section whose noun is not a physical thing carries
    `<!-- figure-ok: a reason of six words or more -->`. The check lists each one, and the
    baseline counts them, so each one shows in the PR's diff for the reviewer.
  - Every equation is a display block `$$ … $$ (eq-name)`, cited with `{math:numref}`. A line
    `where` follows it, then one list item per symbol, ending with its unit or `dimensionless`.
  - Every file or path named is a link: `{repo}` in the docs, a Markdown link in
    [README.md](README.md) and this file.

  Check a page with
  `uv run --no-project python -I tools/docs_lint.py --no-front-matter --rules all <page>`
  ([`tools/docs_lint.py`](tools/docs_lint.py)). The test
  [`tests/test_doc_style.py`](tests/test_doc_style.py) holds the findings per page in
  [`tests/doc_rules_baseline.json`](tests/doc_rules_baseline.json). A PR that fixes pages lowers
  it with `uv run --locked --group docs python tests/test_doc_style.py --write-rules-baseline`.
  That command refuses to raise a count; `--allow-raise` raises it, and the commit says why.
- A change to a table, in a page or in [`src/gf180tcad/docgen.py`](src/gf180tcad/docgen.py), needs a
  check at 400 px wide, because no test sees the rendered width. Build the docs, then take a
  screenshot of the page with
  `google-chrome --headless=new --hide-scrollbars --window-size=400,1800 --screenshot=tmp/shot.png file://$PWD/tmp/docs-html/<page>.html`.
- In the screenshot, the table must not scroll sideways and no number may break across lines
  ([`docs/_static/narrow.css`](docs/_static/narrow.css) sets the narrow-screen table style).
  Attach the screenshots to the PR.

## Forks only

Never interact with upstream or third-party repositories: no PRs, issues, comments or
stars. Changes to third-party code live only in forks under [github.com/mithro](https://github.com/mithro), and
PRs are opened only inside `mithro/*` repositories.

## Public data only

Every process or [PDK](https://gf180-tcad.readthedocs.io/en/latest/glossary.html#term-PDK) number in the repository, docs, commit history and images must
cite a public source. No NDA-derived material (GF portal, sales kits, private notes)
may enter the repo in any form.

## Latest versions

Use the latest version of every tool, library, PDK and base image. An older version
may be used only to prove that something once worked (for example, a plugin against
the release it was written for). The item is then upgraded to the latest version and
re-verified, and the "worked on old, verified on latest" step is recorded in the docs.

## Development

Needs [uv](https://docs.astral.sh/uv/); lint with [ruff](https://docs.astral.sh/ruff/), test
with [pytest](https://docs.pytest.org/).

```
uv sync --locked --group docs
make lint
uv run pytest -m "not sandbox"
```

The repository installs no git hooks, so a commit or a push runs no checks. The checks run in
[CI](.github/workflows/ci.yml) on every pull request. Its `lint-test` check runs `make lint`
(ruff check, ruff format --check) from the [Makefile](Makefile), then every test except the two
that build the docs.

Those two are [`tests/test_docgen.py`](tests/test_docgen.py) and
[`tests/test_doc_links.py`](tests/test_doc_links.py). Four `docs-tests` checks run them in
parallel. Each of the two slowest docgen tests has its own check, the rest of that file has one,
and the links file has one.
The check named docs builds the docs. The commands above run the same lint and all the tests by hand.

CI cancels the run of a superseded commit when a newer one is pushed to the same pull request.
Runs on `main` are never cancelled.

Each CI check has a time limit, which stops a hung check. A runner can take twice as long as
another on the same suite, so a limit cannot show a twice slower suite.

The daily [ci-cost workflow](.github/workflows/ci-cost.yml) looks at many runs instead. It takes
the median time of the last 7 successful runs on `main`. It fails when that median reaches 1.6
times the median of up to 20 runs before them. It also fails at 1.6 times the committed reference
median. A pull request that slows the suite on purpose raises that reference, and one that speeds
it up lowers it.

The check is [`tools/ci_cost.py`](tools/ci_cost.py), tested by
[`tests/test_ci_cost.py`](tests/test_ci_cost.py).

The [linkcheck workflow](.github/workflows/linkcheck.yml) fails a pull request when an external link answers with an error
such as 404. It also fails when a linked issue or pull request number does not exist. A site that
only times out shows as a warning and does not fail a pull request. The weekly scheduled run fails when
a URL times out in three runs in a row, so a dead site is caught. The checks are in
[`tools/linkcheck_report.py`](tools/linkcheck_report.py), tested by [`tests/test_linkcheck_report.py`](tests/test_linkcheck_report.py).

Push only the checked-out branch, with `git push origin HEAD`, and set
`git config push.default simple`. Every worktree of a clone shares its branches. A bare
`git push` under `push.default=matching` pushes the unfinished branches of other worktrees, and
CI starts on them. A change to the [`third_party/gplugins`](third_party) pin needs the pinned
commit on the `main` branch of the [gplugins fork](https://github.com/mithro/gplugins) first.
[`tests/test_submodule.py`](tests/test_submodule.py) fails in CI otherwise.

The generator registry is [`src/gf180tcad/generators.json`](src/gf180tcad/generators.json)
(described in [docs/reproduce/index.md](docs/reproduce/index.md)). A module that a [TCAD](https://gf180-tcad.readthedocs.io/en/latest/glossary.html#term-TCAD)
entry point starts to import goes in it, and so does an added entry point, results folder or
image. [`tests/tcad/test_tcad_provenance.py`](tests/tcad/test_tcad_provenance.py) names a module
that is missing from it. A change to a hashed module changes the hash of each results folder
whose writer imports it. Regenerate those folders, or update their
[provenance](https://gf180-tcad.readthedocs.io/en/latest/glossary.html#term-provenance) as that
page says.

[`uv.lock`](uv.lock) is committed. Tests that run simulators are marked
[`sandbox`](https://gf180-tcad.readthedocs.io/en/latest/glossary.html#term-sandbox); they run only through [`tools/sandbox-run`](tools/sandbox-run)
([sandbox docs](https://gf180-tcad.readthedocs.io/en/latest/reproduce/sandbox.html)) and are excluded from
[CI](.github/workflows/ci.yml) by default.
