"""The settings table, the sigma, Batch Edit, the regions on the plot and Detect Peaks."""
from __future__ import annotations

import numpy as np
import pytest
from plotted import drawn, legend
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMessageBox, QWidget

from app import detection
from tools.parameters_table import COL_ALPHA, COL_INCLUDE, COL_METHOD, COL_MIN_CONT, COL_SIGMA
from ui.panels import detection as panel_module
from widget.wrap_row import WrapRow

pytestmark = pytest.mark.usefixtures("no_errors")


@pytest.fixture
def window(project_window):
    """Two detected samples, on the iron of the first one; nothing waits."""
    project_window.detect_particles()
    project_window.unsaved_changes = False
    return project_window


def edit(window, name, column, value, role=Qt.ItemDataRole.EditRole):
    """Change a cell of the settings table, as its editor does."""
    model = window.parameters_table.model()
    model.setData(model.index(window.parameters_table.row_of(name), column), value, role)


def waiting(window):
    return {sample: [isotope.name for isotope in isotopes]
            for sample, isotopes in detection.waiting(window).items()}


def particles_with(window, sample, name):
    """How many particles of a sample have an isotope."""
    return sum(name in particle["elements"]
               for particle in window.sample_particle_data[sample].to_dicts())


def sigmas(window, sample):
    return {name: values["sigma"] for name, values in window.sample_parameters[sample].items()}


def open_sample(window, number):
    window.on_sample_selected(window.sample_table.item(number, 0))


def test_a_setting_is_kept_at_once(window):
    first = window.current_sample
    edit(window, "56Fe", COL_MIN_CONT, 3.0)
    assert window.sample_parameters[first]["56Fe"]["min_continuous"] == 3
    assert window.unsaved_changes and waiting(window) == {first: ["56Fe"]}
    edit(window, "56Fe", COL_MIN_CONT, 1.0)
    assert waiting(window) == {}


def test_a_typed_alpha_stays(window):
    first = window.current_sample
    edit(window, "56Fe", COL_ALPHA, 1e-4)
    window.detect_particles()
    assert window.sample_parameters[first]["56Fe"]["alpha"] == 1e-4
    edit(window, "197Au", COL_METHOD, "Manual")
    assert not window.sample_parameters[first]["197Au"].get("alpha_user_set")


def test_an_editor_that_is_only_opened_changes_nothing(window):
    """Its box has fewer decimals than the setting."""
    first, table = window.current_sample, window.parameters_table
    window.sample_parameters[first]["56Fe"]["sigma"] = 0.45678
    window.detection_panel.refresh()
    before = repr(window.sample_parameters[first])
    index = table.model().index(table.row_of("56Fe"), COL_SIGMA)
    editor = table.itemDelegate().createEditor(table, None, index)
    table.itemDelegate().setEditorData(editor, index)
    table.itemDelegate().setModelData(editor, table.model(), index)
    assert editor.value() == 0.457 and repr(window.sample_parameters[first]) == before
    editor.setValue(0.5)
    table.itemDelegate().setModelData(editor, table.model(), index)
    assert sigmas(window, first)["56Fe"] == 0.5


def test_an_isotope_left_out_of_one_sample_stays_in_the_others(window):
    first, second = window.samples.names()
    before = particles_with(window, second, "56Fe")
    edit(window, "56Fe", COL_INCLUDE, Qt.CheckState.Unchecked, Qt.ItemDataRole.CheckStateRole)
    detection.change_settings(window, second, "197Au", {"min_continuous": 2})
    window.detect_particles()
    assert window.sample_detected_peaks[first]["56Fe"] == []
    assert particles_with(window, first, "56Fe") == 0
    assert particles_with(window, second, "56Fe") == before > 0


def test_an_isotope_the_open_sample_does_not_have_stays_in_the_others(window):
    """It is not in the table, but it was measured in the second sample."""
    first, second = window.samples.names()
    before = particles_with(window, second, "197Au")
    del window.data_by_sample[first]["197Au"]
    detection.clear(window, [first, second])
    open_sample(window, 0)
    assert window.parameters_table.row_of("197Au") == -1
    window.detect_particles()
    assert particles_with(window, second, "197Au") == before > 0
    assert waiting(window) == {}


def test_particles_of_an_older_project_get_their_isotope_back(window):
    """Up to version 1.15, an isotope left out of the open sample was missing in all."""
    window.saturation_filter_button.setChecked(False)
    first, second = window.samples.names()
    good, untouched = window.sample_particle_data[second].to_dicts(), window.sample_particle_data[first]
    peaks = window.sample_detected_peaks[second]
    iron = peaks.pop("56Fe")
    detection.build_particles(window, second)
    peaks["56Fe"] = iron
    assert particles_with(window, second, "56Fe") == 0
    detection.update_opened_project(window)
    assert particles_with(window, second, "56Fe") == sum("56Fe" in p["elements"] for p in good) > 0
    assert len(window.sample_particle_data[second]) == len(good)
    assert window.sample_particle_data[first] is untouched


