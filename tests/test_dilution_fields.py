"""One dilution per sample: set in its window or the export, read by the canvas nodes."""

import pytest
from PySide6.QtCore import QPoint, Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QDialog, QLabel, QMainWindow, QMenu, QProgressBar, QPushButton

from results.figures.base.per_ml import per_ml_factor
from tests.test_canvas_memory import particles
from tools import dilution_utils
from utils import native_menu
from results.canvas import batch as batch_module, batch_dialog, samples, selector_items, selectors, window
from widget import dilution_fields, row_highlight
from widget.dilution_fields import DilutionList, parse_factor

SAMPLES = ["Soil_100X_1", "Soil_50X_2", "Blank"]
COUNTS = dict(zip(SAMPLES, (300, 480, 40)))


class Window(QMainWindow):
    """A main window with a transport rate and 0.02 mL analysed per sample."""

    def __init__(self):
        super().__init__()
        self.window_number = 1
        self.canvas_results_dialog = None
        self.sample_particle_data = {s: particles(n, s, 1) for s, n in COUNTS.items()}
        self.data_by_sample = {s: {} for s in SAMPLES}
        self.sample_to_folder_map = {s: f"/data/{s}" for s in SAMPLES}
        self.sample_dilutions = {}
        self.selected_isotopes = {}
        self.sample_mean_signal = {}

    def effective_volume_ml(self, sample):
        return 0.02

    def get_sample_dilution(self, sample):
        return self.sample_dilutions.get(sample, 1.0)

    def has_transport_rate(self):
        return True


@pytest.fixture
def window(monkeypatch):
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(selectors, "warn_before_changes", lambda *a: True)
    monkeypatch.setattr(batch_module, "warn_before_changes", lambda *a: True)
    return Window()


def _open(monkeypatch, node, window, act, accept=True):
    """Open a node's window, let *act* use it, and press OK or Cancel."""
    def run(dialog):
        act(dialog)
        return QDialog.Accepted if accept else QDialog.Rejected
    monkeypatch.setattr(QDialog, "exec", run)
    return node.configure(window)


def _group(dialog):
    """Put the two soils in one group."""
    for sample in SAMPLES[:2]:
        _row, box, group = dialog._row_widgets[sample]
        box.setChecked(True)
        group.setText("Soil")


@pytest.mark.parametrize("text, factor", [
    ("100", 100), ("100x", 100), ("2.5×", 2.5), ("1:50", 50), ("1/50", 50), ("1e5", 1e5),
    ("2,5", 2.5), ("0.5", None), ("abc", None), ("", None), ("-3", None)])
def test_what_can_be_typed(text, factor):
    assert parse_factor(text) == factor


def _node_fields(dialog):
    return {s: (f.value, f.note.text()) for s, f in dialog.dilution.fields.items()}


def test_the_dilution_window_fills_names_in_and_applies_to_many(window):
    dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
    rows = dialog.list
    assert {s: f.value for s, f in rows.dilution.fields.items()} == {
        "Soil_100X_1": 100, "Soil_50X_2": 50, "Blank": None}
    rows._hl_set(["Soil_50X_2", "Blank"])
    rows._typed.setText("1:8")
    rows.apply_typed()
    assert rows.dilution.values() == {"Soil_100X_1": 100, "Soil_50X_2": 8, "Blank": 8}
    assert rows.dilution.fields["Soil_50X_2"].note.text() == "name: 50×"
    rows.read_names()
    assert rows.dilution.values()["Soil_50X_2"] == 50 and rows.dilution.values()["Blank"] == 8
    rows.dilution.fields["Blank"].edit.setText("nonsense")
    dialog._save()
    assert dict(window.sample_dilutions) == {"Soil_100X_1": 100, "Soil_50X_2": 50, "Blank": 8}
    again = dilution_utils.DilutionFactorDialog(window, SAMPLES)
    again.list.dilution.fields["Blank"].edit.setText("")
    again._save()
    assert "Blank" not in window.sample_dilutions


