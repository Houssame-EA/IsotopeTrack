"""Results that a code got from the functions of the app, such as ``co_occurrence()``, kept as they were given.

A number of a figure that is one of them was worked out by the app already; the check only has to find that it has the
right name.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import numpy as np
import pandas as pd

from results.ai.check_tools import same_heights

MOST_RECORDS = 400
MOST_ROWS = 300_000
FROM_APP = ", a function of IsotopeTrack"
WORDS = {'median': "medians", 'mean': "means", 'min': "smallest", 'max': "largest"}


@dataclass
class Record:
    """One result.

    Attributes:
        function (str): Name of the function.
        given (tuple[str, ...]): Its arguments that are texts.
        frame (pandas.DataFrame): What it returned.
    """

    function: str
    given: tuple
    frame: pd.DataFrame


class Recorder:
    """Keeps what the functions of the app return while a code runs.

    Attributes:
        records (list[Record]): In the order of the calls.
    """

    def __init__(self):
        self.records = []

    def kept(self, function, name=None):
        """A function that also keeps its results here.

        Args:
            function (Callable): The function.
            name (str): What to call it, when not by its own name.
        """
        def call(*args, **kwargs):
            """See the function itself."""
            result = function(*args, **kwargs)
            if isinstance(result, pd.DataFrame) and len(self.records) < MOST_RECORDS and len(result) <= MOST_ROWS:
                given = tuple(str(one) for one in (*args, *kwargs.values()) if isinstance(one, str))
                self.records.append(Record(name or function.__name__, given, result.copy()))
            return result
        call.__name__, call.__doc__ = name or function.__name__, function.__doc__
        return call


class Records:
    """Finds numbers of a figure among the results that were kept.

    Args:
        records (list[Record]): The results.
        values (Values): The data, for the names of samples and isotopes.
    """

    def __init__(self, records, values):
        self.v = values
        self._by_function = {}
        for record in records:
            frame = record.frame.reset_index(drop=True)
            for place, text in enumerate(record.given[:3]):
                frame[f'given {place}'] = text
            self._by_function.setdefault(record.function, []).append(frame)
        self._frames = {name: pd.concat(frames, ignore_index=True) if len(frames) > 1 else frames[0] for name, frames in self._by_function.items()}

    def named(self, cells, shown, numbers, hows=('median', 'mean')):
        """Find numbers with names.

        Args:
            cells (list[Cell]): The numbers with what their names mean.
            shown (numpy.ndarray): What the figure shows.
            numbers (NamedNumbers): Knows the groups.
            hows (tuple[str, ...]): What can be done with the runs of a group.

        Returns:
            tuple[numpy.ndarray, str, bool] | None: The numbers of the app, what they are, and whether they are at the
            right names.
        """
        mixed = None
        for function, frame in self._frames.items():
            labels = [name for name in frame.columns if frame[name].dtype == object or pd.api.types.is_string_dtype(frame[name])]
            measured = [name for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name]) and name in numbers.plot.code]
            measured += [name for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name]) and name not in measured][:12]
            if not labels or not measured:
                continue
            rows = self._rows(frame, labels, cells)
            if rows is None:
                continue
            for how in ('', *hows) if any(len(row) > 1 for row in rows) else ('',):
                for name, column in self._columns(frame, measured):
                    own = np.array([self._one(column, row, how) for row in rows])
                    if not np.isfinite(own).all():
                        continue
                    for look, word in ((lambda v: v, ''), (lambda v: v * 100, ' (%)'), (np.log10, ', as log10'), (lambda v: -np.log10(v), ', as -log10'), (np.log2, ', as log2')):
                        with np.errstate(all='ignore'):
                            ours = look(own)
                        if np.isfinite(ours).all() and (same_heights(ours, shown, False) and np.ptp(shown) > 0):
                            over = f"{WORDS[how]} of the runs of " if how else ''
                            return ours, f"{over}\"{name}\"{word} of {function}(){FROM_APP}", True
                        if mixed is None and not word and np.isfinite(ours).all() and numbers.are_mixed(ours, shown):
                            mixed = ours, f"\"{name}\" of {function}()", False
        return mixed

    @staticmethod
    def _one(column, row, how):
        """The number of a cell: of its only row, or of its runs together."""
        each = column[row]
        each = each[np.isfinite(each)]
        if not len(each) or (not how and len(each) > 1 and np.ptp(each) > 0):
            return np.nan
        return float({'median': np.median, 'min': np.min, 'max': np.max}.get(how, np.mean)(each))

    @staticmethod
    def _columns(frame, measured):
        """The numbers of a result, then one column divided by another."""
        arrays = {name: frame[name].to_numpy(dtype=float) for name in measured}
        yield from arrays.items()
        for name, over in arrays.items():
            for other, under in arrays.items():
                if name != other and name != 'n' and other != 'n':
                    with np.errstate(all='ignore'):
                        yield f'{name} / {other}', over / under

    def _rows(self, frame, labels, cells):
        """The rows of a result that each cell is about, or None when a cell has none."""
        texts = {name: frame[name].astype(str).to_numpy() for name in labels}
        known = {name: set(column.tolist()) for name, column in texts.items()}
        symbols = {name: {re.sub(r'^\d+', '', text): text for text in every if text in self.v.labels} for name, every in known.items()}
        found = []
        for cell in cells:
            mask = np.ones(len(frame), dtype=bool)
            told = False
            members = set(self.v.groups.get(cell.group, (cell.group,))) if cell.group is not None else None
            for name in labels:
                if members is not None and name in ('sample', 'run') and members & known[name]:
                    mask &= np.isin(texts[name], list(members))
                    told = True
            parts = [part for text in cell.names for part in re.split(r'\s*(?:\+|/|–|-| vs\.? | and )\s*', text) if part]
            parts = [part for part in parts if self.v.name_in(part) is None]
            if parts:
                wanted, open_labels = list(dict.fromkeys(parts)), [name for name in labels if name not in ('sample', 'run')]
                for part in wanted:
                    there = np.zeros(len(frame), dtype=bool)
                    for name in open_labels:
                        there |= (texts[name] == part) | (texts[name] == symbols[name].get(part, part))
                    if there.any():
                        mask &= there
                        told = True
                    else:
                        return None
            if not told or not mask.any():
                return None
            found.append(np.flatnonzero(mask))
        return found

    def curve(self, x, y):
        """Find a curve, such as the raw signal of a run.

        Args:
            x (numpy.ndarray): Along x.
            y (numpy.ndarray): Along y.

        Returns:
            str: What it is; empty when it is not found.
        """
        for function, frames in self._by_function.items():
            for frame in frames:
                arrays = {name: frame[name].to_numpy(dtype=float) for name in frame.columns if pd.api.types.is_numeric_dtype(frame[name])}
                for name, along in arrays.items():
                    if len(along) < len(x) or not np.isin(x[:3], along).all():
                        continue
                    order = np.argsort(along, kind='stable')
                    place = order[np.clip(np.searchsorted(along, x, sorter=order), 0, len(along) - 1)]
                    if not np.allclose(along[place], x, rtol=1e-9):
                        continue
                    for other, up in arrays.items():
                        if other != name and np.allclose(up[place], y, rtol=1e-6, atol=1e-9, equal_nan=True):
                            given = ', '.join(str(frame[column].iloc[0]) for column in frame.columns if str(column).startswith('given '))
                            return f"\"{other}\" of {function}({given})"
        return ''
