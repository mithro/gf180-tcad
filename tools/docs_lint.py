#!/usr/bin/env python3
# SPDX-License-Identifier: Apache-2.0
# Vendored (below this header) from github.com/mithro/dot-claude, branch
# docs-writing-skill, commit e0dde9e99ba4d0f9d01bdabc8ac51ef87603825b,
# marketplace/docs-writing/skills/writing-docs/scripts/docs_lint.py
# (sha256 d0dedd0829489311d2738420f3b670cfe7216010c28fde3b59f854488f5b79ff of the original file).
# Copyright Tim Ansell; Apache License 2.0 (the LICENSE at the root of that branch).
# Local additions: the block between "--- LOCAL" and "--- end LOCAL" and the lines marked
# "# LOCAL" (the --rules option: the house rules FIGURE, EQUATION and FILELINK of gf180-tcad
# spec §10.3; {table} directives read as tables; fences, directives and pipe tables indented
# under a list item; links and code stripped over the joined paragraph, so one that wraps
# across lines is a mention; quotes paired over the lines, outside code, and also stripped per
# line, and a sentence over the cap in either reading is reported, so a wrapped quotation hides
# no prose (the per-line reading still counts its words); fence indents count from
# the holding list item's content column, a close is a run of the opener's character at least
# as long and under that column plus 4, an unclosed fence ends with its list item or the page
# and is warned about, and a backtick fence opener holds no backtick after its mark; for the
# sentence count a MyST role is its text ({term}) or one word, a substitution is one word, and
# bold markers are dropped).
# Everything else is the upstream file unchanged. Update by copying the new upstream file
# below this header, changing the commit and sha256, and carrying the LOCAL parts over.
"""Check Markdown documentation pages against the writing-docs rules.

usage: uv run --no-project docs_lint.py [--no-front-matter] [--front-matter-keys type,owner,reader,review]
                                        [--max-links 15] FILE.md [FILE.md ...]

Fails (exit 1) on:
  - missing front matter, or a front matter without each required key (unless --no-front-matter);
  - a level-1 title over 65 characters;
  - a banned word or a forbidden phrase used in prose (a word set in `code` or inside "double quotes" is a
    mention, not a use, and is skipped; code fences and tables are skipped);
  - a sentence over 25 words, counted across wrapped lines;
  - a list with more than 7 items;
  - a heading deeper than five levels;
  - an image with no alt text, or alt text over 150 characters;
  - a how-to page (front matter `type: how-to`) whose level-2 headings are not exactly
    What you need, Steps, Check, If it fails, Next, in that order;
  - a callout (admonition) that contains a numbered step.
Warns (no failure) on: the watched words new / now / latest; a paragraph over 5 sentences; more than
--max-links links; more than two callouts; a page that is only links (unless its type is landing).

Markdown dialects: CommonMark, MyST (``` {directive} and ::: fences, % comments) and GitHub (> [!NOTE]).
"""
import argparse
import pathlib
import re
import sys

BANNED = ["just", "simply", "easy", "easily", "straightforward", "please note", "click here", "currently",
          "soon", "e.g.", "i.e.", "etc.", "in order to", "as of this writing"]
WATCH = ["new", "now", "latest"]
PHRASES = ["Future:", "Sources:", "unverified", "TODO", "not yet", "as read on"]
HOWTO_HEADINGS = ["What you need", "Steps", "Check", "If it fails", "Next"]
CALLOUT_DIRECTIVES = {"note", "warning", "tip", "important", "caution", "admonition", "hint", "danger",
                      "attention", "seealso", "error"}
LIST_ITEM = re.compile(r"^\s*(\d+[.)]|[-*+])\s+")
STEP_ITEM = re.compile(r"^\s*\d+[.)]\s+")
IMAGE = re.compile(r"!\[([^\]]*)\]\([^)]*\)")
LINK = re.compile(r"(?<!!)\[[^\]]+\]\([^)]+\)")
DIRECTIVE = re.compile(r"^(```+|~~~+|:::+)\s*\{([a-zA-Z0-9_-]+)\}")
FENCE = re.compile(r"^(```+|~~~+|:::+)")


def _indent(line):  # LOCAL (gf180-tcad, #239): a tab steps to the next multiple of 4
    wide = line.expandtabs(4)
    return len(wide) - len(wide.lstrip())


def words(s):
    return len(re.findall(r"[A-Za-z0-9'’`-]+", s))


def mentions_stripped(line):
    line = IMAGE.sub(" ", line)
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)   # keep link text only
    line = re.sub(r"`[^`]*`", " X ", line)                 # code spans are mentions
    line = re.sub(r"\"[^\"]*\"", " X ", line)              # quoted spans are mentions
    line = re.sub(r"“[^”]*”", " X ", line)
    return line


# --- LOCAL (gf180-tcad): mentions_stripped in two halves, for the sentence count, with
# roles, substitutions and bold (#229)
def _line_quotes_stripped(line):
    line = re.sub(r"\"[^\"]*\"", " X ", line)
    return re.sub(r"“[^”]*”", " X ", line)


def _paired_quotes_stripped(text):
    # #239: each quotation of the joined paragraph, wrapped across lines or not, becomes one
    # word. A quote opens after a character that is not a letter or digit, closes after one that
    # is not a space (after a digit only while a quote of its kind is open), and pairs only with
    # its own kind, outside code spans (a run of backticks that a run as long closes). The
    # characters of each pair are masked, then masked runs become one word each, so nested
    # quotations cannot shift the text.
    mask, opened, code = [False] * len(text), {}, 0
    i = 0
    while i < len(text):
        c = text[i]
        if c == "`":
            n = len(text[i:]) - len(text[i:].lstrip("`"))
            if code == n:
                code = 0
            elif not code and re.search(r"(?<!`)`{%d}(?!`)" % n, text[i + n :]):
                code = n  # a run opens code only when a run as long closes it, as in Markdown
            i += n
            continue
        if not code and c in "\"“”":
            before = text[i - 1] if i else " "
            after = text[i + 1] if i + 1 < len(text) else " "
            kind = "“" if c in "“”" else '"'
            opens = c == "“" or (c == '"' and not after.isspace() and not before.isalnum())
            closes = c == "”" or (
                c == '"' and not before.isspace()
                and (not before.isdigit() or kind in opened)
                and (after.isspace() or after in ".,;:!?)]>/*_'”")
            )  # fmt: skip
            if closes and kind in opened:
                for k in range(opened.pop(kind), i + 1):
                    mask[k] = True
            elif opens:
                opened[kind] = i
        i += 1
    out, k = [], 0
    while k < len(text):
        if mask[k]:
            while k < len(text) and mask[k]:
                k += 1
            out.append(" X ")
        else:
            out.append(text[k])
            k += 1
    return "".join(out)


def _quote_strippings(lines):
    # #239: the joined paragraph with its quotes paired over the lines, and with each line's
    # quotes stripped on their own (as upstream). The sentence check reads both and reports a
    # sentence either one finds over the cap, so the pairing can add findings but never hide one.
    paired = _paired_quotes_stripped(" ".join(line.strip() for line in lines))
    per_line = " ".join(_line_quotes_stripped(line).strip() for line in lines)
    return paired, per_line


