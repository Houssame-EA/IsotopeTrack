"""Sensitivity and Transport Rate can be used while the isotopes of samples load."""

from __future__ import annotations

import pathlib
import time

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtCore import QEvent, QPointF, Qt, QThread, QTimer
from PySide6.QtGui import QMouseEvent
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from loading import sample_reader
from ui.busy_lock import WHILE_LOADING, WaitCover, WaitStrip, busy, busy_lock, is_busy
from ui.progress import run_in_background

PROJECT = pathlib.Path(__file__).parent / "data" / "old_project_v2.itproj"
FE = 55.9349
AU = 196.9666


@pytest.fixture
def window(monkeypatch):
    """A main window that fails the test when it shows a message."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    win = MainWindow()
    win.resize(1700, 1200)
    win.show()
    win.activateWindow()
    app.processEvents()
    yield win
    assert not is_busy()
    win.unsaved_changes = False
    win.close()
    app.processEvents()


@pytest.fixture
def runs(tmp_path, monkeypatch):
    """Four run folders that take 0.2 s each to read."""
    real = sample_reader.SampleReader.read

    def slow(reader):
        QThread.msleep(200)
        return real(reader)

    monkeypatch.setattr(sample_reader.SampleReader, "read", slow)
    return [write_run(tmp_path, name, seed=n) for n, name in enumerate("ABCD")]


def press(button):
    """Click a button the way a mouse does, through its native window."""
    top = button.window()
    QTest.mouseClick(top.windowHandle(), Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier,
                     button.mapTo(top, button.rect().center()))


def card_button(win, text):
    """A button of the card on the main window."""
    return next(b for c in win.findChildren(WaitCover) for b in c.buttons if b.text() == text)


def during(win, *steps):
    """Run steps one after the other while the window loads.

    Each step is ``(condition, action)``. The returned list gets an entry for
    each action that ran while the app was busy.
    """
    ran = []
    left = list(steps)
    timer = QTimer(win)

    def look():
        while left and left[0][0]():
            _, action = left.pop(0)
            assert is_busy()
            ran.append(action)
            action()

    timer.timeout.connect(look)
    timer.start(5)
    return ran


def loaded(win, count):
    """A condition: the card is on the window and so many samples are loaded."""
    return lambda: len(win.data_by_sample) >= count and win.findChildren(WaitCover)


def test_the_import_goes_on_while_calibration_files_are_read(window, runs, tmp_path):
    """Both buttons open their window, and a long read there does not stop the import."""
    runs += [write_run(tmp_path, name) for name in "EFGH"]
    window.import_samples(runs)
    seen = {}

    def open_sensitivity():
        press(card_button(window, "Sensitivity"))
        seen["open"] = window.ionic_calibration_window.isVisible()

    def read_there():
        seen["before"] = len(window.data_by_sample)
        run_in_background(time.sleep, 0.5)
        seen["after"] = len(window.data_by_sample)

    ran = during(window, (loaded(window, 1), open_sensitivity), (loaded(window, 1), read_there),
                 (lambda: "after" in seen, lambda: press(card_button(window, "Transport Rate"))))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert len(ran) == 3 and seen["open"] and window.transport_rate_window.isVisible()
    assert seen["after"] >= seen["before"] + 2
    assert sorted(window.data_by_sample) == list("ABCDEFGH")
    assert all(np.asarray(d["56Fe"]).size == 2000 for d in window.data_by_sample.values())


def test_only_the_calibration_window_answers(window, runs):
    """The main window stays locked, and so does everything during a calibration job."""
    from ui.busy_lock import busy
    clicks = []
    target = next(b for b in window.findChildren(QPushButton) if b.text() == "Results")
    target.clicked.disconnect()
    target.clicked.connect(lambda *_: clicks.append("main"))
    window.import_samples(runs)

    def try_both():
        window.open_ionic_calibration()
        sensitivity = window.ionic_calibration_window
        button = QPushButton("Test", sensitivity)
        button.setGeometry(300, 300, 80, 30)
        button.show()
        button.clicked.connect(lambda *_: clicks.append("sensitivity"))
        press(button)
        press(target)
        assert clicks == ["sensitivity"]
        with busy(sensitivity, "Reading calibration files", own_progress=True):
            press(button)
            press(card_button(window, "Transport Rate"))
            for kind in (QEvent.Type.MouseButtonPress, QEvent.Type.MouseButtonRelease):
                middle = QPointF(button.rect().center())
                QApplication.postEvent(button, QMouseEvent(
                    kind, middle, button.mapToGlobal(middle), Qt.MouseButton.LeftButton,
                    Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier))
        QApplication.processEvents()
        assert clicks == ["sensitivity"] and window.transport_rate_window is None
        press(button)
        assert clicks == ["sensitivity"] * 2

    ran = during(window, (loaded(window, 1), try_both))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert len(ran) == 1


def test_a_window_opened_from_the_calibration_is_free(window, runs):
    """The periodic table of the transport rate has no parent, and can be used."""
    from widget.periodic_table_widget import PeriodicTableWidget
    window.import_samples(runs)
    seen = []

    def open_table():
        window.open_transport_rate_calibration()
        window.transport_rate_window.activateWindow()
        QApplication.processEvents()
        table = window.transport_rate_window.table = PeriodicTableWidget()
        table.show()
        button = QPushButton("Test", table)
        button.setGeometry(10, 10, 80, 30)
        button.show()
        button.clicked.connect(lambda *_: seen.append(True))
        press(button)
        table.close()

    during(window, (loaded(window, 1), open_table))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert seen == [True]


def test_the_strip_shows_the_progress_and_goes_away(window, runs):
    """One line in the calibration window follows the import, says it is done, then goes."""
    window.import_samples(runs)
    texts = []

    def strips():
        return [s for s in window.ionic_calibration_window.findChildren(WaitStrip) if s.isVisible()]

    ran = during(window, (loaded(window, 1), window.open_ionic_calibration),
                 (loaded(window, 3), lambda: texts.append(
                     [(s.title.text(), s.bar.value(), window.progress_bar.value()) for s in strips()])))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert len(ran) == 2 and len(texts[0]) == 1
    title, percent, below = texts[0][0]
    assert title == "Loading elements" and 0 < percent == below
    assert [s.note.text() for s in strips()] == ["Finished. Go back to the main window to continue."]
    window.ionic_calibration_window.hide()
    assert strips() == []


def test_a_calibration_window_gets_one_strip(window):
    """Also when the lock looks at the window again before the strip is drawn."""
    with busy(window, "Loading elements", beside=WHILE_LOADING):
        window.open_ionic_calibration()
        busy_lock()._refresh()
        QTest.qWait(50)
        assert len(window.ionic_calibration_window.findChildren(WaitStrip)) == 1


def test_isotopes_chosen_in_sensitivity_wait_for_the_import(window, runs):
    """The samples get them after the import, and reopening the window keeps them."""
    window.import_samples(runs)
    seen = []

    def choose():
        window.open_ionic_calibration()
        window.ionic_calibration_window.on_selection_confirmed({"Fe": [FE], "Au": [AU]})
        seen.append(dict(window.selected_isotopes))
        window.open_ionic_calibration()
        seen.append(dict(window.ionic_calibration_window.selected_isotopes))

    during(window, (loaded(window, 1), choose))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert seen == [{"Fe": [FE]}, {"Fe": [FE], "Au": [AU]}]
    end = time.monotonic() + 10
    while time.monotonic() < end and (is_busy() or window._isotopes_waiting is not None):
        QTest.qWait(20)
    assert window.selected_isotopes == {"Fe": [FE], "Au": [AU]}
    assert all(set(d) == {"56Fe", "197Au"} for d in window.data_by_sample.values())


def test_no_buttons_before_the_isotopes_are_chosen(window, runs, monkeypatch):
    """The first step of an import only shows the card, there is nothing to calibrate yet."""
    masses = sample_reader.SampleReader.get_masses_only

    def slow_masses(path):
        QThread.msleep(100)
        return masses(path)

    monkeypatch.setattr(sample_reader.SampleReader, "get_masses_only", staticmethod(slow_masses))
    seen = []

    def look():
        card, = window.findChildren(WaitCover)
        seen.append((card.title.text(), [b.text() for b in card.buttons]))

    during(window, (lambda: len(window.samples) >= 1 and window.findChildren(WaitCover), look))
    window.import_samples(runs)
    during(window, (loaded(window, 1), look))
    window.handle_isotopes_selected({"Fe": [FE]})
    assert seen == [("Importing samples", []), ("Loading elements", ["Sensitivity", "Transport Rate"])]


def test_the_periodic_table_waits_for_the_user(window, runs):
    """It does not cover the calibration window, and shows on coming back."""
    window.import_samples(runs[:2])
    window.handle_isotopes_selected({"Fe": [FE]})
    window.periodic_table_widget.close()
    ran = during(window, (loaded(window, 3), window.open_ionic_calibration),
                 (lambda: True, lambda: window.ionic_calibration_window.activateWindow()))
    window.import_samples(runs[2:])
    assert len(ran) == 2 and len(window.data_by_sample) == 4
    QTest.qWait(50)
    table = window.periodic_table_widget
    assert not table.isVisible()
    assert list(window.ionic_calibration_window.periodic_table.all_masses) == sorted(window.all_masses)
    window.ionic_calibration_window.hide()
    window.activateWindow()
    for _ in range(100):
        QTest.qWait(20)
        if table.isVisible():
            break
    assert table.isVisible()
    table.close()


def test_closing_the_window_forgets_the_waiting_periodic_table(window, runs):
    window.import_samples(runs[:1])
    window.isotope_chooser.waiting = True
    window.unsaved_changes = False
    window.close()
    window.isotope_chooser.show_waiting()
    assert window.periodic_table_widget is None


def test_closing_the_window_stops_the_import(window, runs):
    """No further sample is read once the window is gone."""
    from ui.main_window import MainWindow
    other = MainWindow()
    other.show()


    def answer():
        box = QApplication.activeModalWidget()
        next(b for b in box.buttons() if b.text() == "Close Window").click()

    read = other.samples
    during(other, (lambda: len(read) >= 1, other.close),
           (lambda: isinstance(QApplication.activeModalWidget(), QMessageBox), answer))
    other.import_samples(runs * 50)
    assert not is_busy() and len(read) < 200


def test_no_buttons_while_a_project_opens(window, monkeypatch):
    """The card of an opening project shows its progress and nothing else."""
    from save_export import project_reader
    real = project_reader._read_all_arrays

    def slow(zf, entries):
        for item in real(zf, entries):
            QThread.msleep(200)
            yield item

    monkeypatch.setattr(project_reader, "_read_all_arrays", slow)
    seen = []

    def look():
        card, = window.findChildren(WaitCover)
        seen.append((card.title.text(), card.buttons))

    during(window, (lambda: window.data_by_sample and window.findChildren(WaitCover), look))
    assert window.project_manager.load_project(str(PROJECT))
    assert seen == [("Opening project", [])]


def test_an_untouched_project_has_no_unsaved_changes(window):
    """Opening a project does not count as a change."""
    assert window.project_manager.load_project(str(PROJECT))
    assert not window.unsaved_changes


def test_calibration_folders_load_before_any_sample(window, tmp_path):
    """Sensitivity accepts folders while the main window has no masses to compare with."""
    window.open_ionic_calibration()
    folder = write_run(tmp_path, "standard")
    window.ionic_calibration_window.add_standards([folder])
    assert list(window.ionic_calibration_window.standards) == [folder]
    window.ionic_calibration_window.data_modified = False
