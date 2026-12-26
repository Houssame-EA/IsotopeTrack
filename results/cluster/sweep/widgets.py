"""The parts of the sweep window: ranges, lists, cards and the table of results."""

from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QAbstractTableModel, QModelIndex, Qt, QThread, Signal
from PySide6.QtGui import QColor, QFont
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDoubleSpinBox,
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QSpinBox,
    QWidget,
)

from results.cluster import helper as fit_helper
from results.cluster.prep import DR_PARAM_SPECS, KEEP_ALL
from results.cluster.sweep.options import ALGO_PARAM_SPECS, DEFAULT_ALGORITHMS
from results.cluster.sweep.run import HelperRunner, run_sweep

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.sweep.widgets')


_BEST_ROW_COLOR = QColor("#57CB3A")


class _RangeBuilder(QWidget):
    """A from / to / step selector, or an explicit list, for one parameter.

    The sweep tests every value the range produces; the values themselves
    are not displayed, only the bounds and the step (default derived from
    the parameter — 1 for integer cluster counts).

    Float parameters honour an optional ``decimals`` key on their spec,
    defaulting to 3. Tolerances and regularisation terms live at 1e-6 or
    below and would round to a flat zero at three decimals, which is not a
    value any estimator accepts.

    A from/to/step range is evenly spaced, which suits a cluster count
    swept one at a time but not a parameter whose effect is multiplicative.
    A neighbourhood radius, a merge threshold, a covariance regulariser and
    a perplexity all act on scale: the interesting values are spread over
    orders of magnitude, so the useful samples are 0.5, 1, 2, 5, 10, 20
    rather than anything a constant step produces. Reaching 20 from 0.5 by
    a step small enough to resolve the bottom of that span costs tens of
    fits per parameter, and the grid is multiplicative, so that waste is
    paid again for every other parameter and every preprocessing pipeline
    in the sweep. The practical outcome is a range chosen narrow enough to
    stay affordable, which then samples one decade and silently leaves the
    rest of the parameter untested.

    The ``values`` field accepts an explicit comma- or space-separated list
    and takes precedence over the range whenever it parses to at least one
    number in the spec's bounds, so a log-spaced set can be entered
    directly. Values outside the bounds, and text that is not a number, are
    ignored rather than rejected, which keeps a half-typed entry from
    blocking the dialog; an empty field falls back to the range, so the
    existing behaviour is unchanged for anyone who does not use it.
    """

    def __init__(self, spec, parent=None):
        """Build from/to/step spin boxes for a numeric parameter spec.

        Args:
            spec (dict): A numeric parameter spec from :data:`ALGO_PARAM_SPECS`.
            parent (QWidget or None): Optional parent.
        """
        super().__init__(parent)
        self._is_float = (spec['kind'] == 'float_range')
        self._decimals = int(spec.get('decimals', 3))
        self._min = spec.get('min', 0)
        self._max = spec.get('max', 10_000)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        mk = QDoubleSpinBox if self._is_float else QSpinBox
        self.f_from = mk()
        self.f_to = mk()
        self.f_step = mk()
        for sb in (self.f_from, self.f_to):
            sb.setMinimum(self._min if self._is_float else int(self._min))
            sb.setMaximum(self._max if self._is_float else int(self._max))
            if self._is_float:
                sb.setDecimals(self._decimals)
                sb.setSingleStep(10.0 ** -min(self._decimals, 3))
            sb.setFixedWidth(72)
        if self._is_float:
            smallest = 10.0 ** -self._decimals
            self.f_step.setRange(smallest, max(1.0, float(self._max)))
            self.f_step.setDecimals(self._decimals)
        else:
            self.f_step.setRange(1, max(1, int(self._max)))
        self.f_step.setFixedWidth(72)
        defaults = sorted(spec.get('default', [0]))
        self.f_from.setValue(defaults[0])
        self.f_to.setValue(defaults[-1])
        self.f_step.setValue(self._default_step(defaults))
        self.f_list = QLineEdit()
        self.f_list.setPlaceholderText("or list: 0.5, 1, 2, 5, 10")
        self.f_list.setToolTip(
            "Comma- or space-separated values. Overrides from/to/step "
            "when it contains at least one number.")
        self.f_list.setMinimumWidth(150)
        lay.addWidget(QLabel("from"))
        lay.addWidget(self.f_from)
        lay.addWidget(QLabel("to"))
        lay.addWidget(self.f_to)
        lay.addWidget(QLabel("step"))
        lay.addWidget(self.f_step)
        lay.addWidget(self.f_list, 1)

    def _default_step(self, sorted_defaults):
        """Return a sensible step: the smallest gap in the defaults, else 1/0.1."""
        if len(sorted_defaults) >= 2:
            gaps = [b - a for a, b in zip(sorted_defaults, sorted_defaults[1:]) if b > a]
            if gaps:
                g = min(gaps)
                return (round(g, self._decimals) if self._is_float
                        else max(1, int(round(g))))
        return (10.0 ** -min(self._decimals, 1)) if self._is_float else 1

    def _parse_list(self):
        """Return the values typed into the list field, in the order given.

        Returns:
            list: Parsed values within the spec's bounds, duplicates
                removed and order preserved; empty when the field holds no
                usable number.
        """
        text = self.f_list.text().replace(',', ' ').split()
        out = []
        for token in text:
            try:
                v = float(token)
            except ValueError:
                continue
            if not (self._min <= v <= self._max):
                continue
            v = round(v, self._decimals) if self._is_float else int(round(v))
            if v not in out:
                out.append(v)
        return out

    def values(self):
        """Return every value this parameter should be swept over.

        Returns:
            list: The explicit list when one was typed, otherwise every
                value the from/to/step range produces.
        """
        listed = self._parse_list()
        if listed:
            return listed
        a, b, s = self.f_from.value(), self.f_to.value(), self.f_step.value()
        if s <= 0 or b < a:
            return [round(a, self._decimals) if self._is_float else int(a)]
        out, x, guard = [], a, 0
        while x <= b + 1e-9 and guard < 100000:
            out.append(round(x, self._decimals) if self._is_float
                       else int(round(x)))
            x += s
            guard += 1
        return out

    def set_values(self, vals):
        """Restore the widget so it reproduces ``vals``.

        An evenly spaced set is restored as from/to/step, which keeps the
        familiar display for cluster counts and other regular sweeps. An
        irregular set has no such representation, so it goes into the list
        field verbatim; coercing it to the nearest range would silently
        hand back a different sweep than the one that was saved.

        Args:
            vals (list): The values this widget should produce.
        """
        vals = sorted(set(vals))
        if not vals:
            return
        self.f_from.setValue(vals[0])
        self.f_to.setValue(vals[-1])
        step = self._default_step(vals)
        self.f_step.setValue(step)
        gaps = [b - a for a, b in zip(vals, vals[1:])]
        even = all(abs(g - step) <= 10.0 ** -self._decimals for g in gaps)
        if len(vals) > 1 and not even:
            self.f_list.setText(", ".join(str(v) for v in vals))
        else:
            self.f_list.clear()