def _role_text(m):
    # A {term} role is a word of the sentence: keep its text (capitalised, so a sentence may
    # start with it), without the <target>. Any other role is a mention: one word, and so is a
    # bare code span (group 1 empty).
    if m.group(1) != "term":
        return " X "
    shown = re.sub(r"\s*<[^>]*>\s*$", "", m.group(2)).strip() or "X"
    return " " + shown[0].upper() + shown[1:] + " "


def _links_and_code_stripped(text):
    text = IMAGE.sub(" ", text)
    text = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", text)
    # #229: a MyST role counts as its text (term) or as one word, not with its role name; a
    # substitution {{ name }} is one word; bold markers go, so "**Label.** Text" and a sentence
    # that opens in bold split like any other.
    # Roles and code spans go in one left-to-right pass, so a role or {{ written inside a code
    # span is code, and cannot pair with the backtick of a later span (review of #244).
    text = re.sub(r"(?:\{([\w:.-]+)\})?`([^`]*)`", _role_text, text)
    text = re.sub(r"\{\{[^}]*\}\}", " X ", text)
    return text.replace("**", "")
# --- end LOCAL


class Page:
    def __init__(self, path, args):
        self.path = pathlib.Path(path)
        self.name = self.path.name
        self.args = args
        self.failed = False
        self.text = self.path.read_text(encoding="utf-8")
        self.lines = self.text.splitlines()
        self.type = None

    def fail(self, line, msg):
        self.failed = True
        print(f"{self.name}:{line}: FAIL {msg}")

    def warn(self, line, msg):
        print(f"{self.name}:{line}: warn {msg}")

    def check(self):
        self.front_matter()
        prose = self.classify()
        self.headings_and_lists(prose)
        self.words_and_images(prose)
        self.sentences(prose)
        self.counts(prose)
        outside_sphinx = self.name in ("README.md", "CONTRIBUTING.md")  # LOCAL
        rules = getattr(self.args, "rules", ())  # LOCAL
        reader = include_reader(self.path)  # LOCAL
        for line, check, msg in rule_findings(self.text, rules, not outside_sphinx, reader):  # LOCAL
            self.failed = True  # LOCAL
            print(f"{self.path}:{line}: FAIL {check} {msg}")  # LOCAL
        if "figure" in rules:  # LOCAL
            for line, reason in figure_opt_outs(self.text):  # LOCAL
                print(f"{self.path}:{line}: NOTE FIGURE-OK {reason}")  # LOCAL

    def front_matter(self):
        fm = re.match(r"---\n(.*?)\n---\n", self.text, flags=re.S)
        if fm:
            m = re.search(r"^type:\s*(\S+)", fm.group(1), flags=re.M)
            self.type = m.group(1).strip() if m else None
        if self.args.no_front_matter:
            return
        if not fm:
            self.fail(1, "no front matter (--no-front-matter to allow)")
            return
        for key in self.args.front_matter_keys.split(","):
            if key and not re.search(rf"^{re.escape(key)}:", fm.group(1), flags=re.M):
                self.fail(1, f"front matter lacks {key}")

    def item_col(self, i):  # LOCAL (gf180-tcad, #239)
        """The content column of the list item that holds line i (1-based), 0 at top level."""
        indent = _indent(self.lines[i - 1])
        for k in range(i - 2, -1, -1):
            row = self.lines[k]
            if not row.strip():
                continue
            m = LIST_ITEM.match(row.expandtabs(4))
            if m:
                # 1 to 4 spaces after the marker set the column; 5 or more start indented code
                marker_end = len(m.group(0).rstrip())
                gap = len(m.group(0)) - marker_end
                col = marker_end + (gap if gap <= 4 else 1)
                if col <= indent:
                    return col
                continue
            # an unindented row after a non-blank row is lazy continuation of that paragraph
            if not row[0].isspace() and (k == 0 or not self.lines[k - 1].strip()):
                return 0
        return 0

    def classify(self):
        """Return a list of (lineno, line, kind) for prose lines, with kind in prose/heading/table/callout."""
        out = []
        in_fm = False
        fence = None          # the fence string that opened a skipped block
        fence_line = fence_col = 0  # LOCAL (gf180-tcad, #239): where it opened, its item's column
        table_fence = None    # LOCAL (gf180-tcad): the fence of an open {table} directive
        in_callout = 0
        callout_fence = []
        # LOCAL (gf180-tcad): the line numbers of indented pipe tables (a block of lines that
        # start with | after their indent and hold a |---| delimiter row).
        indented_rows, block = set(), []
        for j, row in enumerate([*self.lines, ""], 1):
            if row.startswith((" ", "\t")) and row.lstrip().startswith("|"):
                block.append(j)
                continue
            if any(re.match(r"^\|[\s:|-]*-[\s:|-]*\|$", self.lines[k - 1].strip()) for k in block):
                indented_rows.update(block)
            block = []
        for i, line in enumerate(self.lines, 1):
            if i == 1 and line.strip() == "---":
                in_fm = True
                continue
            if in_fm:
                if line.strip() == "---":
                    in_fm = False
                continue
            if fence:
                # LOCAL (gf180-tcad, #239): indents count from the content column of the list
                # item that holds the fence (0 at top level), as in CommonMark. A non-blank line
                # left of that column ends the item and the fence with it. A close is a run of
                # the opener's character at least as long, indented under that column plus 4.
                indent = _indent(line)  # LOCAL
                if line.strip() and indent < fence_col:  # LOCAL
                    self.warn(fence_line, "fence never closed: it ends with its list item")  # LOCAL
                    fence = None  # LOCAL
                    out.append((i, "", "prose"))  # LOCAL: the paragraph before stays apart
                else:  # LOCAL
                    close = re.escape(fence[0]) + "{%d,}" % len(fence)  # LOCAL
                    if re.fullmatch(close, line.strip()) and indent < fence_col + 4:  # LOCAL
                        fence = None
                    continue
            # LOCAL (gf180-tcad): a {table} directive holds a pipe table and its caption, which
            # are checked like any table and sentence; only its fences and options are skipped.
            if table_fence:
                if line.strip() == table_fence:
                    table_fence = None
                    continue
                if re.match(r"^\s*:[\w-]+:", line):
                    continue
            # LOCAL (gf180-tcad): a fence, a directive or a pipe table may sit indented under a
            # list item, as CommonMark and MyST allow; it is read as if it started the line.
            d = DIRECTIVE.match(line.lstrip())
            if d and d.group(2).lower() == "table" and not table_fence:
                table_fence = d.group(1)
                caption = line.lstrip()[d.end():].strip()
                if caption:
                    out.append((i, caption, "prose"))
                continue
            if d:
                mark, name = d.group(1), d.group(2).lower()
                if name in CALLOUT_DIRECTIVES:
                    in_callout += 1
                    callout_fence.append(mark)
                    out.append((i, line, "callout-open"))
                else:
                    fence, fence_line, fence_col = mark, i, self.item_col(i)  # LOCAL
                continue
            f = FENCE.match(line.lstrip())  # LOCAL
            # LOCAL (gf180-tcad, #239): a backtick fence's info string holds no backtick
            # (CommonMark), so a wrapped prose line that starts with ```code``` opens nothing.
            if f and f.group(1)[0] == "`" and "`" in line.lstrip()[len(f.group(1)):]:  # LOCAL
                f = None  # LOCAL
            if f:
                mark = f.group(1)
                if callout_fence and mark[:3] == callout_fence[-1][:3] and line.strip() == mark:
                    callout_fence.pop()
                    in_callout -= 1
                    continue
                fence, fence_line, fence_col = mark, i, self.item_col(i)  # LOCAL
                continue
            if line.startswith("%") or line.startswith("<!--"):
                continue
            if re.match(r"^\s*>\s*\[!(NOTE|TIP|IMPORTANT|WARNING|CAUTION)\]", line, flags=re.I):
                out.append((i, line, "callout-open"))
                continue
            # LOCAL (gf180-tcad): an indented pipe line is a table row only in a block of such
            # lines with a delimiter row; a wrapped prose line can start with |x|.
            if line.startswith("|") or i in indented_rows:
                out.append((i, line, "table"))
                continue
            if line.startswith("#"):
                out.append((i, line, "heading"))
                continue
            kind = "callout" if in_callout else "prose"
            out.append((i, line.lstrip("> ") if line.startswith(">") and in_callout else line, kind))
        if fence:  # LOCAL (gf180-tcad, #239)
            self.warn(fence_line, "fence never closed: it runs to the end of the page")  # LOCAL
        return out

    def headings_and_lists(self, prose):
        h2 = []
        list_count = 0
        list_start = 0
        for i, line, kind in prose:
            if kind == "heading":
                level = len(line) - len(line.lstrip("#"))
                title = line.lstrip("# ").strip()
                if level > 5:
                    self.fail(i, "heading deeper than five levels")
                if level == 1 and len(title) > 65:
                    self.fail(i, f"title over 65 characters ({len(title)})")
                if level == 2:
                    h2.append((i, title))
                list_count = 0
                continue
            if kind != "prose" and kind != "callout":
                list_count = 0
                continue
            is_item = bool(LIST_ITEM.match(line)) and not line.startswith("  ") and not line.startswith("\t")
            is_sub = bool(LIST_ITEM.match(line)) and (line.startswith("  ") or line.startswith("\t"))
            if is_item:
                if list_count == 0:
                    list_start = i
                list_count += 1
                if list_count == 8:
                    self.fail(i, f"more than 7 items in the list starting at line {list_start}")
            elif line.strip() and not is_sub and not line.startswith("  ") and not line.startswith("\t"):
                list_count = 0
            if kind == "callout" and STEP_ITEM.match(line):
                self.fail(i, "a numbered step inside a callout")
        if self.type == "how-to":
            titles = [t for _, t in h2]
            includes = re.search(r"^(```+|~~~+|:::+)\s*\{include\}", self.text, flags=re.M)
            if includes and not titles:
                self.warn(1, "how-to headings come from an {include}: lint the included file")
            elif titles != HOWTO_HEADINGS:
                line = h2[0][0] if h2 else 1
                self.fail(line, "how-to headings must be exactly: " + " · ".join(HOWTO_HEADINGS)
                          + f" (found: {' · '.join(titles) or 'none'})")

    def words_and_images(self, prose):
        for i, line, kind in prose:
            if kind in ("table", "callout-open"):
                continue
            for m in IMAGE.finditer(line):
                alt = m.group(1).strip()
                if not alt:
                    self.fail(i, "image with no alt text")
                elif len(alt) > 150:
                    self.fail(i, f"alt text over 150 characters ({len(alt)})")
            if kind == "heading":
                continue
            plain = mentions_stripped(line)
            low = " " + plain.lower() + " "
            for w in BANNED:
                if re.search(r"(?<![a-z0-9-])" + re.escape(w) + r"(?![a-z0-9-])", low):
                    self.fail(i, f"banned word '{w}'")
            for w in WATCH:
                if re.search(r"(?<![a-z0-9-])" + w + r"(?![a-z0-9-])", low):
                    self.warn(i, f"watch word '{w}' (allowed when not about time)")
            for p in PHRASES:
                if p in plain:
                    self.fail(i, f"forbidden phrase '{p}'")

    def sentences(self, prose):
        para, start = [], 0

        def flush():
            if not para:
                return
            # LOCAL (gf180-tcad): links and code spans are stripped over the joined paragraph,
            # so one that wraps across lines is a mention. Quotes are read both paired over the
            # lines and per line (as upstream): a sentence over the cap in either is reported, so
            # a wrapped quotation hides no prose; the per-line reading still counts its words, and
            # a sentence holding one can be reported by both readings (#239).
            seen = set()  # LOCAL
            for variant in _quote_strippings(para):  # LOCAL
                joined = _links_and_code_stripped(variant)  # LOCAL
                joined = re.sub(r"^\s*(\d+[.)]|[-*+])\s+", "", joined)  # LOCAL (indented)
                parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'(“])", joined.strip())  # LOCAL
                sents = [x for x in parts if x.strip()]  # LOCAL
                for x in sents:  # LOCAL (indented)
                    if words(x) > 25 and (words(x), x[:60]) not in seen:  # LOCAL
                        seen.add((words(x), x[:60]))  # LOCAL
                        self.fail(start, f"sentence of {words(x)} words: {x[:60]}…")  # LOCAL
            if len(sents) > 5 and not LIST_ITEM.match(para[0]):  # LOCAL: the per-line count
                self.warn(start, f"paragraph of {len(sents)} sentences (3 to 5 wanted)")

        for i, line, kind in prose:
            if kind in ("heading", "table", "callout-open") or not line.strip():
                flush()
                para = []
                continue
            if LIST_ITEM.match(line):
                flush()
                para, start = [line], i
                continue
            if not para:
                start = i
            para.append(line)
        flush()

    def counts(self, prose):
        links = sum(len(LINK.findall(line)) for _, line, kind in prose if kind != "callout-open")
        if links > self.args.max_links:
            self.warn(1, f"{links} links on the page (at most {self.args.max_links})")
        callouts = sum(1 for _, _, kind in prose if kind == "callout-open")
        if callouts > 2:
            self.warn(1, f"{callouts} callouts on the page (at most 2)")
        body = [line for _, line, kind in prose if kind in ("prose", "callout") and line.strip()]
        link_only = body and all(LINK.search(l) or LIST_ITEM.match(l) for l in body)
        if link_only and self.type != "landing":
            self.warn(1, "a page that is only links (a landing page says type: landing)")