def test_every_dilution_is_kept_in_the_real_main_window():
    """Saving one sample's dilution once erased those of all the others."""
    from ui.main_window import MainWindow
    QApplication.instance() or QApplication([])
    window = MainWindow()
    names = [f"LiqQuant_13kyrBP_TGP85DA_N151_{i}_2022-12-13_16h40m23s" for i in range(7)] + ["Blank"]
    for name in names:
        window.sample_to_folder_map[name] = f"/data/{name}"
    dialog = dilution_utils.DilutionFactorDialog(window, names)
    dialog.list._hl_set(names[:7])
    dialog.list._typed.setText("100")
    dialog.list.apply_typed()
    dialog._save()
    assert dict(window.sample_dilutions) == dict.fromkeys(names[:7], 100)
    again = dilution_utils.DilutionFactorDialog(window, names)
    assert [f.value for f in again.list.dilution.fields.values()] == [100] * 7 + [None]
    again.list.dilution.set_values({names[0]: 5.0, names[1]: None})
    again._save()
    assert dict(window.sample_dilutions) == {names[0]: 5, **dict.fromkeys(names[2:7], 100)}
    window.deleteLater()


def test_the_dilution_stays_visible_beside_a_long_name(window):
    names = ["LiqQuant_34kyrBP_TGN161DB_N136_blank_2022-12-13_16h50m16s_and_more" * 2]
    rows = DilutionList(window, names, checkable=True)
    rows.resize(560, 300)
    rows.show()
    QApplication.processEvents()
    field = rows.dilution.fields[names[0]]
    assert field.mapTo(rows, field.rect().topRight()).x() < rows.width()
    rows.close()


def test_enter_applies_a_dilution_without_closing_the_window(window):
    dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
    dialog.show()
    rows = dialog.list
    rows._hl_set(["Blank"])
    QTest.keyClicks(rows._typed, "12")
    QTest.keyClick(rows._typed, Qt.Key_Return)
    assert rows.dilution.fields["Blank"].value == 12 and dialog.isVisible()
    field = rows.dilution.fields["Soil_50X_2"]
    field.edit.selectAll()
    QTest.keyClicks(field.edit, "33")
    QTest.keyClick(field.edit, Qt.Key_Return)
    assert field.value == 33 and dialog.isVisible()
    QTest.mouseClick(rows._hl_row["Blank"], Qt.LeftButton)
    QTest.keyClick(rows, Qt.Key_A, Qt.ControlModifier)
    assert len(rows._highlighted) == 3
    dialog.reject()


def test_only_changed_samples_update_the_open_canvas(window):
    asked = []
    window.canvas_results_dialog = type("Canvas", (), {"refresh_data": lambda self, s: asked.append(s)})()
    window.sample_dilutions.update({"Soil_100X_1": 100.0, "Soil_50X_2": 50.0})
    dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
    dialog.list.dilution.set_values({"Blank": 3.0})
    dialog._save()
    assert asked == [{"Blank"}]
    dilution_utils.DilutionFactorDialog(window, SAMPLES)._save()
    assert asked == [{"Blank"}]
    window.canvas_results_dialog = None


def test_groups_count_each_sample_with_its_own_dilution(monkeypatch, window):
    window.sample_dilutions.update({"Soil_100X_1": 100.0, "Soil_50X_2": 50.0})
    node = selectors.MultipleSampleSelectorNode(window)
    seen = {}

    def act(dialog):
        _group(dialog)
        dialog._row_widgets["Blank"][1].setChecked(True)
        seen["text"] = dialog._preview.text()
    assert _open(monkeypatch, node, window, act)
    assert "mixes 50× and 100×" in seen["text"] and "1.30 × 10⁶ particles/mL" in seen["text"]
    assert "No dilution set for 1 of 3 samples" in seen["text"]
    out = node.get_output_data()
    assert per_ml_factor(out, "Soil") * 780 == pytest.approx(780 / (0.02 / 100 + 0.02 / 50))


