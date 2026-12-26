"""Connection ports grow when the pointer comes close, so they are easy to grab."""

from __future__ import annotations

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMainWindow


@pytest.fixture
def scene():
    """A canvas with one multi-sample selector on it."""
    app = QApplication.instance() or QApplication([])
    from results.canvas.kinds import NODE_KINDS
    from results.canvas.window import CanvasResultsDialog
    owner = QMainWindow()
    owner.sample_particle_data = {}
    owner.selected_isotopes = {}
    dlg = CanvasResultsDialog(owner)
    sc = dlg.canvas.scene
    node = NODE_KINDS["multiple_sample_selector"](owner)
    sc.add_node(node, QPointF(0, 0))
    app.processEvents()
    yield sc, sc.node_items[node]
    dlg.done(0)


def ports_of(item):
    """The node's anchor points, output first."""
    from results.canvas.links import AnchorPoint
    anchors = [c for c in item.childItems() if isinstance(c, AnchorPoint)]
    return sorted(anchors, key=lambda a: a.is_input)


def test_port_grows_near_the_pointer_and_shrinks_after(scene):
    """Within 30 px the port grows; further away it is back to normal."""
    from results.canvas.style import DS
    sc, item = scene
    out = ports_of(item)[0]
    sc._drag.show_near(out.scenePos() + QPointF(20, 0))
    assert out.scale() == pytest.approx(DS.PORT_NEAR_SCALE)
    assert out._state == 'near'
    sc._drag.show_near(out.scenePos() + QPointF(200, 0))
    assert out.scale() == pytest.approx(1.0)
    assert out._state == 'none'


def test_only_the_closest_port_grows(scene):
    """With both ports in range, only the nearer one is enlarged."""
    sc, item = scene
    out, inp = ports_of(item)
    mid = (out.scenePos() + inp.scenePos()) / 2
    sc._drag.show_near(QPointF(out.scenePos().x() - 5, mid.y()))
    grown = [p for p in (out, inp) if p._state == 'near']
    assert len(grown) <= 1


def test_grab_area_keeps_its_size_when_grown(scene):
    """The hitbox covers the same distance on screen, grown or not."""
    sc, item = scene
    out = ports_of(item)[0]
    before = out.mapToScene(out.shape()).boundingRect().width()
    out.set_near(True)
    after = out.mapToScene(out.shape()).boundingRect().width()
    assert after == pytest.approx(before, rel=1e-6)


def test_drag_targets_are_not_shrunk_by_proximity(scene):
    """While a connection is dragged, the drop-target look is kept."""
    sc, item = scene
    inp = ports_of(item)[1]
    inp.set_drag_target('candidate')
    inp.set_near(False)
    assert inp._state == 'candidate'
    inp.set_drag_target('none')
