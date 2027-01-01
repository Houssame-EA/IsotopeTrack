"""Changing many samples at once refreshes the Multi-Sample dialog only once."""

from __future__ import annotations

import pytest
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication

from results.canvas.samples_dialog import MultipleSampleSelectorDialog
from tools.theme import theme

SAMPLES = [f"{root}_{i}" for root in ("soil", "water", "air") for i in range(1, 6)] + ["blank"]


@pytest.fixture
def dialog():
    """The dialog over three sets of replicates and a lone sample, counting refreshes."""
    QApplication.instance() or QApplication([])
    dlg = MultipleSampleSelectorDialog(None, SAMPLES, counts=dict.fromkeys(SAMPLES, 10))
    dlg.refreshes = 0
    real = dlg._update_preview

    def counted():
        dlg.refreshes += 1
        real()

    dlg._update_preview = counted
    yield dlg
    dlg.deleteLater()


def test_auto_group(dialog):
    dialog._auto_group()
    assert dialog.refreshes == 1
    config = dialog.current_sample_config
    assert {config[s]["sum_group"] for s in SAMPLES[:5]} == {"soil"}
    assert not config["blank"]["included"]
    assert 'group "air" (5 samples, 50 particles)' in dialog._preview.text()
    colors = {dialog._tags[f"{r}_1"].styleSheet() for r in ("soil", "water", "air")}
    assert len(colors) == 3
    dialog._auto_group()
    assert dialog.refreshes == 1


def test_buttons_for_all_samples(dialog):
    dialog._select_all()
    assert dialog.refreshes == 1 and "16 individual" in dialog._preview.text()
    dialog._group_input.setText("everything")
    dialog._apply_group_to_checked()
    assert dialog.refreshes == 2 and 'group "everything" (16 samples' in dialog._preview.text()
    dialog._clear_groups()
    assert dialog.refreshes == 3 and "16 individual" in dialog._preview.text()
    dialog._clear_all()
    assert dialog.refreshes == 4 and dialog._preview.text() == "No samples selected"


def test_a_single_change_still_shows_at_once(dialog):
    _, box, group = dialog._row_widgets["blank"]
    box.setChecked(True)
    assert dialog.refreshes == 1 and "1 individual" in dialog._preview.text()
    group.setText("control")
    assert dialog.refreshes == 2 and 'group "control"' in dialog._preview.text()


def test_a_click_on_a_row_styles_only_the_rows_that_change(dialog):
    """With hundreds of samples, a new style for every row made each click slow."""
    styled = []
    for sample, row in dialog._hl_row.items():
        def style(css, sample=sample, whole=row.setStyleSheet):
            styled.append(sample)
            whole(css)

        row.setStyleSheet = style
    none = dialog._hl_row["blank"].styleSheet()
    for sample, others in (("soil_1", []), ("water_2", ["soil_1"])):
        styled.clear()
        dialog._hl_click(sample, Qt.KeyboardModifier.NoModifier)
        assert sorted(styled) == sorted([*others, sample])
        assert [s for s, row in dialog._hl_row.items() if row.styleSheet() != none] == [sample]
    styled.clear()
    dialog._hl_click("water_2", Qt.KeyboardModifier.NoModifier)
    assert not styled
    dialog._hl_click("air_1", Qt.KeyboardModifier.ShiftModifier)
    assert dialog._hl_ordered() == ["water_2", "water_3", "water_4", "water_5", "air_1"]
    assert sorted(styled) == ["air_1", "water_3", "water_4", "water_5"]


def test_all_rows_follow_another_theme(dialog):
    dialog._hl_click("soil_1", Qt.KeyboardModifier.NoModifier)
    name = theme.palette.name
    before = [row.styleSheet() for row in dialog._hl_row.values()]
    theme.set_theme("light" if name == "dark" else "dark")
    dialog._hl_refresh()
    after = [row.styleSheet() for row in dialog._hl_row.values()]
    theme.set_theme(name)
    assert all(a != b for a, b in zip(before, after))
