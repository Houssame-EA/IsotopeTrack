"""Importing samples: their names, and the questions when they do not fit those that are open."""
from __future__ import annotations

import numpy as np
import pytest
from data_files import set_up, write_data_file
from nu_run import MASSES, write_run
from PySide6.QtWidgets import QApplication, QMessageBox

from app import samples
from ui import importing
from ui.dialogs import open_data

FE, AU = 55.93494, 196.96655


@pytest.fixture
def window(monkeypatch):
    """An empty main window. A message box fails the test."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[1:])))
    monkeypatch.setattr(importing, "show_csv_structure_dialog", lambda paths, parent: set_up(paths))
    win = MainWindow()
    win.show()
    app.processEvents()
    yield win
    win.unsaved_changes = False
    win.close()


@pytest.fixture
def others(window, monkeypatch):
    """What would open in new windows: a list of paths for each of them."""
    opened = []
    monkeypatch.setattr(importing, "_open_in_new_window", lambda window, paths: opened.append(paths))
    return opened


def test_samples_of_the_same_name(window, tmp_path):
    folders = [tmp_path / name for name in ("monday", "tuesday", "wednesday")]
    for folder in folders:
        folder.mkdir()
    window.import_samples([write_run(folder, "A") for folder in folders[:2]])
    window.import_samples([write_run(folders[2], "A")])
    assert window.sample_table.names() == ["A", "A (1)", "A (2)"]
    assert len(set(window.sample_to_folder_map.values())) == 3


def test_new_samples_are_unsaved_and_get_the_chosen_isotopes(window, tmp_path):
    window.import_samples([write_run(tmp_path, "A")])
    window.handle_isotopes_selected({"Fe": [FE]})
    window.unsaved_changes = False
    window.import_samples([write_run(tmp_path, "B")])
    assert window.unsaved_changes
    assert [list(signals) for signals in window.data_by_sample.values()] == [["56Fe"], ["56Fe"]]
    assert window.samples["B"].info.masses == pytest.approx(MASSES, abs=1e-3)
    assert not window.progress_bar.isVisible()


def test_folders_without_a_run(window, tmp_path, monkeypatch):
    told = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: told.append(a[2]))
    (tmp_path / "empty").mkdir()
    window.import_samples([str(tmp_path / "empty")])
    assert len(told) == 1 and "No valid data" in told[0]
    window.import_samples([write_run(tmp_path, "A"), str(tmp_path / "empty")])
    assert window.sample_table.names() == ["A"] and len(told) == 1


@pytest.mark.parametrize("answer, names, elsewhere", [
    ("add", ["A", "B"], 0), ("window", ["A"], 1), (None, ["A"], 0)])
def test_another_mass_range(window, others, tmp_path, monkeypatch, answer, names, elsewhere):
    asked = []
    monkeypatch.setattr(open_data, "ask_about_masses", lambda window, other: asked.append(other) or answer)
    window.import_samples([write_run(tmp_path, "A")])
    window.import_samples([write_run(tmp_path, "B", masses=(10.0, 20.0, 55.935))])
    assert window.sample_table.names() == names and len(others) == elsewhere
    assert asked[0].common == 1 and asked[0].new[2] == 3 and asked[0].loaded[2] == 4


@pytest.mark.parametrize("wanted", [True, False])
def test_data_of_another_kind(window, others, tmp_path, monkeypatch, wanted):
    """They do not mix, also not with the samples of a project that was opened."""
    from save_export.fast_project_io import save_project_v2
    asked, project = [], str(tmp_path / "p.itproj")
    monkeypatch.setattr(open_data, "ask_for_new_window",
                        lambda window, loaded, new: asked.append((loaded, new)) or wanted)
    window.import_samples([write_run(tmp_path, "A")])
    window.handle_isotopes_selected({"Fe": [FE]})
    file = write_data_file(tmp_path / "B.csv")
    window.import_samples([file])
    assert save_project_v2(project, window)
    assert window.project_manager.load_project(project)
    window.import_samples([file])
    assert asked == [("nu", "data")] * 2 and others == [[file]] * 2 * wanted
    assert window.sample_table.names() == ["A"]


def test_opening_in_a_new_window(window, tmp_path):
    importing._open_in_new_window(window, [write_run(tmp_path, "A")])
    other = QApplication.instance().main_windows[-1]
    for _ in range(300):
        QApplication.processEvents()
        importing.run_in_background(lambda: None)
        if other.isotope_chooser.table is not None:
            break
    assert other is not window and other.sample_table.names() == ["A"]
    assert window.sample_table.names() == []
    other.unsaved_changes = False
    other.close()


def test_what_the_mass_ranges_tell():
    loaded = [23.0, 56.0, 197.0]
    assert samples.other_masses(loaded, np.array(loaded) + 0.3) is None
    assert samples.other_masses(None, loaded) is None and samples.other_masses(loaded, []) is None
    other = samples.other_masses(loaded, [23.0, 60.0, 61.0, 197.0, 198.5])
    assert (other.loaded, other.new, other.common) == ((23.0, 197.0, 3), (23.0, 198.5, 5), 2)


@pytest.mark.parametrize("info, dwell", [
    ({"SegmentInfo": [{"AcquisitionPeriodNs": 20000.0}], "NumAccumulations1": 2, "NumAccumulations2": 5}, 0.2),
    ({"DwellTimeMs": 0.05, "SegmentInfo": [{"AcquisitionPeriodNs": 1.0}]}, 0.05), ({"DwellTime": 1e-4}, None)])
def test_the_dwell_time_of_a_run(info, dwell):
    assert samples._dwell_time(info) == (dwell if dwell is None else pytest.approx(dwell))


def test_the_date_of_an_analysis():
    assert samples._date("2026-12-01T10:05:00Z") == {
        "date": "2026-12-01", "time": "10:05:00", "raw": "2026-12-01T10:05:00Z"}
    assert samples._date("Unknown") == {"date": "Unknown", "time": "", "raw": "Unknown"}
