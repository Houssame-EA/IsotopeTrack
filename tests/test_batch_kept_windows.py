"""Batch Windows keeps the data of windows closed after they were added."""

import os

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest
from PySide6.QtWidgets import QApplication

from results.canvas import batch as batch_module, batch_dialog, samples, selector_items, selectors


class _Win:
    def __init__(self, num, project, samples):
        self.window_number = num
        self._project_filepath = f"/x/{project}.itproj"
        self.selected_isotopes = {'Fe': [55.9349]}
        self.data_by_sample = {s: {} for s in samples}
        self.sample_particle_data = {s: [{'elements': {'56Fe': 10.0}}] * 3 for s in samples}
        self.sample_mean_signal = {s: {'56Fe': 1.0} for s in samples}


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def windows(monkeypatch):
    w1, w2, w3 = _Win(1, "B4-6", ["B4_1", "B4_2"]), _Win(2, "B7-8", ["B7_1"]), _Win(3, "BF-3", ["BF_1"])
    open_now = [w1, w2]
    monkeypatch.setattr(samples, "main_windows", lambda: list(open_now))
    monkeypatch.setattr(batch_module, "main_windows", lambda: list(open_now))
    monkeypatch.setattr(batch_dialog, "main_windows", lambda: list(open_now))
    monkeypatch.setattr(selector_items, "main_windows", lambda: list(open_now))
    monkeypatch.setattr(selectors, "concentration_meta_of", lambda w, s: None)
    monkeypatch.setattr(batch_module, "concentration_meta_of", lambda w, s: None)
    return w1, w2, w3, open_now


def _node(windows):
    w1, w2, _, _ = windows
    node = batch_module.BatchSampleSelectorNode()
    node.selected_windows = [w1, w2]
    node.get_output_data()
    return node


def test_closed_window_data_is_kept(windows):
    w1, w2, _, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    out = node.get_output_data()
    assert out['sample_names'] == ["B7_1 [W2 (B7-8)]", "B4_1 [W1 (B4-6)]", "B4_2 [W1 (B4-6)]"]
    assert len(out['particle_data']) == 9
    assert node.selected_windows == [w1]
    assert list(node.kept_parts()) == ["W2 (B7-8)"]


def test_kept_window_stays_when_a_new_window_is_added(windows):
    w1, w2, w3, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    open_now.append(w3)
    node.apply_selection([w1, w3], ["W2 (B7-8)"])
    names = node.get_output_data()['sample_names']
    assert "B7_1 [W2 (B7-8)]" in names and "BF_1 [W3 (BF-3)]" in names


def test_unticked_or_removed_window_leaves_the_batch(windows):
    w1, w2, w3, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    open_now.append(w3)
    node.kept_parts()
    node.apply_selection([w1, w3], [])
    names = node.get_output_data()['sample_names']
    assert not any("W2" in n for n in names)
    assert node.get_output_data()['source_windows'] == 2


def test_saved_snapshot_is_split_per_window():
    snap = {'sample_names': ["A_1 [W1 (P)]", "B_1 [W2 (Q)]"],
            'particle_data': [{'source_sample': "A_1 [W1 (P)]", 'source_window': "W1 (P)"},
                              {'source_sample': "B_1 [W2 (Q)]", 'source_window': "W2 (Q)"}],
            'available_isotopes': {'Fe': [55.9349]},
            'mean_signal': {"A_1 [W1 (P)]": {'56Fe': 2.0}}}
    parts = batch_module.BatchSampleSelectorNode.split_snapshot(snap)
    assert sorted(parts) == ["W1 (P)", "W2 (Q)"]
    assert len(parts["W1 (P)"]['particles']) == 1


def test_dialog_lists_kept_windows_and_remove_drops_them(app, windows):
    w1, w2, _, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    dlg = batch_dialog.BatchSampleSelectorDialog(None, previously_selected=node.selected_windows,
                                       kept_parts=node.kept_parts())
    assert dlg.get_selection() == ([w1], ["W2 (B7-8)"])
    assert "3 samples" in dlg.preview_label.text()
    dlg._remove_kept("W2 (B7-8)")
    assert dlg.get_selection() == ([w1], [])
    dlg.deleteLater()


def test_same_project_can_only_be_ticked_once(app, windows):
    w1, w2, _, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    w2b = _Win(5, "B7-8", ["B7_1"])
    open_now.append(w2b)
    dlg = batch_dialog.BatchSampleSelectorDialog(None, previously_selected=node.selected_windows,
                                       kept_parts=node.kept_parts())
    reopened = next(cb for cb in dlg.window_checkboxes if cb.window_ref is w2b)
    kept = dlg.kept_checkboxes["W2 (B7-8)"]
    assert kept.isChecked() and not reopened.isChecked()
    reopened.setChecked(True)
    assert not kept.isChecked()
    kept.setChecked(True)
    assert not reopened.isChecked()
    dlg.deleteLater()


def test_open_window_replaces_a_kept_window_of_the_same_project(windows):
    w1, w2, _, open_now = windows
    node = _node(windows)
    open_now.remove(w2)
    node.kept_parts()
    w2b = _Win(5, "B7-8", ["B7_1"])
    open_now.append(w2b)
    node.apply_selection([w1, w2b], ["W2 (B7-8)"])
    names = node.get_output_data()['sample_names']
    assert names.count("B7_1 [W5 (B7-8)]") == 1
    assert not any("W2 (B7-8)" in n for n in names)


def test_unsaved_windows_are_never_treated_as_the_same_project():
    assert samples.project_key("W1 (Unnamed)") is None
    assert samples.project_key("W3 (B7-8)") == "b7-8"


def test_a_window_without_a_transport_rate_is_named(app):
    """Its particles have no mass, which the list of windows says."""
    from PySide6.QtWidgets import QLabel
    from results.canvas.batch_dialog import BatchSampleSelectorDialog

    def part(known):
        return {"names": ["S"], "particles": [], "concentration_meta": {"S": {"te_available": known}}}

    dialog = BatchSampleSelectorDialog(None, kept_parts={"W1 (A)": part(True), "W2 (B)": part(False)})
    assert len(dialog.findChildren(QLabel, "batchNoRate")) == 1
    assert dialog.kept_rows["W2 (B)"].findChild(QLabel, "batchNoRate") is not None
