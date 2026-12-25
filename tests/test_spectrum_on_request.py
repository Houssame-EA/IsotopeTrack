"""Older projects read a sample's spectrum from its run folder only when the user asks."""

import json
import types

import numpy as np
import pytest

from app import spectrum
from core.model import Isotope
from save_export.project_manager import samples_waiting_for_spectrum


@pytest.fixture(autouse=True)
def app():
    """The QApplication the wait cursor and the plot need."""
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def write_run(folder, n=3, points=40):
    """A Nu run folder with *n* raw snapshots of *points* points each."""
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "raw.index").write_text(json.dumps([{"FileNum": 1}]))
    records = "".join(json.dumps({"raw": [1] * points}) for _ in range(n))
    (folder / "1.raw").write_text(records)
    return folder


RUN_INFO = {
    "MassCalCoefficients": [0.0, 1e-3], "AverageSingleIonArea": 1.0,
    "SegmentInfo": [{"Num": 1, "AcquisitionTriggerDelayNs": 0.0,
                     "AcquisitionPeriodNs": 50000.0, "AcquisitionCount": 40}]}
"""What the mass of each point is worked out from."""


def window(folder_map, stored=None, on_request=()):
    """The parts of the main window that the spectra need."""
    return types.SimpleNamespace(
        sample_raw_spectrum=dict(stored or {}),
        sample_to_folder_map=dict(folder_map),
        sample_run_info=dict.fromkeys(folder_map, RUN_INFO),
        _raw_spectrum_missing=set(),
        _raw_spectrum_on_request=set(on_request),
        _interference_by_sample={},
    )


def test_opened_project_waits_for_every_sample_saved_without_a_spectrum():
    """Samples with a stored spectrum are ready; the others wait for the user."""
    win = types.SimpleNamespace(
        sample_to_folder_map={"A": "/run/A", "B": "/run/B", "C": "/run/C"},
        sample_raw_spectrum={"A": {"spectrum": np.ones(3), "n_snapshots": 2}, "B": {}})
    assert samples_waiting_for_spectrum(win) == {"B", "C"}
    assert samples_waiting_for_spectrum(types.SimpleNamespace()) == set()


def test_waiting_sample_is_not_looked_up_in_its_folder(tmp_path, monkeypatch):
    """No folder is read on its own for a sample waiting for the user."""
    win = window({"A": write_run(tmp_path / "A")}, on_request={"A"})
    monkeypatch.setattr(spectrum, "_read", lambda *a: pytest.fail("the folder was read"))
    assert spectrum.spectrum_of(win, "A") is None
    assert spectrum.waits(win, "A")


def test_new_sample_is_still_read_from_its_folder(tmp_path):
    """A sample loaded from its folder in this session reads its spectrum as before."""
    win = window({"A": write_run(tmp_path / "A", n=3)})
    found = spectrum.spectrum_of(win, "A")
    assert found.entry["n_snapshots"] == 3 and found.signal.size == found.masses.size == 40
    assert spectrum.spectrum_of(win, "A").entry is found.entry
    assert not spectrum.waits(win, "A")


def test_a_run_without_a_spectrum_is_looked_up_once(tmp_path, monkeypatch):
    """Also when it could not be read."""
    (tmp_path / "A").mkdir()
    win = window({"A": tmp_path / "A"})
    assert spectrum.spectrum_of(win, "A") is None and win._raw_spectrum_missing == {"A"}
    monkeypatch.setattr(spectrum, "_read", lambda *a: pytest.fail("the folder was read again"))
    assert spectrum.spectrum_of(win, "A") is None


def test_loading_reads_the_spectrum_once_and_keeps_it(tmp_path):
    """What was known about the sample without its spectrum is forgotten."""
    win = window({"A": write_run(tmp_path / "A", n=2)}, on_request={"A"})
    win._interference_by_sample["A"] = "old"
    assert spectrum.load(win, "A") is True
    assert "A" not in win._raw_spectrum_on_request and win._interference_by_sample == {}
    assert win.sample_raw_spectrum["A"]["n_snapshots"] == 2


