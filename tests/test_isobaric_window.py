"""Isobaric corrections applied through the main window and IsobaricCorrector."""
import gc
import zipfile

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from app import isotopes
from core.model import Isotope
from save_export.fast_project_io import save_project_v2
from save_export.isotope_reserve import read_reserve_channel

CD, SN = "114Cd", "118Sn"
SEL = {"Cd": [113.903358], "Sn": [117.901606]}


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
    window.sample_detected_peaks["A"] = {"114Cd": [{"left_idx": 1, "right_idx": 2}]}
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


def test_each_sample_is_looked_through_for_itself(window):
    """The isotopes of the open sample were used for all of them."""
    raw = _raw(window)
    del window.data_by_sample["A"][SN]
    assert window.apply_isobaric_correction() == 1
    assert np.array_equal(window.data_by_sample["A"][CD], raw["A"])
    assert np.all(window.data_by_sample["B"][CD] < raw["B"])
    assert window.isobaric_corrector.applied_samples() == ["B"]


def test_an_isotope_of_the_same_mass_gets_the_measured_signal(window):
    """It got the one that was corrected for the other isotope."""
    raw = _raw(window)["A"]
    window.apply_isobaric_correction()
    window.selected_isotopes["Sn"].append(113.902783)
    assert isotopes.add_from_memory(window, [Isotope(113.902783, "Sn")]) == {}
    assert np.array_equal(window.data["114Sn"], raw)


def test_applying_twice_corrects_once(window):
    """The second time was subtracted from the first."""
    raw = np.array(window.data_by_sample["A"][CD], dtype=float)
    window.apply_isobaric_correction()
    once = window.data_by_sample["A"][CD].copy()
    window.apply_isobaric_correction()
    assert np.array_equal(window.data_by_sample["A"][CD], once)
    assert np.array_equal(window._isobaric_raw_backup["A"][CD], raw)
    window.revert_isobaric_correction()
    assert np.array_equal(window.data_by_sample["A"][CD], raw)


def test_an_opened_project_knows_what_is_corrected(window, tmp_path):
    """It took the corrected signals for measured ones, and Apply subtracted once more."""
    raw, path = _raw(window), tmp_path / "p.itproj"
    window.apply_isobaric_correction(sample_names=["A"])
    once = window.data_by_sample["A"][CD].copy()
    assert save_project_v2(path, window)
    with zipfile.ZipFile(path) as file, file.open("arrays/A.npz") as entry:
        arrays = np.load(entry)
        assert arrays["__mass_safe_keys__"].tolist() == ["mass_113.903358", "mass_117.901606"]
        assert np.array_equal(arrays["mass_113.903358"], once)
    assert window.project_manager.load_project(str(path))
    assert window.isobaric_corrector.applied_samples() == ["A"]
    window.apply_isobaric_correction(sample_names=["A"])
    assert np.array_equal(window.data_by_sample["A"][CD], once)
    window.revert_isobaric_correction()
    assert all(np.array_equal(window.data_by_sample[s][CD], raw[s]) for s in ("A", "B"))


def test_a_corrected_isotope_that_is_taken_out(window, tmp_path):
    """It comes back as it was, and the project keeps what was measured."""
    raw, cadmium = _raw(window)["A"], Isotope(113.903358, "Cd")
    window.apply_isobaric_correction(sample_names=["A"])
    once = window.data[CD]
    isotopes.take_out(window, [cadmium])
    assert not window.isobaric_applied
    assert save_project_v2(tmp_path / "p.itproj", window)
    assert np.array_equal(read_reserve_channel(tmp_path / "p.itproj", "A", cadmium.mass), raw)
    assert isotopes.add_from_memory(window, [cadmium]) == {} and window.data[CD] is once
    assert window.isobaric_applied
    isotopes.take_out(window, [cadmium])
    window.revert_isobaric_correction()
    assert isotopes.add_from_memory(window, [cadmium]) == {} and np.array_equal(window.data[CD], raw)
    assert window.project_manager.load_project(str(tmp_path / "p.itproj"))
    assert "A" not in window._isobaric_raw_backup