# --- LOCAL (gf180-tcad): the house rules of spec §10.3, owner 2026-11-03 02:00 ----------------
# Not part of the upstream file. Run only with --rules, so the upstream checks and their output
# are unchanged without it.

RULES = ("figure", "equation", "filelink")
OPT_OUT_WORDS = 6  # a figure-ok reason has six words or more
RULES_HELP = """\
house rules (--rules all, or a comma-separated subset of figure,equation,filelink):
  FIGURE    a section (the text from one heading to the next) whose prose names a physical
            situation (a word of SITUATION_NOUNS: curve, mesh, stack, profile, cross section,
            region, band, band diagram, gate, oxide, channel, doping, depletion, fringe, plan
            view, drawing, plot, geometry and others, or a plural; "the well", "n-well",
            "electric field") or "the figure above" has no {figure} directive and no {numref}
            role. Tables, headings, code, comments, glossary bodies and role targets are not
            prose; a {term} role's text is; a software stack is not a stack. In README.md and
            CONTRIBUTING.md (read on GitHub) a Markdown image, or an <img> with alt
            text (as in a <picture>), counts as a figure. Opt-out for a
            section whose noun is not a physical thing (a mesh file, a sweep command):
            <!-- figure-ok: a reason of six words or more --> in the section. Each opt-out
            prints PATH:LINE: NOTE FIGURE-OK reason.
            A {numref} to a table (a {table} named on the page, or a name starting "tab-")
            is not a figure. A {table} directive's caption and cells are read as a table's.
  TABLE-REF  (with figure) a table named without a {numref}, in prose or a caption: "the
            table below", "the following table", "this/these/those table(s)", "in/see the table",
            "both tables", "the second table", "the table gives/has/lists/...". Each paragraph
            is read with its lines joined. Another document's table ("the tables of the PDK
            manual") and "table-driven" are left alone. Cite the table with {numref}.
  NUMBER-REF  (with figure, Sphinx pages only) "Figure 3", "Fig. 3" or "Table 12" written by
            hand in prose, a caption or a table cell. Each figure and table is identified by
            its label ("Table poe-pairs", docs/_ext/stable_ids.py), so no number names one:
            cite it with {numref}. Another document's item ("Table 2-1 of the user manual")
            is left alone.
  FIGURE-FORM  a {figure} with no :name:, no caption, or no {numref} on the page citing it.
            The only-dark twin of a light/dark pair is exempt (the light twin carries the name).
            A {numref} to a target not on the page needs the page's title in its text
            ({numref}`Figure %s of <title> <name>`), so the reader knows where the link
            leads before following it.
            Labels of a file the page {include}s count as on the page (docs/_generated after a
            build); a "tab-" target is reported as a table ("Table %s of <title>").
  EQUATION  a display math block that is not in the house form: $$ ... $$ (label), then a line
            "where", then a list with one item per symbol, each starting with the symbol in
            $...$ and ending with ", in <SI unit symbols>" (F/m², cm⁻³) or ", dimensionless".
            The symbols are parsed from the LaTeX (a letter or Greek letter with its
            subscript); every one must be defined, and no item may define a symbol the equation
            does not use. A {math} directive is reported too.
  FILELINK  a file or path that is not a link: inline code that is a path (under results/,
            tools/, data/, docs/, src/, tests/, docker/, third_party/, bin/ or logs/), a
            file name with an extension (.py, .json, .toml, .md, .csv and similar, with an
            optional :line suffix) or Makefile, Dockerfile, README and similar. In bare prose:
            repository paths, file names with an extension, Makefile, Dockerfile and
            Containerfile. A role ({repo}, {test}) or [text](url) is a link. Code blocks
            are skipped; figure captions and tables are checked; `np.log` is code, not a file.
            A path under ~/ is on the reader's own computer, with nothing to link: not reported.
Each finding prints PATH:LINE: FAIL CHECK message.
"""

