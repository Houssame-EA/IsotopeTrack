"""The table of the detection settings: one row per isotope of the open sample.

It only shows rows, dictionaries with the settings of an isotope. What the user
changes is reported by ``cellChanged``; keeping it is up to
:class:`ui.panels.detection.DetectionPanel`.
"""

from PySide6.QtCore import (Qt, QAbstractTableModel, QModelIndex, QRect,
                             QRectF, QEvent, Signal)
from PySide6.QtGui import QBrush, QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QDoubleSpinBox,
    QHeaderView, QHBoxLayout, QSpinBox, QStyle,
    QStyledItemDelegate, QTableView, QWidget,
)

from processing import detection_registry

COL_ELEMENT   = 0
COL_INCLUDE   = 1
COL_METHOD    = 2
COL_SIGMA     = 3
COL_THRESHOLD = 4
COL_MIN_CONT  = 5
COL_ALPHA     = 6
COL_ITERATIVE = 7
COL_WINDOW    = 8
COL_INTEG     = 9
COL_SPLIT     = 10
COL_VALLEY    = 11
COL_SHARE     = 12

NUM_COLUMNS = 13

_HEADERS = [
    'Element', 'Include', 'Detection Method', 'Sigma',
    'Manual Threshold', 'Min Points', 'Alpha (Error Rate)', 'Iterative',
    'Window Size', 'Integration Method', 'Split Method', 'Valley Ratio',
    'Split Correction',
]

_TOOLTIPS = [
    'element',
    'include in analysis',
    'detection method; Automatic uses Gaussian when the background is above '
    'about 10 counts and CPLN table below',
    'per-isotope sigma for the Compound Poisson LogNormal methods',
    'manual threshold value (when Manual method selected)',
    'minimum continuous dwell time points above the threshold',
    'Alpha',
    'iterative background calculation (recommended)',
    'window size for background calculation',
    'integration method',
    'split method; Auto Watershed (Dev new) splits with a noise test and shares '
    'the counts with fitted peak shapes',
    'valley ratio for watershed',
    'when an event is split, give each particle the counts hidden under its '
    'neighbour, shared with fitted peak shapes (default: on)',
]

METHOD_OPTIONS = detection_registry.selectable_labels()
INTEG_OPTIONS  = ["Background", "Threshold", "Midpoint"]
SPLIT_OPTIONS  = ["No Splitting", "1D Watershed", "Auto Watershed (Dev new)"]

SIGMA_HIGHLIGHT_LIGHT = "#FFF3CD"
SIGMA_HIGHLIGHT_DARK  = "#3a3a1f"

_SUP = str.maketrans('0123456789', '⁰¹²³⁴⁵⁶⁷⁸⁹')


def _fmt_alpha(v):
    """Return alpha as compact scientific notation, e.g. 1x10^-6."""
    if v == 0:
        return '0'
    exp = int(f'{v:.0e}'.split('e')[1])
    mant = v / (10 ** exp)
    mant_s = f'{mant:.4g}'
    sup = str(exp).replace('-', '⁻').translate(_SUP)
    return f'{mant_s}×10{sup}'


