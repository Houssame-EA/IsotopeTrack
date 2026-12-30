"""The settings of the chosen panel, in tabs."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QFrame,
    QGroupBox,
    QLabel,
    QLineEdit,
    QMenu,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QSpinBox,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from results.figure_builder.core import engine as E
from results.figure_builder.core.drawn import KEPT
from results.figure_builder.core.expressions import (
    QUANTITY_PREFIXES,
    split_list,
    validate,
)
from results.figure_builder.ui.fields import (
    ANNOTATION_COLUMNS,
    DIST,
    FIELDS,
    FUNCTION_SNIPPETS,
    GROUPING,
    LABELS,
    MASS_BIAS,
    PART_COLUMNS,
    RULE_COLUMNS,
    SCALED,
    SERIES_COLUMNS,
    SHAPE_COLUMNS,
    SHARES,
    SPECIAL_NAMES,
    TAB_HINTS,
    TESTABLE,
)
from results.figure_builder.ui.icons import kind_icon
from results.figure_builder.ui.widgets import (
    ColorButton,
    ExpressionEdit,
    GroupsTable,
    RowTable,
    mono_font,
)
from utils.unit import units
from widget.flow_layout import FlowLayout as _FlowLayout
from widget.windows import release_window


class _WrapTabStrip(QWidget):
    """Tab buttons for a QTabWidget that wrap onto more lines instead of being cut."""

    def __init__(self, tabs, extra=None):
        super().__init__()
        self._tabs = tabs
        self._buttons = []
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._flow = _FlowLayout(self)
        self._extra = extra
        policy = QSizePolicy(QSizePolicy.Preferred, QSizePolicy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)
        tabs.currentChanged.connect(lambda *_: self.refresh())

    def refresh(self):
        """Match the buttons to the tabs: names, which are shown, which is current."""
        while len(self._buttons) < self._tabs.count():
            index = len(self._buttons)
            btn = QToolButton()
            btn.setObjectName('fbWrapTab')
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.clicked.connect(lambda _=False, i=index: self._tabs.setCurrentIndex(i))
            self._group.addButton(btn)
            self._buttons.append(btn)
            if self._extra is not None:
                self._flow.removeWidget(self._extra)
            self._flow.addWidget(btn)
            if self._extra is not None:
                self._flow.addWidget(self._extra)
        for i, btn in enumerate(self._buttons):
            btn.setText(self._tabs.tabText(i))
            btn.setVisible(self._tabs.isTabVisible(i))
            btn.setChecked(i == self._tabs.currentIndex())
        self.updateGeometry()

    def hasHeightForWidth(self):
        return True

    def heightForWidth(self, width):
        return self._flow.heightForWidth(width)


class PanelEditor(QWidget):
    """Tabbed form editing the settings of the selected panel.

    Signals:
        changed(): any field of the panel changed.
        kind_changed(): the chart type (or pie mode) changed.
    """

    changed = Signal()
    kind_changed = Signal()
    styles_requested = Signal()
    rename_requested = Signal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.panel = None
        self.table = None
        self.palette = list(E.PALETTE)
        self._loading = False
        self._last_expr = None
        self.widgets: dict = {}
        self.rows: dict = {}
        self.sections: dict = {}
        self.tab_pages: dict = {}
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(4)
        self.empty = QLabel('Select a panel on the page, or drag on the page to draw a new one.')
        self.empty.setWordWrap(True)
        self.empty.setObjectName('fbEmpty')
        root.addWidget(self.empty)
        self.error = QLabel('')
        self.error.setWordWrap(True)
        self.error.setObjectName('fbError')
        self.error.hide()
        root.addWidget(self.error)
        self.tabs = QTabWidget()
        self.tabs.setDocumentMode(True)
        self.tabs.setUsesScrollButtons(True)
        self.insert_btn = QToolButton()
        self.insert_btn.setText('Insert ▾')
        self.insert_btn.setToolTip('Insert an isotope, quantity, variable or function into the '
                                   'last expression box you used')
        self.insert_btn.setPopupMode(QToolButton.InstantPopup)
        self.insert_btn.setAutoRaise(True)
        self.insert_menu = QMenu(self.insert_btn)
        self.insert_btn.setMenu(self.insert_menu)
        self.tabs.tabBar().hide()
        self.tab_strip = _WrapTabStrip(self.tabs, self.insert_btn)
        root.addWidget(self.tab_strip)
        root.addWidget(self.tabs, 1)
        for tab, section, key, label, kind, _kinds, opts in FIELDS:
            if tab not in self.tab_pages:
                scroll = QScrollArea()
                scroll.setWidgetResizable(True)
                scroll.setFrameShape(QFrame.NoFrame)
                scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
                page = QWidget()
                lay = QVBoxLayout(page)
                lay.setContentsMargins(2, 4, 2, 4)
                lay.setSpacing(4)
                if tab in TAB_HINTS:
                    hint = QLabel(TAB_HINTS[tab])
                    hint.setWordWrap(True)
                    hint.setObjectName('fbHint')
                    lay.addWidget(hint)
                scroll.setWidget(page)
                self.tabs.addTab(scroll, tab)
                self.tab_pages[tab] = (scroll, lay)
            if (tab, section) not in self.sections:
                box = QGroupBox(section)
                form = QFormLayout(box)
                form.setFieldGrowthPolicy(QFormLayout.ExpandingFieldsGrow)
                form.setRowWrapPolicy(QFormLayout.WrapLongRows)
                form.setLabelAlignment(Qt.AlignLeft | Qt.AlignVCenter)
                form.setVerticalSpacing(4)
                form.setHorizontalSpacing(8)
                form.setContentsMargins(6, 4, 6, 4)
                self.sections[(tab, section)] = (box, form)
                self.tab_pages[tab][1].addWidget(box)
            box, form = self.sections[(tab, section)]
            w = self._make(key, kind, opts)
            self.widgets[key] = (kind, w)
            if kind in ('rules', 'series', 'annotations', 'shapes', 'parts', 'groups', 'code', 'longtext', 'button'):
                form.addRow(w)
                self.rows[key] = (None, w)
            else:
                form.addRow(label, w)
                lab = form.labelForField(w)
                if isinstance(lab, QLabel):
                    lab.setWordWrap(True)
                if isinstance(w, QComboBox):
                    w.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon)
                    w.setMinimumContentsLength(8)
                self.rows[key] = (lab, w)
        for _scroll, lay in self.tab_pages.values():
            lay.addStretch()
        self.tab_strip.refresh()
        self.tabs.hide()
        self.tab_strip.hide()

    def color_kinds(self, color):
        """Give each kind of chart in the list its icon.

        Args:
            color (str): Colour of the icons.
        """
        kinds = self.widgets['kind'][1]
        for row in range(kinds.count()):
            kinds.setItemIcon(row, kind_icon(kinds.itemData(row), color))

    def _make(self, key, kind, opts):
        """Create the widget for one field and wire it to the panel."""
        if kind == 'combo':
            w = QComboBox()
            for k, label in opts.items():
                w.addItem(units.relabel(label) if key in ('data_type', 'heat_quantity', 'marginals_unit') else label, k)
            w.currentIndexChanged.connect(lambda _i, k=key, ww=w: self._set(k, ww.currentData()))
        elif kind in ('expr', 'mask'):
            w = ExpressionEdit()
            if opts:
                w.setPlaceholderText(opts)
            w.textEdited.connect(lambda t, k=key: self._set(k, t))
            w.focused.connect(self._remember_expr)
        elif kind == 'text':
            w = QLineEdit()
            if opts:
                w.setPlaceholderText(opts)
            w.textEdited.connect(lambda t, k=key: self._set(k, t))
        elif kind == 'check':
            w = QCheckBox()
            w.toggled.connect(lambda v, k=key: self._set(k, bool(v)))
        elif kind == 'float':
            w = QDoubleSpinBox()
            lo, hi, step = opts
            w.setRange(lo, hi)
            w.setSingleStep(step)
            w.setDecimals(2)
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, k=key: self._set(k, float(v)))
        elif kind == 'int':
            w = QSpinBox()
            w.setRange(*opts)
            w.setKeyboardTracking(False)
            w.valueChanged.connect(lambda v, k=key: self._set(k, int(v)))
        elif kind == 'color':
            w = ColorButton()
            w.color_changed.connect(lambda c, k=key: self._set(k, c))
        elif kind == 'rules':
            w = RowTable(RULE_COLUMNS, '+ Add rule',
                         lambda i: {'name': f'Group {i + 1}', 'when': '',
                                    'color': self.palette[(i + 1) % len(self.palette)]})
            w.changed.connect(lambda ww=w: self._set('rules', ww.rows()))
        elif kind == 'series':
            w = RowTable(SERIES_COLUMNS, '+ Add series',
                         lambda i: {'label': '', 'x': (self.panel or {}).get('x', ''), 'y': '',
                                    'filter': '', 'style': 'points', 'marker': 'o', 'size': 14.0,
                                    'color': self.palette[(i + 2) % len(self.palette)]})
            w.changed.connect(lambda ww=w: self._set('series', ww.rows()))
        elif kind == 'shapes':
            w = RowTable(SHAPE_COLUMNS, '+ Add grey area or line',
                         lambda i: {'type': 'xband', 'color': '#9ca3af', 'alpha': 0.25,
                                    'hatch': '', 'style': '--', 'layer': 'back'})
            w.changed.connect(lambda ww=w: self._set('shapes', ww.rows()))
        elif kind == 'parts':
            w = RowTable(PART_COLUMNS, None, keep=KEPT)
            w.changed.connect(lambda ww=w: self._set('parts', ww.rows()))
        elif kind == 'annotations':
            w = RowTable(ANNOTATION_COLUMNS, '+ Add text',
                         lambda i: {'text': 'Note', 'x': '0.05', 'y': f'{0.92 - 0.08 * i:.2f}',
                                    'coords': 'axes', 'size': 10.0, 'color': '#222222'},
                         keep=('ha', 'va', 'turn'))
            w.changed.connect(lambda ww=w: self._set('annotations', ww.rows()))
        elif kind == 'groups':
            w = GroupsTable()
            w.changed.connect(self._groups_changed)
        elif kind == 'button':
            w = QPushButton(opts)
            if key in ('refs_button', 'refs_button_ptl', 'refs_button_iso'):
                w.clicked.connect(self._edit_references)
            else:
                w.clicked.connect(self.styles_requested if key == 'styles_button' else self.rename_requested)
        elif kind == 'longtext':
            w = QPlainTextEdit()
            w.setMinimumHeight(120)
            w.setPlaceholderText('Caption, method note, sample description…\n\n'
                                 'A new line starts a paragraph, **words** are bold,\n'
                                 'and a line starting with ✓, ✗ or – is drawn as a check.')
            w.setToolTip('The text wraps to the panel\'s width. A new line starts a paragraph, '
                         '**words** are set in bold, and a line starting with ✓, ✗ or – '
                         'is drawn as a coloured check.')
            w.textChanged.connect(lambda ww=w: self._set('text', ww.toPlainText()))
        else:
            w = QPlainTextEdit()
            w.setFont(mono_font())
            w.setMinimumHeight(260)
            w.setPlaceholderText(
                'Variables: ax, fig, df (one row per particle), labels, groups, '
                'group_colors, col("Fe/Cu"), color(i), np, pd, stats, report("text")\n\n'
                + E.CODE_EXAMPLE)
            w.textChanged.connect(lambda ww=w: self._set('code', ww.toPlainText()))
        return w

    def _edit_references(self):
        """Open the reference values window and redraw when they changed."""
        from results.figure_builder.ui.references_dialog import ReferencesDialog
        dialog = ReferencesDialog(self)
        accepted = dialog.exec()
        release_window(dialog)
        if accepted:
            self.changed.emit()

    def _remember_expr(self, w):
        self._last_expr = w

    def _build_insert_menu(self, table):
        """Fill the insert menu for *table*, deleting the submenus of the previous fill.

        ``QMenu.clear()`` removes actions but keeps the submenus ``addMenu``
        created as children of the menu, so each refill would add another set.
        """
        m = self.insert_menu
        for sub in m.findChildren(QMenu, options=Qt.FindChildOption.FindDirectChildrenOnly):
            sub.deleteLater()
        m.clear()
        if table is None:
            return
        aliases = table.symbol_aliases()
        iso_names = list(aliases) or list(table.labels)
        iso = m.addMenu('Isotope')
        for name in iso_names:
            iso.addAction(name, lambda n=name: self._insert_chip(n))
        if aliases:
            full = m.addMenu('Isotope (full label)')
            for lab in table.labels:
                full.addAction(lab, lambda n=lab: self._insert_chip(n))
        for prefix, (_key, human, unit) in QUANTITY_PREFIXES.items():
            if prefix == table.default_prefix:
                continue
            sub = m.addMenu(f'{(human or prefix).capitalize()} ({units.relabel(unit)})')
            for name in iso_names:
                sub.addAction(f'{prefix}:{name}', lambda n=f'{prefix}:{name}': self._insert_chip(n))
        if table.variables:
            var = m.addMenu('My variables')
            for name in table.variables:
                var.addAction(name, lambda n=name: self._insert_chip(n))
        special = m.addMenu('Built-in values')
        for name in SPECIAL_NAMES:
            special.addAction(name, lambda n=name: self._insert_chip(n))
        funcs = m.addMenu('Functions')
        for name in FUNCTION_SNIPPETS:
            funcs.addAction(name, lambda n=name: self._insert_chip(n))

    def _insert_chip(self, text):
        target = self._last_expr
        if target is None or not target.isVisible():
            for key in ('x', 'value', 'a', 'filter'):
                cand = self.widgets[key][1]
                if cand.isVisible():
                    target = cand
                    break
        if target is not None:
            target.insert_text(text)

    def set_table(self, table, palette=None):
        """Give the editor the particle table for completion, chips and checks."""
        self.table = table
        if palette:
            self.palette = list(palette)
        names = table.names() if table is not None else []
        hints = names + ['log', 'ln', 'sqrt', 'abs', 'exp', 'min', 'max', 'where',
                         'mean', 'median', 'std', 'percentile']
        for _key, (kind, w) in self.widgets.items():
            if isinstance(w, ExpressionEdit):
                w.set_names(hints)
            if isinstance(w, RowTable):
                w.set_table_source(table)
        self._build_insert_menu(table)
        self._check_expressions()
        self.refresh_groups()

    def set_panel(self, panel):
        """Show ``panel`` (a dict, edited in place) or nothing when None."""
        self.panel = panel
        self.empty.setVisible(panel is None)
        self.tabs.setVisible(panel is not None)
        self.tab_strip.setVisible(panel is not None)
        if panel is None:
            self.error.hide()
            return
        self._loading = True
        kinds = self.widgets['kind'][1]
        for stored in ('image', 'drawn'):
            kinds.view().setRowHidden(kinds.findData(stored), panel.get('kind') != stored)
        for key, (kind, w) in self.widgets.items():
            v = panel.get(key, E.PANEL_DEFAULTS.get(key))
            if kind == 'combo':
                w.setCurrentIndex(max(0, w.findData(v)))
            elif kind in ('text', 'expr', 'mask'):
                w.setText('' if v is None else str(v))
            elif kind == 'check':
                w.setChecked(bool(v))
            elif kind == 'float':
                w.setValue(float(v or 0))
            elif kind == 'int':
                w.setValue(int(v or 0))
            elif kind == 'color':
                w.set_color(v)
            elif kind in ('rules', 'series', 'annotations', 'shapes', 'parts'):
                w.set_rows(v)
            elif kind in ('groups', 'button'):
                pass
            else:
                if w.toPlainText() != (v or ''):
                    w.setPlainText(v or '')
        self._loading = False
        self._update_visibility()
        self._check_expressions()
        self.refresh_groups()

    def refresh_groups(self):
        """Rebuild the groups table from the current data and grouping."""
        if self.panel is None or self.table is None:
            return
        w = self.widgets['groups'][1]
        if not w.isVisibleTo(self) and self.panel.get('group_by', 'none') == 'none':
            return
        try:
            probe = dict(self.panel)
            probe['_palette'] = self.palette
            groups = E.candidate_groups(probe, self.table) if len(self.table) else []
        except Exception:
            groups = []
        w.set_groups(self.panel, groups)

    def show_error(self, message):
        """Show the last render error of this panel (or hide it)."""
        self.error.setText(f'⚠ {message}' if message else '')
        self.error.setVisible(bool(message) and self.panel is not None)

    def _groups_changed(self):
        self.refresh_groups()
        self.changed.emit()

    def _set(self, key, value):
        if self._loading or self.panel is None:
            return
        self.panel[key] = value
        if key in ('kind', 'group_by', 'test', 'pie_mode', 'rules', 'y', 'heat_rows', 'heat_sort',
                   'heat_search', 'show_fit', 'fit_lines', 'trend',
                   'share_mode', 'facet', 'bin_mode', 'donut', 'color_by', 'show_missing', 'agg', 'stat_band',
                   'mb_method', 'mb_source',
                   'natural_line', 'dl_value', 'marginals'):
            if key == 'kind' and value == 'code' and not (self.panel.get('code') or '').strip():
                self.panel['code'] = E.CODE_EXAMPLE
                self._loading = True
                self.widgets['code'][1].setPlainText(E.CODE_EXAMPLE)
                self._loading = False
            self._update_visibility()
            if key in ('kind', 'pie_mode'):
                self.kind_changed.emit()
            if key in ('group_by', 'rules', 'kind'):
                self.refresh_groups()
        if key == 'filter':
            self.refresh_groups()
        if self.widgets.get(key, (None,))[0] in ('expr', 'mask'):
            self._check_expressions()
        self.changed.emit()

    @staticmethod
    def _kinds(key):
        for _t, _s, k, _l, _w, kinds, _o in FIELDS:
            if k == key:
                return kinds
        return set()

    def _visible_for_image(self, key):
        """An image of one isotope has a colour map, several over each other have a legend, a finished picture none."""
        image = self.panel.get('image') or {}
        if image.get('picture'):
            return key in ('kind', 'title', 'caption')
        several = len(image.get('layers') or ()) > 1
        if key.startswith('legend') or key == 'marks_in_legend':
            return several
        return not (several and (key.startswith('cbar') or key in ('colormap', 'reverse_cmap', 'c_min', 'c_max')))

    def _visible(self, key, kinds):
        """Whether ``key`` should show for the current panel state."""
        p = self.panel
        kind = p.get('kind')
        group = p.get('group_by', 'none')
        grouped = kind in GROUPING
        if key == 'code' and kind == 'drawn':
            return bool(p.get('code'))
        if key == 'type_only':
            return kind in kinds and bool((p.get('types') or {}).get('types'))
        if key in ('show_other', 'other_label'):
            return group in ('rules', 'types') and grouped
        if key == 'rules':
            return group == 'rules' and grouped
        if key == 'groups':
            return group != 'none' and grouped
        if key == 'test_log':
            return kind in TESTABLE and p.get('test', 'none') != 'none'
        if key in ('marginals_unit', 'marg_top_label', 'marg_right_label'):
            return kind == 'scatter' and p.get('marginals', 'none') != 'none'
        if key == 'test_unit':
            return kind in DIST and p.get('test', 'none') != 'none'
        if key in ('pairs', 'correction', 'p_format', 'hide_ns'):
            if kind not in TESTABLE or p.get('test') not in E.PAIRWISE_TESTS:
                return False
            return not (key in ('p_format', 'hide_ns') and kind == 'histogram')
        if key == 'color':
            return kind in kinds and (group == 'none' or not grouped)
        if key == 'value' and kind == 'pie':
            return p.get('pie_mode') == 'values'
        if kind == 'strip' and key in ('isotopes', 'top_n'):
            return p.get('strip_color') == 'combination'
        if kind == 'pie' and key in ('isotopes', 'top_n'):
            mode = p.get('pie_mode', 'groups')
            return mode in ('detect', 'combinations', 'single_multi', 'sunburst') and (
                key == 'isotopes' or mode in ('combinations', 'sunburst'))
        if key == 'sun_outer':
            return kind == 'pie' and p.get('pie_mode') == 'sunburst'
        if kind == 'pie' and p.get('pie_mode') == 'sunburst' and key in (
                'other_pct', 'donut', 'donut_text', 'pie_labels', 'pie_label_pos', 'pie_explode'):
            return False
        if key == 'per_ml':
            if self.table is None or not self.table.has_per_ml():
                return False
            if kind == 'bar':
                return p.get('agg') in ('count', 'detect')
            if kind == 'pie':
                return p.get('pie_mode', 'groups') != 'values'
            return kind in kinds
        if key in ('facet_cols', 'facet_share'):
            return kind in kinds and p.get('facet') == 'groups'
        if key == 'facet':
            return kind in kinds and group != 'none'
        if key in ('bins', 'bin_width') and kind == 'histogram':
            return (p.get('bin_mode') == 'width') == (key == 'bin_width')
        if key == 'donut_text':
            return kind == 'pie' and bool(p.get('donut'))
        if key in ('sd_band',):
            return (kind == 'scatter' and bool(p.get('show_fit'))
                    and str(p.get('fit_lines') or '1') == '1')
        if key == 'natural_color':
            return kind == 'scatter' and bool(p.get('natural_line'))
        if key == 'band_color':
            return kind in kinds and p.get('stat_band', 'none') != 'none'
        if key in ('dl_label', 'dl_color'):
            return kind in kinds and bool(str(p.get('dl_value') or '').strip())
        if key == 'heat_sort':
            return kind == 'heatmap' and p.get('heat_rows') != 'particles'
        if key == 'heat_sort_el':
            return kind == 'heatmap' and p.get('heat_rows') != 'particles' and p.get('heat_sort') in ('element', 'element_total', 'element_mean')
        if key in ('heat_search', 'heat_start', 'heat_min_share'):
            return kind == 'heatmap' and p.get('heat_rows') == 'combinations'
        if key == 'heat_search_mode':
            return (kind == 'heatmap' and p.get('heat_rows') == 'combinations'
                    and bool((p.get('heat_search') or '').strip()))
        if key == 'heat_spread':
            return kind == 'heatmap' and p.get('heat_rows') != 'particles'
        if key.startswith('mb_') and key != 'mb_method':
            if kind not in MASS_BIAS or p.get('mb_method', 'none') == 'none':
                return False
            if key in ('mb_ref', 'mb_certified'):
                return p.get('mb_source', 'manual') == 'manual'
            return True
        if key in ('c_min', 'c_max') and kind in ('scatter', 'ternary'):
            return bool((p.get('color_by') or '').strip())
        if kind == 'drawn' and key in SCALED:
            return bool((p.get('drawn') or {}).get('scale'))
        if kind == 'image':
            return kind in kinds and self._visible_for_image(key)
        if key == 'show_missing':
            return kind == 'scatter' and bool((p.get('color_by') or '').strip())
        if key in ('missing_color', 'missing_label'):
            return (kind == 'scatter' and bool((p.get('color_by') or '').strip())
                    and bool(p.get('show_missing')))
        if key == 'agg' and kind == 'line':
            return bool((p.get('y') or '').strip())
        if key.startswith('cbar_') and key != 'cbar_label' and kind == 'scatter':
            return bool((p.get('color_by') or '').strip())
        if kind in SHARES and key in ('isotopes', 'top_n', 'combo_filter'):
            return p.get('share_mode') == 'combinations'
        if key == 'trend_bins':
            return kind == 'scatter' and p.get('trend', 'none') != 'none'
        if key == 'fit_lines':
            return kind == 'scatter' and bool(p.get('show_fit'))
        if key == 'fit_color_points':
            return (kind == 'scatter' and bool(p.get('show_fit'))
                    and str(p.get('fit_lines') or '1') != '1'
                    and not (p.get('color_by') or '').strip())
        if key == 'fit_band':
            return (kind == 'scatter' and bool(p.get('show_fit'))
                    and str(p.get('fit_lines') or '1') == '1')
        if key == 'max_rows':
            return kind == 'heatmap' and p.get('heat_rows') == 'particles'
        if key in ('top_n', 'heat_max_label') and kind == 'heatmap':
            return p.get('heat_rows') == 'combinations'
        if key == 'heat_value':
            return kind == 'heatmap' and p.get('heat_rows') != 'particles'
        return kind in kinds

    def _update_visibility(self):
        if self.panel is None:
            return
        kind = self.panel.get('kind')
        shown = {name: False for name in self.sections}
        for tab, section, key, label, _t, kinds, _o in FIELDS:
            vis = self._visible(key, kinds)
            lab, w = self.rows[key]
            if lab is not None:
                lab.setVisible(vis)
                if isinstance(lab, QLabel):
                    lab.setText(LABELS.get((key, kind), label))
            w.setVisible(vis)
            shown[(tab, section)] = shown[(tab, section)] or vis
        tab_any = {}
        for (tab, section), (box, _form) in self.sections.items():
            box.setVisible(shown[(tab, section)])
            tab_any[tab] = tab_any.get(tab, False) or shown[(tab, section)]
        for i in range(self.tabs.count()):
            name = self.tabs.tabText(i)
            self.tabs.setTabVisible(i, tab_any.get(name, False))
        self.tab_strip.refresh()

    def _check_expressions(self):
        """Mark expression fields that do not evaluate on the current data."""
        if self.panel is None:
            return
        for key, (kind, w) in self.widgets.items():
            if kind not in ('expr', 'mask'):
                continue
            text = w.text().strip()
            msg = None
            if text and self.table is not None and len(self.table):
                tbl = self.table.view(self.panel.get('data_type'))
                if key == 'isotopes' or (key == 'value' and self.panel.get('kind') in ('bar', 'pie')):
                    for part in split_list(text):
                        msg = validate(part, tbl) or msg
                else:
                    msg = validate(text, tbl)
            w.mark(msg)