SITUATION_NOUNS = ("curve", "mesh", "stack", "profile", "cross section", "region", "sweep",
                   "layout", "die", "junction", "band", "band diagram", "band gap", "bandgap",
                   "gate", "oxide", "channel", "body", "bodies", "doping", "dopant", "depletion",
                   "depleted layer", "fringe", "plan view", "drawing", "diagram", "plot", "graph",
                   "crystal", "bond")
# Not "geometry": in these docs it names a W/L size ({term}`geometry id`), not a shape.
# A space in a noun matches a space or a hyphen ("cross-section", "plan-view"). Longer nouns
# first, so "band diagram" wins over "band".
_NOUN = re.compile(r"(?<![\w-])(" + "|".join(
    re.escape(n).replace(r"\ ", r"[\s-]+") for n in sorted(SITUATION_NOUNS, key=len, reverse=True))
    + r")(e?s)?(?![\w-])", flags=re.I)
# Nouns with a common non-physical sense count only with a qualifier: "the well" or "n-well",
# not "works well"; "electric field", not "the field `t_ox`".
_QUALIFIED_NOUN = re.compile(
    r"(?:\b[np][-+]?-|\bdeep\s+|\bthe\s+|\beach\s+|\bone\s+|\ba\s+)(wells?)(?![\w-])|\b(wells)\b"
    r"|\b(?:electric|fringe|fringing|lateral|vertical|surface)\s+(fields?)\b", flags=re.I)
_ABOVE = re.compile(r"\b((?:figure|drawing|plot|graph|diagram|picture|image)s?\s+(?:above|below))\b",
                    flags=re.I)
_FENCE_OPEN = re.compile(r"^(\s*)(`{3,}|~{3,}|:{3,})\s*(.*)$")
_PROSE_DIRECTIVES = CALLOUT_DIRECTIVES | {"dropdown", "card", "tab-item", "tab-set"}
_MATH_OPEN = re.compile(r"^\s*\$\$(.*)$")
_MATH_CLOSE = re.compile(r"^(.*?)\$\$\s*(?:\((?P<label>[\w.:-]+)\))?\s*$")
_ROLE = re.compile(r"\{(?P<name>[\w:.-]+)\}`(?P<body>[^`]*)`")
_MD_LINK = re.compile(r"\[(?:[^\[\]]|\[[^\]]*\])*\]\([^)]*\)")
_CODE = re.compile(r"(?<!`)`(?P<body>[^`]+)`(?!`)")
_PATH_DIRS = r"(results|tools|data|docs|src|tests|docker|third_party|bin|logs)"
_PATH_EXTS = r"(py|json|toml|md|csv|tsv|yml|yaml|txt|svg|png|sh|cfg|ini|lock|gds|tcl|ipynb|log|pdf|msh|exo)"
_PLAIN_NAMES = r"(Makefile|Dockerfile|Containerfile|README|LICENSE|CONTRIBUTING|CHANGELOG)"
_LINE_NO = r"(:\d+(-\d+)?)"
_PATHLIKE = re.compile(rf"^(\./)?{_PATH_DIRS}/\S*$"
                       rf"|^[^\s/]*(/[^\s/]+)*\.{_PATH_EXTS}(#\S*|::\S*|{_LINE_NO})?$"
                       rf"|^([^\s/]+/)*{_PLAIN_NAMES}{_LINE_NO}?$")
# A file name in prose, outside code, roles and links: a path under a repository folder, a path
# under ~/, or a name with a file extension.
_PROSE_PATH = re.compile(rf"(?<![\w/.~-])((\./)?{_PATH_DIRS}/[\w./-]*[\w/]"
                         rf"|([\w.-]+/)*(Makefile|Dockerfile|Containerfile)"
                         rf"|[\w-]+(/[\w.-]+)*\.{_PATH_EXTS}{_LINE_NO}?)(?![\w/-])")
# A path under ~/ is a file on the reader's own computer: there is nothing to link to, so
# FILELINK does not report it (link the code that writes it where the text needs one).
# `np.log`, `logger.log`, `self.md`: Python names, not files.
_CODE_NAMES = {"np", "numpy", "math", "logger", "logging", "log", "self", "cls", "os", "sys", "re",
               "sp", "scipy", "plt", "pd", "json"}