# ==============================================================================
# Model
# ==============================================================================
class ParametersModel(QAbstractTableModel):
    """Stores all parameter data as a list of plain Python dicts.
    No Qt widgets are ever created here."""

    cellChanged = Signal(int, int)
    """The user changed a cell: its row and its column."""

    sigma_hl_color = SIGMA_HIGHLIGHT_LIGHT

    def __init__(self, parent=None):
        super().__init__(parent)
        self._rows = []

    def rowCount(self, parent=QModelIndex()):
        return len(self._rows)

    def columnCount(self, parent=QModelIndex()):
        return NUM_COLUMNS

    def headerData(self, section, orientation, role=Qt.DisplayRole):
        if orientation == Qt.Horizontal:
            if role == Qt.DisplayRole:
                return _HEADERS[section]
            if role == Qt.ToolTipRole:
                return _TOOLTIPS[section]
        return None

    def flags(self, index):
        if not index.isValid():
            return Qt.NoItemFlags
        base = Qt.ItemIsEnabled | Qt.ItemIsSelectable
        if index.column() == COL_ELEMENT or _is_cell_disabled(self._rows[index.row()], index.column()):
            return base
        return base | Qt.ItemIsEditable

    def data(self, index, role=Qt.DisplayRole):
        if not index.isValid():
            return None
        r, c = index.row(), index.column()
        d = self._rows[r]

        if role == Qt.DisplayRole:
            return _display(d, c)
        if role == Qt.ToolTipRole:
            return _NOT_USED[c] if _is_cell_disabled(d, c) else None
        if role == Qt.EditRole:
            return _edit_value(d, c)
        if role == Qt.CheckStateRole:
            if c == COL_INCLUDE:
                return Qt.Checked if d['include'] else Qt.Unchecked
            if c == COL_ITERATIVE:
                return Qt.Checked if d['iterative'] else Qt.Unchecked
            if c == COL_SHARE:
                return Qt.Checked if d.get('share_split_counts', True) else Qt.Unchecked
        if role == Qt.BackgroundRole:
            bg = d.get('_bg_color')
            if bg is not None:
                return bg
            if c == COL_SIGMA and d.get('_sigma_highlighted'):
                return QBrush(QColor(ParametersModel.sigma_hl_color))
            return None
        if role == Qt.ForegroundRole:
            return d.get('_fg_color')
        if role == Qt.UserRole:
            return d
        return None

    def setData(self, index, value, role=Qt.EditRole):
        if not index.isValid():
            return False
        r, c = index.row(), index.column()
        d = self._rows[r]

        if role == Qt.CheckStateRole:
            if c == COL_INCLUDE:
                d['include'] = (value == Qt.Checked)
            elif c == COL_ITERATIVE:
                d['iterative'] = (value == Qt.Checked)
            elif c == COL_SHARE:
                d['share_split_counts'] = (value == Qt.Checked)
            else:
                return False
            self.dataChanged.emit(index, index, [role, Qt.DisplayRole])
            self.cellChanged.emit(r, c)
            return True

        if role == Qt.EditRole:
            _apply_edit(d, c, value)
            self.dataChanged.emit(index, index, [role, Qt.DisplayRole])
            self.cellChanged.emit(r, c)
            return True

        if role == Qt.BackgroundRole:
            d['_bg_color'] = value
            self._emit_row(r, [Qt.BackgroundRole])
            return True

        if role == Qt.ForegroundRole:
            d['_fg_color'] = value
            self._emit_row(r, [Qt.ForegroundRole])
            return True

        return False

    def _emit_row(self, row, roles):
        tl = self.index(row, 0)
        br = self.index(row, NUM_COLUMNS - 1)
        self.dataChanged.emit(tl, br, roles)

    def names(self):
        """The isotopes in the table.

        Returns:
            list[str]: Such as ``"56Fe"``, one per row.
        """
        return [row['element_key'] for row in self._rows]

    def show_rows(self, rows):
        """Show the settings of some isotopes.

        When they are the isotopes that are shown already, only their cells are
        drawn again, so the selected row stays selected.

        Args:
            rows (list[dict]): The settings of each isotope, with its name as
                ``element_key`` and ``element_label``.
        """
        if [row['element_key'] for row in rows] != self.names():
            self.beginResetModel()
            self._rows = [dict(row) for row in rows]
            self.endResetModel()
            return
        for number, row in enumerate(rows):
            shown = self._rows[number]
            if any(shown.get(name) != value for name, value in row.items()):
                shown.update(row)
                self._emit_row(number, [])

    def row_data(self, row):
        if 0 <= row < len(self._rows):
            return dict(self._rows[row])
        return {}

    def set_row_colors(self, row, bg=None, fg=None):
        if not (0 <= row < len(self._rows)):
            return
        d = self._rows[row]
        if bg is not None:
            if isinstance(bg, QBrush) and (bg.style() == Qt.NoBrush or not bg.color().isValid()):
                d.pop('_bg_color', None)
            else:
                d['_bg_color'] = bg
        if fg is not None:
            if isinstance(fg, QBrush) and (fg.style() == Qt.NoBrush or not fg.color().isValid()):
                d.pop('_fg_color', None)
            else:
                d['_fg_color'] = fg
        self._emit_row(row, [Qt.BackgroundRole, Qt.ForegroundRole])


