"""Memory that used to grow over a long session: plot redraws, the log buffer, sample data."""

from __future__ import annotations

import logging

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMenu


@pytest.fixture
def app():
    """The application, with any pending deletions run before and after the test."""
    application = QApplication.instance() or QApplication([])
    flush(application)
    yield application
    flush(application)


def flush(app):
    """Run pending deletions, as the event loop would once a handler returns."""
    from PySide6.QtTest import QTest
    QTest.qWait(50)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete.value)
    app.processEvents()


def test_redrawing_a_plot_layout_does_not_keep_old_plots(app):
    """Each redraw frees the plots it replaced, with their menus."""
    import pyqtgraph as pg
    import shiboken6
    from results.shared_plot_utils import clear_plot_layout
    glw = pg.GraphicsLayoutWidget()
    replaced = []
    for _ in range(5):
        replaced += [i.ctrlMenu for i in glw.scene().items() if isinstance(i, pg.PlotItem)]
        clear_plot_layout(glw)
        glw.addPlot()
        glw.addPlot(row=1, col=0)
        flush(app)
    assert len(replaced) == 8
    assert not any(shiboken6.isValid(m) for m in replaced)
    items = [i for i in glw.scene().items() if isinstance(i, pg.PlotItem)]
    assert len(items) == 2 and all(i.ctrlMenu is not None for i in items)


def test_clearing_a_plot_layout_keeps_items_outside_it(app):
    """A crosshair added straight to the view is left alone."""
    import pyqtgraph as pg
    from results.shared_plot_utils import clear_plot_layout
    glw = pg.GraphicsLayoutWidget()
    glw.addPlot()
    line = pg.InfiniteLine()
    glw.scene().addItem(line)
    clear_plot_layout(glw)
    assert line.scene() is glw.scene()


def test_log_buffer_before_the_log_window_is_bounded():
    """Log records kept for the log window stop at what the window can show."""
    from tools import logging_utils as lu
    buffer = lu.EnhancedLoggingManager._pre_window_buffer
    handler = lu._BufferHandler(buffer)
    record = logging.LogRecord("t", logging.DEBUG, __file__, 1, "message", None, None)
    for _ in range(lu._MAX_GUI_ENTRIES + 100):
        handler.emit(record)
    assert len(buffer) == lu._MAX_GUI_ENTRIES
    buffer.clear()


@pytest.fixture
def mw(app, monkeypatch):
    """A main window whose confirmation boxes answer Yes and whose notices stay silent."""
    from PySide6.QtWidgets import QMessageBox
    monkeypatch.setattr(QMessageBox, "question", staticmethod(lambda *a, **k: QMessageBox.StandardButton.Yes))
    monkeypatch.setattr(QMessageBox, "information", staticmethod(lambda *a, **k: None))
    from ui.main_window import MainWindow
    w = MainWindow()
    w.unsaved_changes = False
    yield w
    w.unsaved_changes = False
    w.close()


def test_reset_lets_go_of_isobaric_backups_and_detections(mw):
    """Removing all samples, or loading a project, drops what belonged to the old samples."""
    mw._isobaric_raw_backup = {"S1": {"56Fe": [1.0] * 1000}}
    mw.sample_particle_data = {"S1": [{"elements": {"56Fe": 1.0}}]}
    mw.saturation_filtered_peaks = {"S1": {}}
    mw.detection_states = {"S1": {}}
    mw.reset_data_structures()
    assert mw._isobaric_raw_backup == {}
    assert mw.sample_particle_data == {}
    assert mw.saturation_filtered_peaks == {}
    assert mw.detection_states == {}


def test_removing_a_sample_drops_its_isobaric_backup(mw):
    """A removed sample's raw-channel backup and settings go with it."""
    mw.sample_to_folder_map = {"S1": "/a", "S2": "/b"}
    mw._isobaric_raw_backup = {"S1": {"56Fe": [1.0]}, "S2": {"56Fe": [2.0]}}
    mw.sample_dilutions = {"S1": 10.0, "S2": 5.0}
    mw.sample_table.remove("S1")
    assert "S1" not in mw._isobaric_raw_backup and "S2" in mw._isobaric_raw_backup
    assert "S1" not in mw.sample_dilutions


