"""The Figure Builder window."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QAction, QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QSizePolicy,
    QSplitter,
    QTabWidget,
    QTextBrowser,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from results.figure_builder.core import engine as E
from results.figure_builder.core import styles as S
from results.figure_builder.core.expressions import DATA_TYPES
from results.figure_builder.core.recipes import RECIPES
from results.figure_builder.node import FigureBuilderNode
from results.figure_builder.ui import interact, look
from results.figure_builder.ui.clipboard import copied_images
from results.figure_builder.ui.dataview import DataExplorer
from results.figure_builder.ui.editor import PanelEditor
from results.figure_builder.ui.help_text import HELP_HTML
from results.figure_builder.ui.icons import named_icon, swatch_icon
from results.figure_builder.ui.preview import PreviewLabel
from results.figure_builder.ui.sketch import LayoutSketch
from results.figure_builder.ui.widgets import RowTable
from results.figure_builder.ui.window.chrome import ChromePart
from results.figure_builder.ui.window.data import DataPart
from results.figure_builder.ui.window.designs import DesignsPart
from results.figure_builder.ui.window.mouse import MousePart
from results.figure_builder.ui.window.output import OutputPart
from results.figure_builder.ui.window.page import PagePart
from results.figure_builder.ui.window.paste import PastePart
from tools import window_glass
from widget.unit_combo import UnitComboBox
from widget.windows import release_window


class FigureBuilderDialog(PagePart, PastePart, MousePart, DesignsPart, DataPart, OutputPart, ChromePart, QDialog):
    """Window where a figure is designed panel by panel."""

    def __init__(self, node: FigureBuilderNode, parent_window=None):
        super().__init__(parent_window)
        self.node = node
        self.parent_window = parent_window
        self.setWindowTitle('Figure Builder')
        self.setMinimumSize(1200, 760)
        self.setWindowFlag(Qt.WindowMaximizeButtonHint, True)
        node.config = E.normalise_spec(node.config)
        self.spec = node.config
        self._read_table()
        self._last_report = E.RenderReport()
        self.last_fig = None
        self._panels_drawn, self._drawn_for, self._drawings = None, 0.0, 0
        self._hits = []
        self._history: list[str] = []
        self._hindex = -1
        self._restoring = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(220)
        self._timer.timeout.connect(self._render)
        self._icon_buttons = []
        self.setObjectName("figureBuilderDialog")
        window_glass.attach(self, self._on_glass_active)
        self._build_ui()
        self._restore_sidebar_state()
        self._apply_theme()
        look.connect(self._apply_theme)
        self._shortcuts()
        self.node.configuration_changed.connect(self._on_node_data)
        first = self.spec['panels'][0]['id'] if self.spec['panels'] else ''
        self.sketch.select(first)
        self._on_select(first)
        self._push_history()
        self._schedule()

    def _build_ui(self):
        """Lay out the window: settings on the left, toolbar, preview and tables on the right."""
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self._build_toolbar()
        split = QSplitter(Qt.Horizontal)
        split.setObjectName('fbSplit')
        split.setHandleWidth(1)
        split.setChildrenCollapsible(False)
        self._split = split
        self.left_panel = self._build_sidebar()
        split.addWidget(self.left_panel)
        right = QSplitter(Qt.Vertical)
        right.setChildrenCollapsible(False)
        right.addWidget(self._build_preview())
        right.addWidget(self._build_tables())
        right.setStretchFactor(0, 5)
        right.setStretchFactor(1, 2)
        right.setSizes([720, 150])
        main_col = QWidget()
        main_col.setObjectName('fbMain')
        main_lo = QVBoxLayout(main_col)
        self._main_lo = main_lo
        main_lo.setContentsMargins(8, 8, 8, 8)
        main_lo.setSpacing(6)
        main_lo.addWidget(self._toolbar)
        main_lo.addWidget(right, 1)
        split.addWidget(main_col)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([360, 1060])
        root.addWidget(split, 1)
        split.splitterMoved.connect(lambda *_: self._save_sidebar_state())

    def _build_toolbar(self):
        """The row of tools above the preview."""
        toolbar = QFrame()
        toolbar.setObjectName('fbToolbar')
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(6, 4, 6, 4)
        bar.setSpacing(2)
        self.sidebar_btn = self._tool('', 'mdi6.dock-left', 'Show or hide the settings sidebar',
                                      lambda: self._toggle_sidebar())
        self.sidebar_btn.setCheckable(True)
        self.sidebar_btn.setChecked(True)
        bar.addWidget(self.sidebar_btn)
        self._sidebar_sep = self._sep()
        bar.addWidget(self._sidebar_sep)
        self._toolbar_layout = bar
        self.undo_btn = self._tool('', 'fa6s.rotate-left', 'Undo (Ctrl+Z)', self.undo)
        self.redo_btn = self._tool('', 'fa6s.rotate-right', 'Redo (Ctrl+Shift+Z)', self.redo)
        bar.addWidget(self.undo_btn)
        bar.addWidget(self.redo_btn)
        bar.addWidget(self._sep())
        add_menu = QMenu(self)
        self._kind_actions = {key: add_menu.addAction(label, lambda k=key: self.add_panel(k))
                              for key, label in E.KINDS_TO_ADD.items()}
        add_menu.addSeparator()
        self._recipe_menu = add_menu.addMenu('Like a node of the app')
        for key, label in RECIPES.items():
            self._recipe_menu.addAction(label, lambda k=key: self.add_recipe(k))
        paste = QAction('Paste image', add_menu)
        paste.triggered.connect(self.paste_images)
        add_menu.insertAction(add_menu.actions()[0], paste)
        add_menu.aboutToShow.connect(lambda: paste.setVisible(bool(copied_images())))
        bar.addWidget(self._tool('Add panel', 'fa6s.square-plus', 'Add a panel of a given type',
                                 menu=add_menu))
        bar.addWidget(self._tool('Gallery', 'fa6s.images', 'See every chart type drawn with your data '
                                 'and pick one', self.open_gallery))
        layout_menu = QMenu(self)
        for name in S.TEMPLATES:
            layout_menu.addAction(name, lambda n=name: self._apply_template(n))
        self._stories_menu = layout_menu.addMenu('Story of the groups')
        self._stories_menu.aboutToShow.connect(self._fill_stories_menu)
        layout_menu.aboutToShow.connect(
            lambda: self._stories_menu.menuAction().setVisible(bool(self.table.clusters())))
        layout_menu.addSeparator()
        layout_menu.addAction('Clear page', self._clear)
        bar.addWidget(self._tool('Layouts', 'fa6s.table-cells-large', 'Ready-made layouts',
                                 menu=layout_menu))
        bar.addWidget(self._sep())
        bar.addWidget(self._tool('Figure', 'fa6s.sliders', 'Size, fonts, palette, panel letters',
                                 self._figure_settings))
        bar.addWidget(self._tool('', 'fa6s.font', 'Text styles: bold, italic, size and colour of every text '
                                 'in the whole figure', self._figure_text_styles))
        style_menu = QMenu(self)
        for name in S.STYLE_PRESETS:
            style_menu.addAction(name, lambda n=name: self._apply_style(n))
        bar.addWidget(self._tool('Style', 'fa6s.wand-magic-sparkles',
                                 'Apply a style to the whole figure', menu=style_menu))
        self.palette_menu = QMenu(self)
        for name, cols in S.PALETTES.items():
            act = self.palette_menu.addAction(swatch_icon(cols), name)
            act.triggered.connect(lambda _=False, n=name: self._set_palette(n))
        bar.addWidget(self._tool('Colours', 'fa6s.palette', 'Colour palette for groups',
                                 menu=self.palette_menu))
        bar.addWidget(self._tool('', 'fa6s.dice', 'Surprise me: try a random look (Ctrl+Z brings the old '
                                 'one back)', self.surprise))
        bar.addWidget(self._sep())
        self.designs_menu = QMenu(self)
        self.designs_menu.aboutToShow.connect(self._fill_designs_menu)
        bar.addWidget(self._tool('', 'fa6s.bookmark',
                                 'Designs: save this figure design and reuse it on other data',
                                 menu=self.designs_menu))
        bar.addWidget(self._tool('', 'fa6s.circle-question', 'How to write expressions and more',
                                 self._help))
        bar.addSpacing(12)
        self._quantity_label = QLabel('Quantity')
        bar.addWidget(self._quantity_label)
        self.data_type = UnitComboBox()
        for k in DATA_TYPES:
            self.data_type.addItem(k, k)
        self.data_type.setCurrentIndex(max(0, self.data_type.findData(self.spec.get('data_type', 'Counts'))))
        self.data_type.setToolTip('What a bare isotope name such as Fe means in your expressions')
        self.data_type.currentIndexChanged.connect(self._on_data_type)
        bar.addWidget(self.data_type)
        self._overflow_btn = QToolButton()
        self._overflow_btn.setText('»')
        self._overflow_btn.setToolTip('More tools')
        self._overflow_btn.setAutoRaise(True)
        self._overflow_btn.setPopupMode(QToolButton.InstantPopup)
        self._overflow_menu = QMenu(self)
        self._overflow_menu.aboutToShow.connect(self._fill_overflow_menu)
        self._overflow_btn.setMenu(self._overflow_menu)
        self._overflow_btn.hide()
        self._overflow_items = [bar.itemAt(i).widget() for i in range(bar.count())
                                if bar.itemAt(i).widget() is not None]
        bar.addWidget(self._overflow_btn)
        bar.addStretch()
        self.status = QLabel('')
        self.status.setMinimumWidth(260)
        self.status.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
        self.status.setObjectName('fbStatus')
        bar.addWidget(self._tool('', 'fa6s.copy', 'Copy the figure as an image (Ctrl+Shift+C)',
                                 self._copy))
        export = QPushButton(named_icon('fa6s.file-export', look.palette().text_inverse), ' Export figure…')
        export.setObjectName('fbPrimary')
        export.clicked.connect(self._export)
        self.export_btn = export
        bar.addWidget(export)
        self._toolbar = toolbar
        self._toolbar_right = [bar.itemAt(i).widget() for i in range(bar.count())
                               if bar.itemAt(i).widget() is not None
                               and bar.itemAt(i).widget() not in self._overflow_items
                               and bar.itemAt(i).widget() is not self._overflow_btn]
        for w in self._overflow_items + self._toolbar_right:
            if isinstance(w, QToolButton):
                w.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        toolbar.installEventFilter(self)

    def _build_sidebar(self):
        """The layout page and the settings of the chosen panel."""
        left = QSplitter(Qt.Vertical)
        left.setChildrenCollapsible(False)
        top = QWidget()
        tl = QVBoxLayout(top)
        tl.setContentsMargins(0, 0, 0, 0)
        tl.setSpacing(2)
        self.sketch = LayoutSketch(self.spec)
        self.sketch.setToolTip('Drag to draw a panel · Shift-drag for insets · drag to move · '
                               'corner to resize · arrows nudge · right-click for more')
        self.sketch.panel_factory = self._new_panel
        self.sketch.setMinimumHeight(110)
        self.sketch.selection_changed.connect(self._on_select)
        self.sketch.layout_changed.connect(self._on_layout)
        self.sketch.kind_requested.connect(self._on_kind_requested)
        tl.addWidget(self.sketch, 1)
        left.addWidget(top)
        self.editor = PanelEditor()
        self.editor.set_table(self.table, S.palette_colors(self.spec['figure'].get('palette')))
        self.editor.changed.connect(self._schedule)
        self.editor.kind_changed.connect(self._on_editor_kind)
        self.editor.styles_requested.connect(self._panel_text_styles)
        self.editor.rename_requested.connect(
            lambda: self.after_edit(interact.rename_items(self, self.editor.panel)) if self.editor.panel else None)
        left.addWidget(self.editor)
        left.setStretchFactor(0, 1)
        left.setStretchFactor(1, 5)
        left.setSizes([150, 620])
        left.setMinimumWidth(300)
        sidebar = QFrame()
        sidebar.setObjectName('fbSidebar')
        side_lo = QVBoxLayout(sidebar)
        side_lo.setContentsMargins(8, 8, 8, 8)
        side_lo.setSpacing(0)
        self._sb_top = QWidget()
        self._sb_top.setFixedHeight(0)
        side_lo.addWidget(self._sb_top)
        side_lo.addWidget(left, 1)
        return sidebar

    def _build_preview(self):
        """The preview of the figure with its zoom."""
        frame = QFrame()
        frame.setObjectName('fbPreview')
        fl = QVBoxLayout(frame)
        fl.setContentsMargins(10, 10, 10, 10)
        fl.setSpacing(4)
        self.preview = PreviewLabel()
        zoom_row = QHBoxLayout()
        zoom_row.setSpacing(2)
        zoom_row.addStretch()
        self.zoom_out_btn = self._tool('', 'fa6s.magnifying-glass-minus', 'Zoom out (Ctrl+−)',
                                       self.preview.zoom_out)
        self.zoom_label = QPushButton('Fit')
        self.zoom_label.setObjectName('fbZoomLabel')
        self.zoom_label.setFlat(True)
        self.zoom_label.setToolTip('Show the whole figure (Ctrl+0)')
        self.zoom_label.setMinimumWidth(68)
        self.zoom_label.clicked.connect(self.preview.zoom_fit)
        self.zoom_in_btn = self._tool('', 'fa6s.magnifying-glass-plus', 'Zoom in (Ctrl++) · mouse wheel '
                                      'or pinch to zoom · swipe, middle-drag or Space-drag to move',
                                      self.preview.zoom_in)
        for widget in (self.zoom_out_btn, self.zoom_label, self.zoom_in_btn):
            zoom_row.addWidget(widget)
        fl.addLayout(zoom_row)
        self.zoom_out_btn.setEnabled(False)
        self.preview.zoom_changed.connect(self._on_zoom)
        self.preview.resized.connect(self._schedule)
        self.preview.clicked.connect(self._on_preview_click)
        self.preview.double_clicked.connect(self._on_preview_double)
        self.preview.context_requested.connect(self._on_preview_context)
        self.preview.hovered.connect(self._on_hover)
        self.preview.drag_finished.connect(self._on_drag_finished)
        self.preview.drag_resolver = self._drag_resolver
        self.plot_widget = self.preview
        fl.addWidget(self.preview)
        return frame

    def _build_tables(self):
        """The tabs under the preview: statistics, data and variables."""
        self.bottom = QTabWidget()
        self.bottom.setDocumentMode(True)
        self.bottom.setCornerWidget(self.status, Qt.TopRightCorner)
        stats_page = QWidget()
        sl = QVBoxLayout(stats_page)
        sl.setContentsMargins(0, 4, 0, 0)
        self.stats_box = QTextBrowser()
        self.stats_box.setPlaceholderText('Fits, tests and p-values appear here.')
        sl.addWidget(self.stats_box)
        self.bottom.addTab(stats_page, 'Statistics')
        self.data_view = DataExplorer()
        self.data_view.set_table(self.table)
        self.bottom.addTab(self.data_view, 'Data')
        var_page = QWidget()
        vl = QVBoxLayout(var_page)
        vl.setContentsMargins(0, 4, 0, 0)
        tip = QLabel('Define your own per-particle values once and use them anywhere, '
                     'e.g. ratio = Fe/Cu or pctAg = 100*Ag/total.')
        tip.setWordWrap(True)
        tip.setObjectName('fbHint')
        vl.addWidget(tip)
        self.var_table = RowTable([('name', 'Name', 'text', None, 120),
                                   ('expr', 'Expression', 'expr', None, 0)],
                                  '+ Add variable',
                                  lambda i: {'name': f'var{i + 1}', 'expr': ''})
        self.var_table.set_rows(self.spec.get('variables'))
        self.var_table.set_table_source(self.table)
        self.var_table.changed.connect(self._on_variables)
        vl.addWidget(self.var_table)
        self.var_status = QLabel('')
        self.var_status.setWordWrap(True)
        self.var_status.setObjectName('fbError')
        vl.addWidget(self.var_status)
        vl.addStretch()
        self.bottom.addTab(var_page, 'Variables')
        return self.bottom

    def _shortcuts(self):
        for seq, slot in ((QKeySequence.Undo, self.undo), (QKeySequence.Redo, self.redo),
                          (QKeySequence('Ctrl+Shift+Z'), self.redo),
                          (QKeySequence('Ctrl+D'), self.sketch.duplicate_selected),
                          (QKeySequence('Ctrl+Shift+C'), self._copy),
                          (QKeySequence.Paste, self.paste_images),
                          (QKeySequence('Ctrl+E'), self._export),
                          (QKeySequence.ZoomIn, self.preview.zoom_in),
                          (QKeySequence('Ctrl+='), self.preview.zoom_in),
                          (QKeySequence.ZoomOut, self.preview.zoom_out),
                          (QKeySequence('Ctrl+0'), self.preview.zoom_fit)):
            sc = QShortcut(seq, self)
            sc.setContext(Qt.WindowShortcut)
            sc.activated.connect(slot)

    def _help(self):
        dlg = QDialog(self)
        dlg.setWindowTitle('Figure Builder — help')
        dlg.resize(700, 680)
        lay = QVBoxLayout(dlg)
        text = QTextBrowser()
        names = ', '.join(f'<code>{n}</code>' for n in self.table.labels) or 'connect a sample first'
        text.setHtml(HELP_HTML + f'<h3>Isotopes in this data</h3><p>{names}</p>')
        lay.addWidget(text)
        bb = QDialogButtonBox(QDialogButtonBox.Close)
        bb.rejected.connect(dlg.reject)
        lay.addWidget(bb)
        dlg.exec()
        release_window(dlg)