def test_a_node_keeps_its_own_dilution_until_the_samples_changes(monkeypatch, window):
    """What is typed in a node stays there, and ends when the Dilution window changes it."""
    window.sample_dilutions.update({"Soil_100X_1": 100.0, "Soil_50X_2": 50.0})
    node, other = selectors.SampleSelectorNode(window), selectors.SampleSelectorNode(window)
    other.selected_sample = "Blank"

    def type_seven(dialog):
        dialog._checkboxes["Blank"].setChecked(True)
        dialog.dilution.set_values({"Blank": 7.0, "Soil_50X_2": 9.0})
        assert _node_fields(dialog)["Blank"] == (7, "this node")
    assert _open(monkeypatch, node, window, type_seven)
    assert dict(window.sample_dilutions) == {"Soil_100X_1": 100, "Soil_50X_2": 50}
    assert per_ml_factor(node.get_output_data(), "Blank") == pytest.approx(7 / 0.02)
    assert per_ml_factor(other.get_output_data(), "Blank") == pytest.approx(1 / 0.02)

    window.sample_dilutions["Soil_100X_1"] = 30.0
    assert per_ml_factor(node.get_output_data(), "Blank") == pytest.approx(7 / 0.02)
    window.sample_dilutions["Blank"] = 4.0
    assert per_ml_factor(node.get_output_data(), "Blank") == pytest.approx(4 / 0.02)
    del window.sample_dilutions["Blank"]
    assert per_ml_factor(node.get_output_data(), "Blank") == pytest.approx(1 / 0.02)
    assert node.own_dilutions == {"Soil_50X_2": [9.0, 50.0]}

    def clear(dialog):
        assert _node_fields(dialog)["Soil_50X_2"] == (9, "this node")
        dialog.dilution.fields["Soil_50X_2"].edit.setText("")
    _open(monkeypatch, node, window, clear, accept=False)
    assert node.own_dilutions == {"Soil_50X_2": [9.0, 50.0]}
    _open(monkeypatch, node, window, clear)
    assert node.own_dilutions == {}


def test_one_dilution_for_the_highlighted_samples_of_a_node(monkeypatch, window):
    node = selectors.MultipleSampleSelectorNode(window)

    def act(dialog):
        assert _node_fields(dialog)["Soil_50X_2"] == (None, "name: 50×")
        dialog._hl_set(["Soil_50X_2", "Blank"])
        dialog.show()
        QTest.keyClicks(dialog._typed, "100")
        QTest.keyClick(dialog._typed, Qt.Key_Return)
        assert dialog.isVisible()
        dialog._row_widgets["Blank"][1].setChecked(True)
    assert _open(monkeypatch, node, window, act)
    assert node.own_dilutions == {"Soil_50X_2": [100, 1.0], "Blank": [100, 1.0]}
    assert dict(window.sample_dilutions) == {}


def _right_click(monkeypatch, open_menu, pick):
    """Open a right-click menu, trigger the entry *pick*, and return all entries."""
    seen = []

    class Menu(QMenu):
        def exec(self, *_args):
            seen.extend((a.text().split("\t")[0], a.isEnabled()) for a in self.actions() if a.text())
            for action in self.actions():
                if pick and action.text().startswith(pick) and action.isEnabled():
                    action.trigger()

    monkeypatch.setattr(dilution_fields, "QMenu", Menu)
    monkeypatch.setattr(row_highlight, "QMenu", Menu)
    open_menu()
    return seen