GREEK = {"alpha", "beta", "gamma", "delta", "epsilon", "varepsilon", "zeta", "eta", "theta",
         "vartheta", "iota", "kappa", "lambda", "mu", "nu", "xi", "pi", "rho", "varrho", "sigma",
         "varsigma", "tau", "upsilon", "phi", "varphi", "chi", "psi", "omega", "Gamma", "Delta",
         "Theta", "Lambda", "Xi", "Pi", "Sigma", "Upsilon", "Phi", "Psi", "Omega"}
# Upright function names: "sin x" written without the backslash is sin, not s, i and n.
_FUNCTION_NAMES = {"sin", "cos", "tan", "cot", "sec", "csc", "sinh", "cosh", "tanh", "coth",
                   "arcsin", "arccos", "arctan", "exp", "ln", "log", "lg", "max", "min", "sup",
                   "inf", "lim", "det", "erf", "erfc", "sgn", "arg"}
_TEXT_COMMANDS = {"mathrm", "text", "textrm", "operatorname", "mbox", "hbox", "label", "tag"}
_WHERE_ITEM = re.compile(r"^\s*[-*]\s+(?P<syms>\$[^$]+\$(?:\s*(?:,|and)\s*\$[^$]+\$)*)(?P<rest>.*)$",
                         flags=re.S)
_UNIT = re.compile(r",\s*(in\s+(?P<unit>[^,;]+?)|dimensionless)[.;]?\s*$", flags=re.S)
# An SI unit written with symbols: m, cm⁻³, F/m², m²/(V·s), eV, cm^-3, 1/cm³.
_UNIT_ONE = (r"(?:(?:[YZEPTGMkhdcmµμunpfa]?(?:mol|cd|Hz|Pa|eV|rad|sr|Wb|Ω|m|s|g|A|K|V|F|C|J|W|S|H|T|N|L))"
             r"|1)(?:\^\{?[-−]?\d+\}?|[⁻]?[⁰¹²³⁴⁵⁶⁷⁸⁹]+)?")
_UNIT_EXPR = re.compile(rf"{_UNIT_ONE}(?:\s*[·⋅*/ ]\s*{_UNIT_ONE})*")


def _is_unit(m):
    """True when a 'where' item ends with ', dimensionless' or ', in <SI unit symbols>'."""
    if not m:
        return False
    unit = m.group("unit")
    return unit is None or bool(_UNIT_EXPR.fullmatch(re.sub(r"[()]", "", unit.strip())))


def _group(s, i):
    """The content of the brace group that opens at s[i] == "{", and the index after it."""
    depth, j = 0, i
    while j < len(s):
        if s[j] == "{":
            depth += 1
        elif s[j] == "}":
            depth -= 1
            if depth == 0:
                return s[i + 1:j], j + 1
        j += 1
    return s[i + 1:], len(s)


def _subscript(s):
    s = re.sub(r"\\(" + "|".join(_TEXT_COMMANDS) + r")\s*\{([^{}]*)\}", r"\2", s)
    return re.sub(r"\\[,;:! ]|[\s{}]", "", s)


def latex_symbols(latex):
    """The symbols of a LaTeX formula: each Latin letter or Greek letter with its subscript, as
    'V_bi' or '\\varepsilon_si' (braces, spaces and \\mathrm dropped from the subscript)."""
    out, i = set(), 0
    while i < len(latex):
        c = latex[i]
        base = None
        if c == "\\":
            m = re.match(r"\\([A-Za-z]+)", latex[i:])
            if not m:
                i += 2
                continue
            name, i = m.group(1), i + len(m.group(0))
            if name in _TEXT_COMMANDS:
                while i < len(latex) and latex[i] == " ":
                    i += 1
                if i < len(latex) and latex[i] == "{":
                    _, i = _group(latex, i)
                continue
            if name not in GREEK:
                continue
            base = "\\" + name
        elif c.isalpha() and c.isascii():
            word = re.match(r"[A-Za-z]+", latex[i:]).group(0)
            if word in _FUNCTION_NAMES and (i == 0 or not latex[i - 1].isalpha()):
                i += len(word)  # an upright function name written without its backslash
                continue
            base, i = c, i + 1
        else:
            i += 1
            continue
        if i < len(latex) and latex[i] == "_":
            i += 1
            if i < len(latex) and latex[i] == "{":
                sub, i = _group(latex, i)
            elif i < len(latex) and latex[i] == "\\":
                m = re.match(r"\\[A-Za-z]+", latex[i:])
                sub = m.group(0) if m else latex[i:i + 2]
                i += len(sub)
            else:
                sub, i = latex[i:i + 1], i + 1
            base += "_" + _subscript(sub)
        while i < len(latex) and latex[i] == "'":
            base, i = base + "'", i + 1
        out.add(base)
    return out


def _rule_lines(text):
    """(lineno, line, kind) for each line; kind is prose, table, heading, caption, figure, math,
    mathdir, code, option, comment, label, blank or front."""
    lines = text.splitlines()
    out, stack, in_comment, in_math = [], [], False, False
    front = 0
    if lines and lines[0].strip() == "---":
        front = next((k + 1 for k in range(1, len(lines)) if lines[k].strip() == "---"), 0)
    for i, line in enumerate(lines, 1):
        s = line.strip()
        if i <= front:
            out.append((i, line, "front"))
            continue
        if stack:
            mark, kind = stack[-1]
            if s and set(s) == {mark[0]} and len(s) >= len(mark):
                stack.pop()
                out.append((i, line, "fence"))
                continue
            if kind in ("code", "mathdir"):
                out.append((i, line, "code"))
                continue
            if kind == "figure" and re.match(r"^\s*:[\w-]+:", line):
                out.append((i, line, "option"))
                continue
            if kind == "tabledir" and re.match(r"^\s*:[\w-]+:", line):
                out.append((i, line, "tableopt"))
                continue
        if in_comment:
            out.append((i, line, "comment"))
            in_comment = "-->" not in line
            continue
        if in_math:
            out.append((i, line, "math"))
            in_math = not _MATH_CLOSE.match(line)
            continue
        f = _FENCE_OPEN.match(line)
        if f and f.group(2)[0] in "`~:":
            info = f.group(3).strip()
            d = re.match(r"^\{([\w:-]+)\}", info)
            name = d.group(1).lower() if d else None
            if name == "figure":
                kind = "figure"
            elif name == "math":
                kind = "mathdir"
            elif name == "table":
                kind = "tabledir"
            elif name in _PROSE_DIRECTIVES:
                kind = "callout"
            else:
                kind = "code"
            stack.append((f.group(2), kind))
            # A {table}'s opening line holds its caption, checked as a caption is.
            shown = {"figure": "figure", "mathdir": "mathdir", "tabledir": "caption"}
            out.append((i, line, shown.get(kind, "fence")))
            continue
        context = stack[-1][1] if stack else None
        if s.startswith("<!--"):
            out.append((i, line, "comment"))
            in_comment = "-->" not in line
            continue
        m = _MATH_OPEN.match(line)
        if m:
            out.append((i, line, "math"))
            rest = m.group(1)
            in_math = not (rest.strip() and _MATH_CLOSE.match(rest))
            continue
        if not s:
            kind = "blank"
        elif context == "figure":
            kind = "caption"
        elif re.match(r"^\([\w.:-]+\)=\s*$", s) or s.startswith("%"):
            kind = "label"
        elif s.startswith("|"):
            kind = "table"
        elif re.match(r"^#{1,6}\s", s) and context is None:
            kind = "heading"
        elif context == "callout" and re.match(r"^:[\w-]+:", s):
            kind = "option"
        else:
            kind = "prose"
        out.append((i, line, kind))
    return out