def test_figure_builder_insert_menu_does_not_pile_up_submenus(app):
    """Refilling the expression insert menu replaces its submenus instead of adding more."""
    import sys
    sys.path.insert(0, "tests")
    from test_figure_builder import make_input
    from results.figure_builder import FigureBuilderNode
    from results.figure_builder.ui.editor import PanelEditor
    node = FigureBuilderNode()
    node.process_data(make_input(n=200))
    editor = PanelEditor()
    table = node.build_table()

    def submenus():
        return editor.insert_menu.findChildren(QMenu)

    editor.set_table(table)
    flush(app)
    first = len(submenus())
    assert first > 0
    for _ in range(5):
        editor.set_table(table)
        flush(app)
    assert len(submenus()) == first


def test_clearing_the_canvas_empties_the_insights_caches(app):
    """Insights stops holding the particles of a canvas that was cleared."""
    from results.insights import engine
    from widget.canvas_widgets import EnhancedCanvasScene
    batch = [{"elements": {"56Fe": 1.0}, "source_sample": "A"}]
    engine._split_batch(batch)
    engine._CTX_CACHE["old"] = object()
    EnhancedCanvasScene().clear_workflow()
    assert engine._BATCH_SPLITS == {} and engine._CTX_CACHE == {}


def test_insights_menus_keep_one_action_group(app):
    """Refilling the element and node menus reuses their action group."""
    from PySide6.QtGui import QActionGroup
    from PySide6.QtWidgets import QMainWindow
    from results.insights.panel import SmartInsightsPanel
    from widget.canvas_widgets import EnhancedCanvasScene
    owner = QMainWindow()
    owner.sample_particle_data = {}
    panel = SmartInsightsPanel(EnhancedCanvasScene(owner), owner)
    panel._poll.stop()
    for symbols in (["Fe"], ["Fe", "Ti"], [], ["Ce", "La", "Fe"]):
        panel._fill_focus_menu(symbols)
        panel._fill_node_menu()
    flush(app)
    assert len(panel._focus_menu.findChildren(QActionGroup)) == 1
    assert len(panel._node_menu.findChildren(QActionGroup)) == 1
    labels = [a.text() for a in panel._focus_menu.actions() if a.text()]
    assert labels == ["All elements", "Ce", "La", "Fe"]
    group = panel._focus_menu.findChild(QActionGroup)
    assert len(group.actions()) == 4 and group.isExclusive()
    panel._teardown()
    panel.deleteLater()


def test_isotope_figure_natural_ratio_builds_no_periodic_table(app):
    """The natural ratio is read from the element data, not from a hidden periodic table."""
    from types import SimpleNamespace
    from PySide6.QtWidgets import QApplication
    from results import results_isotope
    from results.results_periodic import CompactPeriodicTableWidget

    def tables():
        return [w for w in QApplication.allWidgets() if isinstance(w, CompactPeriodicTableWidget)]

    before = len(tables())
    dialog = next(cls for cls in vars(results_isotope).values()
                  if isinstance(cls, type) and "_auto_calc_natural" in vars(cls))
    holder = SimpleNamespace(node=SimpleNamespace(config={"element1": "56Fe", "element2": "54Fe"}))
    for _ in range(3):
        dialog._auto_calc_natural(holder)
    flush(app)
    assert len(tables()) == before
    assert holder.node.config["natural_ratio"] == pytest.approx(91.754 / 5.845, rel=0.01)


def test_figure_render_releases_matplotlib_font_memory(app, monkeypatch):
    """Each Figure Builder draw first drops the fonts and labels matplotlib kept from the last one."""
    import sys
    sys.path.insert(0, "tests")
    from matplotlib import font_manager
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from matplotlib.mathtext import MathTextParser
    from test_figure_builder import make_input
    from results.figure_builder import FigureBuilderNode
    from results.figure_builder.core import engine
    parser = MathTextParser("agg")
    for mass in range(60):
        parser.parse(rf"$^{{{mass}}}$Fe", 100)
    assert font_manager._get_font.cache_info().currsize > 0
    assert MathTextParser._parse_cached.cache_info().currsize > 0
    engine.release_font_memory()
    assert font_manager._get_font.cache_info().currsize == 0
    assert MathTextParser._parse_cached.cache_info().currsize == 0
    calls = []
    monkeypatch.setattr(engine, "release_font_memory", lambda: calls.append(1))
    node = FigureBuilderNode()
    node.process_data(make_input(n=200))
    fig = Figure()
    FigureCanvasAgg(fig)
    engine.render(fig, node.config, node.build_table())
    assert calls == [1]
