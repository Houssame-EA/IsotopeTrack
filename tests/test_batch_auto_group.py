"""Auto-Group and group suggestions for samples coming from a Batch Windows node."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from widget.canvas_widgets import suggest_group_name

NAMES = [
    "B7_10X_1 [W2 (B7-8)]", "B7_10X_2 [W2 (B7-8)]", "B7_10X_3 [W2 (B7-8)]",
    "B9_10X_1 [W3 (B9-10)]", "B9_10X_2 [W3 (B9-10)]",
]


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def test_suggested_name_for_batch_replicates():
    assert suggest_group_name(NAMES[:3]) == "B7_10X [W2 (B7-8)]"


def test_auto_group_groups_batch_replicates_per_window(app):
    from widget import canvas_widgets as cw
    cls = next(c for c in vars(cw).values()
               if isinstance(c, type) and hasattr(c, "_auto_group"))
    dlg = cls.__new__(cls)
    rows = {}

    class _Edit:
        def __init__(self):
            self.value = ""

        def setText(self, v):
            self.value = v

    class _Check:
        def __init__(self):
            self.on = False

        def setChecked(self, v):
            self.on = v

    for n in NAMES:
        rows[n] = (None, _Check(), _Edit())
    dlg.samples = NAMES
    dlg._row_widgets = rows
    cls._auto_group(dlg)
    groups = {n: rows[n][2].value for n in NAMES}
    assert groups[NAMES[0]] == groups[NAMES[2]] == "B7_10X [W2 (B7-8)]"
    assert groups[NAMES[3]] == groups[NAMES[4]] == "B9_10X [W3 (B9-10)]"
    assert all(rows[n][1].on for n in NAMES)