def _visible(line):
    """Prose as a reader sees it: a {term} role keeps its text, other roles, code, math and link
    targets go."""
    line = re.sub(r"\{term\}`([^`<]*?)\s*(<[^`>]*>)?`", r"\1", line)
    line = _ROLE.sub(" ", line)
    line = re.sub(r"\[([^\]]*)\]\([^)]*\)", r"\1", line)
    line = re.sub(r"`[^`]*`|\$[^$]*\$|\{\{[^}]*\}\}|<!--.*?-->", " ", line)
    return line


_SOFTWARE_STACK = re.compile(r"\b(software|TCAD|tool|image|latest|stable|dev|2023|Sept-2023|two|both)"
                             r"\s+stacks?\b|\bstacks?\s+of\s+20\d\d\b|\bstacks?\s+of\s+(?:the\s+)?(?:\w+\s+)?results\b"
                             r"|\b(?:entry|quality|review|merge)\s+gates?\b",
                             flags=re.I)
_FIGURE_OK = re.compile(r"<!--\s*figure-ok:\s*(?P<reason>[^>]*?)\s*-->")
# README.md's figure: a Markdown image, or the <img> of a <picture> that follows the theme.
_IMAGE_LINE = re.compile(r"^\s*(!\[[^\]]+\]\([^)]+\)|<img\s[^>]*\balt=\"[^\"]+\"[^>]*\bsrc=)")


_NUMREF = re.compile(r"\{numref\}`(?:([^`<]*)<)?\s*([^`<>]+?)\s*>?`")


def _table_names(lines):
    """The :name: of each {table} directive on the page."""
    return {m.group(1) for _, ln, k in lines if k == "tableopt"
            for m in [re.match(r"^\s*:name:\s*(\S+)", ln)] if m}


def _cites_a_figure(line, tables):
    """Whether the line has a {numref} to something other than a table: a {table} named on the
    page, or a "tab-" name (the label prefix of every table)."""
    return any(m.group(2) not in tables and not m.group(2).startswith("tab-")
               for m in _NUMREF.finditer(line))


def figure_findings(lines, sphinx=True):
    out, sections = [], [[]]
    for row in lines:
        if row[2] == "heading":
            sections.append([])
        sections[-1].append(row)
    # A {numref} to a table is not a figure: a table named on the page, or any "tab-" name.
    tables = _table_names(lines)
    for sec in sections:
        has_figure = any(k == "figure" or _cites_a_figure(ln, tables) for _, ln, k in sec)
        if not sphinx:
            has_figure = has_figure or any(_IMAGE_LINE.match(ln) for _, ln, _k in sec)
        opt_out = any(len((m.group("reason") or "").split()) >= OPT_OUT_WORDS
                      for _, ln, _k in sec for m in _FIGURE_OK.finditer(ln))
        if has_figure or opt_out:
            continue
        title = sec[0][1].lstrip("# ").strip() if sec and sec[0][2] == "heading" else "(page top)"
        for i, line, kind in sec:
            if kind != "prose":
                continue
            text = _SOFTWARE_STACK.sub(" ", _visible(line))
            above = _ABOVE.search(text)
            if above:
                out.append((i, "FIGURE", f"section '{title}' refers to the {above.group(1).lower()} "
                                         "with no {numref}: cite the figure by its name"))
                break
            m = _NOUN.search(text) or _QUALIFIED_NOUN.search(text)
            if m:
                noun = next(g for g in m.groups() if g and g.lower() not in ("s", "es"))
                out.append((i, "FIGURE", f"section '{title}' describes a {noun.lower()} with no "
                                         "{figure} and no {numref} in it"))
                break
    return out


def figure_opt_outs(text):
    """(line, reason) of each <!-- figure-ok: reason --> whose reason has OPT_OUT_WORDS words or
    more; --rules prints each as a NOTE, and the baseline counts them as FIGURE-OK."""
    out = []
    for i, line, kind in _rule_lines(text):
        if kind != "comment":
            continue
        for m in _FIGURE_OK.finditer(line):
            reason = " ".join((m.group("reason") or "").split())
            if len(reason.split()) >= OPT_OUT_WORDS:
                out.append((i, reason))
    return out


def _figure_blocks(lines):
    """(line, options, caption lines) of each {figure} directive."""
    out, k, n = [], 0, len(lines)
    while k < n:
        i, line, kind = lines[k]
        k += 1
        if kind != "figure":
            continue
        opts, caption = {}, []
        while k < n and lines[k][2] in ("option", "caption", "blank"):
            _, ln, kd = lines[k]
            if kd == "option":
                o = re.match(r"^\s*:([\w-]+):\s*(.*)$", ln)
                opts[o.group(1)] = o.group(2).strip()
            elif kd == "caption":
                caption.append(ln.strip())
            k += 1
        out.append((i, opts, caption))
    return out


_INCLUDE = re.compile(r"^\s*(?:`{3,}|~{3,}|:{3,})\s*\{include\}\s+(\S+)")


def _included_names(lines, include_text):
    """(labels, unread): the :name: labels of the files the page pulls in with {include}, which
    land on the page, so a {numref} to one cites the same page; and the include paths that could
    not be read. ``include_text(path)`` gives a file's text (the path as the directive writes
    it) or None when it cannot be read."""
    names, unread = set(), []
    if include_text is None:
        return names, unread
    for _, ln, _ in lines:
        m = _INCLUDE.match(ln)
        if not m:
            continue
        text = include_text(m.group(1))
        if text is None:
            unread.append(m.group(1))
        else:
            names |= set(re.findall(r"^\s*:name:\s*(\S+)\s*$", text, flags=re.M))
    return names, unread


