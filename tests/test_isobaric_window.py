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
from ui.dialogs import isobaric

CD, SN = "114Cd", "118Sn"
SEL = {"Cd": [113.903358], "Sn": [117.901606]}


@pytest.fixture
def window():
    QApplication.instance() or QApplication([])
    from ui.main_window import MainWindow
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
    corrections = window.isobaric_corrector.corrections()
    assert any(c.enabled and c.analyte_label == "Cd 114" for c in corrections)


def test_preview_changes_nothing(window):
    before = np.array(window.data_by_sample["A"][CD], copy=True)
    preview = window.isobaric_corrector.preview()
    assert CD in preview
    assert np.all(preview[CD]["corrected"] <= preview[CD]["raw"])
    assert np.array_equal(window.data_by_sample["A"][CD], before)
    assert not window.isobaric_applied


def test_apply_then_revert_restores_the_raw_signal(window):
    raw = {s: np.array(window.data_by_sample[s][CD], dtype=float) for s in ("A", "B")}
    window.sample_detected_peaks["A"] = {"114Cd": [{"left_idx": 1, "right_idx": 2}]}
    assert isobaric.apply(window) == 2
    assert window.isobaric_applied and window.isobaric_corrector.applied
    for s in ("A", "B"):
        assert np.all(window.data_by_sample[s][CD] < raw[s])
        assert np.array_equal(window._isobaric_raw_backup[s][CD], raw[s])
    assert window.data is window.data_by_sample["A"]
    assert "A" not in window.sample_detected_peaks and "A" in window.needs_initial_detection
    assert "cleared" in window.status_label.text()
    isobaric.revert(window)
    assert not window.isobaric_applied
    for s in ("A", "B"):
        assert np.array_equal(window.data_by_sample[s][CD], raw[s])
    assert dict(window._isobaric_raw_backup) == {}


def test_each_sample_is_looked_through_for_itself(window):
    """The isotopes of the open sample were used for all of them."""
    raw = _raw(window)
    del window.data_by_sample["A"][SN]
    assert isobaric.apply(window) == 1
    assert np.array_equal(window.data_by_sample["A"][CD], raw["A"])
    assert np.all(window.data_by_sample["B"][CD] < raw["B"])
    assert window.isobaric_corrector.applied_samples() == ["B"]


def test_an_isotope_of_the_same_mass_gets_the_measured_signal(window):
    """It got the one that was corrected for the other isotope."""
    raw = _raw(window)["A"]
    isobaric.apply(window)
    window.selected_isotopes["Sn"].append(113.902783)
    assert isotopes.add_from_memory(window, [Isotope(113.902783, "Sn")]) == {}
    assert np.array_equal(window.data["114Sn"], raw)


def test_applying_twice_corrects_once(window):
    """The second time was subtracted from the first."""
    raw = np.array(window.data_by_sample["A"][CD], dtype=float)
    isobaric.apply(window)
    once = window.data_by_sample["A"][CD].copy()
    isobaric.apply(window)
    assert np.array_equal(window.data_by_sample["A"][CD], once)
    assert np.array_equal(window._isobaric_raw_backup["A"][CD], raw)
    isobaric.revert(window)
    assert np.array_equal(window.data_by_sample["A"][CD], raw)


def test_an_opened_project_knows_what_is_corrected(window, tmp_path):
    """It took the corrected signals for measured ones, and Apply subtracted once more."""
    raw, path = _raw(window), tmp_path / "p.itproj"
    isobaric.apply(window, ["A"])
    once = window.data_by_sample["A"][CD].copy()
    assert save_project_v2(path, window)
    with zipfile.ZipFile(path) as file, file.open("arrays/A.npz") as entry:
        arrays = np.load(entry)
        assert arrays["__mass_safe_keys__"].tolist() == ["mass_113.903358", "mass_117.901606"]
        assert np.array_equal(arrays["mass_113.903358"], once)
    assert window.project_manager.load_project(str(path))
    assert window.isobaric_corrector.applied_samples() == ["A"]
    isobaric.apply(window, ["A"])
    assert np.array_equal(window.data_by_sample["A"][CD], once)
    isobaric.revert(window)
    assert all(np.array_equal(window.data_by_sample[s][CD], raw[s]) for s in ("A", "B"))


def test_a_corrected_isotope_that_is_taken_out(window, tmp_path):
    """It comes back as it was, and the project keeps what was measured."""
    raw, cadmium = _raw(window)["A"], Isotope(113.903358, "Cd")
    isobaric.apply(window, ["A"])
    once = window.data[CD]
    isotopes.take_out(window, [cadmium])
    assert not window.isobaric_applied
    assert save_project_v2(tmp_path / "p.itproj", window)
    assert np.array_equal(read_reserve_channel(tmp_path / "p.itproj", "A", cadmium.mass), raw)
    assert isotopes.add_from_memory(window, [cadmium]) == {} and window.data[CD] is once
    assert window.isobaric_applied
    isotopes.take_out(window, [cadmium])
    isobaric.revert(window)
    assert isotopes.add_from_memory(window, [cadmium]) == {} and np.array_equal(window.data[CD], raw)
    assert window.project_manager.load_project(str(tmp_path / "p.itproj"))
    assert "A" not in window._isobaric_raw_backup


