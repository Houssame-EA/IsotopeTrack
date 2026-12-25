"""The list of samples: opening one with the mouse or the keys, and removing samples."""
from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QMessageBox

from ui.panels.samples import _type_of

FIRST, SECOND = "Au_60nm_rep1", "Soil 2709a"


@pytest.fixture
def window(project_window, monkeypatch):
    """Two samples, with every question answered with Yes."""
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a: None)
    return project_window


def test_the_keys_open_the_sample_above_or_below(window):
    samples = window.sample_table
    assert samples.names() == [FIRST, SECOND] and window.current_sample == FIRST
    for key, name in ((Qt.Key.Key_Up, FIRST), (Qt.Key.Key_Down, SECOND), (Qt.Key.Key_Down, SECOND),
                      (Qt.Key.Key_Up, FIRST)):
        QTest.keyClick(samples, key)
        assert window.current_sample == name and samples.currentRow() == samples.names().index(name)


def test_the_keys_go_to_the_settings_and_back(window):
    """Shift+Tab went to another cell of the settings instead."""
    samples, settings = window.sample_table, window.parameters_table
    window.show()
    assert QTest.qWaitForWindowActive(window)
    samples.setFocus()
    QTest.keyClick(samples, Qt.Key.Key_Tab)
    assert settings.hasFocus() and settings.currentRow() >= 0
    settings.setCurrentCell(0, 0)
    names = [settings.item(row, 0).text() for row in range(settings.rowCount())]
    for key, row in ((Qt.Key.Key_Down, 1), (Qt.Key.Key_Down, 2), (Qt.Key.Key_Down, 2),
                     (Qt.Key.Key_Up, 1), (Qt.Key.Key_Up, 0), (Qt.Key.Key_Up, 0)):
        QTest.keyClick(settings, key)
        assert settings.currentRow() == row and window.open_isotope.name == names[row]
    QTest.keyClick(settings, Qt.Key.Key_Backtab)
    assert samples.hasFocus()


def test_opening_a_sample(window):
    samples = window.sample_table
    assert samples.open(SECOND) and window.current_sample == SECOND
    assert samples.open("gone") and window.current_sample == SECOND
    window.current_sample = None
    assert samples.open() and (window.current_sample, samples.currentRow()) == (FIRST, 0)


def test_removing_a_sample(window):
    """Another one opens only when it was the open one."""
    samples = window.sample_table
    samples.open(SECOND)
    samples.remove(FIRST)
    assert samples.names() == [SECOND] and window.current_sample == SECOND
    assert [index.row() for index in samples.selectionModel().selectedRows()] == [0]
    assert FIRST not in window.samples and window.unsaved_changes
    samples.remove(SECOND)
    assert samples.names() == [] and window.current_sample is None
    assert window.parameters_table.rowCount() == 0


def test_removing_the_open_sample_opens_the_first_one(window):
    window.sample_table.open(FIRST)
    window.sample_table.remove(FIRST)
    assert window.current_sample == SECOND and window.data is window.data_by_sample[SECOND]


def test_nothing_is_removed_without_a_yes(window, monkeypatch):
    monkeypatch.setattr(QMessageBox, "question", lambda *a: QMessageBox.StandardButton.No)
    window.sample_table.remove(FIRST)
    window.sample_table.remove_all()
    assert window.sample_table.names() == [FIRST, SECOND]


def test_no_isotopes_to_choose_after_removing_all_samples(window, monkeypatch):
    """The periodic table still showed what had been measured in them."""
    told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *a: told.append(a[1]))
    window.sample_table.remove_all()
    assert window.sample_table.names() == [] and window.all_masses is None
    window.show_periodic_table()
    assert told == ["No Data Loaded"]


@pytest.mark.parametrize("source, text", [
    ("/runs/13-21-16 2709a_3", "Folder"), ("/runs/a.csv", "CSV"), ("/runs/a.xlsx", "XLSX"),
    ("/runs/a.h5", "H5"), ("", "Folder"), (None, "Folder")])
def test_what_a_sample_was_read_from(source, text):
    assert _type_of(source) == text