def test_every_isotope_has_its_own_regions(window):
    """The plot shows those of the open isotope; each one waits for its own."""
    first, plot = window.current_sample, window.plot_widget
    window._exclusion_regions_by_sample.pop(first, None)
    window.detect_particles()

    def look_at(name):
        window.parameters_table_clicked(window.parameters_table.row_of(name), 0)

    def kept():
        return {(region["element_key"], region["bounds"])
                for region in window._exclusion_regions_by_sample[first]}

    look_at("56Fe")
    plot.add_exclusion_region(0.05, 0.10, scope="element")
    look_at("197Au")
    assert plot.get_exclusion_regions() == []
    plot.add_exclusion_region(0.20, 0.25, scope="element")
    assert kept() == {("56Fe", (0.05, 0.10)), ("197Au", (0.20, 0.25))}
    assert waiting(window) == {first: ["197Au", "56Fe"]}
    look_at("56Fe")
    assert plot.get_exclusion_regions() == [(0.05, 0.10, "element")]
    plot.clear_exclusion_regions()
    assert kept() == {("197Au", (0.20, 0.25))} and waiting(window) == {first: ["197Au"]}


def test_nothing_is_detected_inside_a_region(window):
    first = window.current_sample
    time = window.time_array_by_sample[first]
    peaks = window.sample_detected_peaks[first]["56Fe"]
    peak = peaks[len(peaks) // 2]
    begin, end = time[peak["left_idx"]] - 1e-4, time[peak["right_idx"]] + 1e-4
    window.plot_widget.add_exclusion_region(begin, end, scope="element")
    signal = window.data_by_sample[first]["56Fe"].copy()
    window.detect_particles()
    left = [time[p["left_idx"]] for p in window.sample_detected_peaks[first]["56Fe"]]
    assert left and not any(begin <= t <= end for t in left)
    assert np.array_equal(window.data_by_sample[first]["56Fe"], signal)
    assert waiting(window) == {}


def test_a_sample_that_is_imported_again_waits(window, monkeypatch):
    first, second = window.samples.names()
    channels, time = window.data_by_sample[second], window.time_array_by_sample[second]
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.StandardButton.Yes)
    monkeypatch.setattr(QMessageBox, "information", lambda *a, **k: None)
    window.sample_table.remove(second)
    window.data_by_sample[second], window.time_array_by_sample[second] = channels, time
    assert waiting(window) == {second: [isotope.name for isotope in window.isotopes]}


class Dialog:
    """Batch Parameters for all samples, answered with Apply after some changes."""

    def __init__(self, monkeypatch, window, isotopes, change=lambda dialog: None):
        def answer(dialog):
            names = {plain: shown for shown, plain in dialog._names.items()}
            dialog.isotopes.choose(names[name] for name in isotopes)
            dialog.samples.choose_shown(True)
            self.shown = dialog.fields["method"].currentText()
            change(dialog)
            self.note, self.can_apply = dialog.note.text(), dialog.apply_button.isEnabled()
            return QDialog.DialogCode.Accepted

        monkeypatch.setattr(panel_module.BatchSettingsDialog, "exec", answer)
        window.detection_panel.edit_several()


def set_field(name, value):
    return lambda dialog: dialog.fields[name].setValue(value)


def test_batch_edit_keeps_the_sigma_of_each_isotope(window, monkeypatch):
    second = window.samples.names()[1]
    window.detection_panel.sigma_per_isotope_radio.setChecked(True)
    detection.change_settings(window, second, "56Fe", {"sigma": 0.8, "_sigma_from_sia": True})
    Dialog(monkeypatch, window, ["56Fe", "197Au"], set_field("min_continuous", 2))
    settings = window.sample_parameters[second]
    assert settings["56Fe"]["sigma"] == 0.8 and settings["56Fe"]["min_continuous"] == 2
    assert settings["197Au"]["min_continuous"] == 2 and settings["48Ti"]["min_continuous"] == 1