def figure_form_findings(lines, include_text=None):
    """FIGURE-FORM: a {figure} needs a :name:, a caption and a {numref} on the page that cites
    it. The dark twin of a light/dark pair (:figclass: only-dark) carries no name and is exempt.
    Labels in an {include}d file are on the page (``include_text``, see _included_names)."""
    cited, refs = set(), []
    for i, line, kind in lines:
        if kind in ("prose", "table", "caption", "heading"):
            for m in re.finditer(r"\{numref\}`(?:([^`<]*)<)?\s*([^`<>]+?)\s*>?`", line):
                cited.add(m.group(2))
                refs.append((i, m.group(1), m.group(2)))
    out = []
    # A {numref} to another page's figure names that page, so the reader knows where it leads.
    targets = {opts["name"] for _, opts, _ in _figure_blocks(lines) if opts.get("name")}
    targets |= {re.match(r"^\s*\(([\w.:-]+)\)=", ln).group(1) for _, ln, k in lines if k == "label"
                and re.match(r"^\s*\(([\w.:-]+)\)=", ln)}
    targets |= _table_names(lines)
    included, unread = _included_names(lines, include_text)
    targets |= included
    for i, text, target in refs:
        if target in targets:
            continue
        words = re.sub(r"%s|\{number\}|\{name\}|\bFig(ure)?\b\.?|\bTable\b", " ", text or "").split()
        if len(words) < 2 and unread:
            # The target may be in a file the page includes but that cannot be read yet: say
            # that, not that it is on another page.
            out.append((i, "FIGURE-FORM", f"{{numref}} to '{target}', not on the page as read: "
                                          f"cannot read included {', '.join(unread)}; run a docs "
                                          "build first (it writes docs/_generated), then lint "
                                          "again"))
        elif len(words) < 2:
            what = ("a table", "Table") if target.startswith("tab-") else ("a figure", "Figure")
            out.append((i, "FIGURE-FORM", f"{{numref}} to '{target}', {what[0]} on another page: "
                                          "write the page's title in the text, so the reader "
                                          f"knows where it leads, {{numref}}`{what[1]} %s of <title> "
                                          f"<{target}>`"))
    for i, opts, caption in _figure_blocks(lines):
        if "only-dark" in opts.get("figclass", "").split():
            continue
        name = opts.get("name")
        if not name:
            out.append((i, "FIGURE-FORM", "this {figure} has no :name:, so the text cannot cite it "
                                          "with {numref}: name it (the light twin of a pair)"))
        elif not any(caption):
            out.append((i, "FIGURE-FORM", f"the {{figure}} '{name}' has no caption: write one"))
        elif name not in cited:
            out.append((i, "FIGURE-FORM", f"no {{numref}} on the page cites the {{figure}} '{name}': "
                                          "cite it in the text"))
    return out


def _where_list(lines, j):
    """The items (start line, text) of the "where" list that starts at index j, or None."""
    n = len(lines)
    while j < n and lines[j][2] == "blank":
        j += 1
    if j >= n or not re.match(r"^\s*where:?\s*$", lines[j][1], flags=re.I):
        return None
    j += 1
    while j < n and lines[j][2] == "blank":
        j += 1
    items = []
    while j < n:
        i, line, kind = lines[j]
        if re.match(r"^\s*[-*]\s+", line) and kind == "prose":
            items.append([i, line.strip()])
        elif items and kind == "prose" and line.startswith((" ", "\t")):
            items[-1][1] += " " + line.strip()
        else:
            break
        j += 1
    return items


def equation_findings(lines):
    out, j, n = [], 0, len(lines)
    while j < n:
        i, line, kind = lines[j]
        if kind == "mathdir":
            out.append((i, "EQUATION", "a {math} directive: the house form is $$ ... $$ (label) "
                                       "with a 'where' list"))
            j += 1
            continue
        if kind != "math":
            j += 1
            continue
        start, body = i, []
        while j < n and lines[j][2] == "math":
            body.append(lines[j][1])
            j += 1
        block = "\n".join(body)
        close = _MATH_CLOSE.match(body[-1].strip()) if body else None
        label = close.group("label") if close else None
        latex = re.sub(r"\$\$\s*(\([\w.:-]+\))?", " ", block)
        symbols = latex_symbols(latex)
        if not label:
            out.append((start, "EQUATION", "display math with no label: end it with $$ (eq-name) "
                                           "and cite it with {math:numref}"))
        items = _where_list(lines, j)
        if items is None:
            out.append((start, "EQUATION", "no 'where' list after the equation defines "
                                           + ", ".join(sorted(symbols))))
            continue
        defined = set()
        # One item may hold several definitions: "$E$ is ..., in J; $m$ is ..., in kg."
        defs = [(n, part if k == 0 else "- " + part)
                for n, it in items for k, part in enumerate(re.split(r";\s+(?=\$)", it))]
        for line_no, item in defs:
            m = _WHERE_ITEM.match(item)
            if not m:
                out.append((line_no, "EQUATION", "a 'where' item that does not start with its "
                                                 "symbol in $...$"))
                continue
            item_syms = set()
            for span in re.findall(r"\$([^$]+)\$", m.group("syms")):
                item_syms |= latex_symbols(span)
            defined |= item_syms
            extra = item_syms - symbols
            if extra:
                out.append((line_no, "EQUATION", "the 'where' list defines " + ", ".join(sorted(extra))
                                                 + ", which the equation does not use"))
            if not _is_unit(_UNIT.search(m.group("rest"))):
                out.append((line_no, "EQUATION", f"the 'where' item for {m.group('syms')} gives no "
                                                 "unit: end it with ', in <SI unit symbol>' (F/m², "
                                                 "cm⁻³) or ', dimensionless'"))
        missing = symbols - defined
        if missing:
            out.append((start, "EQUATION", "the 'where' list does not define "
                                           + ", ".join(sorted(missing))))
    return out


def filelink_findings(lines):
    out, open_code = [], False
    for i, line, kind in lines:
        if kind not in ("prose", "table", "heading", "caption"):
            open_code = False
            continue
        # A code span that a line break splits: the text up to its closing backtick is code.
        bare = line
        if open_code:
            bare = " " + line.split("`", 1)[1] if "`" in line else ""
        open_code = (open_code and "`" not in line) or bool(bare.count("`") % 2)
        if bare.count("`") % 2:
            bare = bare[: bare.rindex("`")]
        linked = [m.span() for m in _ROLE.finditer(line)] + [m.span() for m in _MD_LINK.finditer(line)]
        for m in _CODE.finditer(line):
            body = m.group("body").strip()
            if ("://" in body or body.startswith("~/") or not _PATHLIKE.match(body)
                    or _is_code_name(body)):
                continue
            if any(a <= m.start() < b for a, b in linked):
                continue
            out.append((i, "FILELINK", f"`{body}` is not a link: link the file "
                                       "({repo} for a file of this repository, a GitHub URL at a "
                                       "pinned commit otherwise)"))
        for m in _PROSE_PATH.finditer(_bare_prose(bare)):
            body = m.group(1)
            if _is_code_name(body):
                continue
            out.append((i, "FILELINK", f"`{body}` (in the prose) is not a link: link the file "
                                       "({repo} for a file of this repository, a GitHub URL at a "
                                       "pinned commit otherwise)"))
    return out


def _is_code_name(body):
    """`np.log`, `logger.log`, `self.md`: a Python name and an attribute, not a file."""
    m = re.fullmatch(r"([A-Za-z_]\w*)\.(\w+)", body)
    return bool(m) and m.group(1) in _CODE_NAMES


def _bare_prose(line):
    """The text of a line outside code, roles, links (their text too), math, URLs and comments,
    each replaced by a space: where a file name is not a link."""
    line = re.sub(r"<!--.*?-->", " ", line)
    line = _ROLE.sub(" ", line)
    line = _MD_LINK.sub(" ", line)
    line = re.sub(r"`[^`]*`|\$[^$]*\$|\{\{[^}]*\}\}|<[^>]*>|https?://\S+", " ", line)
    return line


# A table named without a {numref}: by its place, by "the table" doing something, by ordinal
# or count, by its parts. "tables?(?!-)" leaves "table-driven" alone; "(?!\s+of\b)" leaves
# another document's table ("in the tables of the PDK manual", "these tables of Green's paper",
# "the second table of the user manual") alone, and "of the table" counts only where the
# sentence ends on it.
_TABLE = r"tables?\b(?!-)"
_OF_ANOTHER = r"(?!\s+of\b)"
_TABLE_VERBS = (r"(?:gives?|lists?|shows?|holds?|asks?|says?|repeats?|has|have|contains?|records?"
                r"|reports?|compares?|sums?|covers?|sets?)")
