"""The main window's old per-sample attributes are views on ``mw.samples``."""
import pathlib

import numpy as np
import pytest
from nu_run import write_run
from PySide6.QtWidgets import QApplication

from core.model import LEGACY_FIELDS, SampleFlagView, SampleStore, SampleView


@pytest.fixture
def make_window():
    QApplication.instance() or QApplication([])
    from mainwindow import MainWindow
    made = []

    def make():
        w = MainWindow()
        made.append(w)
        return w

    yield make
    for w in made:
        w.unsaved_changes = False
        w.close()


def test_every_old_attribute_is_a_view_on_the_store(make_window):
    w = make_window()
    assert isinstance(w.samples, SampleStore)
    for name in LEGACY_FIELDS:
        assert isinstance(getattr(w, name), (SampleView, SampleFlagView)), name
        assert getattr(w, name) is getattr(w, name)


def test_old_attributes_and_samples_show_the_same_data(make_window):
    w = make_window()
    sig = np.arange(4.0)
    w.data_by_sample["S1"] = {55.93: sig}
    w.sample_dilutions["S1"] = 5.0
    w.needs_initial_detection.add("S1")
    s = w.samples["S1"]
    assert s.signals.channels[55.93] is sig
    assert s.info.dilution == 5.0
    assert s.detection.needs_initial_detection is True
    s.info.dilution = 7.0
    assert w.sample_dilutions["S1"] == 7.0


def test_assigning_a_new_dict_or_set_replaces_the_content(make_window):
    w = make_window()
    w.sample_dilutions["A"] = 1.0
    w.sample_dilutions = {"B": 2.0}
    assert dict(w.sample_dilutions) == {"B": 2.0}
    w.needs_initial_detection = {"B", "C"}
    assert set(w.needs_initial_detection) == {"B", "C"}
    w.needs_initial_detection = set()
    assert set(w.needs_initial_detection) == set()


def test_reset_empties_every_sample(make_window):
    w = make_window()
    w.data_by_sample["S1"] = {1.0: np.zeros(2)}
    w.sample_run_info["S1"] = {}
    w.reset_data_structures()
    assert len(w.samples) == 0


def test_two_windows_keep_their_own_samples(make_window):
    a, b = make_window(), make_window()
    a.sample_dilutions["S1"] = 3.0
    assert "S1" not in b.sample_dilutions
    assert a.samples is not b.samples


def _fill_every_field(w, name):
    from core.model import SampleFlagView
    for legacy in LEGACY_FIELDS:
        view = getattr(w, legacy)
        if isinstance(view, SampleFlagView):
            view.add(name)
        else:
            view[name] = {"value": legacy}


def test_remove_sample_drops_all_its_fields_and_keeps_the_others(make_window, monkeypatch):
    import mainwindow
    w = make_window()
    _fill_every_field(w, "S1")
    _fill_every_field(w, "S2")
    monkeypatch.setattr(mainwindow.QMessageBox, "question",
                        staticmethod(lambda *a, **k: mainwindow.QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(mainwindow.QMessageBox, "information", staticmethod(lambda *a, **k: None))
    w.remove_sample("S1")
    left = [legacy for legacy in LEGACY_FIELDS if "S1" in getattr(w, legacy)]
    assert left == []
    assert "S1" not in w.samples
    assert all("S2" in getattr(w, legacy) for legacy in LEGACY_FIELDS)
    assert "30 data structures" in w.status_label.text()


def test_filled_count_counts_values_and_flags_that_are_on():
    from core.model import Sample
    s = Sample("S1")
    assert s.filled_count() == 0
    s.info.dilution = 2.0
    s.signals.raw_spectrum_missing = True
    s.detection.needs_initial_detection = False
    assert s.filled_count() == 2


def test_a_sample_that_cannot_be_read_is_named_and_the_others_are_loaded(
        make_window, tmp_path, monkeypatch):
    import mainwindow
    shown = []
    monkeypatch.setattr(mainwindow.QMessageBox, "warning",
                        staticmethod(lambda *a, **k: shown.append(a[2])))
    w = make_window()
    w.process_folders([write_run(tmp_path, name) for name in "ABC"])
    for part in pathlib.Path(tmp_path, "B").glob("*.integ"):
        part.unlink()
    w.handle_isotopes_selected({"Fe": [55.93494], "Au": [196.96655]})
    assert len(shown) == 1 and "B" in shown[0] and "A:" not in shown[0]
    assert [len(w.data_by_sample.get(name) or ()) for name in "ABC"] == [2, 0, 2]


def test_an_error_of_the_csv_import_is_shown(make_window, monkeypatch):
    import mainwindow
    shown = []
    monkeypatch.setattr(mainwindow.QMessageBox, "critical",
                        staticmethod(lambda *a, **k: shown.append(a[2])))
    make_window().handle_error("no such column")
    assert "no such column" in shown[0]
