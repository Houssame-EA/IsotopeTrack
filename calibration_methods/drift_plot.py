"""The drift of the sensitivity on the signals of the standard that was measured several times."""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pyqtgraph as pg
from PySide6.QtCore import Qt

from core.calibration.sensitivity_checks import drift_monitor
from core.detection.exclusions import kept_points, regions_of
from ui.widgets.amounts import amount
from ui.widgets.signal_curves import SIGNAL
from ui.warnings.card import percent

VIEW = "Drift and correction"
"""Name of this view above the plot of the signals."""

DRIFT, CORRECTED = (217, 119, 6), (5, 150, 105)
"""The colours of the drift and of the signal after its correction."""

FINE, COARSE = 400, 40
"""Points that a run is drawn with, each one a mean: for the signal and for its level."""

GAP = 0.06
"""Room between two runs, as a part of the longest one."""

LONGEST_NAME = 26
"""Letters of the name of a run below the plot."""


@dataclass(frozen=True)
class RepeatedRun:
    """One measurement of the standard that was repeated.

    Attributes:
        name (str): Name of the run.
        time (np.ndarray): Time since its start of each point that is used, in seconds.
        rate (np.ndarray): Its signal in counts/s.
        factor (float): Its sensitivity as a part of that of the first one.
    """

    name: str
    time: np.ndarray
    rate: np.ndarray
    factor: float


def repeated_runs(fits, standards, isotope):
    """The measurements that show the drift of an isotope, in their order.

    Args:
        fits (core.calibration.sensitivity_fits.SensitivityFits): The fits.
        standards (dict[str, core.calibration.standards.Standard]): The
            standards by path.
        isotope (Isotope): The isotope.

    Returns:
        tuple[float, list[RepeatedRun]]: Their concentration in ppb, and the
        runs; none when no standard was measured more than once.
    """
    found = fits.results.get(isotope.name)
    if not found or not found["x"]:
        return 0.0, []
    levels, used = np.asarray(found.get("y_raw", found["y"]), dtype=float), np.zeros(len(found["x"]), dtype=bool)
    used[fits.used(isotope.name)] = True
    runs = []
    numbers = drift_monitor(found["x"], levels, used) or []
    for number in numbers:
        standard = standards.get(found["folders"][number])
        signal = standard.signal_of(isotope) if standard else None
        if signal is None:
            continue
        time = standard.time
        kept = kept_points(time, regions_of(standard.regions, isotope.name))
        if kept.any():
            runs.append(RepeatedRun(standard.name, time[kept], signal[kept] / standard.dwell,
                                    float(levels[number] / levels[numbers[0]])))
    return (float(found["x"][numbers[0]]) if runs else 0.0), runs if len(runs) > 1 else []


def running_mean(time, rate, steps):
    """The mean of a signal in steps.

    Args:
        time (np.ndarray): Time of each point.
        rate (np.ndarray): The signal.
        steps (int): How many steps, fewer for a short signal.

    Returns:
        tuple[np.ndarray, np.ndarray]: The middle of each step, and its mean.
    """
    starts = np.linspace(0, len(rate), min(steps, len(rate)), endpoint=False).astype(int)
    sizes = np.diff(np.append(starts, len(rate)))
    return np.add.reduceat(time, starts) / sizes, np.add.reduceat(rate, starts) / sizes


def draw_drift(plot, isotope, concentration, runs, corrects):
    """Draw the runs next to each other: the signal, its drift and the signal after the correction.

    Args:
        plot (EnhancedPlotWidget): An empty plot.
        isotope (Isotope): The isotope.
        concentration (float): Concentration of the standard, in ppb.
        runs (list[RepeatedRun]): Its measurements.
        corrects (bool): Whether the calibration uses the correction.
    """
    pale = pg.mkColor(*SIGNAL)
    pale.setAlpha(90)
    room = GAP * max(run.time[-1] - run.time[0] for run in runs)
    start, middles, parts = 0.0, [], {"raw": [], "mean": [], "corrected": []}
    for run in runs:
        moved = run.time - run.time[0] + start
        middles.append(start + (run.time[-1] - run.time[0]) / 2)
        start = moved[-1] + room
        steps, means = running_mean(moved, run.rate, COARSE)
        parts["raw"].append(running_mean(moved, run.rate, FINE))
        parts["mean"].append((steps, means))
        parts["corrected"].append((steps, means / run.factor))
    first = float(np.mean(runs[0].rate))
    levels = [first * run.factor for run in runs]
    for name, key, color, width in (("Signal", "raw", pale, 1), ("Its mean", "mean", SIGNAL, 3),
                                    ("After the correction", "corrected", CORRECTED, 3)):
        x, y = _joined(parts[key])
        plot.addItem(pg.PlotCurveItem(x=x, y=y, name=name, connect="finite", antialias=False,
                                      pen=pg.mkPen(pg.mkColor(color), width=width)))
    plot.addItem(pg.PlotCurveItem(x=np.array(middles), y=np.array(levels), name="Drift", antialias=True,
                                  pen=pg.mkPen(DRIFT, width=2, style=Qt.PenStyle.DashLine)))
    names = [_name(run, None if run is runs[0] else run.factor - 1) for run in runs]
    plot.getPlotItem().getAxis("bottom").setTicks([list(zip(middles, names))])
    everything = np.concatenate([means for _, means in (*parts["raw"], *parts["corrected"])])
    low, high = float(everything.min()), float(everything.max())
    space = max(high - low, 0.02 * high)
    plot.setYRange(max(0.0, low - 0.1 * space), high + 0.8 * space, padding=0)
    plot.setXRange(0, start - room, padding=0.02)
    plot.setTitle(f"{isotope.superscript} in {amount(concentration, 'concentration')}, measured {len(runs)} times: "
                  f"{percent(runs[-1].factor - 1)}, {'corrected' if corrects else 'not corrected yet'}")


def _name(run, change):
    """The name of a run below the plot, with its change since the first one."""
    name = run.name if len(run.name) <= LONGEST_NAME else f"{run.name[:LONGEST_NAME - 1]}…"
    return name if change is None else f"{name}  ({percent(change)})"


def _joined(lines):
    """Several lines as one, with a gap between them."""
    gap = np.array([np.nan])
    return tuple(np.concatenate([part for line in lines for part in (line[side], gap)]) for side in (0, 1))
