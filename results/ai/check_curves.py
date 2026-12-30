"""Checks curves: cumulative ones, counts over time or size as a line, smooth densities, fits and the raw signal."""
from __future__ import annotations

import re

import numpy as np
from scipy import stats

from results.ai.check_tools import (
    DIFFERENT,
    LOGS,
    SAME,
    UNKNOWN,
    Found,
    binned,
    same_bars,
)
from results.ai.check_values import START, factor_in, flat

MOST_FOR_DENSITY = 60_000


PER_SECOND = re.compile(r'per second|/\s*s\b|s\s*-1|\brate\b|particles per s\b', re.IGNORECASE)


def per_second(found, text, step, scale):
    """The answer for particles counted over time: whether they are per second, as the axis says.

    Args:
        found (Found): The answer so far.
        text (str): Of the axis with the counts.
        step (float): Length of a step in seconds.
        scale (float | numpy.ndarray): What one particle is worth on the figure.
    """
    worth = float(np.max(scale))
    rate = abs(worth * step - 1) < 1e-6
    if PER_SECOND.search(flat(text)) and not rate:
        found.state, found.words = DIFFERENT, f"The figure says \"{flat(text)}\", but it shows the particles in steps of {step:.3g} s."
    elif not rate or step == 1:
        found.note = f"Particles are counted in steps of {step:.3g} s."
    return found


