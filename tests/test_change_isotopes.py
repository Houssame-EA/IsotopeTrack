"""Choosing other isotopes: where their signals come from, and going back when they are out of reach."""
from __future__ import annotations

import shutil
from types import SimpleNamespace

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication, QMessageBox

from app import isotopes
from core.model import Isotope, MassRules
from core.model.sample import SampleStore
from ui.dialogs import open_data

FE, AU, TI, AG = {"Fe": [55.93494]}, {"Au": [196.96655]}, {"Ti": [47.94795]}, {"Ag": [106.90509]}
MASS = {name: masses[0] for part in (FE, AU, TI, AG) for name, masses in part.items()}


def choice(*parts):
    return {element: list(masses) for part in parts for element, masses in part.items()}


@pytest.fixture
def runs(tmp_path):
    """Two run folders with particles, and a third without gold and silver."""
    return [write_run(tmp_path, "A", every=60), write_run(tmp_path, "B", every=60, seed=1),
            write_run(tmp_path, "C", every=60, seed=2, masses=(47.948, 55.935))]


@pytest.fixture
def window(runs, monkeypatch):
    """Three samples with iron and titanium that are detected. A message box fails the test."""
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    for kind in ("critical", "warning", "question", "information"):
        monkeypatch.setattr(QMessageBox, kind, lambda *a: pytest.fail(str(a[1:])))
    win = MainWindow()
    win.show()
    app.processEvents()
    win.import_samples(runs)
    win.handle_isotopes_selected(choice(FE, TI))
    win.isotope_chooser.table.hide()
    win.detect_particles()
    yield win
    win.unsaved_changes = False
    win.close()


def signals(window):
    """The elements that each sample has a signal of."""
    return {name: sorted(isotope.lstrip("0123456789") for isotope in channels)
            for name, channels in window.data_by_sample.items()}


def marked(window):
    """The elements that are marked in the periodic table."""
    return sorted(symbol for symbol, button in window.isotope_chooser.table.buttons.items()
                  if button.isotope_display and button.isotope_display.selected_isotopes)


def gone(runs):
    for run in runs:
        shutil.move(run, run + " gone")


def test_what_is_open_stays_open(window):
    """The first isotope of the first sample was opened after every change."""
    window.sample_table.open("B")
    window.open_isotope_named("56Fe")
    window.handle_isotopes_selected(choice(FE, TI, AU))
    assert (window.current_sample, window.open_isotope.name) == ("B", "56Fe")
    assert signals(window) == {"A": ["Au", "Fe", "Ti"], "B": ["Au", "Fe", "Ti"], "C": ["Fe", "Ti"]}
    window.handle_isotopes_selected(choice(AU, TI))
    assert (window.current_sample, window.open_isotope.name) == ("B", "48Ti")
    assert window.sample_table.currentRow() == 1


def test_giving_up_changes_nothing(window, runs, monkeypatch):
    """The removed isotope was chosen again, but its signals and peaks were gone."""
    before = {name: dict(channels) for name, channels in window.data_by_sample.items()}
    peaks, particles = len(window.sample_detected_peaks["B"]["48Ti"]), window.sample_particle_data["B"]
    gone(runs)
    asked = []
    monkeypatch.setattr(open_data, "ask_to_reconnect", lambda window, gone: asked.append(list(gone)))
    window.isotope_chooser.table.update_selection(choice(AU))
    window.handle_isotopes_selected(choice(FE, AU))
    assert asked == [["A", "B"]]
    assert window.selected_isotopes == choice(FE, TI) and marked(window) == ["Fe", "Ti"]
    assert signals(window) == {name: ["Fe", "Ti"] for name in "ABC"}
    assert all(window.data_by_sample[name][isotope] is signal
               for name, channels in before.items() for isotope, signal in channels.items())
    assert len(window.sample_detected_peaks["B"]["48Ti"]) == peaks > 10
    assert window.sample_particle_data["B"] is particles
    assert not window.progress_bar.isVisible()


