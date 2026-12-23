"""Removing isotopes from the selection rebuilds the multi-element particles.

The multi-element particles were built while the isotopes were selected.
After they are removed, every sample's particles must only hold the
remaining isotopes, whether the non-linearity filter is on or off, and with
one isotope left each detected peak is exactly one particle.
"""
import sys
from pathlib import Path
from unittest import mock

import pytest
from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent / "data"))

from make_old_project_fixture import build

AU = {"Au": [196.966569]}


@pytest.fixture(params=[False, True], ids=["filter_off", "filter_on"])
def window(request, tmp_path):
    app = QApplication.instance() or QApplication([])
    from mainwindow import MainWindow
    w = MainWindow()
    build(w, tmp_path)
    w.on_saturation_filter_toggled(request.param)
    w.on_sample_selected(w.sample_table.item(0, 0))
    app.processEvents()
    yield w
    w.unsaved_changes = False
    w.close()


def _labels(particles):
    particle, isotope, value, _ = particles.signals("elements")
    return {particles.labels[i] for i in isotope[value > 0].tolist()}


def test_removed_isotopes_leave_every_sample_s_particles(window):
    assert len(_labels(window.sample_particle_data[window.current_sample])) == 3
    with mock.patch("mainwindow.QMessageBox.question"):
        window.handle_isotopes_selected(dict(AU))
    for sname in window.sample_detected_peaks:
        particles = window.sample_particle_data[sname]
        peaks = window.sample_detected_peaks[sname][("Au", 196.966569)]
        assert _labels(particles) == {"197Au"}, sname
        assert len(particles) == len(peaks), sname
    assert window.multi_element_particles is window.sample_particle_data[window.current_sample]