_TABLE_REF = re.compile(
    "(" + "|".join([
        rf"\b{_TABLE}\s+(?:above|below)\b",
        rf"\b(?:the|these)\s+(?:following|next|previous)\s+{_TABLE}",
        rf"\b(?:this|these|those)\s+{_TABLE}{_OF_ANOTHER}",
        rf"\b(?:in|see)\s+the\s+{_TABLE}{_OF_ANOTHER}",
        rf"\bboth\s+{_TABLE}{_OF_ANOTHER}",
        rf"\bthe\s+(?:first|second|third|fourth|fifth|last|other|two|three|four|five)\s+"
        rf"{_TABLE}{_OF_ANOTHER}",
        rf"\bthe\s+{_TABLE}\s+{_TABLE_VERBS}\b",
        r"\bthe\s+table['\u2019]s\b",
        rf"\bthe\s+{_TABLE}\s+at\s+the\s+(?:end|top|bottom|start|foot|head)\b",
        rf"\b(?:rows?|columns?|cells?|entries|captions?|headers?)\s+of\s+the\s+{_TABLE}"
        rf"{_OF_ANOTHER}",
        rf"\bof\s+the\s+{_TABLE}(?=\s*(?:[.;:!?]|$))",
    ]) + ")",
    flags=re.I,
)


def _paragraphs(lines, kinds=("prose", "caption")):
    """Runs of consecutive non-blank lines of ``kinds``, each as (text, starts): the visible
    text of the lines joined by single spaces, and the (offset, line number) where each line
    starts in it, so a match across a line wrap maps back to its first line."""
    out, text, starts, last = [], "", [], None
    for i, line, kind in lines:
        if kind in kinds and line.strip() and (last is None or i == last + 1):
            vis = _visible(line).strip()
            if text:
                text += " "
            starts.append((len(text), i))
            text += vis
            last = i
            continue
        if text:
            out.append((text, starts))
        text, starts, last = "", [], None
        if kind in kinds and line.strip():
            starts.append((0, i))
            text, last = _visible(line).strip(), i
    if text:
        out.append((text, starts))
    return out


def table_ref_findings(lines):
    """TABLE-REF: a table named without a {numref}: by its place ("the table below", "the
    following table", "the table at the end"), as "this/these/those table(s)", "in/see the
    table", "both tables", "the second table", "the two tables", "the table's", "the rows of
    the table", "of the table" ending a sentence, or "the table gives/has/lists/reports/...".
    A table followed by "of" is another document's and is left alone. Each paragraph is read
    with its wrapped lines joined, so a phrase split across a line break is found too."""
    out = []
    for text, starts in _paragraphs(lines):
        for m in _TABLE_REF.finditer(text):
            line = max((n for off, n in starts if off <= m.start()), default=starts[0][1])
            phrase = " ".join(m.group(1).split())
            out.append((line, "TABLE-REF", f"'{phrase}': cite the table with {{numref}} "
                                           "(give it a {table} directive with a :name:)"))
    return out


# A figure or table cited by a number typed by hand. Figures and tables are identified by their
# labels (docs/_ext/stable_ids.py), so no number of this site's own exists to cite. Another
# document's item, which a citation names with "of" ("Table 2-1 of the user manual"), is left
# alone.
_NUMBER_REF = re.compile(
    r"\b((?:Fig(?:ure)?s?\.?|Tables?|Tab\.)\s+\d+(?:[-.]\d+)*)\b(?![-.]?\d)(?!\s+of\b)")


def number_ref_findings(lines):
    """NUMBER-REF: "Figure 3" or "Table 12" written by hand in prose, a caption or a table cell.
    Each figure and table is identified by its label, so a number names nothing on the site:
    cite the item with {numref}. "Table 2-1 of the user manual", another document's table, is
    left alone. Each paragraph is read with its lines joined, as TABLE-REF reads it."""
    out = []
    for text, starts in _paragraphs(lines, kinds=("prose", "caption", "table")):
        for m in _NUMBER_REF.finditer(text):
            line = max((n for off, n in starts if off <= m.start()), default=starts[0][1])
            phrase = " ".join(m.group(1).split())
            out.append((line, "NUMBER-REF", f"'{phrase}': figures and tables are identified by "
                                            "their labels, not numbers; cite it with {numref}"))
    return out


def include_reader(page, generated=None):
    """A function that reads a file ``page`` {include}s, by the path the directive writes:
    "/x" from the docs source folder (the nearest folder above ``page`` that holds conf.py),
    "x" from the page's folder. ``generated`` stands in for the docs folder's _generated, for
    docgen output written elsewhere (the tests' docgen.generate). It returns None for a file it
    cannot read: docs/_generated exists only after a docs build or docgen.generate."""
    page = pathlib.Path(page).resolve()
    root = next((p for p in page.parents if (p / "conf.py").is_file()), page.parent)

    def read(target):
        if target.startswith("/"):
            rel = target.lstrip("/")
            if generated is not None and rel.startswith("_generated/"):
                path = pathlib.Path(generated) / rel[len("_generated/"):]
            else:
                path = root / rel
        else:
            path = page.parent / target
        try:
            return path.read_text(encoding="utf-8")
        except OSError:
            return None

    return read


def rule_findings(text, rules=RULES, sphinx=True, include_text=None):
    """(line, CHECK, message) of each finding of the house rules in a page's text. With
    sphinx=False (README.md, CONTRIBUTING.md: read on GitHub) a Markdown image is a figure.
    ``include_text(path)`` reads a file the page {include}s (see include_reader)."""
    lines = _rule_lines(text)
    out = []
    if "figure" in rules:
        out += figure_findings(lines, sphinx)
        out += figure_form_findings(lines, include_text)
        out += table_ref_findings(lines)
        if sphinx:  # README.md and CONTRIBUTING.md number their own figures by hand
            out += number_ref_findings(lines)
    if "equation" in rules:
        out += equation_findings(lines)
    if "filelink" in rules:
        out += filelink_findings(lines)
    return sorted(out)

# --- end LOCAL ------------------------------------------------------------------------------


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter,
                                 epilog=RULES_HELP)  # LOCAL: epilog
    ap.add_argument("files", nargs="+")
    ap.add_argument("--no-front-matter", action="store_true", help="do not require front matter")
    ap.add_argument("--front-matter-keys", default="type,owner,reader,review",
                    help="comma-separated keys every front matter must carry")
    ap.add_argument("--max-links", type=int, default=15)
    ap.add_argument("--rules", default="", metavar="all|figure,equation,filelink",  # LOCAL
                    help="also check the house rules FIGURE, EQUATION and FILELINK (see below)")  # LOCAL
    args = ap.parse_args(argv)
    args.rules = RULES if args.rules == "all" else tuple(r for r in args.rules.split(",") if r)  # LOCAL
    unknown = set(args.rules) - set(RULES)  # LOCAL
    if unknown:  # LOCAL
        ap.error(f"unknown rule(s): {', '.join(sorted(unknown))}")  # LOCAL
    rc = 0
    for path in args.files:
        page = Page(path, args)
        page.check()
        if page.failed:
            rc = 1
    return rc


if __name__ == "__main__":
    sys.exit(main())
