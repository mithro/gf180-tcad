# SPDX-License-Identifier: Apache-2.0
"""Checks of a drawn figure's look, shared by the figure tests: an artist's legend label,
colour, line style and marker, the palette it is drawn in, a scatter's marker and its hollow
points (issues #304, #324)."""

import matplotlib.colors
import matplotlib.markers
import numpy as np

from gf180tcad.explain import figures as ef


def look(ln, gid: str, *, label=None, color=None, ls=None, marker=None, filled=None) -> None:
    """Check a line's legend label, colour (any matplotlib colour), line style, marker and
    whether its marker is filled, each where given. ``gid`` only names the line in a failure.

    A call that checks the look of a line with a legend entry (a label that is not empty and
    does not start with ``_``) must also give its ``label``, so a line drawn right is drawn under the right words.
    The second argument is not checked: a label passed there would check nothing (issue #324,
    the review of #343)."""
    styled = (color, ls, marker, filled) != (None, None, None, None)
    if label is None:
        # no legend entry: an empty label, or one starting with "_" (matplotlib's _childN)
        assert not styled or not ln.get_label() or ln.get_label().startswith("_"), (
            gid, "a legend line: pass label=", ln.get_label())  # fmt: skip
    else:
        assert ln.get_label() == label, (gid, ln.get_label(), label)
    if color is not None:
        got, want = matplotlib.colors.to_hex(ln.get_color()), matplotlib.colors.to_hex(color)
        assert got == want, (gid, got, want)
    if ls is not None:
        assert ln.get_linestyle() == ls, (gid, ln.get_linestyle(), ls)
    if marker is not None:
        assert ln.get_marker() == marker, (gid, ln.get_marker(), marker)
    if filled is not None:
        face = ln.get_markerfacecolor()
        assert (face != "none") == filled, (gid, face, filled)


def palette(artist, key: str) -> dict:
    """The palette (explain.figures.PALETTES) whose ``key`` colour ``artist`` is drawn in."""
    # a line's colour, else a patch's face colour
    get = getattr(artist, "get_color", None) or artist.get_facecolor
    colour = matplotlib.colors.to_hex(get())
    found = [p for p in ef.PALETTES.values() if matplotlib.colors.to_hex(p[key]) == colour]
    assert len(found) == 1, (artist.get_gid(), colour, key)
    return found[0]


def palette_of_colour(colour, key: str) -> dict:
    """The palette whose ``key`` colour is ``colour``."""
    found = [p for p in ef.PALETTES.values()
             if matplotlib.colors.to_hex(p[key]) == matplotlib.colors.to_hex(colour)]  # fmt: skip
    assert len(found) == 1, (matplotlib.colors.to_hex(colour), key)
    return found[0]


def hollow(coll) -> list[bool]:
    """Per point of a scatter, whether its face is transparent."""
    faces = coll.get_facecolors()
    n = len(coll.get_offsets())
    if len(faces) == 0:  # facecolors="none" stores no face at all: every point is hollow
        return [True] * n
    return [bool(f[3] == 0) for f in np.broadcast_to(faces, (n, 4))]


def scatter_marker(sc) -> str:
    """The marker of a scatter whose points share one: the MarkerStyle whose path it draws."""
    verts = sc.get_paths()[0].vertices

    def path(m):  # the path a scatter stores: the marker's path in its own transform
        style = matplotlib.markers.MarkerStyle(m)
        return style.get_path().transformed(style.get_transform()).vertices

    found = [m for m in ("o", "s", "^", "D", "x", "v")
             if path(m).shape == verts.shape and np.allclose(path(m), verts)]  # fmt: skip
    assert len(found) == 1, found
    return found[0]
