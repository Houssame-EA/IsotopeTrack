"""Emptying a layout leaves no wrapper of an item that Qt has deleted."""

import gc

import pytest
import shiboken6
from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from utils.qt_layouts import remove_widgets


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def _address(obj):
    return shiboken6.getCppPointer(obj)[0]


def _items_in(layout):
    """Addresses of the items a layout holds, nested ones included."""
    found = set()
    for i in range(layout.count()):
        item = layout.itemAt(i)
        found.add(_address(item))
        if item.widget() is None and item.layout() is not None:
            found |= _items_in(item.layout())
    return found


def _stale():
    """Number of wrapped widget items that are in no layout any more."""
    QApplication.sendPostedEvents(None, QEvent.DeferredDelete)
    QApplication.processEvents()
    gc.collect()
    wrapped = [o for o in shiboken6.getAllValidWrappers() if type(o).__name__ == "QWidgetItem"]
    alive = set()
    for widget in QApplication.allWidgets():
        layout = shiboken6.Shiboken.isValid(widget) and QWidget.layout(widget)
        if layout:
            alive |= _items_in(layout)
    return sum(_address(o) not in alive for o in wrapped)


@pytest.mark.parametrize("delete", [True, False])
def test_widgets_leave_and_the_rest_stays(delete):
    window = QWidget()
    layout, row = QVBoxLayout(window), QHBoxLayout()
    labels = [QLabel(str(i), window) for i in range(3)]
    inner = QLabel("inner")
    row.addWidget(inner)
    layout.addWidget(labels[0])
    layout.addStretch()
    layout.addWidget(labels[1])
    layout.addLayout(row)
    layout.addWidget(labels[2])
    before = _stale()
    remove_widgets(layout, delete=delete)
    assert layout.count() == 2
    assert row.itemAt(0).widget() is inner
    assert _stale() == before
    if delete:
        assert not any(shiboken6.isValid(w) for w in labels)
    else:
        assert all(w.parent() is None for w in labels)


def test_the_unsafe_way_is_noticed_by_this_test():
    window = QWidget()
    layout = QVBoxLayout(window)
    for i in range(4):
        layout.addWidget(QLabel(str(i)))
    before = _stale()
    for i in range(4):
        layout.itemAt(i).widget().deleteLater()
    assert _stale() == before + 4


def test_periodic_table_updates_leave_nothing_behind():
    from widget.periodic_table_widget import PeriodicTableWidget
    table = PeriodicTableWidget()
    masses = [i["mass"] if isinstance(i, dict) else i
              for e in table.get_elements() for i in e["isotopes"]]
    before = _stale()
    for some in (masses, masses[::2], masses):
        table.update_available_masses(some)
        assert _stale() == before
    table.deleteLater()


def test_changing_the_transport_rate_method_leaves_nothing_behind():
    from calibration_methods.TE import TransportRateCalibrationWindow
    window = TransportRateCalibrationWindow(["Liquid weight", "Number based", "Mass based"])
    before = _stale()
    for i in (1, 2, 0, 1):
        window._show_selected_method(i)
        assert _stale() == before
        assert window._content_layout.count() == 1
    window.deleteLater()
