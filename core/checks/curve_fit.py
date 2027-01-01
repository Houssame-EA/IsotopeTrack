"""Fitting the shape of the mass curve from the sessions that a user measured.

Every sample gives the limits that its elements show. In a session the middle
one of each element counts once, so a session with fifty samples is not worth
more than one with ten. The height is free in every session; the slope, the bend
and the elements that are always beside the curve are the same in all of them.

How good a shape is, is tested by hiding: one element of a sample is hidden and
worked out from the others. For a fitted shape this is done with sessions that
were left out of its fit, because it always suits those that it was made from.
"""
from __future__ import annotations

import math
from dataclasses import dataclass, replace

import numpy as np
from scipy.optimize import least_squares

from core.checks.mass_curve import BUILT_IN, LONGEST_DWELL, REFERENCE, TOFWERK, CurveShape

LEAST_SESSIONS, LEAST_ELEMENTS = 3, 5
"""Sessions and different elements that a fit needs."""

BESIDE, BESIDE_SESSIONS = 0.08, 3
"""An element is beside the curve when it is this far away, always on the same side, in so many sessions."""

LEAST_SPREAD, UNKNOWN_SPREAD = 0.02, 0.08
"""Error of the middle limit of an element in a session: at least, and with fewer than three samples."""


@dataclass(frozen=True)
class Session:
    """The limits that the samples of a session show.

    Attributes:
        name (object): What tells it from others.
        dwell (float): Dwell time in ms.
        samples (tuple[dict[str, tuple[float, float]], ...]): Mass and limit,
            in counts above the background, by element, for each sample.
    """

    name: object
    dwell: float
    samples: tuple

    def middle(self):
        """dict[str, tuple[float, float, float]]: Mass, middle limit and its relative error, by element."""
        found = {}
        for sample in self.samples:
            for element, (mass, limit) in sample.items():
                found.setdefault(element, (mass, []))[1].append(math.log(limit))
        out = {}
        for element, (mass, limits) in found.items():
            middle = float(np.median(limits))
            spread = 1.4826 * float(np.median(np.abs(np.array(limits) - middle))) / math.sqrt(len(limits))
            out[element] = mass, math.exp(middle), max(spread, LEAST_SPREAD if len(limits) >= 3 else UNKNOWN_SPREAD)
        return out


@dataclass(frozen=True)
class Fit:
    """A shape that was fitted, and how good it is.

    Attributes:
        form (CurveShape): The shape.
        spreads (dict[str, float]): Standard error of ``"slope"``, ``"bend"`` and of the factor of each element.
        heights (dict[object, float]): Height of each session, by its name.
        samples (int): Samples that it comes from.
        before (tuple[float, float] | None): How far hidden elements are with
            the shape that is used now: the middle one, and 95 % of them.
        after (tuple[float, float] | None): The same with fits of the other sessions.
    """

    form: CurveShape
    spreads: dict
    heights: dict
    samples: int
    before: tuple | None
    after: tuple | None


def _solve(sessions, beside, start):
    """Fit the logarithms of the limits.

    Returns:
        tuple: Slope, bend, factor of each element in *beside* over that of
        *start*, their errors, and the height of each session.
    """
    rows = [(place, session.dwell, element, *middle) for place, session in enumerate(sessions)
            for element, middle in session.middle().items()]
    place = np.array([row[0] for row in rows])
    away = np.log(np.array([row[3] for row in rows]) / REFERENCE)
    own = np.array([[row[2] == element for element in beside] for row in rows], dtype=float).reshape(len(rows), -1)
    known = np.array([math.log(start.at(REFERENCE, row[2], row[1])) if row[2] in beside else 0.0 for row in rows])
    limits, errors = np.log([row[4] for row in rows]) - known, np.array([row[5] for row in rows])
    table = np.column_stack([*(place == one for one in range(len(sessions))), away, away ** 2, own]).astype(float)
    first = np.linalg.lstsq(table, limits, rcond=None)[0]
    found = least_squares(lambda x: (table @ x - limits) / errors, first, loss="soft_l1")
    free = max(len(rows) - len(first), 1)
    spread = np.sqrt(np.clip(np.diag(np.linalg.pinv(found.jac.T @ found.jac)), 0, None) * max(2 * found.cost / free, 1.0))
    count = len(sessions)
    return found.x[count:count + 2], np.exp(found.x[count + 2:]), spread[count:], np.exp(found.x[:count])


