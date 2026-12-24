"""No click reaches the main window while it opens, saves, detects or imports."""

from __future__ import annotations

import json
import pathlib

import numpy as np
import pytest
from PySide6.QtCore import QEventLoop, Qt, QThread, QTimer, Signal
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QMessageBox, QPushButton

from ui.busy_lock import WaitCover, is_busy

PROJECT = pathlib.Path(__file__).parent / "data" / "old_project_v2.itproj"


@pytest.fixture
def window(monkeypatch):
    """A main window whose buttons only count their clicks."""
    from mainwindow import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[2:])))
    win = MainWindow()
    win.resize(1700, 1200)
    win.show()
    app.processEvents()
    win.reached = []
    win.titles = set()
    win.targets = [b for b in win.findChildren(QPushButton)
                   if b.text() in ("Import Data", "Add/Edit Elements", "Results", "Detect Peaks")]
    assert len(win.targets) == 4
    for button in win.targets:
        button.clicked.disconnect()
        button.clicked.connect(lambda *_, n=button.text(): win.reached.append((n, is_busy())))
    win.tries = 0
    timer = QTimer(win)
    timer.setInterval(0)
    timer.timeout.connect(lambda: _use_mouse_and_keyboard(win))
    timer.start()
    yield win
    timer.stop()
    assert not is_busy()
    assert win.findChildren(WaitCover) == [] or not any(
        c.isVisible() for c in win.findChildren(WaitCover))
    win.unsaved_changes = False
    win.close()


def _use_mouse_and_keyboard(win):
    """Click every button and press the space bar, as an impatient user."""
    if not is_busy():
        return
    win.tries += 1
    win.titles |= {c.title.text() for c in win.findChildren(WaitCover)}
    for button in win.targets:
        QTest.mouseClick(win.windowHandle(), Qt.MouseButton.LeftButton,
                         Qt.KeyboardModifier.NoModifier,
                         button.mapTo(win, button.rect().center()))
    win.targets[0].setFocus()
    QTest.keyClick(win.windowHandle(), Qt.Key.Key_Space)


def assert_locked(win, title):
    """The user tried, nothing was reached during the work, and the card named it."""
    assert win.tries > 0
    assert [name for name, busy in win.reached if busy] == []
    assert title in win.titles


def test_opening_and_detecting(window):
    """Opening a project and detecting its particles."""
    assert window.project_manager.load_project(str(PROJECT))
    assert_locked(window, "Opening project")
    window.tries = 0
    window.needs_initial_detection = set(window.data_by_sample)
    window.detect_particles()
    assert_locked(window, "Detecting particles")


def test_saving(window, tmp_path, monkeypatch):
    """A save in the background keeps the window locked until the file is written."""
    from save_export import project_manager
    real = project_manager.save_project_v2

    def slow(*args, **kwargs):
        QThread.msleep(500)
        return real(*args, **kwargs)

    window.project_manager.load_project(str(PROJECT))
    monkeypatch.setattr(project_manager, "save_project_v2", slow)
    window._project_filepath = str(tmp_path / "saved.itproj")
    window.tries = 0
    done = []
    loop = QEventLoop()
    window.project_manager.save_project(on_complete=lambda ok: (done.append((ok, is_busy())), loop.quit()))
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    assert done == [(True, False)]
    assert_locked(window, "Saving project")
    assert (tmp_path / "saved.itproj").exists()


def _run_folder(root, name):
    folder = root / name
    folder.mkdir()
    (folder / "run.info").write_text(json.dumps({"SampleName": name}))
    return str(folder)


class _FakeReader(QThread):
    """Reads no file: 200 ms per sample, then one signal per mass."""

    progress = Signal(int)
    finished = Signal(object, object, object, str, str)
    error = Signal(str)

    def __init__(self, folder, masses, name):
        super().__init__()
        self.masses = masses
        self.name = name

    @staticmethod
    def get_masses_only(_folder):
        """The masses every folder has."""
        return [55.9349, 106.905]

    def run(self):
        """Hand over the signals."""
        self.msleep(200)
        self.finished.emit({m: np.zeros(50) for m in self.masses}, {}, np.arange(50) / 1e3, self.name, '')


def test_importing_and_choosing_elements(window, tmp_path, monkeypatch):
    """Reading run folders, then loading the chosen isotope for each sample."""
    import mainwindow
    monkeypatch.setattr(mainwindow, "DataProcessThread", _FakeReader)
    window.process_folders([_run_folder(tmp_path, n) for n in ("A", "B", "C")])
    assert list(window.sample_to_folder_map) == ["A", "B", "C"]
    assert_locked(window, "Importing samples")
    window.tries = 0
    window.handle_isotopes_selected({"Fe": [55.9349]})
    assert sorted(window.data_by_sample) == ["A", "B", "C"]
    assert_locked(window, "Loading elements")


def test_no_recovery_file_while_busy(window, monkeypatch):
    """Autosave waits until the project is open."""
    from ui.busy_lock import busy
    autosave = window._autosave
    window.project_manager.load_project(str(PROJECT))
    window.unsaved_changes = True
    written = []
    monkeypatch.setattr(autosave, "_write", written.append)
    monkeypatch.setattr(autosave, "_last_write_ms", -10 ** 9)
    with busy(window, "Opening project"):
        autosave._poll()
        assert written == []
    autosave._poll()
    assert len(written) == 1


def test_a_project_from_the_finder_waits(window, monkeypatch):
    """Double-clicking a project file does nothing while the app is busy."""
    from Run import IsotopeTrackApplication
    from ui.busy_lock import busy
    opened = []
    monkeypatch.setattr(window, "load_project", lambda filepath: opened.append(filepath), raising=False)

    class App:
        """Only what the method reads."""

        main_windows = [window]

    with busy(window, "Importing samples"):
        assert IsotopeTrackApplication._dispatch_open(App(), "a.itproj")
    assert opened == []
    assert IsotopeTrackApplication._dispatch_open(App(), "a.itproj")
    assert opened == ["a.itproj"]


def test_reading_the_single_ion_file(window, monkeypatch):
    """The window is locked while the SIA file is read, and free after it."""
    from loading.SIA_manager import SIAWorker

    def slow(worker, *_):
        QThread.msleep(400)
        worker.error.emit("stopped by the test")

    monkeypatch.setattr(SIAWorker, "process_sia_data", slow)
    monkeypatch.setattr(type(window.sia_manager), "_themed_msgbox", lambda *a, **k: None)
    window.sia_manager._start_sia_processing("folder", "nu")
    assert is_busy()
    end = QTimer(window)
    loop = QEventLoop()
    end.timeout.connect(lambda: is_busy() or loop.quit())
    end.start(20)
    QTimer.singleShot(20000, loop.quit)
    loop.exec()
    end.stop()
    assert_locked(window, "Processing SIA")
    assert "stopped by the test" in window.status_label.text()