def test_loading_with_the_folder_gone_keeps_waiting(tmp_path):
    """With the drive unplugged the sample keeps its button and nothing is marked missing."""
    win = window({"A": tmp_path / "gone"}, on_request={"A"})
    assert spectrum.load(win, "A") is False
    assert spectrum.waits(win, "A") and "A" not in win._raw_spectrum_missing


def test_loading_a_run_that_cannot_be_read(tmp_path, caplog):
    """It is not tried again and again, and the log says why."""
    def broken(path):
        raise OSError("broken file")

    win = window({"A": write_run(tmp_path / "A")}, on_request={"A"})
    assert spectrum.load(win, "A", broken) is False
    assert not spectrum.waits(win, "A") and "A" in win._raw_spectrum_missing
    assert "Could not read the spectrum of A" in caplog.text


def test_a_sample_is_compared_with_a_blank_that_is_loaded_later(monkeypatch):
    """What was found without the blank, or with another one, is worked out again."""
    compared = []

    def identify(entry, run_info, blank_entry=None, blank_run_info=None):
        compared.append(blank_entry and blank_entry["name"])

    monkeypatch.setattr(spectrum.interference_detection, "identify_run", identify)
    entries = {name: {"spectrum": np.ones(40), "n_snapshots": 1, "name": name}
               for name in ("A", "Blank 1", "Blank 2")}
    win = window({"A": "/run/A"}, stored={"A": entries["A"]})
    found = spectrum.spectrum_of(win, "A")

    def check():
        spectrum.check_peak(win, "A", found, Isotope.named("56Fe"))
        spectrum.check_peak(win, "A", found, Isotope.named("197Au"))

    check()
    for name in ("Blank 1", "Blank 2"):
        win.sample_to_folder_map = {"A": "/run/A", name: f"/run/{name}"}
        win.sample_run_info[name] = RUN_INFO
        win.sample_raw_spectrum[name] = entries[name]
        check()
    assert compared == [None, "Blank 1", "Blank 2"]


def test_the_view_offers_to_load_the_spectrum(project_window, tmp_path):
    """It says where the spectrum would come from, and the button reads it from there."""
    win = project_window
    first, second = win.samples.names()
    for sample, folder in ((first, write_run(tmp_path / "A")), (second, tmp_path / "gone")):
        win.sample_to_folder_map[sample] = str(folder)
        win.sample_run_info[sample] = RUN_INFO
        win.sample_raw_spectrum.pop(sample, None)
        win._raw_spectrum_missing.discard(sample)
        win._raw_spectrum_on_request.add(sample)
    win.plot_panel.show_view("spectrum")
    plot = win.plot_panel.spectrum_plot
    text = plot._message.toPlainText()
    assert str(tmp_path / "A") in text and "not reachable" not in text
    assert plot._action_btn.text() == "Load spectrum from the run folder"
    plot._action_btn.click()
    assert win.sample_raw_spectrum[first]["n_snapshots"] == 3
    assert not plot._message.isVisible() and win.status_label.text() == f"Spectrum of {first} loaded"
    win.on_sample_selected(win.sample_table.item(1, 0))
    assert "not reachable" in plot._message.toPlainText()
    plot._action_btn.click()
    assert win.status_label.text() == f"Run folder of {second} not found"
    assert "not reachable" in plot._message.toPlainText()


def test_spectrum_view_shows_the_button_only_with_an_action():
    """The button appears with a request and goes away with a plain message or a spectrum."""
    from widget.custom_plot_widget import SpectrumPlotWidget
    w = SpectrumPlotWidget()
    w.resize(800, 400)
    w.show()
    clicked = []
    w.show_message("Waiting", ("Load", lambda: clicked.append(1)))
    assert w._action_btn.isVisible() and w._action_btn.text() == "Load"
    w._action_btn.click()
    assert clicked == [1]
    w.show_message("Nothing here")
    assert not w._action_btn.isVisible()
    w.show_message("Waiting", ("Load", lambda: None))
    w.set_spectrum("A", np.linspace(1, 10, 50), np.ones(50))
    assert not w._action_btn.isVisible()
    w.hide()