def test_batch_edit_shows_the_method_and_leaves_the_alpha_automatic(window, monkeypatch):
    """The alpha it shows is the one chosen for the first isotope."""
    first, second = window.samples.names()
    for sample in (first, second):
        for name in ("48Ti", "56Fe", "197Au"):
            detection.change_settings(window, sample, name, {"method": "Automatic", "alpha": 1e-7})
    Dialog(monkeypatch, window, ["56Fe"])
    assert not window.sample_parameters[second]["56Fe"].get("alpha_user_set")
    Dialog(monkeypatch, window, ["56Fe"], set_field("alpha", 1e-4))
    assert window.sample_parameters[second]["56Fe"]["alpha"] == 1e-4
    assert window.sample_parameters[second]["56Fe"]["alpha_user_set"]
    for name in window.sample_parameters[first]:
        detection.change_settings(window, first, name, {"method": "Manual"})
    window.sample_table.open(second)
    assert Dialog(monkeypatch, window, ["48Ti"]).shown == "Manual"


def test_batch_edit_changes_only_what_the_user_changed(window, monkeypatch):
    """All settings of the first isotope were given to all chosen ones."""
    first, second = window.samples.names()
    detection.change_settings(window, first, "48Ti", {"method": "Manual", "manual_threshold": 77.0})
    detection.change_settings(window, second, "197Au", {"integration_method": "Midpoint", "iterative": False})
    before = {(sample, name): dict(settings) for sample in (first, second)
              for name, settings in window.sample_parameters[sample].items()}
    asked = Dialog(monkeypatch, window, ["48Ti", "56Fe", "197Au"], set_field("min_continuous", 3))
    assert asked.can_apply and "Minimum points" in asked.note and "3 isotopes in 2 samples" in asked.note
    for (sample, name), settings in before.items():
        assert window.sample_parameters[sample][name] == {**settings, "min_continuous": 3}


def test_batch_edit_says_what_differs(window, monkeypatch):
    first, second = window.samples.names()
    for name in ("48Ti", "56Fe"):
        detection.change_settings(window, first, name, {"valley_ratio": 0.3})
    texts = []

    def look(dialog):
        texts.append((dialog._now["valley_ratio"].text(), dialog._now["min_continuous"].text(),
                      dialog._now["alpha"].text(), dialog.values()))
        dialog.fields["share_split_counts"].setCurrentText("No")
        dialog.ticks["valley_ratio"].setChecked(True)
        texts.append(dialog.values())

    asked = Dialog(monkeypatch, window, ["48Ti"], look)
    assert texts[0][:2] == ("2 different values now", "") and texts[0][3] == {}
    assert texts[1] == {"share_split_counts": False, "valley_ratio": 0.3}
    assert asked.can_apply and not Dialog(monkeypatch, window, [], look).can_apply


def test_batch_edit_ticks_what_the_isotopes_have_in_common(window, monkeypatch):
    first = window.samples.names()[0]
    detection.change_settings(window, first, "48Ti", {"valley_ratio": 0.3})
    ticked = []

    def look(dialog):
        ticked.append({name for name, tick in dialog.ticks.items() if tick.isChecked()})

    asked = Dialog(monkeypatch, window, ["48Ti", "56Fe"], look)
    assert ticked[0] == {"include", "method", "min_continuous", "iterative", "window",
                         "integration_method", "split_method", "share_split_counts"}
    assert not asked.can_apply and "already" in asked.note


def test_batch_edit_has_one_field_for_the_window(window, monkeypatch):
    """There were two: one for having a window, and one for its size."""
    first, second = window.samples.names()[:2]
    detection.change_settings(window, first, "56Fe", {"use_window_size": True, "window_size": 800})
    shown = []

    def look(dialog):
        field = dialog.fields["window"]
        shown.append((field.text(), dialog.ticks["window"].isChecked()))
        field.setValue(0)
        shown.append((field.text(), dialog.values()))
        field.stepBy(1)
        shown.append((field.text(), dialog.values()))
        field.setValue(3)
        field.editingFinished.emit()
        shown.append((field.text(), dialog.values()))

    asked = Dialog(monkeypatch, window, ["56Fe"], look)
    assert shown[0] == ("800 points", False) and "Background window" in asked.note
    assert shown[1:] == [("Whole run", {"use_window_size": False}),
                         ("5000 points", {"use_window_size": True, "window_size": 5000}),
                         ("10 points", {"use_window_size": True, "window_size": 10})]
    for sample in (first, second):
        settings = window.sample_parameters[sample]["56Fe"]
        assert settings["use_window_size"] and settings["window_size"] == 10


