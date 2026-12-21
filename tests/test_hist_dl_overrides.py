"""The histogram's one Detection Limits control: data values with typed overrides."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from results import results_bar_charts as rb


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def _dialog(cfg, limits):
    return rb.HistogramSettingsDialog(
        dict(rb.HistogramPlotNode.DEFAULT_CONFIG, **cfg), False, ["A"],
        available_elements=["28Si", "56Fe"], detection_limits=limits)


def _row(dlg, label):
    return next(r for r in range(dlg._dl_table.rowCount())
                if dlg._dl_table.item(r, 0).text() == label)


def test_table_shows_data_values_and_typed_value_is_saved(app):
    dlg = _dialog({}, {"56Fe": 25.0, "28Si": 15.3})
    assert dlg._dl_table.item(_row(dlg, "56Fe"), 1).text() == "25 cts"
    dlg._dl_table.item(_row(dlg, "28Si"), 2).setText("20")
    out = dlg.collect()
    assert out['det_limit_overrides'] == {'Counts': {'28Si': 20.0}}
    assert out['show_det_limit'] is False
    dlg.deleteLater()


def test_reset_clears_typed_values(app):
    dlg = _dialog({'det_limit_overrides': {'Counts': {'56Fe': 40.0}}}, {"56Fe": 25.0})
    assert dlg._dl_table.item(_row(dlg, "56Fe"), 2).text() == "40"
    dlg._reset_dl_overrides()
    assert 'Counts' not in dlg.collect()['det_limit_overrides']
    dlg.deleteLater()


def test_overrides_of_other_data_types_are_kept(app):
    dlg = _dialog({'det_limit_overrides': {'Element Mass (fg)': {'56Fe': 0.2}}}, {})
    assert dlg.collect()['det_limit_overrides'] == {'Element Mass (fg)': {'56Fe': 0.2}}
    dlg.deleteLater()


def test_typed_value_replaces_data_value_when_drawing():
    disp = rb.HistogramDisplayDialog.__new__(rb.HistogramDisplayDialog)
    cfg = {'data_type_display': 'Counts', 'det_limit_overrides': {'Counts': {'28Si': 20.0}}}
    assert disp._with_overrides({'56Fe': 25.0, '28Si': 15.3}, cfg) == {'56Fe': 25.0, '28Si': 20.0}