def test_only_the_corrected_samples_are_detected_again(window):
    del window.data_by_sample["B"][SN]
    peaks = {"114Cd": [{"left_idx": 1, "right_idx": 2}]}
    window.sample_detected_peaks.update({"A": dict(peaks), "B": dict(peaks)})
    isobaric.apply(window)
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
    assert isobaric.apply(window, ["A"]) == 1
    assert np.all(window.data_by_sample["A"][CD] < raw["A"])
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert "B" in window.sample_detected_peaks


def test_revert_one_sample_keeps_the_other_corrected(window):
    raw = _raw(window)
    isobaric.apply(window)
    corrected_b = np.array(window.data_by_sample["B"][CD], copy=True)
    isobaric.revert(window, ["A"])
    assert np.array_equal(window.data_by_sample["A"][CD], raw["A"])
    assert np.array_equal(window.data_by_sample["B"][CD], corrected_b)
    assert window.isobaric_corrector.applied_samples() == ["B"]
    assert window.isobaric_applied
    isobaric.revert(window, ["B"])
    assert not window.isobaric_applied
    assert np.array_equal(window.data_by_sample["B"][CD], raw["B"])


def test_reverting_an_uncorrected_sample_does_nothing(window):
    isobaric.apply(window, ["A"])
    window.sample_detected_peaks["B"] = {"114Cd": []}
    isobaric.revert(window, ["B"])
    assert window.isobaric_corrector.applied_samples() == ["A"]
    assert "B" in window.sample_detected_peaks


@pytest.fixture
def dialog(window):
    from ui.dialogs.isobaric_window import IsobaricCorrectionDialog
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


@pytest.fixture
def kept(monkeypatch):
    """The equations of the user, kept in memory instead of the file."""
    from utils import isobaric_correction
    saved = {}
    monkeypatch.setattr(isobaric_correction, "load_overrides", lambda *a: dict(saved))
    monkeypatch.setattr(isobaric_correction, "save_overrides",
                        lambda overrides, *a: (saved.clear(), saved.update(overrides)))
    return saved


def test_an_isotope_can_be_left_out(window, kept, dialog):
    """Every equation that could be calculated was applied."""
    dialog.reload()
    equation = dialog._chosen()
    assert equation.isotope.name == CD and equation.ready
    raw = _raw(window)
    dialog.table.cellWidget(0, 0).setChecked(False)
    assert dialog.table.item(0, 3).text() == "not used" and not dialog.apply_btn.isEnabled()
    assert kept == {"eq::Cd 114": {"off": True}}
    dialog.reload()
    assert not dialog._chosen().used
    dialog.table.cellWidget(0, 0).setChecked(True)
    assert not kept
    dialog.apply_btn.click()
    assert not np.array_equal(window.data_by_sample["A"][CD], raw["A"])


def test_an_equation_of_the_user(window, kept, dialog):
    dialog.reload()
    dialog.expr_edit.setText("raw - 2*Sn118")
    dialog.expr_edit.textEdited.emit("raw - 2*Sn118")
    assert kept == {"eq::Cd 114": {"expr": "raw - 2*Sn118"}} and not dialog.reset_btn.isHidden()
    dialog.expr_edit.setText("raw - 2*")
    dialog.expr_edit.textEdited.emit("raw - 2*")
    assert "Not used" in dialog.state_label.text() and kept["eq::Cd 114"]["expr"] == "raw - 2*Sn118"
    dialog.reset_btn.click()
    assert not kept and dialog.expr_edit.text() == dialog._chosen().usual


def test_an_isotope_that_the_equation_needs_can_be_added(window, kept, dialog, monkeypatch):
    """The window said that a channel was not measured, also when the isotope was only not chosen."""
    from ui import importing
    window.selected_isotopes = {"Cd": SEL["Cd"]}
    for sample in ("A", "B"):
        window.data_by_sample[sample].pop(SN)
    window.all_masses = [113.9034, 117.9016]
    dialog.reload()
    assert dialog.table.item(0, 3).text() == "needs ¹¹⁸Sn"
    assert dialog.add_isotope.text() == "Add ¹¹⁸Sn" and not dialog.add_isotope.isHidden()
    asked = []
    monkeypatch.setattr(importing, "change_isotopes", lambda window, chosen: asked.append(chosen))
    dialog.add_isotope.click()
    assert list(asked[0]) == ["Cd", "Sn"]
    window.all_masses = [113.9034]
    dialog.reload()
    assert dialog.add_isotope.isHidden()


def test_the_texts_can_be_read_in_dark_mode(window, kept, dialog):
    """The rows were black on a dark background."""
    from tools.theme import theme
    before = theme.palette.name
    theme.set_theme("dark")
    dialog.reload()
    assert dialog.table.item(0, 2).foreground().color().lightness() > 150
    theme.set_theme(before)
