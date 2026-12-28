"""The canvas: which nodes can be linked, how data goes over the links, undo, and links drawn with the mouse."""

import pytest
from PySide6.QtCore import QPointF
from PySide6.QtWidgets import QApplication, QMessageBox

from results.canvas import flow, rules
from results.canvas.kinds import NODE_ITEMS, NODE_KINDS
from results.canvas.links import AnchorPoint, WorkflowLink
from results.canvas.node import WorkflowNode
from results.canvas.scene import CanvasScene


class Step(WorkflowNode):
    """A node that adds its name to what it gets, and counts how often it is asked."""

    def __init__(self, name, before=()):
        super().__init__(name, "test", True, True)
        self.before, self.asked, self.got = list(before), 0, []

    def get_output_data(self):
        self.asked += 1
        return [text for node in self.before for text in node.get_output_data()] + [self.title]

    def process_data(self, data):
        self.got.append(data)


def link(source, sink):
    return WorkflowLink(source, "output", sink, "input")


@pytest.fixture
def scene(monkeypatch):
    """An empty canvas; what the user is told stands in ``told``."""
    QApplication.instance() or QApplication([])
    canvas = CanvasScene()
    canvas.told = []
    monkeypatch.setattr(QMessageBox, "warning", lambda *texts: canvas.told.append(texts[-1]))
    yield canvas
    canvas.clear_workflow()
    canvas._attention_timer.stop()


def put(scene, *kinds):
    """New nodes on the canvas, next to each other."""
    return [scene.add_node(NODE_KINDS[kind](None), QPointF(200 * place, 0))[0] for place, kind in enumerate(kinds)]


def join(scene, source, sink):
    return scene.add_link(source, "output", sink, "input")


# ── The rules ──────────────────────────────────────────────────────────


@pytest.mark.parametrize("source, sink, fits", [
    ("batch_sample_selector", "sample_selector", True), ("sample_selector", "histogram_plot", True),
    ("sample_selector", "particle_filter", True), ("sample_selector", "multiple_sample_selector", False),
    ("batch_sample_selector", "histogram_plot", False), ("particle_filter", "sample_selector", False)])
def test_nodes_go_together_when_one_takes_what_the_other_gives(scene, source, sink, fits):
    one, other = put(scene, source, sink)
    assert (rules.problem_of([], one, other) is None) is fits
    assert (join(scene, one, other) is not None) is fits
    assert not scene.told


def test_the_user_is_told_why_a_classifier_cannot_be_linked(scene):
    classifier, assistant, temp = put(scene, "particle_classifier", "ai_assistant", "temp_pass_through")
    assert join(scene, classifier, assistant) is None and "AI Data Assistant" in scene.told[-1]
    assert join(scene, classifier, temp) is not None
    assert join(scene, temp, assistant) is None and "Temp Node" in scene.told[-1]


def test_a_node_takes_one_link_unless_it_can_take_several(scene):
    one, other, plot, chosen = put(scene, "sample_selector", "sample_selector", "box_plot", "particle_filter")
    assert join(scene, one, plot) and join(scene, other, plot) is None
    assert join(scene, one, chosen) and join(scene, other, chosen)
    assert join(scene, one, chosen) is None


def test_links_cannot_make_a_circle(scene):
    first, second, third = put(scene, *["particle_filter"] * 3)
    assert join(scene, first, second) and join(scene, second, third)
    assert join(scene, third, first) is None and join(scene, first, first) is None


def test_temp_nodes_are_looked_through():
    temps, ends = [Step("t1"), Step("t2")], [Step("a"), Step("b"), Step("c")]
    for temp in temps:
        temp.node_type = rules.TEMP
    links = [link(ends[0], temps[0]), link(temps[0], temps[1]), link(temps[1], ends[1]), link(temps[0], ends[2])]
    assert rules.nodes_before(links, temps[1]) == [ends[0]]
    assert set(rules.nodes_after(links, temps[0])) == {ends[1], ends[2]}


# ── The data ───────────────────────────────────────────────────────────


def test_every_node_works_out_its_data_once():
    """Also in a chain that branches, where each node asks the ones before it."""
    top = Step("top")
    left, right = Step("left", [top]), Step("right", [top])
    end = Step("end", [left, right])
    flow.send_all([end, right, left, top], [link(left, end), link(top, left), link(right, end), link(top, right)])
    assert [node.asked for node in (top, left, right)] == [1, 1, 1]
    assert left.got == [["top"]] and sorted(end.got) == [["top", "left"], ["top", "right"]]
    assert top.get_output_data() == ["top"] and top.asked == 2


def test_a_node_without_data_does_not_stop_the_others():
    broken, fine, one, other = Step("broken"), Step("fine"), Step("one"), Step("other")
    broken.get_output_data = lambda: 1 / 0
    flow.send_all([broken, fine, one, other], [link(broken, one), link(fine, other)])
    assert one.got == [None] and other.got == [["fine"]]


def test_no_data_is_sent_while_it_is_held(scene):
    source, plot = put(scene, "sample_selector", "box_plot")
    got = []
    plot.process_data = got.append
    with scene.data_held():
        assert scene.holds_data and join(scene, source, plot)
        assert not got
    scene.flush_data_flow()
    assert len(got) == 1 and not scene.holds_data


def test_a_project_is_taken_as_it_is(scene):
    """Links that are not possible any more stay in an older project."""
    batch, plot = put(scene, "batch_sample_selector", "histogram_plot")
    with scene.restoring():
        assert join(scene, batch, plot)
    assert join(scene, plot, batch) is None


# ── Undo ───────────────────────────────────────────────────────────────


