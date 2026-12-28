"""The line of a card with the effect, the evidence, the replicates and the coincidence."""

from __future__ import annotations

from PySide6.QtWidgets import QFrame, QGridLayout, QLabel

from ui.widgets.breaking_label import BreakingLabel


def evidence_cells(evidence) -> list[tuple[str, str, bool | None]]:
    """The evidence strip's cells: ``(heading, value, passed)``.

    *passed* is ``None`` for a plain number, ``True`` or ``False`` for a check.
    """
    cells = []
    if evidence.effect:
        cells.append(("Effect", evidence.effect, None))
    if evidence.evidence:
        cells.append(("Evidence", evidence.evidence, None))
    if evidence.replicates:
        n = len(evidence.replicates)
        cells.append(("Reproducible", f"{evidence.n_ok} of {n} replicates", evidence.reproducible))
    fold = evidence.coincidence_fold
    if fold is not None:
        from results.insights.robustness import COINCIDENCE_MIN_FOLD
        text = f"{fold:.0f}× above chance" if fold >= COINCIDENCE_MIN_FOLD else "≈ chance"
        cells.append(("Coincidence", text, fold >= COINCIDENCE_MIN_FOLD))
    return cells


STRIP_COLUMNS = {1: 1, 2: 2, 3: 3, 4: 2}
"""Cells per row of the evidence strip; four go two by two to fit a narrow panel."""


def evidence_strip(evidence) -> QFrame | None:
    """The strip under a card's text: effect, evidence, replicates and coincidence.

    Returns:
        The strip, or ``None`` when the evidence holds nothing to show.
    """
    cells = evidence_cells(evidence)
    if not cells:
        return None
    strip = QFrame()
    strip.setObjectName("iStrip")
    grid = QGridLayout(strip)
    grid.setContentsMargins(8, 6, 8, 6)
    grid.setHorizontalSpacing(12)
    grid.setVerticalSpacing(1)
    tips = {
        "Effect": "How large the pattern is, measured on the finding's particles",
        "Evidence": "False discovery rate after correcting for every test of this kind",
        "Reproducible": "Replicates where the pattern is seen on its own",
        "Coincidence": "Particles carrying both elements against those two particles "
                       "arriving in one event would give by chance",
    }
    for col, (head, value, passed) in enumerate(cells):
        key = QLabel(head)
        key.setObjectName("iStripKey")
        mark = "" if passed is None else ("✓ " if passed else "✗ ")
        val = BreakingLabel(mark + value, "iStripValue" if passed is None
                            else ("iStripOk" if passed else "iStripBad"))
        if head == "Reproducible" and evidence.replicates:
            val.setToolTip("\n".join(f"{'✓' if c.ok else '✗'} {c.label}: {c.value}"
                                      for c in evidence.replicates))
        else:
            val.setToolTip(tips.get(head, ""))
        key.setToolTip(tips.get(head, ""))
        row, col = divmod(col, STRIP_COLUMNS[len(cells)])
        grid.addWidget(key, 2 * row, col)
        grid.addWidget(val, 2 * row + 1, col)
    return strip
