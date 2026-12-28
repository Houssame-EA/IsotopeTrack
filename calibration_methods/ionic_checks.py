"""The window with the checks of a sensitivity calibration."""
from __future__ import annotations

import numpy as np
from PySide6.QtGui import QBrush, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QDialog,
    QHBoxLayout,
    QLabel,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
)

from ui.widgets.amounts import amount, shown, unit_title
from calibration_methods.te_common import action_button, base_stylesheet
from calibration_methods.result_tiles import number_text
from core.calibration.sensitivity import FITS
from core.calibration.sensitivity_checks import (
    ABUNDANCE_LIMIT_PCT,
    DRIFT_LIMIT_PCT,
    HISTORY_LIMIT_PCT,
)
from core.checks.linearity import LEAST_AWAY
from tools.theme import theme
from widget.windows import release_window

TITLES = ("Isotope", "Method", "Slope ± 95% CI (cps/ppb)", "vs abundance", "Linear",
          "Repeated standards", "LOD noise from", "vs last day")

HINT = (f"Flags: a standard more than {100 * LEAST_AWAY:g}% off the line of the others · "
        f"isotope more than {ABUNDANCE_LIMIT_PCT:g}% off its element's abundance scaling "
        "(oxide or isobaric overlap if high) · "
        f"repeated standard changed more than {DRIFT_LIMIT_PCT:g}% during the run · "
        "no 0-concentration blank for the LOD noise · "
        f"slope changed more than {HISTORY_LIMIT_PCT:g}% since the last day saved.")

TIPS = (
    "", "", "",
    "Slope per % abundance relative to the median of this element's isotopes",
    "The same as the message “Not linear”: a standard that is not on the line of the others,\n"
    "or the highest one that is on it. It needs four standards",
    "First to last measurement of a standard run more than once",
    "Include a 0-concentration standard so LOD and LOQ use the true blank noise",
    "Slope compared with the latest earlier day in the history")


def _cells(row):
    """The text of each check of an isotope, and whether it is a warning."""
    slope = number_text(shown(row["slope"], "slope"), kind="slope")
    if np.isfinite(row["ci95"]):
        relative = row["ci95"] / row["slope"] * 100 if row["slope"] else float("nan")
        slope += f" ± {number_text(shown(row['ci95'], 'slope'), 2, 'slope')} ({relative:.1f}%)"
    abundance, line, drift, blank, history = (
        row[key] for key in ("abundance", "linearity", "drift", "blank", "history"))
    return (
        (row["isotope"], False),
        (next((name for name, key in FITS.items() if key == row["method"]), row["method"]), False),
        (slope, False),
        (f"{abundance['deviation_pct']:+.1f}%", abundance["flag"]) if abundance else ("—", False),
        _line_cell(line) if row["method"] != "manual" else ("—", False),
        (f"{drift['max_drift_pct']:+.1f}% at {amount(drift['at_x'], 'concentration')} ({drift['repeats']}×)"
         + (" · corrected" if drift.get("corrected") else ""), drift["flag"]) if drift else ("none repeated", False),
        ("blank (0)" if blank["is_blank"] else f"lowest standard ({amount(blank['x'], 'concentration')})",
         not blank["is_blank"]) if blank else ("—", False),
        (f"{history['change_pct']:+.1f}% vs {history['day']}", history["flag"]) if history
        else ("no earlier day", False))


def _line_cell(line):
    """Whether the standards of an isotope are on a line, and whether that is a warning."""
    if line is None:
        return "too few standards", False
    if not line["flag"]:
        return f"up to {amount(line['up_to'], 'concentration')}", False
    side = "above" if line["deviation_pct"] > 0 else "below"
    return f"{amount(line['at_x'], 'concentration')} is {abs(line['deviation_pct']):.0f}% {side} the line", True


def show_checks(window, rows):
    """Show the checks, with a row for each isotope and the warnings in colour.

    Args:
        window (QWidget): The window that asks for them.
        rows (list[dict]): From
            :meth:`core.calibration.sensitivity_fits.SensitivityFits.checks`.
    """
    p = theme.palette
    dialog = QDialog(window)
    dialog.setWindowTitle("Calibration Checks")
    dialog.resize(1280, 560)
    dialog.setStyleSheet(base_stylesheet(p))
    layout = QVBoxLayout(dialog)
    hint = QLabel(HINT)
    hint.setObjectName("helpInfo")
    hint.setWordWrap(True)
    layout.addWidget(hint)
    table = QTableWidget(len(rows), len(TITLES))
    table.setHorizontalHeaderLabels([unit_title(text) for text in TITLES])
    table.verticalHeader().setVisible(False)
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    for number, row in enumerate(rows):
        for column, ((text, warning), tip) in enumerate(zip(_cells(row), TIPS)):
            item = QTableWidgetItem(f"⚠ {text}" if warning else text)
            item.setToolTip(tip)
            if warning:
                item.setBackground(QBrush(QColor(p.warning_bg)))
            table.setItem(number, column, item)
    table.resizeColumnsToContents()
    for column in range(len(TITLES)):
        table.setColumnWidth(column, table.columnWidth(column) + 18)
    table.horizontalHeader().setStretchLastSection(True)
    layout.addWidget(table)
    bottom = QHBoxLayout()
    bottom.addStretch()
    bottom.addWidget(action_button("Close", dialog.accept, main=True))
    layout.addLayout(bottom)
    dialog.exec()
    release_window(dialog)