COLUMN_OF = {
    'include': COL_INCLUDE,
    'method': COL_METHOD,
    'sigma': COL_SIGMA,
    'manual_threshold': COL_THRESHOLD,
    'min_continuous': COL_MIN_CONT,
    'alpha': COL_ALPHA,
    'iterative': COL_ITERATIVE,
    'use_window_size': COL_WINDOW,
    'window_size': COL_WINDOW,
    'integration_method': COL_INTEG,
    'split_method': COL_SPLIT,
    'valley_ratio': COL_VALLEY,
    'share_split_counts': COL_SHARE,
}
"""The column in which each setting is shown."""


def _display(d, col):
    if col == COL_ELEMENT:   return d.get('element_label', '')
    if col == COL_INCLUDE:   return ''
    if col == COL_METHOD:    return d.get('method', '')
    if col == COL_SIGMA:     return '{:.3f}'.format(d.get('sigma', 0))
    if col == COL_THRESHOLD: return '{:.2f}'.format(d.get('manual_threshold', 0))
    if col == COL_MIN_CONT:  return str(int(d.get('min_continuous', 1)))
    if col == COL_ALPHA:     return _fmt_alpha(d.get('alpha', 0))
    if col == COL_ITERATIVE: return ''
    if col == COL_SHARE:     return ''
    if col == COL_WINDOW:
        if d.get('use_window_size'):
            return '✓ {}'.format(int(d.get('window_size', 5000)))
        return '☐ spikes {}'.format(d['spike_window']) if d.get('spike_window') else '☐ —'
    if col == COL_INTEG:     return d.get('integration_method', '')
    if col == COL_SPLIT:     return d.get('split_method', '')
    if col == COL_VALLEY:
        if d.get('split_method') == 'Auto Watershed (Dev new)':
            return 'auto (z > 3)'
        return '{:.2f}'.format(d.get('valley_ratio', 0))
    return ''


def _edit_value(d, col):
    if col == COL_INCLUDE:   return d.get('include', True)
    if col == COL_METHOD:    return d.get('method', 'Automatic')
    if col == COL_SIGMA:     return d.get('sigma', 0.55)
    if col == COL_THRESHOLD: return d.get('manual_threshold', 10.0)
    if col == COL_MIN_CONT:  return d.get('min_continuous', 1.0)
    if col == COL_ALPHA:     return d.get('alpha', 0.000001)
    if col == COL_ITERATIVE: return d.get('iterative', True)
    if col == COL_WINDOW:
        return (d.get('use_window_size', False), d.get('window_size', 5000))
    if col == COL_INTEG:     return d.get('integration_method', 'Background')
    if col == COL_SPLIT:     return d.get('split_method', '1D Watershed')
    if col == COL_VALLEY:    return d.get('valley_ratio', 0.50)
    if col == COL_SHARE:     return d.get('share_split_counts', True)
    return None


def _apply_edit(d, col, value):
    if col == COL_INCLUDE:     d['include'] = bool(value)
    elif col == COL_METHOD:    d['method'] = str(value)
    elif col == COL_SIGMA:     d['sigma'] = float(value)
    elif col == COL_THRESHOLD: d['manual_threshold'] = float(value)
    elif col == COL_MIN_CONT:  d['min_continuous'] = float(value)
    elif col == COL_ALPHA:     d['alpha'] = float(value)
    elif col == COL_ITERATIVE: d['iterative'] = bool(value)
    elif col == COL_WINDOW:
        use, size = value
        d['use_window_size'] = bool(use)
        d['window_size'] = int(size)
    elif col == COL_INTEG:   d['integration_method'] = str(value)
    elif col == COL_SPLIT:   d['split_method'] = str(value)
    elif col == COL_VALLEY:  d['valley_ratio'] = float(value)
    elif col == COL_SHARE:   d['share_split_counts'] = bool(value)


