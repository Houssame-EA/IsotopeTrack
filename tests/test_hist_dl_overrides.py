"""The histogram's one Detection Limits box: data values with the user's own over them."""

import pytest
from PySide6.QtWidgets import QApplication

from results.figures.histogram import boxes, limits


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def make(app, monkeypatch):
    """Makes the box for some settings and the limits that the data have."""
    def box(config, found):
        monkeypatch.setattr(boxes, "detection_limits", lambda *_: {"A": found})
        part = boxes.LimitBox(config, None, ["28Si", "56Fe"])
        part.widget = part.build()
        return part
    return box


def _row(part, isotope):
    return next(row for row in range(part._table.rowCount()) if part._table.item(row, 0).text() == isotope)


def test_table_shows_data_values_and_typed_value_is_saved(make):
    part = make({}, {"56Fe": 25.0, "28Si": 15.3})
    assert part._table.item(_row(part, "56Fe"), 1).text() == "25 cts"
    part._table.item(_row(part, "28Si"), 2).setText("20")
    chosen = part.collect()
    assert chosen["det_limit_overrides"] == {"Counts": {"28Si": 20.0}}
    assert chosen["show_det_limit"] is False


def test_reset_clears_typed_values(make):
    part = make({"det_limit_overrides": {"Counts": {"56Fe": 40.0}}}, {"56Fe": 25.0})
    assert part._table.item(_row(part, "56Fe"), 2).text() == "40"
    part._forget()
    assert "Counts" not in part.collect()["det_limit_overrides"]


def test_overrides_of_other_data_types_are_kept(make):
    part = make({"det_limit_overrides": {"Element Mass (fg)": {"56Fe": 0.2}}}, {})
    assert part.collect()["det_limit_overrides"] == {"Element Mass (fg)": {"56Fe": 0.2}}


def test_only_the_typed_limits_of_the_shown_data_count():
    config = {"data_type_display": "Counts",
              "det_limit_overrides": {"Counts": {"28Si": 20.0}, "Element Mass (fg)": {"56Fe": 0.2}}}
    assert limits.typed_limits(config) == {"28Si": 20.0}