def test_going_on_without_the_samples_that_are_gone(window, runs, monkeypatch):
    """What they miss is looked for again with the next new isotope."""
    gone(runs[:1])
    monkeypatch.setattr(open_data, "ask_to_reconnect", lambda window, gone: "skip")
    window.handle_isotopes_selected(choice(FE, AU))
    assert signals(window) == {"A": ["Fe"], "B": ["Au", "Fe"], "C": ["Fe"]}
    shutil.move(runs[0] + " gone", runs[0])
    window.handle_isotopes_selected(choice(FE, AU, AG))
    assert signals(window) == {"A": ["Ag", "Au", "Fe"], "B": ["Ag", "Au", "Fe"], "C": ["Fe"]}


def test_a_drive_that_comes_back(window, runs, monkeypatch):
    gone(runs)

    def bring_back(window, gone):
        for run in runs:
            shutil.move(run + " gone", run)
        return "retry"

    monkeypatch.setattr(open_data, "ask_to_reconnect", bring_back)
    window.handle_isotopes_selected(choice(FE, TI, AU))
    assert signals(window)["B"] == ["Au", "Fe", "Ti"]


def test_a_drive_that_goes_while_it_is_read(window, runs, monkeypatch):
    """What was read of the new isotope is taken out again."""
    told = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: told.append(a[1:]))
    monkeypatch.setattr("app.samples.source_is_readable", lambda path: True)
    gone(runs[1:2])
    window.handle_isotopes_selected(choice(FE, AU))
    assert [title for title, _ in told] == ["Data Source Lost"] and "'B'" in told[0][1]
    assert signals(window) == {name: ["Fe", "Ti"] for name in "ABC"}
    assert window.selected_isotopes == choice(FE, TI)


def test_an_error_is_shown_and_changes_nothing(window, monkeypatch):
    """It was only written to the log."""
    told = []
    monkeypatch.setattr(QMessageBox, "critical", lambda *a: told.append(a[2]))
    monkeypatch.setattr(isotopes, "add_from_memory", lambda *a: 1 / 0)
    window.handle_isotopes_selected(choice(FE, AU))
    assert len(told) == 1 and "division by zero" in told[0]
    assert window.selected_isotopes == choice(FE, TI) and signals(window)["A"] == ["Fe", "Ti"]


def test_an_undo_step_brings_the_signals_back(window):
    """The isotope was chosen again, but without its signals."""
    steps = window._undo_manager
    steps.stop()
    steps._maybe_record()
    signal = window.data_by_sample["A"]["48Ti"]
    window.handle_isotopes_selected(choice(FE))
    steps._maybe_record()
    steps.undo()
    assert window.selected_isotopes == choice(FE, TI) and marked(window) == ["Fe", "Ti"]
    assert window.data_by_sample["A"]["48Ti"] is signal
    steps.redo()
    assert signals(window)["A"] == ["Fe"] and marked(window) == ["Fe"]


def test_isotopes_come_from_the_project_when_the_runs_are_gone(window, runs, tmp_path):
    from save_export.fast_project_io import save_project_v2
    project = str(tmp_path / "p.itproj")
    window.handle_isotopes_selected(choice(FE, TI, AU))
    signal = window.data_by_sample["B"]["197Au"].copy()
    window.handle_isotopes_selected(choice(FE))
    assert save_project_v2(project, window)
    gone(runs)
    assert window.project_manager.load_project(project)
    window.handle_isotopes_selected(choice(FE, AU, AG))
    assert signals(window) == {"A": ["Ag", "Au", "Fe"], "B": ["Ag", "Au", "Fe"], "C": ["Fe"]}
    assert np.array_equal(window.data_by_sample["B"]["197Au"], signal)


