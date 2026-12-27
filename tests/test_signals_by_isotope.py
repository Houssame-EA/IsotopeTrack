"""The signals of the samples, which are kept by isotope.

A batch does not have to be uniform: instrument software often writes one file
per element, so that each sample has other isotopes. What a sample was not
measured with is missing in it, and never taken from a neighbour.
"""
from __future__ import annotations

import json
import zipfile

import numpy as np
import pyqtgraph as pg
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication

from app import detection
from app.results import mean_signals
from app.sample_info import masses
from app.signals import trace_of
from core.model import Isotope
from loading.sample_reader import Job, read_samples
from save_export.fast_project_io import load_project_v2, save_project_v2

TI, FE, AU = {"Ti": [47.94795]}, {"Fe": [55.93494]}, {"Au": [196.96655]}


@pytest.fixture
def window():
    from ui.main_window import MainWindow
    app = QApplication.instance() or QApplication([])
    win = MainWindow()
    win.show()
    app.processEvents()
    yield win
    win.unsaved_changes = False
    win.close()


@pytest.fixture
def two_runs(window, tmp_path):
    """The second run was measured without gold, and is open."""
    window.import_samples([write_run(tmp_path, "A", every=60),
                           write_run(tmp_path, "B", every=60, seed=1, masses=(47.948, 55.935))])
    window.handle_isotopes_selected({**TI, **FE, **AU})
    window.isotope_chooser.table.hide()
    window.sample_table.open("B")
    window.detect_particles()
    return window


def test_a_sample_does_not_take_the_signal_of_another_isotope(two_runs):
    window, gold = two_runs, Isotope(196.96655, "Au")
    assert {name: list(signals) for name, signals in window.data_by_sample.items()} == {
        "A": ["48Ti", "56Fe", "197Au"], "B": ["48Ti", "56Fe"]}
    assert trace_of(window, "B", gold) is None and detection.signal_of(window, "B", gold) is None
    assert trace_of(window, "A", gold).signal is window.data_by_sample["A"]["197Au"]
    assert [isotope.name for isotope in detection.measured(window, "B")] == ["48Ti", "56Fe"]
    assert {name: set(means) for name, means in mean_signals(window).items()} == {
        "A": {"48Ti", "56Fe", "197Au"}, "B": {"48Ti", "56Fe"}}
    assert len(window.sample_detected_peaks["A"]["197Au"]) > 10


def test_the_view_of_several_signals_leaves_out_what_was_not_measured(two_runs):
    """It drew the signal of iron under the name of gold."""
    from ui.dialogs.multi_signal import MultiSignalDialog
    dialog = MultiSignalDialog(two_runs)
    dialog.isotopes.choose_shown(True)
    two_runs.plot_panel.show_together(dialog.signals())
    curves = [item.name() for item in two_runs.plot_widget.getPlotItem().items
              if isinstance(item, pg.PlotCurveItem) and item.name()]
    assert curves == ["⁴⁸Ti", "⁵⁶Fe"]
    dialog.close()


def test_one_sample_for_each_element(window, tmp_path):
    """Only the open sample was detected."""
    measured = {"A": "48Ti", "B": "56Fe", "C": "197Au"}
    window.import_samples([write_run(tmp_path, name, every=60, masses=(Isotope.named(isotope).mass,))
                           for name, isotope in measured.items()])
    window.handle_isotopes_selected({**TI, **FE, **AU})
    window.isotope_chooser.table.hide()
    assert {name: list(signals) for name, signals in window.data_by_sample.items()} == {
        name: [isotope] for name, isotope in measured.items()}
    window.detect_particles()
    assert all(len(window.sample_detected_peaks[name][isotope]) > 10
               for name, isotope in measured.items())


def test_a_run_is_read_by_isotope(tmp_path):
    """Two isotopes got the same signal when the whole part of their masses was the same."""
    run = write_run(tmp_path, "A", masses=(14.99, 15.99, 57.94))
    wanted = {name: Isotope.named(name).mass for name in ("16O", "15N", "58Fe", "58Ni", "197Au")}
    (_, (signals, *_), error), = read_samples([Job("A", run, wanted)], lambda step: None)
    assert error is None and list(signals) == ["16O", "15N", "58Fe", "58Ni"]
    assert np.array_equal(signals["58Fe"], signals["58Ni"])
    assert not np.array_equal(signals["16O"], signals["15N"])


def test_a_project_keeps_the_signals_by_mass(two_runs, tmp_path):
    """So that version 1.15 can read them, and unchanged ones are only copied."""
    path = str(tmp_path / "p.itproj")
    before = {name: dict(signals) for name, signals in two_runs.data_by_sample.items()}
    assert save_project_v2(path, two_runs)
    with zipfile.ZipFile(path) as file:
        with file.open("arrays/A.npz") as entry:
            arrays = np.load(entry)
            assert arrays["__mass_keys__"].tolist() == [47.94795, 55.93494, 196.96655]
            assert np.array_equal(arrays["mass_196.966550"], before["A"]["197Au"])
        checksums = json.loads(file.read("manifest.json"))["array_fingerprints"]
    assert two_runs.project_manager.load_project(path)
    assert {name: list(signals) for name, signals in two_runs.data_by_sample.items()} == {
        name: list(signals) for name, signals in before.items()}
    assert all(np.array_equal(two_runs.data_by_sample[name][isotope], signal)
               for name, signals in before.items() for isotope, signal in signals.items())
    assert save_project_v2(path, two_runs)
    with zipfile.ZipFile(path) as file:
        assert json.loads(file.read("manifest.json"))["array_fingerprints"] == checksums


def test_a_signal_that_belongs_to_no_isotope_is_not_lost(two_runs, tmp_path):
    """An older project can have signals of isotopes that are not selected."""
    path = tmp_path / "p.itproj"
    gold = two_runs.data_by_sample["A"]["197Au"].copy()
    assert save_project_v2(str(path), two_runs, include_reserve=False)
    two_runs.selected_isotopes = {**TI, **FE}
    from save_export.fast_project_io import take_signals
    take_signals(two_runs, "A", {47.948: gold, 55.935: gold, 196.967: gold})
    assert list(two_runs.data_by_sample["A"]) == ["48Ti", "56Fe"]
    assert np.array_equal(two_runs.session_reserve["A"]["197Au"], gold)
    two_runs.handle_isotopes_selected({**TI, **FE, **AU})
    assert np.array_equal(two_runs.data_by_sample["A"]["197Au"], gold)
    assert load_project_v2(path, two_runs) and "197Au" in two_runs.data_by_sample["A"]


def test_the_masses_of_an_older_project(two_runs):
    """An isotope that was taken out was measured too."""
    sample = two_runs.samples["A"]
    sample.info.masses, sample.signals.reserve_masses = None, [106.905]
    two_runs.handle_isotopes_selected({**TI, **FE})
    assert masses(sample) == [47.94795, 55.93494, 106.905, Isotope.named("197Au").mass]
