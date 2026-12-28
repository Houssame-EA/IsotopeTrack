"""Notes in a ternary plot: texts that can be moved with the mouse, and marks at a composition.

They come from projects of older versions, in the setting ``annotations``; the
app has no way to add one now.
"""

import math


class Notes:
    """The notes of a figure.

    Args:
        notes (list[dict]): What the project keeps of each. The place of a text
            goes from 0 to 1 across the plot; that of a mark is given by the
            shares ``t``, ``l`` and ``r`` of the isotopes at the upper, the
            left and the right corner.
    """

    def __init__(self, notes):
        self._notes = notes
        self._drawn = []

    @property
    def texts(self):
        """list: The texts, which can be moved on their own."""
        return [text for _, text in self._drawn]

    def draw(self, axes, least):
        """Draw all notes in a plot.

        Args:
            axes (mpltern.ternary.TernaryAxes): The plot.
            least (tuple): The least share of each isotope that the plot shows;
                a mark outside of it is left out.
        """
        for note in self._notes:
            kind = note.get("type", "Text")
            if "Marker" in kind:
                self._draw_mark(axes, note, least)
            if "Text" in kind and note.get("text"):
                self._draw_text(axes, note)

    @staticmethod
    def _draw_mark(axes, note, least):
        """Draw a mark at a composition."""
        top, left, right = (max(0.0, float(note.get(key, 1 / 3))) for key in ("t", "l", "r"))
        whole = top + left + right
        if not whole or any(share / whole < low for share, low in zip((left, right, top), least)):
            return
        axes.scatter([top / whole], [left / whole], [right / whole], marker=note.get("marker", "o"),
                     s=note.get("marker_size", 80), color=note.get("marker_color", "#3B82F6"),
                     alpha=note.get("marker_alpha", 0.85), edgecolors=note.get("marker_edge_color", "#1D4ED8"),
                     linewidths=note.get("marker_edge_width", 1.5), zorder=18)

    def _draw_text(self, axes, note):
        """Write a text that the user can move."""
        box = {"boxstyle": "round,pad=0.3", "facecolor": note.get("box_color", "#FFFFFF"),
               "alpha": note.get("box_alpha", 0.75), "edgecolor": "#AAAAAA", "linewidth": 0.5}
        text = axes.annotate(
            note["text"], _place(note), xycoords="axes fraction", ha="center", va="center", zorder=20,
            fontsize=note.get("fontsize", 11), color=note.get("color", "#222222"),
            fontweight="bold" if note.get("bold") else "normal", fontstyle="italic" if note.get("italic") else "normal",
            bbox=box if note.get("show_box", True) else None)
        text.set_in_layout(False)
        text.draggable()
        self._drawn.append((note, text))

    def keep_moved(self):
        """Keep the place of a text that the user moved, for the text in every plot."""
        for note, text in self._drawn:
            place = tuple(round(float(value), 4) for value in text.xyann)
            if math.dist(place, _place(note)) > 0.001:
                note["x_frac"], note["y_frac"] = place
                for other, copy in self._drawn:
                    if other is note:
                        copy.xyann = place
                text.figure.canvas.draw_idle()
                return


def _place(note):
    """Where the text of a note stands in a plot, from 0 to 1 across it."""
    return note.get("x_frac", 0.5), note.get("y_frac", 0.5)