def test_only_the_corrected_samples_are_detected_again(window):
    del window.data_by_sample["B"][SN]
    peaks = {"114Cd": [{"left_idx": 1, "right_idx": 2}]}
    window.sample_detected_peaks.update({"A": dict(peaks), "B": dict(peaks)})
    window.apply_isobaric_correction()
    assert list(window.sample_detected_peaks) == ["B"]


def test_corrector_holds_its_window_weakly(window):
    corrector = window.isobaric_corrector
    assert corrector._window is window
    assert not any(obj is window for obj in gc.get_referents(vars(corrector)))


def _raw(window):
    return {s: np.array(window.data_by_sample[s][CD], dtype=float) for s in ("A", "B")}


def test_apply_to_one_sample_leaves_the_others_raw(window):
    raw = _raw(window)
    window.sample_detected_peaks["B"] = {"114Cd": [{"left_idx": 1, "right_idx": 2}]}
    assert window.apply_isobaric_correction(sample_names=["A"]) == 1
    assert np.all(window.data_by_sample["A"][CD] < raw["A"])
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert "B" in window.sample_detected_peaks


def test_revert_one_sample_keeps_the_other_corrected(window):
    raw = _raw(window)
    window.apply_isobaric_correction()
    corrected_b = np.array(window.data_by_sample["B"][CD], copy=True)
    window.revert_isobaric_correction(["A"])
    assert np.array_equal(window.data_by_sample["A"][CD], raw["A"])
    assert np.array_equal(window.data_by_sample["B"][CD], corrected_b)
    assert window.isobaric_corrector.applied_samples() == ["B"]
    assert window.isobaric_applied
    window.revert_isobaric_correction(["B"])
    assert not window.isobaric_applied
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])


def test_reverting_an_uncorrected_sample_does_nothing(window):
    window.apply_isobaric_correction(sample_names=["A"])
    window.sample_detected_peaks["B"] = {"114Cd": []}
    window.revert_isobaric_correction(["B"])
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert "B" in window.sample_detected_peaks


@pytest.fixture
def dialog(window):
    from widget.isobaric_correction_dialog import IsobaricCorrectionDialog
    dlg = IsobaricCorrectionDialog(window)
    window._isobaric_dialog = dlg
    yield dlg
    dlg.hide()


def test_dialog_this_sample_applies_and_reverts_only_the_preview_sample(window, dialog):
    raw = _raw(window)
    assert dialog.scope_combo.currentIndex() == 0
    assert dialog.scope_combo.itemText(0) == "This sample (A)"
    dialog._on_apply()
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])
    assert dialog.revert_btn.isEnabled()
    dialog.sample_combo.setCurrentText("B")
    assert dialog.scope_combo.itemText(0) == "This sample (B)"
    assert not dialog.revert_btn.isEnabled()
    dialog._on_apply()
    assert sorted(window.isobaric_corrector.applied_samples()) == ["A", "B"]
    dialog._on_revert()
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])


def test_dialog_reapply_on_one_sample_does_not_touch_the_other(window, dialog):
    raw = _raw(window)
    dialog.scope_combo.setCurrentIndex(1)
    dialog._on_apply()
    corrected_b = np.array(window.data_by_sample["B"][CD], copy=True)
    dialog.scope_combo.setCurrentIndex(0)
    dialog._on_apply()
    assert np.array_equal(window.data_by_sample["B"][CD], corrected_b)
    assert np.array_equal(window._isobaric_raw_backup["A"][CD], raw["A"])


def test_dialog_all_samples_applies_and_reverts_everywhere(window, dialog):
    raw = _raw(window)
    dialog.scope_combo.setCurrentIndex(1)
    dialog._on_apply()
    assert sorted(window.isobaric_corrector.applied_samples()) == ["A", "B"]
    dialog._on_revert()
    assert not window.isobaric_applied
    for s in ("A", "B"):
        assert np.array_equal(window.data_by_sample[s][CD], raw[s])
