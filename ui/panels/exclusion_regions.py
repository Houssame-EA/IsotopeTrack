"""The exclusion regions on the signal plot.

The user draws, moves and removes them on the plot; they belong to the sample,
see :mod:`core.detection.exclusions`. The plot shows those of the open isotope.
"""
from __future__ import annotations

from PySide6.QtCore import QSignalBlocker

from core.detection.exclusions import after_editing, regions_of


def _open_isotope(window):
    return window.open_isotope.name if window.open_isotope else None


def show(window):
    """Draw the regions of the open sample that count for the open isotope.

    Args:
        window (MainWindow): Window with the plot and the project.
    """
    regions = window._exclusion_regions_by_sample.get(window.current_sample)
    with QSignalBlocker(window.plot_widget):
        window.plot_widget.set_exclusion_regions(regions_of(regions, _open_isotope(window)))


def keep(window):
    """Store the regions after the user changed one on the plot.

    Args:
        window (MainWindow): Window with the plot and the project.
    """
    sample = window.current_sample
    if sample not in window.data_by_sample:
        return
    before = window._exclusion_regions_by_sample.get(sample) or []
    regions = after_editing(before, window.plot_widget.get_exclusion_regions(),
                            _open_isotope(window))
    if sorted(regions, key=str) != sorted(before, key=str):
        window._exclusion_regions_by_sample[sample] = regions
        window.unsaved_changes = True
        window.detection_panel.update_attention()