def test_batch_edit_never_has_a_manual_and_an_automatic_threshold(window, monkeypatch):
    """Both could be ticked, and only one of them was used."""
    seen = []

    def look(dialog):
        def state():
            return {name: (dialog.ticks[name].isChecked(), dialog.fields[name].isEnabled())
                    for name in ("manual_threshold", "alpha", "iterative")}

        dialog.fields["alpha"].setValue(1e-3)
        seen.append(state())
        dialog.fields["method"].setCurrentText("Manual")
        dialog.fields["manual_threshold"].setValue(80)
        seen.append(state())
        seen.append(dialog.values())
        dialog.fields["split_method"].setCurrentText("No Splitting")
        assert not dialog.fields["valley_ratio"].isEnabled() and not dialog.ticks["share_split_counts"].isChecked()

    Dialog(monkeypatch, window, ["56Fe"], look)
    assert seen[0] == {"manual_threshold": (False, False), "alpha": (True, True), "iterative": (True, True)}
    assert seen[1] == {"manual_threshold": (True, True), "alpha": (False, False), "iterative": (False, False)}
    assert seen[2] == {"method": "Manual", "manual_threshold": 80.0}
    for sample in window.samples.names():
        settings = window.sample_parameters[sample]["56Fe"]
        assert settings["method"] == "Manual" and settings["split_method"] == "No Splitting"
        assert not settings.get("alpha_user_set")


def test_after_batch_edit_the_plot_follows_the_detection(window, monkeypatch):
    """The open isotope stays open, so its new peaks are shown."""
    window.open_isotope_named("56Fe")
    before = len(window.detected_peaks["56Fe"])
    Dialog(monkeypatch, window, ["56Fe"], set_field("min_continuous", 2))
    assert window.parameters_table.currentRow() == window.parameters_table.row_of("56Fe")
    window.detect_particles()
    marked, _ = drawn(window.plot_widget, "Peak Maximum")
    assert len(marked) == len(window.detected_peaks["56Fe"]) < before
    assert legend(window.plot_widget)[0] == "Mass ⁵⁶Fe"


def test_the_sigma_of_one_isotope(window):
    """Only that isotope gets it, and it stays when that of the others changes."""
    first, second = window.samples.names()
    panel = window.detection_panel
    panel.sigma_per_isotope_radio.setChecked(True)
    before = sigmas(window, first)
    edit(window, "197Au", COL_SIGMA, 0.71)
    assert sigmas(window, first) == {**before, "197Au": 0.71}
    assert waiting(window) == {first: ["197Au"]}
    open_sample(window, 1)
    open_sample(window, 0)
    panel.sigma_spinbox.setValue(0.6)
    assert sigmas(window, first) == {"48Ti": 0.6, "56Fe": 0.6, "197Au": 0.71}
    assert set(sigmas(window, second).values()) == {0.6}
    panel.sigma_global_radio.setChecked(True)
    assert set(sigmas(window, first).values()) == {0.6}


def test_undo_takes_a_setting_back(window):
    first, undo = window.current_sample, window._undo_manager
    undo._maybe_record()
    edit(window, "56Fe", COL_MIN_CONT, 4.0)
    window.detection_panel.sigma_per_isotope_radio.setChecked(True)
    undo._maybe_record()
    undo.undo()
    row = window.parameters_table.row_of("56Fe")
    assert window.sample_parameters[first]["56Fe"]["min_continuous"] == 1
    assert window.parameters_table.get_row_params(row)["min_continuous"] == 1
    assert window.detection_panel.sigma_global_radio.isChecked()
    undo.redo()
    assert window.sample_parameters[first]["56Fe"]["min_continuous"] == 4
    assert window.detection_panel.sigma_per_isotope_radio.isChecked()


def test_undo_takes_the_linear_range_filter_back(window):
    """Its particles are there again, and its button says that it is off."""
    first, undo = window.current_sample, window._undo_manager
    window.saturation_filter_button.setChecked(False)
    peaks = window.sample_detected_peaks[first]["56Fe"]
    count = len(peaks)
    window.saturation_limit_overrides = {"56Fe": float(np.median([peak["max_height"] for peak in peaks]))}
    undo._maybe_record()
    window.saturation_filter_button.setChecked(True)
    undo._maybe_record()
    assert len(window.sample_detected_peaks[first]["56Fe"]) < count
    undo.undo()
    assert len(window.sample_detected_peaks[first]["56Fe"]) == count
    assert window.saturation_filter_button.text() == "Linear-range filter: OFF"
    assert not window.saturation_filter_button.isChecked()
    undo.redo()
    assert len(window.sample_detected_peaks[first]["56Fe"]) < count
    assert window.saturation_filter.excluded_time(first) > 0