class Curves:
    """Finds out what the curves of a plot are.

    Args:
        plot (results.ai.check_plot.Plot): The plot, after its other marks were checked.
    """

    def __init__(self, plot):
        self.plot, self.v = plot, plot.v

    def check(self, mark):
        """Check a curve.

        Args:
            mark (Marks): The curve.

        Returns:
            Found: The answer; its state is ``unknown`` when it is not found out.
        """
        seen = np.isfinite(mark.x) & np.isfinite(mark.y)
        x, y = mark.x[seen], mark.y[seen]
        if len(x) < 3:
            return Found(UNKNOWN)
        for look in (self._fit, self._line, self._known, self._over_values):
            found = look(mark, x, y)
            if found is not None:
                return found
        return Found(UNKNOWN)

    def _fit(self, mark, x, y):
        """The log-normal fit of a histogram that was found right."""
        for found in self.plot.found:
            for piece in found.draw if found.state == SAME else ():
                if piece[0] != 'histogram' or piece[6] or not (piece[2] > 0).all() or not (x > 0).all():
                    continue
                _, own = self.plot.taken(found.column, found.group)
                middle, spread = np.log(own).mean(), np.log(own).std()
                width = np.median(np.diff(np.log(piece[2])))
                fit = len(own) * width * np.exp(-0.5 * ((np.log(x) - middle) / spread) ** 2) / (spread * np.sqrt(2 * np.pi))
                if np.allclose(fit, y, rtol=1e-6, atol=1e-9 * len(own)):
                    piece[1].fit = x, fit
                    return Found(SAME, note=" ")
        return None

    def _line(self, mark, x, y):
        """A straight line through points that were found right, on logarithmic or usual axes."""
        for found in self.plot.found:
            for piece in found.draw if found.state == SAME else ():
                if piece[0] != 'points':
                    continue
                for look, back in ((np.log10, lambda v: 10 ** v), (lambda v: v, lambda v: v)):
                    if look is np.log10 and not ((piece[2] > 0).all() and (piece[3] > 0).all() and (x > 0).all()):
                        continue
                    fit = stats.linregress(look(piece[2]), look(piece[3]))
                    ours = back(fit.intercept + fit.slope * look(x))
                    if np.allclose(ours, y, rtol=1e-6):
                        return Found(SAME, note="The line is the fit through these points.", draw=[('curve', mark, x, ours, piece[4][0], found.group, '')])
        return None

    def _known(self, mark, x, y):
        """A result of a function of the app."""
        words = self.plot.records.curve(x, y)
        return Found(SAME, f"the curve is {words}, a function of IsotopeTrack", draw=[('curve', mark, x, y, (START, ''), None, '')]) if words else None

    def _over_values(self, mark, x, y):
        """Particles counted along x: cumulative, in bins, or as a smooth density."""
        plot = self.plot
        options = [(START, label) for label in dict.fromkeys(['', *(column[1] for column in plot.columns if '/' not in column[1])])][:20]
        options = [*plot.options_of(plot.x_text, mark.name), *options]
        if plot.x_text and 'time' in plot.x_text.lower():
            options = sorted(options, key=lambda column: column[0] != START)
        factor = factor_in(plot.x_text)
        for column in options[:120]:
            for group in plot.groups_of(mark):
                _, own = plot.taken(column, group)
                if len(own) < 3:
                    continue
                for log in plot.logs:
                    places = np.sort(LOGS[log](own * factor))
                    if places[0] > x.max() or places[-1] < x.min():
                        continue
                    found = self._cumulative(mark, x, y, places, column, group, log) or self._bins(mark, x, y, places, column, group, log) \
                        or self._density(mark, x, y, places, column, group, log)
                    if found is not None:
                        return found
        return None

    def _cumulative(self, mark, x, y, places, column, group, log):
        """How many particles are below each place."""
        for side in ('right', 'left'):
            share = np.searchsorted(places, x, side=side) / len(places)
            repeated = len(x) == len(places) and np.array_equal(x, places)
            tries = [share, 1 - share] + ([np.arange(1, len(x) + 1) / len(x), np.arange(len(x)) / len(x), 1 - np.arange(len(x)) / len(x)] if repeated else [])
            for ours in tries:
                for scale in (1.0, 100.0, float(len(places))):
                    if np.ptp(y) > 0 and np.allclose(ours * scale, y, rtol=1e-9, atol=1e-9 * scale):
                        return Found(SAME, '', len(places), column, group, 0, [('curve', mark, x, ours * scale, column, group, log)],
                                     "The curves are cumulative.")
        return None

    def _bins(self, mark, x, y, places, column, group, log):
        """Particles in equal steps along x, such as particles per second."""
        if len(x) < 5 or (np.diff(x) <= 0).any() or not (y >= 0).all():
            return None
        steps = np.diff(x)
        for spaced in (np.allclose(steps, steps[0], rtol=1e-6) and 'even', (x > 0).all() and np.allclose(np.diff(np.log(x)), np.log(x[1] / x[0]), rtol=1e-6) and 'log'):
            if not spaced:
                continue
            for part in dict.fromkeys((mark.place, 0.0, 0.5, 1.0)):
                if spaced == 'even':
                    edges = np.append(x - part * steps[0], x[-1] + (1 - part) * steps[0])
                else:
                    ratio = x[1] / x[0]
                    edges = np.append(x / ratio ** part, x[-1] * ratio ** (1 - part))
                    if part == 0.5 and not self._fits(places, edges, y):
                        first = 2 * x[0] / (1 + ratio)
                        edges = first * ratio ** np.arange(len(x) + 1)
                scale = self._fits(places, edges, y)
                if scale is not None:
                    counts = binned(places, edges)
                    found = Found(SAME, '', int(counts.sum()), column, group, int(len(places) - counts.sum()), [('curve', mark, x, counts * scale, column, group, log)])
                    return per_second(found, self.plot.y_text, float(edges[1] - edges[0]), scale) if column[0] == START else found
        return None

    @staticmethod
    def _fits(places, edges, y):
        """What one particle is worth when the bins are the same, a rate for example."""
        counts = np.histogram(places, bins=edges)[0].astype(float)
        if np.abs(counts - y).sum() == 0 and counts.any():
            return 1.0
        scale = same_bars(places, edges, y)
        if scale is not None:
            return scale
        there = counts > 0
        if there.sum() < 5 or (y[~there] != 0).any():
            return None
        worth = y[there] / counts[there]
        return float(worth.mean()) if np.ptp(worth) <= 1e-9 * worth.max() and np.ptp(counts[there]) > 0 else None

    def _density(self, mark, x, y, places, column, group, log):
        """A smooth density, as ``scipy.stats.gaussian_kde`` makes it."""
        if 'kde' not in self.plot.code or len(places) > MOST_FOR_DENSITY:
            return None
        for look in (lambda v: v, np.log10) if not log and (x > 0).all() else (lambda v: v,):
            ours = stats.gaussian_kde(look(places))(look(x))
            there = ours > 1e-6 * ours.max()
            worth = y[there] / ours[there]
            if np.ptp(worth) <= 1e-6 * worth.max():
                return Found(SAME, '', len(places), column, group, 0, [('curve', mark, x, ours * worth.mean(), column, group, log)],
                             "The curves are smooth densities (KDE).")
        return None