class _ChoiceList(QWidget):
    """A horizontal checkbox group for categorical parameter options."""

    def __init__(self, options, defaults, parent=None):
        """Build a checkbox per option.

        Args:
            options (list[str]): All selectable options.
            defaults (list[str]): Options checked initially.
            parent (QWidget or None): Optional parent.
        """
        super().__init__(parent)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.boxes = {}
        for opt in options:
            cb = QCheckBox(opt)
            cb.setChecked(opt in defaults)
            self.boxes[opt] = cb
            lay.addWidget(cb)
        lay.addStretch()

    def values(self):
        """Return the list of checked options."""
        return [o for o, cb in self.boxes.items() if cb.isChecked()]

    def set_values(self, vals):
        """Check exactly the options present in ``vals``."""
        for o, cb in self.boxes.items():
            cb.setChecked(o in vals)


class AlgoCard(QGroupBox):
    """One algorithm's enable checkbox plus its parameter controls."""

    def __init__(self, name, parent=None):
        """Build the card for algorithm ``name``.

        Args:
            name (str): Algorithm key from :data:`ALGO_PARAM_SPECS`.
            parent (QWidget or None): Optional parent.
        """
        super().__init__(name, parent)
        self.name = name
        self.setCheckable(True)
        self.setChecked(name in DEFAULT_ALGORITHMS)
        form = QGridLayout(self)
        form.setContentsMargins(8, 4, 8, 8)
        self.controls = {}
        r = 0
        for pname, pspec in ALGO_PARAM_SPECS[name]['params'].items():
            form.addWidget(QLabel(pspec['label'] + ':'), r, 0,
                           alignment=Qt.AlignTop)
            if pspec['kind'] in ('int_range', 'float_range'):
                w = _RangeBuilder(pspec)
            else:
                w = _ChoiceList(pspec['options'], pspec['default'])
            self.controls[pname] = w
            form.addWidget(w, r, 1)
            r += 1

    def selections(self):
        """Return ``{param: [values]}`` for this algorithm."""
        return {p: w.values() for p, w in self.controls.items()}

    def get_state(self):
        """Return a serialisable ``{'enabled', 'params'}`` snapshot."""
        return {'enabled': self.isChecked(), 'params': self.selections()}

    def set_state(self, state):
        """Restore enabled state and parameter values from a snapshot."""
        self.setChecked(bool(state.get('enabled', self.isChecked())))
        for p, vals in state.get('params', {}).items():
            if p in self.controls and vals:
                self.controls[p].set_values(vals)