def test_fill_down(monkeypatch, window):
    rows = DilutionList(window, SAMPLES)
    fields = rows.dilution.fields

    def on_row(sample):
        return lambda: rows._hl_menu(sample, QPoint())

    def on_field(sample):
        return lambda: fields[sample].edit.customContextMenuRequested.emit(QPoint())

    seen = _right_click(monkeypatch, on_row("Soil_50X_2"), "Fill Down")
    assert seen[0] == ("Fill Down 50× to 1 Sample Below", True)
    assert rows.dilution.values() == {"Soil_100X_1": 100, "Soil_50X_2": 50, "Blank": 50}
    assert _right_click(monkeypatch, on_row("Blank"), None)[0] == ("Fill Down", False)

    rows._hl_set(["Blank", "Soil_100X_1"])
    seen = _right_click(monkeypatch, on_row("Blank"), "Fill Down")
    assert seen[0] == ("Fill Down 100× to 1 Sample", True)
    assert rows.dilution.values() == {"Soil_100X_1": 100, "Soil_50X_2": 50, "Blank": 100}

    rows._hl_set([])
    edit = fields["Soil_100X_1"].edit
    edit.selectAll()
    QTest.keyClicks(edit, "20")
    seen = _right_click(monkeypatch, on_field("Soil_100X_1"), "Fill Down")
    assert seen[0] == ("Fill Down 20× to 2 Samples Below", True)
    assert any("Paste" in text.replace("&", "") for text, _on in seen)
    assert rows.dilution.values() == dict.fromkeys(SAMPLES, 20)

    edit.selectAll()
    seen = _right_click(monkeypatch, on_field("Soil_100X_1"), None)
    assert edit.selectedText() == "20×"
    assert [on for text, on in seen if "Copy" in text.replace("&", "")] == [True]

    fields["Soil_100X_1"].set_value(None)
    assert _right_click(monkeypatch, on_row("Soil_100X_1"), None)[0] == ("Fill Down", False)
    assert dict(window.sample_dilutions) == {}


def test_fill_down_in_a_node_skips_hidden_samples_and_stays_in_the_node(monkeypatch, window):
    node = selectors.MultipleSampleSelectorNode(window)

    def act(dialog):
        dialog.dilution.fields["Soil_100X_1"].set_value(7.0)
        dialog._row_widgets["Soil_50X_2"][0].hide()
        _right_click(monkeypatch, lambda: dialog._hl_menu("Soil_100X_1", QPoint()), "Fill Down")
        dialog._row_widgets["Blank"][1].setChecked(True)
    assert _open(monkeypatch, node, window, act)
    assert node.own_dilutions == {"Soil_100X_1": [7, 1.0], "Blank": [7, 1.0]}
    assert dict(window.sample_dilutions) == {}


def test_fill_down_through_the_system_menu(window):
    class Menu:
        def popup(self, entries, _pos):
            self.titles = [e.text for e in entries]
            return entries[0].action
    app, backend = QApplication.instance(), Menu()
    native_menu.uninstall_native_menus()
    assert native_menu.install_native_menus(app, backend=backend)
    try:
        for widget in ("row", "field"):
            rows = DilutionList(window, SAMPLES)
            rows.show()
            field = rows.dilution.fields["Soil_100X_1"]
            if widget == "row":
                rows._hl_menu("Soil_100X_1", QPoint(5, 5))
            else:
                field.edit.customContextMenuRequested.emit(QPoint(5, 5))
            assert backend.titles[0] == "Fill Down 100× to 2 Samples Below"
            assert rows.dilution.values() == dict.fromkeys(SAMPLES, 100)
            rows.close()
    finally:
        native_menu.uninstall_native_menus()


def _action(dialog, text):
    return next(b for b in dialog.findChildren(QPushButton)
                if b.objectName() == "sampleAction" and b.text() == text)


def _slow_click(button):
    """Press and release at one place of the screen, with time to repaint between."""
    top, at = button.window(), button.mapTo(button.window(), button.rect().center())
    QTest.mousePress(top.windowHandle(), Qt.LeftButton, Qt.NoModifier, at)
    for _ in range(5):
        QApplication.processEvents()
    QTest.mouseRelease(top.windowHandle(), Qt.LeftButton, Qt.NoModifier, at)


def test_apply_works_again_and_again(window):
    dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
    dialog.show()
    rows, apply = dialog.list, _action(dialog, "Apply")
    rows._hl_set(SAMPLES[:1])
    assert not apply.isEnabled()
    QTest.keyClicks(rows._typed, "20")
    assert apply.isEnabled()
    _slow_click(apply)
    rows._hl_set(SAMPLES[2:])
    _slow_click(apply)
    assert rows.dilution.values() == {"Soil_100X_1": 20, "Soil_50X_2": 50, "Blank": 20}
    rows._typed.setText("abc")
    assert not apply.isEnabled()
    dialog.reject()


