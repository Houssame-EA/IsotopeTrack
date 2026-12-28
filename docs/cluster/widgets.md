# `widgets.py`

The parts of the sweep window: ranges, lists, cards and the table of results.

---

## Constants

| Name | Value |
|------|-------|
| `_BEST_ROW_COLOR` | `QColor('#57CB3A')` |

## Classes

### `_RangeBuilder` *(extends `QWidget`)*

A from / to / step selector, or an explicit list, for one parameter.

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

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, spec, parent=None)` | Build from/to/step spin boxes for a numeric parameter spec. |
| `_default_step` | `(self, sorted_defaults)` | Return a sensible step: the smallest gap in the defaults, else 1/0.1. |
| `_parse_list` | `(self)` | Return the values typed into the list field, in the order given. |
| `values` | `(self)` | Return every value this parameter should be swept over. |
| `set_values` | `(self, vals)` | Restore the widget so it reproduces ``vals``. |

### `_ChoiceList` *(extends `QWidget`)*

A horizontal checkbox group for categorical parameter options.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, options, defaults, parent=None)` | Build a checkbox per option. |
| `values` | `(self)` | Return the list of checked options. |
| `set_values` | `(self, vals)` | Check exactly the options present in ``vals``. |

### `AlgoCard` *(extends `QGroupBox`)*

One algorithm's enable checkbox plus its parameter controls.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, name, parent=None)` | Build the card for algorithm ``name``. |
| `selections` | `(self)` | Return ``{param: [values]}`` for this algorithm. |
| `get_state` | `(self)` | Return a serialisable ``{'enabled', 'params'}`` snapshot. |
| `set_state` | `(self, state)` | Restore enabled state and parameter values from a snapshot. |

### `DRCard` *(extends `QGroupBox`)*

One dimensionality reduction's parameter controls.

Unlike :class:`AlgoCard` this card carries no enable checkbox: the
"Dim. reduction" axis column above already decides which reductions
run, and duplicating that switch here would let the two disagree. The
card mirrors that checkbox instead, greying itself out when the
reduction is not selected.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, name, parent=None)` | Build the card for reduction ``name``. |
| `selections` | `(self)` | Return ``{param: [values]}`` for this reduction. |
| `get_state` | `(self)` | Return a serialisable ``{'params': ...}`` snapshot. |
| `set_state` | `(self, state)` | Restore parameter values from a snapshot. |

### `LeaderboardModel` *(extends `QAbstractTableModel`)*

Virtualised model behind the sweep leaderboard.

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

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Create an empty model. |
| `set_content` | `(self, rows, cols)` | Replace the entire table contents in a single reset. |
| `clear` | `(self)` | Drop every row and column. |
| `result_at` | `(self, row)` | Return the result dict displayed on ``row``. |
| `rowCount` | `(self, parent=QModelIndex())` | Return the number of results held. |
| `columnCount` | `(self, parent=QModelIndex())` | Return the number of configured columns. |
| `headerData` | `(self, section, orientation, role=Qt.DisplayRole)` | Return the header label for a column. |
| `_format` | `(value, kind)` | Render one raw value for display. |
| `data` | `(self, index, role=Qt.DisplayRole)` | Return one cell's text, alignment or winner styling. |
| `sort` | `(self, column, order=Qt.AscendingOrder)` | Reorder the rows by one column, keeping missing values last. |

### `SweepWorker` *(extends `QThread`)*

Runs :func:`run_sweep` off the GUI thread.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, kwargs, parent=None)` | Store the sweep keyword arguments and a cancel flag. |
| `run` | `(self)` | Execute the sweep, its fits in a helper process, and emit the outcome. |