def test_the_linear_range_filter_reaches_the_samples_that_are_not_open(window):
    """What it removes is gone from their particles too, as soon as they are detected."""
    second = window.samples.names()[1]
    heights = sorted(peak["max_height"] for peak in window.sample_detected_peaks[second]["56Fe"])
    window.saturation_limit_overrides = {"56Fe": float(heights[len(heights) // 2])}
    window.saturation_filter.enabled = True
    detection.mark(window, second, ["56Fe"])
    window.detect_particles()
    assert window.saturation_filtered_peaks[second]["56Fe"]
    after = window.sample_particle_data[second].to_dicts()
    detection.build_particles(window, second)
    assert after == window.sample_particle_data[second].to_dicts()


def test_the_rows_turn_red_after_the_detection(window):
    """When nearly all peaks of an isotope are close to the noise."""
    first, table = window.current_sample, window.parameters_table
    row = table.row_of("56Fe")
    index = table.model().index(row, 0)
    assert table.model().data(index, Qt.ItemDataRole.BackgroundRole) is None
    window.sample_detected_peaks[first]["56Fe"] = [{**peak, "SNR": 1.0} for peak
                                                   in window.sample_detected_peaks[first]["56Fe"]]
    detection.mark(window, first, ["48Ti"])
    window.detect_particles()
    assert table.model().data(index, Qt.ItemDataRole.BackgroundRole) is not None


def test_the_search_is_for_isotopes_and_stays_when_another_sample_is_opened(window):
    """The method "Automatic" of the others also has these letters."""
    window.detection_panel.search_box.setText("au")
    open_sample(window, 1)
    table = window.parameters_table
    assert [table.item(row, 0).text() for row in range(table.rowCount())
            if not table.isRowHidden(row)] == ["197Au"]


def test_detect_again_is_for_one_isotope_or_all(window, monkeypatch):
    first, second = window.samples.names()
    jobs = []
    whole = detection.detect
    monkeypatch.setattr(detection, "detect", lambda window, todo, *a: jobs.append(
        {sample: [isotope.name for isotope in isotopes] for sample, isotopes in todo.items()})
        or whole(window, todo, *a))
    window.detection_panel.detect_again(second, ["56Fe"])
    window.detection_panel.detect_again(first)
    assert jobs == [{second: ["56Fe"]}, {first: [isotope.name for isotope in window.isotopes]}]
    assert waiting(window) == {}


def test_the_button_says_how_many_isotopes_wait(window, monkeypatch):
    panel = window.detection_panel
    monkeypatch.setattr(panel_module.QGuiApplication, "applicationState",
                        staticmethod(lambda: Qt.ApplicationState.ApplicationActive))
    window.show()
    edit(window, "56Fe", COL_MIN_CONT, 3.0)
    assert panel.detect_button.toolTip().startswith("1 isotope(s) waiting")
    window.detect_particles()
    assert "waiting" not in panel.detect_button.toolTip()
    assert window.status_label.text().endswith("Processed 1 changed elements")


def test_the_user_is_told_when_a_detection_fails(window, monkeypatch):
    first = window.current_sample
    edit(window, "56Fe", COL_MIN_CONT, 3.0)
    monkeypatch.setattr(window.peak_detector, "find_in_signals", lambda time, searches: {})
    window.detect_particles()
    assert window.status_label.text().startswith("1 of 1 elements could not be detected")
    assert waiting(window) == {first: ["56Fe"]}



def test_the_row_of_choices_wraps_when_one_of_them_grows(window):
    """The peak centre method has a text where the overlap has a narrow box."""
    groups = [QLabel("Sigma"), QLabel("Coincidence")]
    page = QWidget()
    row = WrapRow(groups, spacing=20, parent=page)
    row.resize(sum(group.sizeHint().width() for group in groups) + 30, 40)
    page.show()
    QApplication.processEvents()
    assert row._lines == [2]
    groups[1].setText("a much longer text than there is room for in this row")
    QApplication.processEvents()
    assert row._lines == [1, 1]
    page.close()
    page.deleteLater()


def test_what_the_method_does_not_use_cannot_be_edited(window):
    """An alpha and the iterative threshold could be changed beside a manual threshold, without any effect."""
    from tools.parameters_table import COL_ALPHA, COL_ITERATIVE, COL_METHOD, COL_THRESHOLD
    model = window.parameters_table.model()
    row = window.parameters_table.row_of("56Fe")

    def usable():
        return [bool(model.index(row, column).flags() & Qt.ItemFlag.ItemIsEditable)
                for column in (COL_THRESHOLD, COL_ALPHA, COL_ITERATIVE)]

    assert usable() == [False, True, True]
    edit(window, "56Fe", COL_METHOD, "Manual")
    assert usable() == [True, False, False]
    assert "Manual" in model.index(row, COL_ALPHA).data(Qt.ItemDataRole.ToolTipRole)
