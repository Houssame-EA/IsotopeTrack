"""Data files (CSV, text and Excel): reading them, and importing them as samples."""
from __future__ import annotations

import os

import numpy as np
import pytest
from data_files import COLUMNS, TIME, set_up, table, write_data_file
from PySide6.QtWidgets import QApplication, QMessageBox

from app.isotopes import add_from_memory
from core.model import Isotope
from loading.csv.reader import CPS, masses_of, only_isotopes, read_data_file, setups
from ui import importing
from ui.dialogs import open_data

FE, AG, AU = (Isotope.named(name).mass for name in COLUMNS)


def read(path, masses=None, **settings):
    return read_data_file(path, setups(set_up([path], **settings))[path], masses)


@pytest.mark.parametrize("name", ["A.csv", "A.txt", "A.xlsx"])
def test_a_file_is_read(tmp_path, name):
    path, data = write_data_file(tmp_path / name), table()
    signals, info, time = read(path, dwell_time_ms=0.1)
    assert list(signals) == [FE, AG, AU]
    assert all(np.array_equal(signals[mass], data[column]) for mass, column in zip(signals, COLUMNS))
    assert np.allclose(time, np.arange(len(data)) * 1e-4)
    assert (info["SampleName"], info["OriginalFile"], info["DwellTimeMs"]) == ("A", path, 0.1)
    assert list(read(path, [AU])[0]) == [AU]


def test_what_the_user_set_up_is_followed(tmp_path):
    path, data = write_data_file(tmp_path / "A.csv"), table()
    signals, info, time = read(path, time_column=TIME, time_unit="milliseconds", data_type=CPS,
                               use_calculated_dwell=True, excluded_rows=[0, 2], excluded_columns=["107Ag"])
    kept = data.drop(index=[0, 2])
    assert list(signals) == [FE, AU]
    assert np.allclose(signals[FE], kept["56Fe"] * 1e-4)
    assert np.allclose(time, kept[TIME] / 1000) and info["DwellTimeMs"] == pytest.approx(0.1)


@pytest.mark.parametrize("name", ["A.csv", "A.xlsx"])
def test_each_file_has_its_own_lines_above_the_header(tmp_path, name):
    """The lines of the file that was shown last were left out of every file."""
    plain = write_data_file(tmp_path / f"plain_{name}")
    other = write_data_file(tmp_path / name, above=["Instrument: X", "Operator: Y"])
    config = set_up([plain, other])
    config["files"][1]["skip_rows"] = 2
    for path, setup in setups(config).items():
        assert np.array_equal(read_data_file(path, setup)[0][FE], table()["56Fe"])


def test_a_column_that_is_gone(tmp_path):
    """One is only missing, but without any column the file is not what it was."""
    path = write_data_file(tmp_path / "A.csv", table().drop(columns=["107Ag"]))
    assert list(read(path)[0]) == [FE, AU]
    with pytest.raises(ValueError, match="no column named 107Ag"):
        read(path, [AG])


def test_a_file_without_rows(tmp_path):
    path = write_data_file(tmp_path / "A.csv", table(points=3))
    with pytest.raises(ValueError, match="Every row"):
        read(path, excluded_rows=[0, 1, 2])


def test_only_some_isotopes_of_an_import(tmp_path):
    config = set_up([write_data_file(tmp_path / "A.csv")])
    one = only_isotopes(config, [AU, 1.0])
    assert [masses_of(file) for file in one["files"]] == [[AU]]
    assert masses_of(config["files"][0]) == [FE, AG, AU]


@pytest.fixture
def window(monkeypatch):
    """An empty main window. Importing files sets up all their columns.

    A message box fails the test.
    """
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


def loaded(window):
    return {name: list(channels) for name, channels in window.data_by_sample.items()}


@pytest.mark.parametrize("suffix", [".csv", ".txt", ".xlsx"])
def test_importing_files(window, tmp_path, suffix):
    """More isotopes can be added later, which did nothing for a CSV file."""
    window.import_samples([write_data_file(tmp_path / f"{name}{suffix}", table(seed=seed))
                           for seed, name in enumerate("AB")])
    assert window.sample_table.names() == ["A", "B"] and loaded(window) == {}
    assert window.isotope_chooser.table.isVisible() and window.all_masses == [FE, AG, AU]
    window.handle_isotopes_selected({"Fe": [FE]})
    assert loaded(window) == {"A": ["56Fe"], "B": ["56Fe"]}
    assert window.sample_table.item(0, 1).text() == f"Loaded ({suffix[1:].upper()})"
    assert window.sample_dwell_times["A"] == pytest.approx(window.sample_run_info["A"]["DwellTimeMs"])
    window.handle_isotopes_selected({"Fe": [FE], "Au": [AU]})
    assert loaded(window) == {"A": ["56Fe", "197Au"], "B": ["56Fe", "197Au"]}
    assert np.array_equal(window.data_by_sample["B"]["197Au"], table(seed=1)["197Au"])
    assert not window.progress_bar.isVisible() and window.unsaved_changes
    window.detect_particles()
    assert len(window.sample_detected_peaks["B"]["197Au"]) > 10