# ==============================================================================
# Delegate
# ==============================================================================
class ParametersDelegate(QStyledItemDelegate):
    """Paints the parameters table with the application palette.

    Row backgrounds, text and the check boxes are drawn here from
    :mod:`tools.theme` rather than by the platform style, so the table
    reads the same on every platform and in light and dark mode.
    """

    def paint(self, painter, option, index):
        from tools.theme import theme
        p = theme.palette
        col = index.column()
        self.initStyleOption(option, index)
        rect = option.rect
        if not isinstance(rect, QRect):
            super().paint(painter, option, index)
            return
        d = index.data(Qt.UserRole) or {}
        selected = bool(option.state & QStyle.State_Selected)

        painter.save()
        if selected:
            painter.fillRect(rect, QColor(p.accent_soft))
        else:
            bg = index.data(Qt.BackgroundRole)
            if isinstance(bg, QBrush) and bg.style() == Qt.NoBrush:
                bg = None
            if bg:
                painter.fillRect(rect, bg if isinstance(bg, QBrush) else QBrush(QColor(bg)))
            else:
                alt = index.row() % 2 == 1
                painter.fillRect(rect, QColor(p.bg_tertiary if alt else p.bg_secondary))
        painter.restore()

        if col in (COL_INCLUDE, COL_ITERATIVE, COL_SHARE):
            checked = index.data(Qt.CheckStateRole) == Qt.Checked
            self._paint_check(painter, rect, checked, option,
                              dimmed=_is_cell_disabled(d, col))
        else:
            text = index.data(Qt.DisplayRole) or ''

            painter.save()
            fg = None if selected else index.data(Qt.ForegroundRole)
            if isinstance(fg, QBrush) and fg.style() == Qt.NoBrush:
                fg = None
            if fg:
                painter.setPen(fg.color() if isinstance(fg, QBrush) else QColor(fg))
            elif _is_cell_disabled(d, col):
                painter.setPen(QColor(p.text_muted))
            else:
                painter.setPen(QColor(p.text_primary))

            painter.drawText(
                rect.adjusted(4, 0, -4, 0),
                Qt.AlignVCenter | Qt.AlignLeft,
                text,
            )
            painter.restore()

    @staticmethod
    def _paint_check(painter, rect, checked, option, dimmed=False):
        """Draw a rounded check box centred in the cell.

        Args:
            painter (QPainter): Active painter.
            rect (QRect): Cell rectangle.
            checked (bool): Whether the box is ticked.
            option (QStyleOptionViewItem): Paint options of the cell.
            dimmed (bool): Draw it faded, for a setting that does not apply.
        """
        from tools.theme import theme
        p = theme.palette
        size = 16
        box = QRectF(rect.x() + (rect.width() - size) / 2,
                     rect.y() + (rect.height() - size) / 2, size, size)
        painter.save()
        painter.setRenderHint(QPainter.Antialiasing)
        if dimmed:
            painter.setOpacity(0.4)
        if checked:
            painter.setPen(QPen(QColor(p.accent), 1))
            painter.setBrush(QColor(p.accent))
        else:
            painter.setPen(QPen(QColor(p.text_muted), 1))
            painter.setBrush(QColor(p.bg_secondary))
        painter.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 4, 4)
        if checked:
            tick = QPainterPath()
            tick.moveTo(box.x() + size * 0.25, box.y() + size * 0.52)
            tick.lineTo(box.x() + size * 0.43, box.y() + size * 0.70)
            tick.lineTo(box.x() + size * 0.76, box.y() + size * 0.33)
            pen = QPen(QColor('#ffffff'), 2)
            pen.setCapStyle(Qt.RoundCap)
            pen.setJoinStyle(Qt.RoundJoin)
            painter.setPen(pen)
            painter.setBrush(Qt.NoBrush)
            painter.drawPath(tick)
        painter.restore()

    def editorEvent(self, event, model, option, index):
        col = index.column()

        if col in (COL_INCLUDE, COL_ITERATIVE, COL_SHARE):
            if event.type() == QEvent.MouseButtonRelease and index.flags() & Qt.ItemIsEditable:
                cur = index.data(Qt.CheckStateRole)
                new = Qt.Unchecked if cur == Qt.Checked else Qt.Checked
                model.setData(index, new, Qt.CheckStateRole)
                return True

        if col == COL_WINDOW:
            if event.type() == QEvent.MouseButtonRelease and isinstance(option.rect, QRect):
                rel_x = event.position().x() - option.rect.x()
                if rel_x < 24:
                    d = index.data(Qt.UserRole) or {}
                    model.setData(index,
                                  (not d.get('use_window_size', False),
                                   d.get('window_size', 5000)),
                                  Qt.EditRole)
                    return True

        return super().editorEvent(event, model, option, index)

    def createEditor(self, parent, option, index):
        col = index.column()

        if col in (COL_INCLUDE, COL_ITERATIVE, COL_SHARE, COL_ELEMENT):
            return None

        if col == COL_METHOD:
            w = QComboBox(parent)
            w.addItems(METHOD_OPTIONS)
            return w

        if col == COL_SIGMA:
            w = QDoubleSpinBox(parent)
            w.setRange(0.01, 2.0)
            w.setDecimals(3)
            w.setSingleStep(0.01)
            return w

        if col == COL_THRESHOLD:
            w = QDoubleSpinBox(parent)
            w.setRange(0.0, 999999.0)
            w.setDecimals(2)
            w.setSingleStep(10.0)
            return w

        if col == COL_MIN_CONT:
            w = QDoubleSpinBox(parent)
            w.setRange(1, 5)
            w.setDecimals(0)
            w.setSingleStep(1)
            return w

        if col == COL_ALPHA:
            w = QDoubleSpinBox(parent)
            w.setRange(0.00000001, 0.1)
            w.setDecimals(10)
            w.setSingleStep(0.000001)
            return w

        if col == COL_WINDOW:
            container = QWidget(parent)
            layout = QHBoxLayout(container)
            layout.setContentsMargins(2, 2, 2, 2)
            layout.setSpacing(4)
            cb = QCheckBox(container)
            cb.setObjectName('_use_win_cb')
            sp = QSpinBox(container)
            sp.setObjectName('_win_size_sp')
            sp.setRange(10, 100000)
            sp.setSingleStep(100)
            layout.addWidget(cb)
            layout.addWidget(sp)
            return container

        if col == COL_INTEG:
            w = QComboBox(parent)
            w.addItems(INTEG_OPTIONS)
            return w

        if col == COL_SPLIT:
            w = QComboBox(parent)
            w.addItems(SPLIT_OPTIONS)
            return w

        if col == COL_VALLEY:
            w = QDoubleSpinBox(parent)
            w.setRange(0.01, 0.99)
            w.setDecimals(2)
            w.setSingleStep(0.05)
            return w

        return None

    def setEditorData(self, editor, index):
        col = index.column()
        val = index.data(Qt.EditRole)

        if isinstance(editor, QComboBox):
            editor.setCurrentText(str(val) if val is not None else '')
        elif isinstance(editor, QDoubleSpinBox):
            editor.setValue(float(val) if val is not None else 0.0)
        elif col == COL_WINDOW:
            use, size = val if val else (False, 5000)
            cb = editor.findChild(QCheckBox, '_use_win_cb')
            sp = editor.findChild(QSpinBox, '_win_size_sp')
            if cb:
                cb.setChecked(bool(use))
            if sp:
                sp.setValue(int(size))
        editor.value_shown = self._value_in(editor)

    @staticmethod
    def _value_in(editor):
        """The value an editor shows, which can have fewer decimals than the setting."""
        if isinstance(editor, QComboBox):
            return editor.currentText()
        if isinstance(editor, QDoubleSpinBox):
            return editor.value()
        return (editor.findChild(QCheckBox, '_use_win_cb').isChecked(),
                editor.findChild(QSpinBox, '_win_size_sp').value())

    def setModelData(self, editor, model, index):
        """Take over what the user chose; an editor that was only opened changes nothing."""
        value = self._value_in(editor)
        if value != editor.value_shown:
            model.setData(index, value, Qt.EditRole)

    def updateEditorGeometry(self, editor, option, index):
        if isinstance(option.rect, QRect):
            editor.setGeometry(option.rect)
        else:
            super().updateEditorGeometry(editor, option, index)