def test_a_project_that_cannot_be_read_any_more(window, runs, tmp_path):
    """The runs are read instead."""
    from save_export.fast_project_io import save_project_v2
    project = tmp_path / "p.itproj"
    window.handle_isotopes_selected(choice(FE))
    assert save_project_v2(str(project), window)
    assert window.project_manager.load_project(str(project))
    project.write_bytes(b"damaged")
    window.handle_isotopes_selected(choice(FE, AU))
    assert signals(window) == {"A": ["Au", "Fe"], "B": ["Au", "Fe"], "C": ["Fe"]}


def fake_window(**signals):
    """A window with one sample, as :func:`app.isotopes.add_from_memory` needs it."""
    store = SampleStore()
    sample = store.ensure("S")
    for name, value in signals.items():
        setattr(sample.signals, name, value)
    window = SimpleNamespace(
        mass_rules=MassRules(),
        samples=store, isotopes=[Isotope(1.0, "H"), Isotope(2.0, "D")],
        **{name: store.view(name) for name in ("data_by_sample", "session_reserve", "sample_detected_peaks")})
    return window, sample


def test_two_isotopes_of_one_channel():
    """58Fe and 58Ni have the same signal; choosing both again raised an error."""
    iron, nickel, signal = Isotope(57.93328, "Fe"), Isotope(57.93535, "Ni"), np.arange(3.0)
    window, sample = fake_window(channels={}, session_reserve={"58Ni": signal})
    assert isotopes.add_from_memory(window, [iron, nickel]) == {}
    assert all(sample.signals.channels[name] is signal for name in ("58Fe", "58Ni"))
    assert sample.signals.session_reserve == {}
    window, sample = fake_window(channels={"58Ni": signal})
    assert isotopes.add_from_memory(window, [iron]) == {} and sample.signals.channels["58Fe"] is signal


def test_an_isobaric_correction_stays_with_its_isotope():
    """The other isotope of the same mass gets what was measured."""
    iron, nickel = Isotope(57.93328, "Fe"), Isotope(57.93535, "Ni")
    measured, corrected = np.arange(3.0), np.zeros(3)
    window, sample = fake_window(channels={"58Ni": corrected}, isobaric_backup={"58Ni": measured})
    isotopes.take_out(window, [nickel])
    assert isotopes.add_from_memory(window, [iron]) == {}
    assert sample.signals.channels["58Fe"] is measured
    assert isotopes.add_from_memory(window, [nickel]) == {}
    assert sample.signals.channels["58Ni"] is corrected and sample.signals.session_reserve == {}


def test_only_what_a_sample_can_have_is_looked_for():
    gold, iron = Isotope(MASS["Au"], "Au"), Isotope(MASS["Fe"], "Fe")
    window, sample = fake_window(channels={}, time=np.arange(3.0))
    window.isotopes = [gold, iron]
    assert isotopes.add_from_memory(window, [gold]) == {"S": [gold]}
    sample.info.masses = [47.9]
    assert isotopes.add_from_memory(window, [gold]) == {}
    sample.info.masses = [47.9, 56.0, 196.8]
    assert isotopes.add_from_memory(window, [gold]) == {"S": [gold, iron]}


def test_a_sample_that_was_never_read_needs_all_isotopes():
    window, _ = fake_window(raw_spectrum_missing=True)
    assert isotopes.add_from_memory(window, []) == {"S": window.isotopes}


def test_particles_are_only_built_again_when_they_change(window, monkeypatch):
    built = []
    monkeypatch.setattr("app.detection.build_particles", lambda window, sample: built.append(sample))
    window.handle_isotopes_selected(choice(FE, TI, AU))
    window.handle_isotopes_selected(choice(FE, TI))
    assert built == []
    window.handle_isotopes_selected(choice(FE))
    assert built == ["A", "B", "C"]


def test_what_changes():
    added, removed = isotopes.difference(choice(FE, TI), choice(AU, FE))
    assert (added, removed) == ([Isotope(MASS["Au"], "Au")], [Isotope(MASS["Ti"], "Ti")])