@pytest.mark.parametrize("where", ["window", "multi"])
def test_a_dilution_typed_in_one_sample_is_applied_to_the_others(monkeypatch, window, where):
    window.sample_dilutions.update(Soil_50X_2=50)

    def act(dialog):
        rows = getattr(dialog, "list", dialog)
        dialog.show()
        fields = [rows.dilution.fields[s] for s in SAMPLES]
        apply = _action(dialog, "Apply" if where == "window" else "Apply Dilution")
        QTest.mouseClick(fields[0].edit, Qt.LeftButton)
        fields[0].edit.selectAll()
        QTest.keyClicks(fields[0].edit, "70")
        QTest.mouseClick(fields[2].edit, Qt.LeftButton, Qt.ShiftModifier)
        assert rows._typed.text() == "70"
        _slow_click(apply)
        assert [f.value for f in fields] == [70, 70, 70]
        fields[2].set_value(5.0)
        QTest.mouseClick(fields[2].edit, Qt.LeftButton)
        assert rows._typed.text() == "5"
        rows._typed.selectAll()
        QTest.keyClicks(rows._typed, "9")
        QTest.mouseClick(fields[1].edit, Qt.LeftButton)
        assert rows._typed.text() == "9"
        _slow_click(apply)
        assert [f.value for f in fields] == [70, 9, 5]
    if where == "window":
        dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
        act(dialog)
        dialog.reject()
    else:
        _open(monkeypatch, selectors.MultipleSampleSelectorNode(window), window, act)


def test_apply_is_not_lost_after_typing_in_a_row_of_a_node(monkeypatch, window):
    def act(dialog):
        dialog.show()
        _group(dialog)
        dialog._row_widgets["Blank"][1].setChecked(True)
        dialog._hl_set(SAMPLES[:2])
        dialog._typed.setText("20")
        edit = dialog.dilution.fields["Blank"].edit
        edit.setFocus()
        QTest.keyClicks(edit, "30")
        QApplication.processEvents()
        _slow_click(_action(dialog, "Apply Dilution"))
    node = selectors.MultipleSampleSelectorNode(window)
    assert _open(monkeypatch, node, window, act)
    assert {s: v[0] for s, v in node.own_dilutions.items()} == {
        "Soil_100X_1": 20, "Soil_50X_2": 20, "Blank": 30}


@pytest.mark.parametrize("where", ["window", "single", "multi"])
def test_clicks_in_the_dilution_fields_select_the_samples(monkeypatch, window, where):
    def act(dialog):
        rows = getattr(dialog, "list", dialog)
        dialog.show()
        QApplication.processEvents()
        edits = [rows.dilution.fields[s].edit for s in SAMPLES]
        QTest.mouseClick(edits[0], Qt.LeftButton)
        assert rows._highlighted == SAMPLES[:1]
        QTest.mouseClick(edits[0], Qt.LeftButton)
        assert rows._highlighted == SAMPLES[:1]
        QTest.mouseClick(edits[2], Qt.LeftButton, Qt.ShiftModifier)
        assert rows._highlighted == SAMPLES
        QTest.mouseClick(edits[1], Qt.LeftButton, Qt.ControlModifier)
        assert rows._highlighted == [SAMPLES[0], SAMPLES[2]]
        for _ in range(2):
            QTest.mouseClick(rows._hl_row[SAMPLES[1]], Qt.LeftButton, pos=QPoint(3, 3))
            assert rows._highlighted == [SAMPLES[1]]
    if where == "window":
        dialog = dilution_utils.DilutionFactorDialog(window, SAMPLES)
        act(dialog)
        dialog.reject()
    else:
        kind = selectors.SampleSelectorNode if where == "single" else selectors.MultipleSampleSelectorNode
        _open(monkeypatch, kind(window), window, act)


