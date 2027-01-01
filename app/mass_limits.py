"""The limits that follow from the mass, for the samples of a window, see :mod:`core.checks.mass_curve`."""
from __future__ import annotations

import weakref

import numpy as np

from app.limit_history import instrument_of, shape_for
from core.checks.mass_curve import curve_through
from core.model import Isotope, kept

SAME_POINTS = 5_000
"""Points of a run that are enough for its background."""


class MassLimits:
    """The curve of each sample, from the elements that show their own limit in it.

    Args:
        window (MainWindow): The window; held weakly.
        measured (app.linear_limits.LinearLimits): The limits that were found.

    Attributes:
        shapes (dict[str, dict]): The shapes of the curve that this project uses, by
            instrument; without one it is the shape of the app.
    """

    def __init__(self, window, measured):
        self._window = weakref.ref(window)
        self._measured = measured
        self._backgrounds = {}
        self.shapes = {}

    def form(self, sample):
        """The shape of the curve for a sample.

        Args:
            sample (str): Name of the sample.

        Returns:
            CurveShape | None: None when none is known for its instrument.
        """
        return shape_for(self.shapes, instrument_of(self._window(), sample))

    def why_not(self, sample):
        """Why the curve is not used for a sample.

        Args:
            sample (str): Name of the sample.

        Returns:
            str: A sentence for the user, empty when it can be used.
        """
        form = self.form(sample)
        if form is None:
            return "The mass curve is not known for TOFWERK runs."
        dwell = self._window().sample_dwell_times.get(sample)
        if not dwell:
            return "The dwell time is not known, so the mass curve is not used."
        if not form.dwells[0] <= dwell <= form.dwells[1]:
            return f"The mass curve is not known for a dwell time of {dwell:.3g} ms."
        return ""

    def curve(self, sample):
        """The curve of a sample.

        Args:
            sample (str): Name of the sample.

        Returns:
            MassCurve | None: None when no element shows its limit, or when
            the curve was not tested for such a run.
        """
        found = self._measured.found(sample)
        if not found or self.why_not(sample):
            return None
        return curve_through({element: (one.mass, one.net) for element, one in found.items()},
                             self._window().sample_dwell_times.get(sample), self.form(sample))

    def limit(self, curve, sample, name, exactly=False):
        """The limit of an isotope as the filter needs it.

        Args:
            curve (MassCurve): The curve of the sample.
            sample (str): Name of the sample.
            name (str): The isotope, such as ``"27Al"``.
            exactly (bool): Right on the curve, also for an element that is
                always beside it, such as Fe.

        Returns:
            float: In counts per point, with the background.
        """
        isotope = Isotope.named(name)
        return curve.limit(isotope.mass, "" if exactly else isotope.element) + self._background(sample, name)

    def forget(self):
        """Forget the backgrounds, such as when the project is closed."""
        self._backgrounds.clear()

    def _background(self, sample, name):
        signals = self._window().data_by_sample.get(sample) or {}
        same = kept(signals, name)
        if same is None or not len(same):
            return 0.0
        seen, background = self._backgrounds.get((sample, name), (None, 0.0))
        if seen is None or seen() is not same:
            background = float(np.nanmedian(signals[name][::max(len(same) // SAME_POINTS, 1)]))
            self._backgrounds[sample, name] = weakref.ref(same), background
        return background
