"""Limits of the detector for the elements that do not show their own.

The limit of an isotope goes up with its mass, always in the same way. Only how
high it is changes from one session to another, or with the dwell time. The
elements that show their limit in a sample (:mod:`core.checks.linear_range`)
give this height, and it gives the limits of the others.

Tested on seven sessions of a Nu Vitesse, 12 elements from Mg to Pb: an element
that was hidden came out 2 % away (the middle one), 95 % of them within 10 %.

Longer dwell times were tested with 200 runs of 0.2 ms, whose points were added
together to 0.4, 0.8 and 1.6 ms. This gives the same limits as runs that were
measured with more accumulations. The curve is the same there, only Fe is
farther below it. The limits are less exact, because it matters how a particle
falls into the points: 95 % of the hidden elements were within 13, 23 and 20 %.
It is not known for TOFWERK runs.

The shape can be fitted again from the sessions that a user measured, see
:mod:`core.checks.curve_fit`.
"""
from __future__ import annotations

import json
import math
from dataclasses import asdict, dataclass

import numpy as np

REFERENCE = 60.0
"""Mass at which the height of the curve is given, in u."""

NU, TOFWERK, DATA = "Nu", "TOFWERK", "data"
"""The instruments. A data file does not tell which one it is from. Their runs are never put together."""

ERRORS = ((0.2, 0.10), (0.4, 0.15), (0.8, 0.25))
"""About how far a limit from the curve can be off at a dwell time in ms, relative."""

LONGEST_DWELL = 1.7
"""Dwell time up to which the curve was right, in ms."""


def _at(dwell, table):
    """The value for a dwell time, between those of a table; the first one without a dwell time."""
    times, values = zip(*table)
    return float(np.interp(math.log(dwell), np.log(times), values)) if dwell else values[0]


@dataclass(frozen=True)
class CurveShape:
    """How the limit goes with the mass, for a height of one.

    Attributes:
        slope (float): Of the logarithm of the limit over that of the mass, at :data:`REFERENCE`.
        bend (float): How this slope changes.
        beside (dict[str, tuple[tuple[float, float], ...]]): Elements that are
            always beside the curve, and by how much at a dwell time in ms.
        dwells (tuple[float, float]): Shortest and longest dwell time that it is right for, in ms.
        error (float | None): About how far a limit can be off, relative; None for :data:`ERRORS`.
        sessions (int): How many sessions it was fitted from; 0 for the one of the app.
        day (str): When that was, ``"2026-12-31"``.
    """

    slope: float
    bend: float
    beside: dict
    dwells: tuple = (0.0, LONGEST_DWELL)
    error: float | None = None
    sessions: int = 0
    day: str = ""

    def at(self, mass, element="", dwell=None):
        """The limit of an isotope over that at :data:`REFERENCE`.

        Args:
            mass (float): Its mass, in u.
            element (str): Its symbol; empty for the curve itself.
            dwell (float | None): Dwell time in ms; None for a short one.
        """
        away = math.log(mass / REFERENCE)
        beside = _at(dwell, self.beside[element]) if element in self.beside else 1.0
        return math.exp(self.slope * away + self.bend * away * away) * beside

    def as_dict(self):
        """dict: What a project or the history keeps of it, in lists as they come back from a file."""
        return json.loads(json.dumps(asdict(self)))

    @classmethod
    def from_dict(cls, kept):
        """The shape that was kept.

        Args:
            kept (dict | None): What :meth:`as_dict` gave.

        Returns:
            CurveShape | None: None when it is not readable.
        """
        try:
            beside = {str(element): tuple((float(time), float(factor)) for time, factor in table)
                      for element, table in kept["beside"].items()}
            return cls(float(kept["slope"]), float(kept["bend"]), beside, tuple(map(float, kept["dwells"])),
                       None if kept["error"] is None else float(kept["error"]), int(kept["sessions"]), str(kept["day"]))
        except (TypeError, KeyError, ValueError, AttributeError):
            return None


BUILT_IN = CurveShape(0.430, 0.187, {"Fe": ((0.2, 0.89), (0.4, 0.84), (0.8, 0.77))})
"""The shape of the app, for a Nu Vitesse."""


def error_at(dwell=None):
    """About how far a limit from the curve can be off.

    Args:
        dwell (float | None): Dwell time in ms; None for a short one.

    Returns:
        float: Relative.
    """
    return _at(dwell, ERRORS)


def shape(mass, element="", dwell=None):
    """The limit of an isotope over that at :data:`REFERENCE`, by the shape of the app.

    Args:
        mass (float): Its mass, in u.
        element (str): Its symbol; empty for the curve itself.
        dwell (float | None): Dwell time in ms; None for a short one.
    """
    return BUILT_IN.at(mass, element, dwell)


@dataclass(frozen=True)
class MassCurve:
    """The curve of a sample.

    Attributes:
        height (float): Limit at :data:`REFERENCE`, in counts above the background.
        elements (tuple[str, ...]): The elements that it comes from, by mass.
        dwell (float | None): Dwell time of the sample, in ms.
        form (CurveShape): Its shape.
    """

    height: float
    elements: tuple
    dwell: float | None = None
    form: CurveShape = BUILT_IN

    @property
    def error(self):
        """float: About how far a limit can be off, relative."""
        return error_at(self.dwell) if self.form.error is None else self.form.error

    def limit(self, mass, element=""):
        """The limit of an isotope.

        Args:
            mass (float): Its mass, in u.
            element (str): Its symbol.

        Returns:
            float: In counts above the background.
        """
        return self.height * self.form.at(mass, element, self.dwell)


def curve_through(limits, dwell=None, form=BUILT_IN):
    """Put the curve through the limits that a sample shows.

    Args:
        limits (dict[str, tuple[float, float]]): Mass and limit, in counts
            above the background, by element.
        dwell (float | None): Dwell time of the sample, in ms.
        form (CurveShape): Its shape.

    Returns:
        MassCurve | None: Through the middle of them; None without any.
    """
    if not limits:
        return None
    heights = [limit / form.at(mass, element, dwell) for element, (mass, limit) in limits.items()]
    return MassCurve(float(np.exp(np.median(np.log(heights)))), tuple(sorted(limits, key=lambda element: limits[element][0])),
                     dwell, form)
