"""Changing many samples at once refreshes the Multi-Sample dialog only once."""

from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from results.canvas.samples_dialog import MultipleSampleSelectorDialog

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
