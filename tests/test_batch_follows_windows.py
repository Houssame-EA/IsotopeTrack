"""Batch Windows takes the masses and mean signals of other windows as they are now."""
from __future__ import annotations

import numpy as np
import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication

from app.calibration import update as calibration_changed
from core.calibration.sensitivity import SENSITIVITY
from results.canvas import batch as batch_module
from tests.conftest import REPO_ROOT

pytestmark = pytest.mark.usefixtures("no_errors")


class Accepted:
    """The window selector, in which the user chose some windows."""

    windows = []

    def __init__(self, *_args, **_kept):
        pass

    def exec(self):
        """Say OK."""
        return 1

    def get_selection(self):
        """The windows, and nothing of closed ones."""
        return self.windows, []


@pytest.fixture
def two(project_window, new_window, monkeypatch):
    """Two windows with detected samples; only the first one has its results open, with a batch of the second."""
    first, second = project_window, new_window()
    assert second.project_manager.load_project(str(REPO_ROOT / "tests" / "data" / "old_project_v2.itproj"))
    second.on_sample_selected(second.sample_table.item(0, 0))
    second.detect_particles()
    for window in (first, second):
        window.show()
    monkeypatch.setattr(batch_module, "BatchSampleSelectorDialog", Accepted)
    monkeypatch.setattr(batch_module, "release_window", lambda _dialog: None)
    monkeypatch.setattr(batch_module, "warn_before_changes", lambda *_args: True)
    monkeypatch.setattr(Accepted, "windows", [second])
    first.results_canvas.show()
    QApplication.processEvents()
    return first, second


def batch_of(window):
    """A Batch Windows node on the canvas of a window, on which the user chose the other window."""
    node = batch_module.BatchSampleSelectorNode(window)
    window.results_canvas.dialog.canvas.scene.add_node(node, QPointF(0, 0))
    node.configure(window)
    return node


def calibrate(window, transport_rate):
    """Give the titanium of a window a sensitivity and a transport rate in µL/s, as after a calibration."""
    window.calibration.results[SENSITIVITY] = {"48Ti": {"zero": {"slope": 10.0}}}
    window.calibration.transport_rate = transport_rate
    calibration_changed(window)
    window.results_canvas.mark()


def masses(node):
    """Mass of titanium of all particles of the batch, by sample."""
    out = node.get_output_data()
    found = {}
    for particle in out["particle_data"].to_dicts():
        found.setdefault(particle["source_sample"], []).append((particle.get("element_mass_fg") or {}).get("48Ti", np.nan))
    return {sample: np.nansum(values) for sample, values in found.items()}, out


def by_name(window):
    """Mass of titanium in the particles of a window, when its results were just worked out, by sample."""
    window.results_canvas.work_out()
    return {sample: np.nansum([(particle.get("element_mass_fg") or {}).get("48Ti", np.nan) for particle in table])
            for sample, table in ((name, table.to_dicts()) for name, table in window.sample_particle_data.items())}


def test_a_batch_has_the_masses_of_a_window_whose_results_were_never_open(two):
    first, second = two
    calibrate(second, 0.01)
    before = by_name(second)
    calibrate(second, 0.02)
    assert second.results_canvas.dialog is None
    found, out = masses(batch_of(first))
    assert len(found) == len(before) == 2 and all(out["mean_signal"].values())
    for name, mass in before.items():
        now, = (value for sample, value in found.items() if sample.startswith(name))
        assert mass > 0 and now == pytest.approx(mass * 2)


def test_a_batch_follows_a_later_calibration_of_the_other_window(two):
    first, second = two
    calibrate(second, 0.01)
    node = batch_of(first)
    before, _ = masses(node)
    calibrate(second, 0.02)
    assert first.results_canvas.is_outdated
    first.results_canvas.update()
    assert not first.results_canvas.is_outdated
    now, _ = masses(node)
    assert len(before) == 2 and all(before.values())
    assert all(now[name] == pytest.approx(2 * mass) for name, mass in before.items())


def test_other_windows_are_left_alone_without_a_batch(two):
    first, second = two
    calibrate(second, 0.01)
    assert not first.results_canvas.is_outdated and first.results_canvas.batched_windows() == []
