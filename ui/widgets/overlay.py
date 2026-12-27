"""Signals of several isotopes and samples on one plot."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
from PySide6.QtGui import QColor

from app.signals import trace_of
from core.detection.points import highest_points, integrated_points, peaks_in
from core.model import Isotope
from tools.theme import theme
from ui.widgets.signal_curves import (
    HIGHEST,
    INTEGRATED,
    add_legend,
    add_line,
    add_points,
    label_plot,
)

TONES = {False: (0.28, 0.68), True: (0.42, 0.82)}
"""Lightness of the first and of the last isotope of a sample, in the light and in the dark theme."""

ROWS, COLUMNS = 8, 6
"""Lines of the legend before it gets another column, and most columns."""

FEW = 5
"""Up to this many entries the legend is as large as that of a single signal."""


@dataclass(frozen=True)
class Overlay:
    """A signal among others on a plot.

    Attributes:
        sample (str): Name of the sample.
        isotope (Isotope): The isotope.
        color (str): Colour of the line, such as ``"#1f77b4"``.
        name (str): Its name in the legend.
    """

    sample: str
    isotope: Isotope
    color: str
    name: str


def tone(color, number, total):
    """A darker or lighter tone of a colour.

    Args:
        color (str): Such as ``"#1f77b4"``.
        number (int): Which of the tones, from the darkest one.
        total (int): How many there are; one is the colour itself.

    Returns:
        str: The tone.
    """
    if total < 2:
        return color
    hue, strength, _, _ = QColor(color).getHslF()
    first, last = TONES[theme.is_dark]
    return QColor.fromHslF(max(hue, 0.0), strength, first + (last - first) * number / (total - 1)).name()


def overlays(samples, isotopes):
    """Name and colour the signals of some isotopes in some samples.

    Args:
        samples (list[tuple[str, str]]): Name and colour of each sample.
        isotopes (list[tuple[Isotope, str]]): Each isotope with its colour.

    Returns:
        list[Overlay]: The signals, sample by sample. One sample has the
        colours of the isotopes, several samples have their own ones.
    """
    if len(samples) == 1:
        return [Overlay(samples[0][0], isotope, color, isotope.superscript)
                for isotope, color in isotopes]
    return [Overlay(sample, isotope, tone(color, number, len(isotopes)),
                    sample if len(isotopes) == 1 else f"{isotope.superscript} {sample}")
            for sample, color in samples for number, (isotope, _) in enumerate(isotopes)]


def draw_overlays(plot, window, signals):
    """Draw signals on top of each other, with the points of their peaks.

    What a sample was not measured with is left out.

    Args:
        plot (EnhancedPlotWidget): An empty plot.
        window (MainWindow): Window holding the project.
        signals (list[Overlay]): The signals.

    Returns:
        int: How many were drawn.
    """
    add_legend(plot)
    drawn, summed, highest = 0, [], []
    for overlay in signals:
        trace = trace_of(window, overlay.sample, overlay.isotope)
        if trace is None or trace.time is None:
            continue
        add_line(plot, trace.time, trace.signal, overlay.name, overlay.color)
        drawn += 1
        peaks = peaks_in(trace.signal, trace.peaks) if trace.peaks else []
        if peaks:
            for points, rows in ((summed, integrated_points(trace.signal, peaks, trace.background,
                                                            trace.threshold)),
                                 (highest, highest_points(trace.signal, peaks))):
                points.append((trace.time[rows], trace.signal[rows]))
    for points, name, role, color, size in (
            (summed, "Integrated points", "particle_integration", INTEGRATED, 4),
            (highest, "Peak Maximum", "peak_maximum", HIGHEST, 7)):
        if points:
            add_points(plot, *map(np.concatenate, zip(*points)), name, role, color, size)
    _arrange_legend(plot, signals, drawn)
    return drawn


def _arrange_legend(plot, signals, drawn):
    """Give the legend a line for each sample with its isotopes, or as many columns as it needs."""
    legend = plot.legend
    entries = [(sample.item, label.text) for sample, label in legend.items]
    isotopes = len({overlay.isotope for overlay in signals})
    columns = min(COLUMNS, -(-len(entries) // ROWS))
    if 1 < isotopes <= COLUMNS and drawn == len(signals) > isotopes:
        columns = isotopes
        for number, overlay in enumerate(signals):
            name = overlay.isotope.superscript
            entries[number] = (entries[number][0], name if number % isotopes
                               else f"{overlay.sample} &nbsp; {name}")
    legend.clear()
    legend.layout.setHorizontalSpacing(25 if len(entries) <= FEW else 12)
    legend.setColumnCount(max(columns, 1))
    for item, name in entries:
        legend.addItem(item, name)
    label_plot(plot, legend_size="20pt" if len(entries) <= FEW else "12pt")
