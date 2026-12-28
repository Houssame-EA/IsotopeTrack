"""The box in which the user types which parts of the y axis are left out."""

from PySide6.QtWidgets import (
    QCheckBox,
    QDoubleSpinBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from results.figures.base.boxes import note

NEW_CUT = 50.0, 400.0
"""Where a new part begins and ends."""


class CutBox:
    """Which parts of the y axis are left out, with a row for each of them.

    Args:
        config (dict): The settings of the figure.
        log (QCheckBox | None): The setting for a logarithmic y axis, of which
            no part can be left out.
    """

    def __init__(self, config, log=None):
        self._config, self._log = config, log
        self._cuts = []

    def build(self):
        """Make the box."""
        box = QGroupBox("Broken Y-Axis (cut)")
        self._wanted = QCheckBox("Enable broken Y-axis")
        self._wanted.setChecked(bool(self._config.get("broken_y_enabled", False)))
        self._rows = QVBoxLayout()
        add = QPushButton("+ Add cut")
        add.setFixedWidth(90)
        add.clicked.connect(lambda: self._add_row(NEW_CUT))
        whole = QWidget()
        inside = QVBoxLayout(whole)
        inside.setContentsMargins(0, 0, 0, 0)
        inside.addWidget(self._wanted)
        inside.addWidget(note("Each cut removes a value band from the Y-axis (e.g. cut from 50 to 400). "
                              "Multiple cuts are allowed."))
        inside.addLayout(self._rows)
        inside.addWidget(add)
        outer = QVBoxLayout(box)
        outer.addWidget(whole)
        for cut in self._config.get("broken_y_cuts") or [NEW_CUT]:
            self._add_row(cut)
        if self._log is not None:
            unused = note("Not used while the y axis is logarithmic.", warning=True)
            outer.addWidget(unused)
            self._log.toggled.connect(unused.setVisible)
            self._log.toggled.connect(whole.setDisabled)
            unused.setVisible(self._log.isChecked())
            whole.setDisabled(self._log.isChecked())
        return box

    def _add_row(self, cut):
        """Add a row for a part.

        Args:
            cut (tuple[float, float]): Where it begins and ends.
        """
        row = QWidget()
        inside = QHBoxLayout(row)
        inside.setContentsMargins(0, 0, 0, 0)
        ends = QDoubleSpinBox(), QDoubleSpinBox()
        for end, value, text in zip(ends, cut, ("cut from", "to")):
            end.setRange(0.0, 999999999.0)
            end.setValue(float(value))
            inside.addWidget(QLabel(text))
            inside.addWidget(end)
        remove = QPushButton("Remove cut")
        remove.clicked.connect(lambda: self._remove(row))
        inside.addWidget(remove)
        inside.addStretch()
        self._cuts.append((row, ends, remove))
        self._rows.addWidget(row)
        self._keep_one()

    def _remove(self, row):
        """Remove the row of a part."""
        self._cuts = [cut for cut in self._cuts if cut[0] is not row]
        self._rows.removeWidget(row)
        row.deleteLater()
        self._keep_one()

    def _keep_one(self):
        """Let the user remove rows until one is left."""
        for _, _, remove in self._cuts:
            remove.setEnabled(len(self._cuts) > 1)

    def collect(self):
        """What the user chose; a part that does not end above its beginning is left out of it."""
        cuts = [[low.value(), high.value()] for _, (low, high), _ in self._cuts]
        return {"broken_y_enabled": self._wanted.isChecked(),
                "broken_y_cuts": [cut for cut in cuts if cut[1] > cut[0] > 0]}
