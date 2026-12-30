"""Checks numbers that have names: bars, points over names, heat maps and pies.

Every number is a cell with one or two names, such as a sample and an isotope. The names tell which particles it is
about. Which statistic it is, is found by working out the usual ones and comparing all cells at once.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
from scipy import stats

from results.ai.check_records import FROM_APP
from results.ai.check_tools import (
    CLOSE,
    DIFFERENT,
    SAME,
    UNKNOWN,
    Found,
    same_heights,
    statistic_in,
)
from results.ai.check_values import (
    EXPRESSION,
    SINGLE,
    factor_in,
    families_in,
    family_of,
    flat,
    is_ratio,
    pretty,
)

COUNTED = {'number': "numbers of particles", 'percent': "shares of the particles (%)", 'part': "shares of the particles",
           'per ml': "particles per mL"}
VALUED = {'median': "medians", 'mean': "means", 'geometric mean': "geometric means", 'sum': "sums", 'most': "largest values",
          'deviation': "standard deviations"}
STATISTICS = COUNTED | VALUED
PAIRED = {'number': "numbers of particles with both", 'of row': "shares of the particles of the row that have both (%)",
          'of column': "shares of the particles of the column that have both (%)", 'percent': "shares of the particles that have both (%)",
          'either': "particles with both, as a share of those with one or both", 'spearman': "Spearman correlations",
          'pearson': "Pearson correlations", 'pearson log': "Pearson correlations of the logarithms"}

RUNS = {'': '', 'mean': "means of the runs: ", 'median': "medians of the runs: "}

SUMMARY_WORDS = {'mass_conc_ug_l': "mass concentrations (µg/L)", 'particles_per_ml': "particles per mL",
                 'particles_per_ml_corrected': "particles per mL of the original sample"}

ERRORS = {'SD of the runs': lambda v: (v.mean() - v.std(ddof=1), v.mean() + v.std(ddof=1)),
          'SD of the runs (n)': lambda v: (v.mean() - v.std(), v.mean() + v.std()),
          'standard error of the runs': lambda v: (v.mean() - v.std(ddof=1) / len(v) ** 0.5, v.mean() + v.std(ddof=1) / len(v) ** 0.5),
          'smallest and largest run': lambda v: (v.min(), v.max()),
          'quartiles of the runs': lambda v: tuple(np.percentile(v, [25, 75]))}
SPREADS = {'quartiles': lambda v: tuple(np.percentile(v, [25, 75])), '5 % and 95 %': lambda v: tuple(np.percentile(v, [5, 95])),
           '10 % and 90 %': lambda v: tuple(np.percentile(v, [10, 90])),
           'standard deviation': lambda v: (v.mean() - v.std(ddof=1), v.mean() + v.std(ddof=1)),
           'standard error': lambda v: (v.mean() - v.std(ddof=1) / len(v) ** 0.5, v.mean() + v.std(ddof=1) / len(v) ** 0.5)}

MOST_FOR_NAMES = 400

OTHERS = re.compile(r'other|rest|remaining', re.IGNORECASE)


@dataclass
class Cell:
    """A number with names.

    Attributes:
        names (tuple[str, str]): Along the axis, and of the series or the row.
        value (float): What the figure shows.
        group (str | None): The sample, run or group.
        isotopes (tuple[str, ...]): The isotopes, two for a pair.
        chosen (numpy.ndarray | None): Particles that the names choose, such as those of a combination.
        known (bool): Whether a name means something in the data.
    """

    names: tuple
    value: float
    group: str | None = None
    isotopes: tuple = ()
    chosen: np.ndarray | None = None
    known: bool = False


class NamedNumbers:
    """Finds out what the numbers with names of a plot are.

    Args:
        plot (results.ai.check_plot.Plot): The plot.
    """

    def __init__(self, plot):
        self.plot, self.v = plot, plot.v
        self._pairs = {}

    def check(self, marks):
        """Check marks that belong together: all bars, all points over names, a heat map or a pie.

        Args:
            marks (list[Marks]): They have the same kind.

        Returns:
            Found: The answer for all of them.
        """
        cells = self._cells(marks)
        shown = np.array([cell.value for cell in cells])
        seen = np.isfinite(shown)
        if marks[0].kind == 'pie':
            seen &= [not OTHERS.search(cell.names[0]) for cell in cells]
        if marks[0].kind == 'map':
            seen &= [cell.names[0] != cell.names[1] for cell in cells]
        cells, shown = [cell for cell, there in zip(cells, seen) if there], shown[seen]
        if not len(cells) or not shown.any() or not all(cell.known for cell in cells):
            return Found(UNKNOWN)
        self._told(marks)
        if marks[0].kind == 'pie':
            return self._pie(marks, cells, shown, seen)
        return self._numbers(marks, cells, shown, seen)

    def _told(self, marks):
        """The texts that tell what the numbers are."""
        plot = self.plot
        self.value_text = (plot.bar_text if marks[0].kind == 'map' else plot.x_text if marks[0].sideways else plot.y_text) or ''
        self.told = " ".join((self.value_text, plot.title, plot.heading))
        self.factor = factor_in(self.value_text)
        self.is_map = marks[0].kind == 'map'

    def _cells(self, marks):
        """The numbers of the marks with what their names mean."""
        first = marks[0]
        if first.kind == 'map':
            pairs = [(column, row) for row in first.rows for column in first.names]
            values = first.y
        else:
            pairs = [(name, mark.name) for mark in marks for name in mark.names]
            values = np.concatenate([mark.y for mark in marks])
        combos = any('+' in name for pair in pairs for name in pair)
        numbered = 'n_elements' in self.plot.code
        meant = {}
        for pair in pairs:
            for name in pair:
                if name not in meant:
                    meant[name] = self._meaning(name, combos, numbered)
        return [self._cell(pair, float(value), meant) for pair, value in zip(pairs, values)]

    def _meaning(self, name, combos, numbered):
        """What a name stands for: a sample or group, isotopes, and particles that it chooses."""
        if not name:
            return None, (), None
        group = self.v.name_in(name)
        combo = self.v.combo(name) if '+' in name or (combos and name in self.v.labels) else None
        isotopes = () if group is not None and name in (*self.v.samples, *self.v.runs, *self.v.groups) else tuple(self.v.isotopes_in(name))
        number = re.fullmatch(r'\s*([≥>]=?|)\s*(\d+)\s*(\+|or more|)\s*(?:isotopes?|elements?|)\s*', name) if numbered and group is None and not isotopes else None
        if number and combo is None:
            least, sign = int(number.group(2)), number.group(1)
            combo = (self.v.number > least if sign == '>' else self.v.number >= least if sign or number.group(3) else self.v.number == least)
        if number is None and numbered and combo is None and group is None and not isotopes:
            words = name.strip().lower()
            combo = self.v.number == 1 if words.startswith('single') else self.v.number > 1 if words.startswith('multi') else None
        return group, isotopes, combo

    def _cell(self, pair, value, meant):
        """One number with what its names mean."""
        cell = Cell(pair, value)
        for name in pair:
            group, isotopes, chosen = meant[name]
            cell.group = cell.group or group
            if chosen is not None:
                cell.chosen = chosen if cell.chosen is None else cell.chosen & chosen
            elif len(isotopes) in (1, 2):
                cell.isotopes += tuple(one for one in isotopes if one not in cell.isotopes)
            cell.known = cell.known or group is not None or chosen is not None or len(isotopes) in (1, 2)
        cell.group = cell.group or self.plot.group
        return cell

    def _numbers(self, marks, cells, shown, seen):
        """Find the statistic whose numbers are the ones of the figure."""
        for own, what, column, worth in self._candidates(cells, shown):
            scale = self._same(own, shown, cells, exact=worth[0] == 'number' and not worth[1])
            if scale is None:
                continue
            drawn = self._drawn(marks, own * scale[0] if not callable(scale[0]) else scale[0](own), seen)
            found = Found(SAME, flat(what + scale[1]), 0, column, None, 0, [(marks[0].kind, marks, None, drawn, what + scale[1], None, '')])
            wrong = self._wrong(marks, cells, column, worth, what, seen, bool(scale[1]))
            found.made = None if scale[1] else (*worth, cells)
            if wrong is not None:
                found.state, found.words, found.draw = DIFFERENT, *wrong[:1], wrong[1] or found.draw
                found.made = (statistic_in(self.told), '', cells) if wrong[1] else found.made
            elif any(mark.low is not None for mark in marks):
                found.note = self._error_bars(marks, cells, column, worth)
                if not found.note:
                    self.plot.more = True
                for mark in marks:
                    mark.ends = bool(found.note) and mark.low is not None
            return found
        recorded = self.plot.records.named(cells, shown, self)
        if recorded is not None:
            own, words, right = recorded
            if not right:
                return self._mixed_up(marks, cells, own, shown, words, (), seen, None)
            note = ''
            if any(mark.low is not None for mark in marks):
                note = self._recorded_ends(marks, cells)
                self.plot.more = self.plot.more or not note
                for mark in marks:
                    mark.ends = bool(note) and mark.low is not None
            return Found(SAME, words, 0, (), None, 0, [(marks[0].kind, marks, None, self._drawn(marks, own, seen), words, None, '')], note)
        return self._runs_as_dots(marks, cells, shown) or self._other_names(marks, cells, shown, seen) or self._other(marks, cells, shown, seen)

    def _other_names(self, marks, cells, shown, seen):
        """The answer for right numbers at the wrong names, such as a legend in another order."""
        if len(cells) < 2 or len(np.unique(shown)) < 2 or len(cells) > MOST_FOR_NAMES:
            return None
        for own, what, column, worth in self._candidates(cells, shown, early=False):
            if self.are_mixed(own, shown):
                return self._mixed_up(marks, cells, own, shown, what, column, seen, worth)
        return None

    @staticmethod
    def are_mixed(own, shown, close=1e-9):
        """Whether two lists have the same numbers in another order."""
        if not np.isfinite(own).all():
            return False
        ours, theirs = np.sort(own), np.sort(shown)
        return bool((np.abs(ours - theirs) <= close * np.maximum(np.abs(ours), np.abs(theirs))).all()) and not np.allclose(own, shown, rtol=close, atol=0)

    def _mixed_up(self, marks, cells, own, shown, what, column, seen, worth):
        """Tell of the first number that belongs to another name."""
        first = int(np.argmax(np.abs(own - shown) > 1e-4 * np.maximum(np.abs(own), np.abs(shown))))
        name = ', '.join(name for name in cells[first].names if name)
        return Found(DIFFERENT, f"The numbers are right, but names are mixed up. {name}: the AI shows {shown[first]:.3g}, IsotopeTrack finds {own[first]:.3g}.",
                     0, column, None, 0, [(marks[0].kind, marks, None, self._drawn(marks, own, seen), flat(what), None, '')], made=(*worth, cells) if worth else None)

    @staticmethod
    def _drawn(marks, own, seen):
        """Our numbers for all cells, with NaN for those that were not compared."""
        every = np.full(len(seen), np.nan)
        every[seen] = own
        return every

    def _same(self, own, shown, cells, exact):
        """How our numbers become those of the figure, as ``(scale, words)``; None when they are others."""
        finite = np.isfinite(own)
        if not finite.all():
            if not finite.any() or (np.abs(shown[~finite]) > 0).any():
                return None
            own = np.where(finite, own, 0.0)
        if same_heights(own, shown, exact) or (exact and self._few(own, shown)):
            return 1.0, ''
        if len(own) < 3 or not own.any():
            return None
        if 'log' in self.plot.code and (own > 0).all() and same_heights(np.log10(own), shown, False) and np.ptp(shown) > 0:
            return np.log10, ', as log10'
        if exact or 'max(' in self.plot.code:
            for name, whole in self._wholes(cells, own, shown):
                for hundred, sign in ((100.0, ' (%)'), (1.0, '')):
                    if same_heights(own / whole * hundred, shown, False):
                        return hundred / whole, f', as a share of {name}{sign}'
        return None

    @staticmethod
    def _few(own, shown):
        """Whether counts are the same but for the zeros that a figure leaves out."""
        there = shown != 0
        return bool(there.any()) and np.array_equal(own[there], shown[there]) and not own[~there].any()

    def _wholes(self, cells, own, shown):
        """What shares can be a share of."""
        for place, name in ((0, 'each column' if self.is_map else 'each bar'), (1, 'each row' if self.is_map else 'each series')):
            keys = [cell.names[place] for cell in cells]
            if len(set(keys)) < 2 and place == 1:
                continue
            for how, word in ((np.sum, ''), (np.max, 'the largest of ')):
                total = {key: how(own[[one == key for one in keys]]) for key in set(keys)}
                whole = np.array([total[key] for key in keys])
                if (whole > 0).all() and not (how is np.max and len(set(keys)) == len(keys)):
                    yield word + name if how is np.max else name, whole
        if own.sum() > 0:
            yield 'all', np.full(len(own), own.sum())
            yield 'the largest', np.full(len(own), own.max())

    def _candidates(self, cells, shown, early=True):
        """What the numbers can be: ours, words, the column, and the statistic with how the runs were put together."""
        if all(len(cell.isotopes) == 2 for cell in cells) and cells:
            yield from self._pair_candidates(cells)
            return
        v, plot = self.v, self.plot
        missing = any(not cell.isotopes and cell.chosen is None for cell in cells)
        options = plot.options_of(self.told)
        usual = list(dict.fromkeys(column[1] for column in options if column[1] and not is_ratio(column) and column[0] != EXPRESSION))
        usual = usual[:80] if missing else ['']
        several = any(len(v.members(cell.group)) > 1 for cell in cells)
        overs = ('', 'mean', 'median') if several and cells[0].group is not None else ('',)
        test = sorted(range(len(cells)), key=lambda number: -abs(shown[number]) if np.isfinite(shown[number]) else 0)[:3]

        takes_logs = 'np.log' in plot.code or 'log10(' in plot.code

        def all_of(statistic, column, over):
            """The numbers of all cells, or None when the first ones are others already."""
            if early and statistic != 'number' and not takes_logs:
                for number in test:
                    one = self.worth(cells[number], statistic, column, over) * (1.0 if statistic in COUNTED else self.factor)
                    if not abs(one - shown[number]) <= 2 * CLOSE * max(abs(one), abs(shown[number])):
                        return None
            return np.array([self.worth(cell, statistic, column, over) for cell in cells], dtype=float)
        for labels in ([''], usual) if missing else ([''],):
            for over in overs:
                for statistic in COUNTED:
                    for label in labels:
                        own = all_of(statistic, ('counts', label), over)
                        if own is not None:
                            yield own, RUNS[over] + COUNTED[statistic] + (f" with {label}" if label else ''), ('counts', label), (statistic, over)
        for over in overs:
            for statistic in VALUED:
                for column in self._valued(options, usual, missing):
                    own = all_of(statistic, column, over)
                    if own is not None:
                        yield own * self.factor, RUNS[over] + VALUED[statistic] + self._of_what(column, cells), column, (statistic, over)
        if 'sample_summary' in plot.code:
            yield from self._summary_candidates(cells, usual if missing else [''], overs)

    @staticmethod
    def _valued(options, usual, missing):
        """The columns whose values can be put together: formulas first, ratios last."""
        plain = [column for column in options if column[0] not in SINGLE and column[0] != EXPRESSION and not is_ratio(column)]
        quantities = list(dict.fromkeys(column[0] for column in plain))
        return [column for column in options if column[0] == EXPRESSION] + [(quantity, label) for quantity in quantities for label in usual] + [
            column for column in options if column[0] in SINGLE or (is_ratio(column) and missing)]

    @staticmethod
    def _of_what(column, cells):
        """The end of a sentence about a statistic: of which values it is."""
        if column[1] or column[0] in SINGLE:
            return f" of the {pretty(column)}"
        isotopes = {cell.isotopes for cell in cells}
        return f" of the {pretty((column[0], cells[0].isotopes[0]))}" if len(isotopes) == 1 and cells[0].isotopes else ''

    def _summary_candidates(self, cells, usual, overs):
        """Columns of the results per sample of the main window."""
        table = self.v.summary()
        if not table:
            return
        columns = [name for name, value in next(iter(table.values())).items() if isinstance(value, (int, float)) and name in self.plot.code]
        for name in columns:
            for label in usual:
                for over in (overs if len(overs) > 1 else ('',)):
                    own = []
                    for cell in cells:
                        isotope = cell.isotopes[0] if cell.isotopes else label
                        runs = [run for member in self.v.members(cell.group) for run in self.v.members(member)]
                        each = [table[run, isotope][name] for run in runs if (run, isotope) in table]
                        each = np.array([one for one in each if one == one], dtype=float)
                        own.append(np.nan if not len(each) or (not over and len(each) > 1) else float(np.median(each) if over == 'median' else np.mean(each)))
                    yield (np.array(own), RUNS[over] + SUMMARY_WORDS.get(name, name) + " of the results of the main window" + (f" of {label}" if label else ''),
                           ('counts', label), (name, over))

    def _pair_candidates(self, cells):
        """What a number for two isotopes can be."""
        for statistic, words in PAIRED.items():
            if statistic in ('spearman', 'pearson', 'pearson log'):
                if 'corr' not in self.plot.code and 'spearman' not in self.plot.code and 'pearson' not in self.plot.code:
                    continue
                for quantity in dict.fromkeys(column[0] for column in self.plot.columns if column[0] not in SINGLE and column[0] != EXPRESSION):
                    yield np.array([self._pair(cell, statistic, quantity) for cell in cells]), words, (quantity, ''), (statistic, '')
                continue
            yield np.array([self._pair(cell, statistic, 'counts') for cell in cells]), words, ('counts', ''), (statistic, '')

    def _pair(self, cell, statistic, quantity):
        """A number for two isotopes."""
        one, other = cell.isotopes
        if statistic in ('spearman', 'pearson', 'pearson log'):
            key = (quantity, statistic, cell.group, *sorted(cell.isotopes))
            if key not in self._pairs:
                (rows, first), (others, second) = (self.plot.taken((quantity, label), cell.group) for label in cell.isotopes)
                _, mine, their = np.intersect1d(rows, others, assume_unique=True, return_indices=True)
                first, second = first[mine], second[their]
                if statistic == 'pearson log':
                    first, second = np.log10(first), np.log10(second)
                look = stats.spearmanr if statistic == 'spearman' else stats.pearsonr
                self._pairs[key] = float(look(first, second)[0]) if len(first) > 1 else np.nan
            return self._pairs[key]
        mine = self.plot.mask(cell.group)
        first, second = self.v.with_isotope(one) & mine, self.v.with_isotope(other) & mine
        both = float((first & second).sum())
        below = {'number': 1.0, 'of row': second.sum() / 100, 'of column': first.sum() / 100, 'percent': mine.sum() / 100,
                 'either': (first | second).sum()}[statistic]
        return both / below if below else np.nan

    def worth(self, cell, statistic, column, over=''):
        """One of the statistics for a cell.

        Args:
            cell (Cell): The cell.
            statistic (str): One of :data:`STATISTICS`.
            column (tuple[str, str]): Quantity and isotope; the isotope of the cell goes first.
            over (str): ``mean`` or ``median`` of the runs or samples of its group, or empty for all particles together.

        Returns:
            float: The number, NaN when there is none.
        """
        if over:
            each = self.runs(cell, statistic, column)
            return float(np.median(each) if over == 'median' else np.mean(each)) if len(each) else np.nan
        return self._worth_of(cell, statistic, column, cell.group)

    def runs(self, cell, statistic, column):
        """A statistic for each run or sample of the group of a cell."""
        return np.array([self._worth_of(cell, statistic, column, member) for member in self.v.members(cell.group)])

    def _worth_of(self, cell, statistic, column, group):
        isotope = cell.isotopes[0] if len(cell.isotopes) == 1 and column[0] != EXPRESSION and not is_ratio(column) else column[1]
        mine = self.plot.mask(group, isotope)
        if statistic in COUNTED:
            chosen = mine if cell.chosen is None else mine & cell.chosen
            if isotope and column[0] != EXPRESSION:
                chosen = chosen & self.v.with_isotope(isotope)
            number = float(chosen.sum())
            if statistic == 'number':
                return number
            if statistic == 'per ml':
                return self._per_ml(chosen, group)
            return number / max(1, int(mine.sum())) * (100.0 if statistic == 'percent' else 1.0)
        rows, own = self.v.of((column[0], isotope))
        own = own[mine[rows] if cell.chosen is None else (mine & cell.chosen)[rows]]
        if not len(own):
            return 0.0 if statistic == 'sum' else np.nan
        return float({'median': np.median, 'mean': np.mean, 'sum': np.sum, 'most': np.max, 'deviation': lambda every: every.std(ddof=1) if len(every) > 1 else np.nan,
                      'geometric mean': lambda every: np.exp(np.log(every).mean())}[statistic](own))

    def _per_ml(self, chosen, group):
        """Particles per mL; the samples of a group count with the volume of each."""
        if group in self.v.per_ml:
            return float(chosen.sum()) * self.v.per_ml[group]
        return np.nan

    def _wrong(self, marks, cells, column, worth, what, seen, scaled=False):
        """What the figure says about its numbers when that is not what they are, as words and what to draw."""
        statistic, over = worth
        said = statistic_in(self.told)
        for word, other, name in (('row', 'of column', 'column'), ('column', 'of row', 'row')):
            if statistic == other and re.search(rf'\b{word}\b', self.value_text):
                return f"The figure says \"{flat(self.value_text)}\", but it shows {PAIRED[statistic]}.", None
        if statistic == 'number' and not scaled and re.search(r'%|percent|share|fraction', flat(self.value_text), re.IGNORECASE):
            return f"The figure says \"{flat(self.value_text)}\", but it shows {what}.", None
        if statistic in ('median', 'mean', 'geometric mean') and said and said != statistic and not over and not (said == 'mean' and statistic == 'geometric mean'):
            fair = np.array([self.worth(cell, said, column) for cell in cells]) * self.factor
            words = what.replace(VALUED[statistic], VALUED[said])
            return (f"The figure says {VALUED[said]}, but it shows {VALUED[statistic]}.",
                    [(marks[0].kind, marks, None, self._drawn(marks, fair, seen), words, None, '')])
        if statistic in VALUED:
            shown = column if column[1] or not cells[0].isotopes else (column[0], cells[0].isotopes[0])
            wrong = self.plot.wrong_text(shown, self.value_text, checked=[isotope for cell in cells for isotope in cell.isotopes])
            if wrong:
                return wrong, None
        return None

    def _error_bars(self, marks, cells, column, worth):
        """What the error bars are, or an empty text when they are not found."""
        low, high = (np.concatenate([getattr(mark, end) if getattr(mark, end) is not None else np.full(len(mark.y), np.nan) for mark in marks]) for end in ('low', 'high'))
        if len(low) != len(cells):
            return ''
        there = np.flatnonzero(np.isfinite(low) & np.isfinite(high))
        middle = np.array([cell.value for cell in cells])

        def same(ends):
            """Whether these ends are drawn; only their distance counts, since the middle may be another statistic."""
            for number in there:
                try:
                    ours = ends(cells[number])
                except (ValueError, IndexError):
                    return False
                far = max(abs(ours[0]), abs(ours[1]), abs(middle[number])) * CLOSE
                if ours[0] != ours[0] or not (abs(ours[0] - low[number]) <= far and abs(ours[1] - high[number]) <= far):
                    return False
            return bool(len(there))
        statistic, over = worth
        if statistic in STATISTICS:
            for name, look in ERRORS.items():
                if over and same(lambda cell, look=look: np.array(look(self.runs(cell, statistic, column) * (1.0 if statistic in COUNTED else self.factor)))):
                    return f"The error bars are right: {name}."
            if statistic in VALUED:
                for name, look in SPREADS.items():
                    if same(lambda cell, look=look: np.array(look(self._values_of(cell, column))) * self.factor):
                        return f"The error bars are right: {name}."
        else:
            table = self.v.summary()
            for name, look in ERRORS.items():
                def ends(cell, look=look):
                    """The ends from the results of the runs."""
                    each = [table.get((run, cell.isotopes[0] if cell.isotopes else column[1]), {}).get(statistic, np.nan) for run in self.v.members(cell.group)]
                    each = np.array(each, dtype=float)
                    return look(each[np.isfinite(each)])
                if same(ends):
                    return f"The error bars are right: {name}."
        return self._recorded_ends(marks, cells)

    def _recorded_ends(self, marks, cells):
        """What the error bars are among the results of the functions of the app, or an empty text."""
        ends = [np.concatenate([getattr(mark, end) if getattr(mark, end) is not None else np.full(len(mark.y), np.nan) for mark in marks]) for end in ('low', 'high')]
        if any(len(end) != len(cells) or not np.isfinite(end).all() for end in ends):
            return ''
        known = [self.plot.records.named(cells, end, self, (how,)) for end, how in zip(ends, ('min', 'max'))]
        if any(one is None or not one[2] for one in known):
            return ''
        first, last = (one[1].removesuffix(FROM_APP) for one in known)
        return f"The error bars are right: from {first} to {last}."

    def _values_of(self, cell, column):
        """The values behind a cell."""
        isotope = cell.isotopes[0] if len(cell.isotopes) == 1 and not is_ratio(column) and column[0] != EXPRESSION else column[1]
        rows, own = self.v.of((column[0], isotope))
        mine = self.plot.mask(cell.group, isotope)
        return own[mine[rows] if cell.chosen is None else (mine & cell.chosen)[rows]]

    def _runs_as_dots(self, marks, cells, shown):
        """The answer for points that show each run over the name of its group."""
        if not marks[0].dots or not all(cell.group in self.v.groups for cell in cells):
            return None
        places = {}
        for cell in cells:
            places.setdefault(cell.names, []).append(cell)
        if not all(len(group) == len(self.v.members(group[0].group)) for group in places.values()):
            return None
        firsts = [group[0] for group in places.values()]
        theirs = [np.sort([cell.value for cell in group]) for group in places.values()]
        columns = [('counts', '')] + [column for column in self.plot.options_of(self.told) if column[0] not in SINGLE][:60]
        for statistic in STATISTICS:
            for column in columns if statistic in VALUED else [('counts', label) for label in dict.fromkeys(['', *(one[1] for one in columns if not is_ratio(one))])]:
                ours = [np.sort(self.runs(cell, statistic, column)) for cell in firsts]
                if all(np.isfinite(own).all() and (np.abs(own - their) <= CLOSE * np.abs(own)).all() for own, their in zip(ours, theirs)):
                    order = {id(cell): value for group, own in zip(places.values(), ours)
                             for cell, value in zip(sorted(group, key=lambda cell: cell.value), own)}
                    own = np.array([order[id(cell)] for cell in cells])
                    what = f"{STATISTICS[statistic]} of each run"
                    return Found(SAME, what, 0, column, None, 0, [('bar', marks, None, own, what, None, '')])
        return None

    def _pie(self, marks, cells, shown, seen):
        """The answer for a pie: the slices are shares of all, or of what is shown."""
        mixed = None
        for own, what, column, worth in self._candidates(cells, shown):
            if worth[0] not in ('number', 'sum') or worth[1] or not np.isfinite(own).all():
                continue
            mine = self.plot.mask(self.plot.group)
            for whole in {float(own.sum()), float(mine.sum()), float((mine & (self.v.number > 1)).sum())}:
                if whole and same_heights(own / whole, shown, False):
                    return Found(SAME, flat(what) + ", as shares", 0, column, None, 0,
                                 [('pie', marks, None, self._drawn(marks, own / whole, seen), what, None, '')], made=(*worth, cells))
                if whole and self.are_mixed(own / whole, shown, 1e-5) and mixed is None:
                    mixed = self._mixed_up(marks, cells, own / whole, shown, what, column, seen, worth)
        return mixed or Found(UNKNOWN)

    def _other(self, marks, cells, shown, seen):
        """The answer for numbers that are none of ours, when the figure says what they are."""
        told = self.plot.told
        statistic = told.stat if told.stat in STATISTICS else statistic_in(self.told)
        missing = any(not cell.isotopes and cell.chosen is None for cell in cells)
        column = self.plot.claimed('', self.value_text, [one for one in self.plot.columns if one[0] not in SINGLE])
        if statistic is None or (missing and column is None) or marks[0].kind == 'map':
            return Found(UNKNOWN)
        if statistic in COUNTED:
            column = 'counts', column[1] if column and missing and column[0] != EXPRESSION else ''
        families = families_in(self.value_text)
        quantity = column[0] if column else next((one[0] for one in self.plot.columns if family_of(one) in families), None)
        if quantity is None:
            return Found(UNKNOWN)
        column = column or (quantity, '')
        own = np.array([self.worth(cell, statistic, column) for cell in cells]) * (1.0 if statistic in COUNTED else self.factor)
        if not np.isfinite(own).all():
            return Found(UNKNOWN)
        far = int(np.argmax(np.abs(own - shown) / np.maximum(np.abs(own), 1e-300)))
        name = next((name for name in cells[far].names if name), 'One')
        what = f"{STATISTICS[statistic]}" + (f", {pretty(column)}" if statistic in VALUED and (column[1] or column[0] == EXPRESSION) else '')
        return Found(DIFFERENT, f"IsotopeTrack finds other {STATISTICS[statistic]}. {name}: the AI shows {shown[far]:.3g}, IsotopeTrack "
                     f"finds {own[far]:.3g}. This is right only if you asked for a part of the particles.", 0, column, None, 0,
                     [(marks[0].kind, marks, None, self._drawn(marks, own, seen), what, None, '')], made=(statistic, '', cells))