def _always_beside(sessions, slope, bend, heights, known):
    """The elements that are on the same side of the curve in every session, and far away."""
    found = {}
    for session, height in zip(sessions, heights):
        for element, (mass, limit, _) in session.middle().items():
            away = math.log(mass / REFERENCE)
            found.setdefault(element, []).append(limit / height / math.exp(slope * away + bend * away ** 2) - 1)
    return [element for element, far in found.items() if element not in known and len(far) >= BESIDE_SESSIONS
            and abs(np.median(far)) > BESIDE and (min(far) > 0 or max(far) < 0)]


def _shape(sessions, start, day=""):
    """The shape that suits some sessions best, with the errors of its numbers and the heights."""
    beside = list(start.beside)
    beside = [element for element in beside if any(element in sample for session in sessions for sample in session.samples)]
    (slope, bend), factors, spread, heights = _solve(sessions, beside, start)
    more = _always_beside(sessions, slope, bend, heights, beside)
    if more:
        beside += more
        (slope, bend), factors, spread, heights = _solve(sessions, beside, start)
    tables = dict(start.beside)
    for element, factor in zip(beside, factors):
        tables[element] = tuple((time, own * float(factor)) for time, own in start.beside.get(element, ((0.2, 1.0),)))
    form = CurveShape(float(slope), float(bend), tables, start.dwells, start.error, len(sessions), day)
    spreads = {"slope": spread[0], "bend": spread[1]}
    spreads.update({element: error * _first(tables[element]) for element, error in zip(beside, spread[2:])})
    return form, {name: float(error) for name, error in spreads.items()}, dict(
        zip((session.name for session in sessions), map(float, heights)))


def _first(table):
    return table[0][1]


def hidden(sessions, form):
    """How far elements are from the curve through the others of their sample.

    Args:
        sessions (Iterable[Session]): The sessions.
        form (CurveShape): The shape to test.

    Returns:
        np.ndarray: Relative, one for each element of each sample that has others.
    """
    away = []
    for session in sessions:
        truth = session.middle()
        for sample in session.samples:
            heights = {element: math.log(limit / form.at(mass, element, session.dwell))
                       for element, (mass, limit) in sample.items()}
            for element in sample:
                others = [height for other, height in heights.items() if other != element]
                if others:
                    mass, real, _ = truth[element]
                    away.append(math.exp(np.median(others)) * form.at(mass, element, session.dwell) / real - 1)
    return np.abs(np.array(away))


def summary(away):
    """How far hidden elements are.

    Args:
        away (np.ndarray): From :func:`hidden`.

    Returns:
        tuple[float, float] | None: The middle one, and what 95 % of them
        stay within; None without any.
    """
    return (float(np.median(away)), float(np.percentile(away, 95))) if len(away) else None


def why_not(sessions):
    """Why sessions are not enough for a fit.

    Args:
        sessions (Sequence[Session]): The sessions.

    Returns:
        str: A sentence for the user, empty when they are.
    """
    elements = {element for session in sessions for sample in session.samples for element in sample}
    if len(sessions) < LEAST_SESSIONS or len(elements) < LEAST_ELEMENTS:
        return (f"A fit needs {LEAST_SESSIONS} sessions with {LEAST_ELEMENTS} different elements. "
                f"The ticked ones: {len(sessions)}, with {len(elements)}.")
    return ""


def fit_shape(sessions, instrument, used, day=""):
    """Fit the shape of the curve, and test it.

    Args:
        sessions (Sequence[Session]): Sessions of one instrument, enough of
            them, see :func:`why_not`.
        instrument (str): :data:`~core.checks.mass_curve.NU`,
            :data:`~core.checks.mass_curve.TOFWERK` or :data:`~core.checks.mass_curve.DATA`.
        used (CurveShape | None): The shape that is used now.
        day (str): Today, ``"2026-12-31"``.

    Returns:
        Fit: The shape and its test.
    """
    start = replace(BUILT_IN, beside={}) if instrument == TOFWERK else BUILT_IN
    form, spreads, heights = _shape(sessions, start, day)
    left_out = [hidden([one], _shape([other for other in sessions if other is not one], start)[0]) for one in sessions]
    after = summary(np.concatenate(left_out))
    if instrument == TOFWERK:
        times = [session.dwell for session in sessions]
        form = replace(form, dwells=(min(times) / 1.5, max(times) * 1.5), error=after[1] if after else None)
    else:
        form = replace(form, dwells=(0.0, LONGEST_DWELL))
    return Fit(form, spreads, heights, sum(map(len, (session.samples for session in sessions))),
               summary(hidden(sessions, used)) if used is not None else None, after)