class DRCard(QGroupBox):
    """One dimensionality reduction's parameter controls.

    Unlike :class:`AlgoCard` this card carries no enable checkbox: the
    "Dim. reduction" axis column above already decides which reductions
    run, and duplicating that switch here would let the two disagree. The
    card mirrors that checkbox instead, greying itself out when the
    reduction is not selected.
    """

    def __init__(self, name, parent=None):
        """Build the card for reduction ``name``.

        Args:
            name (str): Reduction key from :data:`DR_PARAM_SPECS`.
            parent (QWidget or None): Optional parent.
        """
        super().__init__(name, parent)
        self.name = name
        form = QGridLayout(self)
        form.setContentsMargins(8, 4, 8, 8)
        self.controls = {}
        r = 0
        for pname, pspec in DR_PARAM_SPECS.get(name, {}).get(
                'params', {}).items():
            form.addWidget(QLabel(pspec['label'] + ':'), r, 0,
                           alignment=Qt.AlignTop)
            if pspec['kind'] in ('int_range', 'float_range'):
                w = _RangeBuilder(pspec)
            else:
                w = _ChoiceList(pspec['options'], pspec['default'])
            self.controls[pname] = w
            form.addWidget(w, r, 1)
            r += 1
        if 'n_components' in self.controls:
            warn = QLabel(
                "'%s' keeps every component. Choosing fewer discards "
                "variance, and the first thing that usually goes is the "
                "rare particle types." % KEEP_ALL)
            warn.setWordWrap(True)
            warn.setStyleSheet("color:#B45309;font-size:10px;")
            form.addWidget(warn, r, 0, 1, 2)

    def selections(self):
        """Return ``{param: [values]}`` for this reduction."""
        return {p: w.values() for p, w in self.controls.items()}

    def get_state(self):
        """Return a serialisable ``{'params': ...}`` snapshot."""
        return {'params': self.selections()}

    def set_state(self, state):
        """Restore parameter values from a snapshot."""
        for p, vals in (state or {}).get('params', {}).items():
            if p in self.controls and vals:
                self.controls[p].set_values(vals)


