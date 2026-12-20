# SPDX-License-Identifier: Apache-2.0
"""The shared figure-look check (tests/figure_looks.py) itself: a check of a legend line's look
must state its label, and a wrong label fails (issue #324, the review of #343)."""

import pytest
from optional import importorskip

importorskip("matplotlib", reason="needs the docs dependency group")

import figure_looks as fl
from matplotlib.lines import Line2D


def test_a_styled_check_of_a_legend_line_needs_its_label():
    """Checking a legend line's colour without its label fails, so a label passed only as the
    second (message-only) argument cannot pass for a checked one."""
    ln = Line2D([0, 1], [0, 1], color="#000000", ls="--", label="intrinsic")
    with pytest.raises(AssertionError, match="pass label="):
        fl.look(ln, "intrinsic", color="#000000", ls="--")
    fl.look(ln, "intrinsic", label="intrinsic", color="#000000", ls="--")


def test_a_wrong_label_fails():
    ln = Line2D([0, 1], [0, 1], color="#000000", label="intrinsic")
    with pytest.raises(AssertionError):
        fl.look(ln, "any name", label="overlap, fringe, gate-bulk", color="#000000")


def test_a_line_without_a_legend_entry_needs_no_label():
    """A line with no legend entry (label starting with ``_``) may be styled without one, and a
    check of its data alone needs no label either."""
    unlabelled = Line2D([0, 1], [0, 1], color="#000000")
    fl.look(unlabelled, "cond", color="#000000")
    labelled = Line2D([0, 1], [0, 1], color="#000000", label="total")
    fl.look(labelled, "total")