def test_files_that_join_get_the_chosen_isotopes(window, tmp_path):
    window.import_samples([write_data_file(tmp_path / "one" / "data.csv")])
    window.handle_isotopes_selected({"Fe": [FE]})
    window.import_samples([write_data_file(tmp_path / "two" / "data.csv", table(seed=5))])
    assert loaded(window) == {"data": ["56Fe"], "data (1)": ["56Fe"]}
    assert not np.array_equal(*(signals["56Fe"] for signals in window.data_by_sample.values()))


def test_a_file_that_is_open_already(window, tmp_path, monkeypatch):
    path = write_data_file(tmp_path / "A.csv")
    window.import_samples([path])
    window.isotope_chooser.table.hide()
    told = []
    monkeypatch.setattr(open_data, "show_not_read", lambda window, problems: told.extend(problems))
    window.import_samples([path])
    assert [name for name, _ in told] == ["A"] and "open already" in told[0][1]
    assert window.sample_table.names() == ["A"] and not window.isotope_chooser.table.isVisible()


def test_a_file_that_is_gone(window, tmp_path, monkeypatch):
    """The others are loaded without it, and the import comes to an end."""
    paths = [write_data_file(tmp_path / f"{name}.csv") for name in "AB"]
    window.import_samples(paths)
    os.remove(paths[1])
    asked = []
    monkeypatch.setattr(open_data, "ask_to_reconnect", lambda window, gone: asked.append(gone) or "skip")
    window.handle_isotopes_selected({"Fe": [FE]})
    assert loaded(window) == {"A": ["56Fe"]} and asked == [{"B": paths[1]}]
    window.handle_isotopes_selected({"Fe": [FE], "Au": [AU]})
    window.handle_isotopes_selected({"Au": [AU]})
    assert loaded(window) == {"A": ["197Au"]} and len(asked) == 2


def test_isotopes_chosen_in_the_sensitivity_window(window, tmp_path):
    """They were not read while data files waited for their isotopes."""
    window.import_samples([write_data_file(tmp_path / "A.csv")])
    window.handle_isotopes_from_calibration({"Au": [AU]})
    for _ in range(50):
        QApplication.processEvents()
    assert loaded(window) == {"A": ["197Au"]}


def test_isotopes_are_added_after_the_project_was_opened_again(window, tmp_path):
    """A project keeps how each file is read."""
    path = write_data_file(tmp_path / "A.csv", above=["Instrument: X"])
    window.import_samples([path])
    window.handle_isotopes_selected({"Fe": [FE]})
    project = str(tmp_path / "p.itproj")
    from save_export.fast_project_io import save_project_v2
    assert save_project_v2(project, window)
    assert window.project_manager.load_project(project)
    assert loaded(window) == {"A": ["56Fe"]} and window.all_masses == [FE, AG, AU]
    window.handle_isotopes_selected({"Fe": [FE], "Ag": [AG]})
    assert np.array_equal(window.data_by_sample["A"]["107Ag"], table()["107Ag"])


def test_a_project_that_does_not_know_the_columns(window, tmp_path, monkeypatch):
    """Up to version 1.15 a project forgot them once a CSV file was read.

    Importing the file again gives them back.
    """
    path = write_data_file(tmp_path / "A.csv")
    window.import_samples([path])
    window.handle_isotopes_selected({"Fe": [FE]})
    del window.samples["A"].info.setup
    del window.samples["A"].info.masses
    told = []
    monkeypatch.setattr(open_data, "show_not_read", lambda window, problems: told.extend(problems))
    window.handle_isotopes_selected({"Fe": [FE], "Au": [AU]})
    assert [name for name, _ in told] == ["A"] and "Import the file again" in str(told[0][1])
    assert loaded(window) == {"A": ["56Fe"]}
    window.import_samples([path])
    assert loaded(window) == {"A": ["56Fe", "197Au"]} and len(told) == 1


def test_files_that_still_wait_in_an_older_project(window, tmp_path):
    """Those that are samples already get their setup, the others are added."""
    from app.samples import take_waiting_files
    paths = [write_data_file(tmp_path / f"{name}.txt") for name in "AB"]
    window.sample_to_folder_map["A"] = tmp_path / "A.txt"
    window.data_by_sample["A"] = {"56Fe": np.zeros(3)}
    take_waiting_files(window, {"csv_config": set_up(paths), "pending_csv_processing": True})
    assert window.samples.names() == ["A", "B"]
    assert all(masses_of(sample.info.setup) == [FE, AG, AU] for sample in window.samples.values())
    window.selected_isotopes = {"Fe": [FE], "Au": [AU]}
    iron, gold = window.isotopes
    assert add_from_memory(window, [gold]) == {"A": [gold], "B": [iron, gold]}
    take_waiting_files(window, {"csv_config": {"files": [{}]}, "pending_csv_processing": True})
    take_waiting_files(window, {})
    assert window.samples.names() == ["A", "B"]