def test_each_step_can_be_undone(scene):
    source, plot = put(scene, "sample_selector", "box_plot")
    join(scene, source, plot)
    scene.delete_node(scene.node_items[plot])
    assert not scene.workflow_links and scene.workflow_nodes == [source]
    scene.undo()
    assert [one.ends() for one in scene.workflow_links] == [(source, "output", plot, "input")]
    scene.delete_link(scene.link_items[scene.workflow_links[0]])
    scene.undo()
    assert len(scene.workflow_links) == 1
    for left in (0, 0, 0):
        scene.undo()
    assert not scene.workflow_links and not scene.workflow_nodes and not scene.node_items


def test_a_temp_node_is_removed_without_losing_the_links(scene):
    source, temp, one, other = put(scene, "sample_selector", "temp_pass_through", "box_plot", "histogram_plot")
    for ends in ((source, temp), (temp, one), (temp, other)):
        assert join(scene, *ends)
    scene.remove_and_reconnect_temp(scene.node_items[temp])
    assert {(link.source_node, link.sink_node) for link in scene.workflow_links} == {(source, one), (source, other)}


# ── The mouse ──────────────────────────────────────────────────────────


def ports(scene, node):
    """The input and the output of a node."""
    found = [item for item in scene.node_items[node].childItems() if isinstance(item, AnchorPoint)]
    return (next((port for port in found if port.is_input is kind), None) for kind in (True, False))


@pytest.mark.parametrize("beside, linked", [(QPointF(30, 20), True), (QPointF(0, 300), False)])
def test_a_link_is_drawn_to_the_port_near_the_mouse(scene, beside, linked):
    source, plot = put(scene, "sample_selector", "box_plot")
    (_, start), (end, _) = ports(scene, source), ports(scene, plot)
    scene._drag.start(start, start.scenePos())
    assert scene._drag.active and end._state == "candidate"
    scene._drag.move(end.scenePos() - beside)
    assert (end._state == "snap") is linked
    scene._drag.finish(end.scenePos() - beside)
    assert not scene._drag.active and end._state == "none"
    assert bool(scene.workflow_links) is linked


def test_links_are_behind_the_nodes(scene):
    source, plot = put(scene, "sample_selector", "box_plot")
    join(scene, source, plot)
    line = next(iter(scene.link_items.values()))
    assert all(line.zValue() < item.zValue() for item in scene.node_items.values())


def test_every_kind_of_node_can_be_put_on_the_canvas_and_copied(scene):
    assert set(NODE_ITEMS) <= set(NODE_KINDS)
    for kind in NODE_KINDS:
        node, item = scene.add_node(NODE_KINDS[kind](None), QPointF(0, 0))
        assert scene.duplicate_node(item).workflow_node.node_type == kind


def test_a_batch_that_changed_is_sent_to_the_sample_nodes(scene, monkeypatch):
    """Results after a new detection, with a Batch Windows node on the canvas."""
    batch, sample = put(scene, "batch_sample_selector", "sample_selector")
    plot, = put(scene, "histogram_plot")
    join(scene, batch, sample)
    join(scene, sample, plot)
    sent, told = [], []
    monkeypatch.setattr(flow, "send_over", sent.append)
    for item in scene.node_items.values():
        if hasattr(item, "_run_calculation_async"):
            monkeypatch.setattr(item, "_run_calculation_async", lambda item=item: item._after_calc(item))
    scene.refresh_sources(None, lambda *left: told.append(left))
    assert [(link.source_node, link.sink_node) for link in sent] == [(batch, sample)]
    assert told[-1] == (0, 2)


def test_a_link_that_is_gone_no_longer_follows_its_nodes(scene, caplog):
    """Neither the one that the mouse drew, nor one that was removed."""
    source, plot = put(scene, "sample_selector", "histogram_plot")
    _, port = ports(scene, source)
    scene._drag.start(port, port.scenePos())
    drawn = scene._drag._link
    scene._drag.finish(QPointF(5000, 5000))
    join(scene, source, plot)
    item, = scene.link_items.values()
    scene.delete_link(item)
    assert drawn.source_anchor is None and item.source_anchor is None and item.sink_anchor is None
    scene.node_items[source].setPos(QPointF(-300, 40))
    assert "already deleted" not in caplog.text


def test_a_note_stays_when_it_is_clicked_and_moved():
    """It vanished at the first click, because only Qt knew it."""
    import gc

    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest

    from results.canvas.notes import StickyNoteItem
    from results.canvas.view import CanvasView
    QApplication.instance() or QApplication([])
    view = CanvasView()
    scene = view.scene
    view.resize(800, 600)
    view.show()
    scene.add_note(QPointF(100, 100))
    gc.collect()
    QApplication.processEvents()

    def notes():
        return [item for item in scene.items() if isinstance(item, StickyNoteItem)]
    place = view.mapFromScene(QPointF(150, 130))
    QTest.mouseClick(view.viewport(), Qt.MouseButton.LeftButton, pos=place)
    gc.collect()
    QApplication.processEvents()
    assert len(notes()) == 1 and notes()[0].isSelected()
    QTest.mousePress(view.viewport(), Qt.MouseButton.LeftButton, pos=place)
    QTest.mouseMove(view.viewport(), place + QPoint(40, 30))
    QTest.mouseRelease(view.viewport(), Qt.MouseButton.LeftButton, pos=place + QPoint(40, 30))
    assert notes()[0].pos().x() > 120
    scene.delete_selected_items()
    assert notes() == [] and scene._notes == []
    scene.add_note(QPointF(0, 0))
    scene.clear_workflow()
    assert scene._notes == []
    view.close()