def test_behind_a_batch(monkeypatch, window):
    """Each sample has the dilution of its window, also after that window was closed."""
    window.sample_dilutions["Blank"] = 8.0
    monkeypatch.setattr(samples, "main_windows", lambda: [window])
    monkeypatch.setattr(batch_module, "main_windows", lambda: [window])
    monkeypatch.setattr(batch_dialog, "main_windows", lambda: [window])
    monkeypatch.setattr(selector_items, "main_windows", lambda: [window])
    batch = batch_module.BatchSampleSelectorNode()
    batch.selected_windows = [window]
    node = selectors.MultipleSampleSelectorNode(None)
    node.process_data(batch.get_output_data())
    soil, _, blank = node.batch_samples
    places = samples.sample_dilutions_for(node, node.batch_samples)
    assert (places[blank].value, places[soil].value, places[soil].detected) == (8, None, 100)

    def act(dialog):
        dialog._row_widgets[blank][1].setChecked(True)
        dialog.dilution.set_values({blank: 5.0})
    _open(monkeypatch, node, None, act)
    assert window.sample_dilutions["Blank"] == 8
    assert per_ml_factor(node.get_output_data(), blank) == pytest.approx(5 / 0.02)
    monkeypatch.setattr(samples, "main_windows", list)
    monkeypatch.setattr(batch_module, "main_windows", list)
    monkeypatch.setattr(batch_dialog, "main_windows", list)
    monkeypatch.setattr(selector_items, "main_windows", list)
    node.process_data(batch.get_output_data())
    assert samples.sample_dilutions_for(node, node.batch_samples)[blank].value == 5
    assert per_ml_factor(node.get_output_data(), blank) == pytest.approx(5 / 0.02)


def test_the_export_window_shares_the_dilutions(monkeypatch, window):
    """It shows the stored ones, and Export stores what was typed."""
    from save_export import export_utils
    window.sample_dilutions["Blank"] = 8.0
    window.current_sample = "Blank"
    window.calculate_mass_limits = lambda: None
    window.progress_bar, window.status_label = QProgressBar(), QLabel()
    given = {}

    class Worker:
        def __init__(self, _window, _dir, _type, samples, dilutions, *args, **kwargs):
            given.update(samples=samples, dilutions=dilutions)
            raise KeyboardInterrupt
    monkeypatch.setattr(export_utils, "_ExportWorker", Worker)
    monkeypatch.setattr(export_utils.QFileDialog, "getExistingDirectory", lambda *a, **k: "/tmp")

    def run(accept):
        def act(dialog):
            rows = dialog.findChild(DilutionList)
            assert rows.dilution.fields["Blank"].value == 8 and all(
                box.isChecked() for box in rows.checkboxes.values())
            rows._hl_set(["Soil_50X_2", "Blank"])
            rows._typed.setText("20")
            rows.apply_typed()
            rows._hl_set(["Soil_100X_1"])
            rows._tick(False)
            return QDialog.Accepted if accept else QDialog.Rejected
        monkeypatch.setattr(QDialog, "exec", act)
        try:
            return export_utils.export_data(window)
        except KeyboardInterrupt:
            return None
    assert run(accept=False) is False and dict(window.sample_dilutions) == {"Blank": 8}
    run(accept=True)
    assert dict(window.sample_dilutions) == {"Soil_100X_1": 100, "Soil_50X_2": 20, "Blank": 20}
    assert given["dilutions"] == {"Soil_50X_2": 20, "Blank": 20}


def test_single_multiple_uses_each_samples_volume_and_dilution(window):
    """Its particles/mL is the sample's own, not that of the sample shown in the main window."""
    from results.figures.single_multiple import data
    window.sample_dilutions.update({"Soil_100X_1": 100.0, "Soil_50X_2": 50.0})
    window.average_transport_rate, window.time_array = 5.0, [0.0, 1000.0]
    source = selectors.MultipleSampleSelectorNode(window)
    source.selected_samples = SAMPLES[:2]
    particles, config = source.get_output_data(), {"use_particles_per_ml": True}
    per_ml = data.per_ml_factors(particles, config, SAMPLES[:2])
    assert per_ml[SAMPLES[0]] == pytest.approx(100 / 0.02)
    assert per_ml[SAMPLES[1]] == pytest.approx(50 / 0.02)
    assert 780 * per_ml[None] == pytest.approx(780 / (0.02 / 100 + 0.02 / 50))
    particles["concentration_meta"] = {}
    assert set(data.per_ml_factors(particles, config, SAMPLES[:2]).values()) == {1}