class LeaderboardModel(QAbstractTableModel):
    """Virtualised model behind the sweep leaderboard.

    A sweep can score tens of thousands of pipelines and every one of
    them is kept — nothing is truncated for display. A model/view pair is
    what makes that affordable: Qt pulls only the cells it is about to
    paint, so filling the leaderboard costs the same whether the sweep
    produced fifty rows or half a million. The item-based table this
    replaced had to allocate one widget item per cell up front and then
    measure every one of them to size its columns, which is why a large
    grid appeared to hang for minutes after the fits had already finished.

    Columns are described by ``(header, key, kind)`` triples. ``kind``
    drives both formatting and sort order: ``'int'`` renders whole
    numbers, ``'float'`` three decimals, ``'score'`` one, and all three
    sort numerically with non-finite values pinned last in either
    direction; ``'text'`` renders as-is and sorts case-insensitively.

    Row order is the ranking handed to :meth:`set_content`; each row's
    1-based position is stamped on it as ``'_rank'`` at that moment, so
    the winning pipeline keeps its highlight and its rank number even
    after the user re-sorts the view by another column.
    """

    def __init__(self, parent=None):
        """Create an empty model.

        Args:
            parent (QObject or None): Optional parent.
        """
        super().__init__(parent)
        self._rows = []
        self._cols = []
        self._bold = QFont(QApplication.font())
        self._bold.setBold(True)

    def set_content(self, rows, cols):
        """Replace the entire table contents in a single reset.

        Args:
            rows (list[dict]): Result dicts in rank order. Each is stamped
                with a 1-based ``'_rank'`` that survives later sorting.
            cols (list[tuple]): ``(header, key, kind)`` column specs.
        """
        self.beginResetModel()
        self._rows = list(rows)
        for i, row in enumerate(self._rows):
            row['_rank'] = i + 1
        self._cols = list(cols)
        self.endResetModel()

    def clear(self):
        """Drop every row and column."""
        self.set_content([], [])

    def result_at(self, row):
        """Return the result dict displayed on ``row``.

        Args:
            row (int): Row index as currently displayed.

        Returns:
            dict or None: The result, or None when ``row`` is out of range.
        """
        if 0 <= row < len(self._rows):
            return self._rows[row]
        return None

    def rowCount(self, parent=QModelIndex()):
        """Return the number of results held.

        Args:
            parent (QModelIndex): Unused; a flat table has no children.

        Returns:
            int: Row count, or 0 under any valid parent.
        """
        return 0 if parent.isValid() else len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        """Return the number of configured columns.

        Args:
            parent (QModelIndex): Unused; a flat table has no children.

        Returns:
            int: Column count, or 0 under any valid parent.
        """
        return 0 if parent.isValid() else len(self._cols)

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        """Return the header label for a column.

        Args:
            section (int): Column index.
            orientation (Qt.Orientation): Only horizontal is labelled.
            role (int): Qt item role.

        Returns:
            str or None: The header text, or None for other roles.
        """
        if role != Qt.DisplayRole or orientation != Qt.Horizontal:
            return None
        if 0 <= section < len(self._cols):
            return self._cols[section][0]
        return None

    @staticmethod
    def _format(value, kind):
        """Render one raw value for display.

        Args:
            value: Raw cell value; may be None or NaN.
            kind (str): Column kind — ``'text'``, ``'int'``, ``'float'``
                or ``'score'``.

        Returns:
            str: Formatted text, or an em dash when the value is missing
                or not finite.
        """
        if value is None:
            return '—'
        if kind == 'text':
            return str(value)
        try:
            num = float(value)
        except (TypeError, ValueError):
            return '—'
        if num != num or num in (float('inf'), float('-inf')):
            return '—'
        if kind == 'int':
            return str(int(num))
        return f"{num:.1f}" if kind == 'score' else f"{num:.3f}"

    def data(self, index, role=Qt.DisplayRole):
        """Return one cell's text, alignment or winner styling.

        Args:
            index (QModelIndex): Cell to describe.
            role (int): Qt item role.

        Returns:
            Any: Role-appropriate value, or None when the role does not
                apply to this cell.
        """
        if not index.isValid():
            return None
        row = self._rows[index.row()]
        _, key, kind = self._cols[index.column()]
        if role == Qt.DisplayRole:
            return self._format(row.get(key), kind)
        if role == Qt.TextAlignmentRole and kind != 'text':
            return int(Qt.AlignRight | Qt.AlignVCenter)
        if row.get('_rank') == 1:
            if role == Qt.BackgroundRole:
                return _BEST_ROW_COLOR
            if role == Qt.FontRole:
                return self._bold
        return None

    def sort(self, column, order=Qt.AscendingOrder):
        """Reorder the rows by one column, keeping missing values last.

        Numeric columns fold the direction into the sort key so that NaN
        and absent values stay at the bottom whichever way the column is
        sorted — the opposite would push a wall of blank rows to the top
        of a descending metric sort. The current selection is carried
        across via persistent indexes, so the detail panel below the table
        keeps describing the same pipeline the user had selected.

        Args:
            column (int): Column index to sort by.
            order (Qt.SortOrder): Ascending or descending.
        """
        if not self._rows or not 0 <= column < len(self._cols):
            return
        _, key, kind = self._cols[column]
        numeric = kind != 'text'
        desc = order == Qt.DescendingOrder

        def _key(row):
            """Sort key for one row under the active column."""
            value = row.get(key)
            if not numeric:
                return (0, str('' if value is None else value).lower())
            try:
                num = float(value)
            except (TypeError, ValueError):
                num = float('nan')
            if num != num:
                return (1, 0.0)
            return (0, -num if desc else num)

        self.layoutAboutToBeChanged.emit()
        old = self.persistentIndexList()
        held = [(i, self._rows[i.row()]) for i in old
                if 0 <= i.row() < len(self._rows)]
        self._rows.sort(key=_key, reverse=(desc and not numeric))
        positions = {id(r): n for n, r in enumerate(self._rows)}
        self.changePersistentIndexList(
            [i for i, _ in held],
            [self.index(positions[id(r)], i.column()) for i, r in held])
        self.layoutChanged.emit()


class SweepWorker(QThread):
    """Runs :func:`run_sweep` off the GUI thread."""

    progressed = Signal(int, int, str)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, kwargs, parent=None):
        """Store the sweep keyword arguments and a cancel flag.

        Args:
            kwargs (dict): Arguments forwarded to :func:`run_sweep`.
            parent (QObject or None): Optional parent.
        """
        super().__init__(parent)
        self._kwargs = kwargs
        self.cancel_event = threading.Event()

    def run(self):
        """Execute the sweep, its fits in a helper process, and emit the outcome.

        Stop ends the fit, reduction or index in progress at once; the
        sweep then returns everything finished before it.
        """
        h = None
        try:
            h = fit_helper.acquire()
        except Exception:
            _itk_log.exception("Handled exception starting the sweep helper")
        runner = (HelperRunner(h, self.cancel_event, getattr(self, 'host_config', None))
                  if h is not None else None)
        try:
            def cb(done, total, msg):
                """Forward engine progress to the GUI thread."""
                self.progressed.emit(done, total, msg)
            res = run_sweep(progress_cb=cb, cancel_event=self.cancel_event,
                            runner=runner, **self._kwargs)
            self.done.emit(res)
        except Exception as exc:
            _itk_log.exception("Handled exception in run")
            self.failed.emit(str(exc))
        finally:
            fit_helper.release(runner.helper if runner is not None else h)
