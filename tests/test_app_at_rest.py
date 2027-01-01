"""An app that nobody touches does nothing: no endless layout, and nothing moves that cannot be seen."""
import time

import pytest
from PySide6.QtCore import QEvent, QEventLoop, QObject, QPointF, QTimer
from PySide6.QtWidgets import QApplication

from results.canvas.kinds import NODE_KINDS
from results.canvas.view import CanvasView


def wait(ms):
    """Let the app run on its own."""
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


class Requests(QObject):
    """Counts how often a widget is asked for a new layout."""

    count = 0

    def eventFilter(self, _watched, event):
        self.count += event.type() == QEvent.Type.LayoutRequest
        return False


def test_the_page_comes_to_rest(project_window):
    """It once shared its height again for every request that this made, which took a whole core."""
    page, requests = project_window.plot_panel.parentWidget(), Requests()
    project_window.resize(1300, 800)
    project_window.show()
    wait(1500)
    page.installEventFilter(requests)
    for panel in (project_window.summary_panel, project_window.results_panel):
        panel.updateGeometry()
    before = time.process_time()
    wait(600)
    assert requests.count < 12
    assert time.process_time() - before < 0.3


@pytest.fixture
def view():
    QApplication.instance() or QApplication([])
    made = CanvasView()
    source, _ = made.scene.add_node(NODE_KINDS["sample_selector"](None), QPointF(0, 0))
    sink, _ = made.scene.add_node(NODE_KINDS["histogram_plot"](None), QPointF(300, 0))
    made.scene.add_link(source, "output", sink, "input")
    yield made
    made.scene.clear_workflow()
    made.close()
    made.deleteLater()


def test_the_canvas_only_moves_while_it_is_seen(view):
    curve = next(iter(view.scene.link_items.values())).curve_item
    wait(150)
    assert curve._dots_at == 0 and not view.scene.moving, "it was not shown yet"
    view.show()
    wait(200)
    seen = curve._dots_at
    assert seen > 0 and view.scene.moving
    view.hide()
    seen = curve._dots_at
    wait(150)
    assert curve._dots_at == seen and not view.scene.moving