_NOT_USED = {
    COL_THRESHOLD: "Only used with the method Manual.",
    COL_ALPHA: "Not used with the method Manual.",
    COL_ITERATIVE: "Not used with the method Manual.",
    COL_VALLEY: "Only used with 1D Watershed.",
    COL_SHARE: "Only used when particles are split.",
}
"""Why a cell is grey, by its column."""


def _is_cell_disabled(d, col):
    """Whether a setting is not used with the others, such as an alpha beside a manual threshold."""
    if col == COL_THRESHOLD:
        return d.get('method', '') != 'Manual'
    if col in (COL_ALPHA, COL_ITERATIVE):
        return d.get('method', '') == 'Manual'
    if col == COL_VALLEY:
        return d.get('split_method', '') != '1D Watershed'
    if col == COL_SHARE:
        return d.get('split_method', '') == 'No Splitting'
    return False


# ==============================================================================
# View
# ==============================================================================
_DEFAULT_COL_WIDTHS = {
    0: 80, 1: 50, 2: 155, 3: 130, 4: 130, 5: 100,
    6: 130, 7: 90, 8: 140, 9: 130, 10: 190, 11: 100, 12: 120,
}


class ParametersTableView(QTableView):
    """The table of the detection settings, see :class:`ParametersModel`."""

    cellClicked = Signal(int, int)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._model    = ParametersModel(self)
        self._delegate = ParametersDelegate(self)
        self.setModel(self._model)
        self.setItemDelegate(self._delegate)
        self.cellChanged = self._model.cellChanged

        self.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.setAlternatingRowColors(True)
        self.verticalHeader().setVisible(False)
        self.setEditTriggers(
            QAbstractItemView.DoubleClicked | QAbstractItemView.EditKeyPressed)
        self.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self.horizontalHeader().setStretchLastSection(True)
        self.horizontalHeader().setMinimumSectionSize(70)
        self.setHorizontalScrollMode(QAbstractItemView.ScrollPerPixel)
        self.verticalHeader().setDefaultSectionSize(45)
        for col, w in _DEFAULT_COL_WIDTHS.items():
            self.setColumnWidth(col, w)

        self.clicked.connect(
            lambda idx: self.cellClicked.emit(idx.row(), idx.column()))

    def show_rows(self, rows):
        """Show the settings of some isotopes, see :meth:`ParametersModel.show_rows`."""
        self._model.show_rows(rows)

    def get_row_params(self, row):
        """The settings in a row, as a new dictionary."""
        return self._model.row_data(row)

    def row_of(self, name):
        """The row of an isotope.

        Args:
            name (str): Such as ``"56Fe"``.

        Returns:
            int: -1 when it is not in the table.
        """
        names = self._model.names()
        return names.index(name) if name in names else -1

    def set_row_colors(self, row, bg=None, fg=None):
        self._model.set_row_colors(row, bg, fg)

    def rowCount(self):
        return self._model.rowCount()

    def columnCount(self):
        return self._model.columnCount()

    def currentRow(self):
        return self.currentIndex().row()

    def setCurrentCell(self, row, col):
        self.setCurrentIndex(self._model.index(row, col))

    def item(self, row, col):
        return _ItemProxy(self._model, row, col)

    def setRowCount(self, n):
        if n == 0:
            self.show_rows([])


class _ItemProxy:
    """One cell, with the ``text()`` of the items of a QTableWidget."""

    def __init__(self, model, row, col):
        self._m   = model
        self._row = row
        self._col = col

    def text(self):
        idx = self._m.index(self._row, self._col)
        return self._m.data(idx, Qt.DisplayRole) or ''

    def __bool__(self):
        return 0 <= self._row < self._m.rowCount()
