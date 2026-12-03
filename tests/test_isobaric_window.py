"""Isobaric corrections applied through the main window and IsobaricCorrector."""
import gc

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

CD, SN = 113.903358, 117.901606
SEL = {"Cd": [CD], "Sn": [SN]}


@pytest.fixture
def window():
    QApplication.instance() or QApplication([])
    from mainwindow import MainWindow
    w = MainWindow()
    w.selected_isotopes = {k: list(v) for k, v in SEL.items()}
    rng = np.random.default_rng(1)
    for name in ("A", "B"):
        w.time_array_by_sample[name] = np.arange(2000) * 1e-4
        w.data_by_sample[name] = {CD: rng.poisson(5.0, 2000).astype(np.float32) + 50,
                                  SN: rng.poisson(5.0, 2000).astype(np.float32) + 100}
    w.current_sample = "A"
    w.data = w.data_by_sample["A"]
    yield w
    w.unsaved_changes = False
    w.close()


def test_cd114_is_corrected_with_sn118(window):
    corrections = window.compute_isobaric_corrections()
    assert any(c.enabled and c.analyte_label == "Cd 114" for c in corrections)


def test_preview_changes_nothing(window):
    before = np.array(window.data_by_sample["A"][CD], copy=True)
    preview = window.preview_isobaric_correction()
    assert CD in preview
    assert np.all(preview[CD]["corrected"] <= preview[CD]["raw"])
    assert np.array_equal(window.data_by_sample["A"][CD], before)
    assert not window.isobaric_applied


def test_apply_then_revert_restores_the_raw_signal(window):
    raw = {s: np.array(window.data_by_sample[s][CD], dtype=float) for s in ("A", "B")}
    window.sample_detected_peaks["A"] = {("Cd", CD): [{"left_idx": 1, "right_idx": 2}]}
    assert window.apply_isobaric_correction() == 2
    assert window.isobaric_applied and window.isobaric_corrector.applied
    for s in ("A", "B"):
        assert np.all(window.data_by_sample[s][CD] < raw[s])
        assert np.array_equal(window._isobaric_raw_backup[s][CD], raw[s])
    assert window.data is window.data_by_sample["A"]
    assert "A" not in window.sample_detected_peaks and "A" in window.needs_initial_detection
    assert "cleared" in window.status_label.text()
    window.revert_isobaric_correction()
    assert not window.isobaric_applied
    for s in ("A", "B"):
        assert np.array_equal(window.data_by_sample[s][CD], raw[s])
    assert dict(window._isobaric_raw_backup) == {}


def test_applying_twice_keeps_the_original_raw(window):
    raw = np.array(window.data_by_sample["A"][CD], dtype=float)
    window.apply_isobaric_correction()
    window.apply_isobaric_correction()
    assert np.array_equal(window._isobaric_raw_backup["A"][CD], raw)
    window.revert_isobaric_correction()
    assert np.array_equal(window.data_by_sample["A"][CD], raw)


def test_corrector_holds_its_window_weakly(window):
    corrector = window.isobaric_corrector
    assert corrector._window is window
    assert not any(obj is window for obj in gc.get_referents(vars(corrector)))
