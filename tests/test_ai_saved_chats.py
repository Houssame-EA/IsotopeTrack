"""The conversations of the AI assistant in a project, and its figures in the Figure Builder."""
from __future__ import annotations

import io
import pickle
import time
from types import SimpleNamespace

import pytest
from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtCore import QPointF
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QApplication

import results.ai.dialog as D
from results.ai import saved_chats
from results.ai.check_view import CheckedFigure
from results.ai.node import AIAssistantNode
from results.ai.report import build_html
from results.ai.saved_chats import (
    items_of,
    ledger_of,
    pack_chats,
    pack_figure,
    parts_of,
    plain,
    unpack_chats,
    unpack_figure,
)
from results.ai.synthetic import make_dataset
from results.ai.to_builder import choices
from results.ai.widgets import (
    CodeBubble,
    ExplorationBubble,
    FigureBubble,
    InteractiveTableBubble,
    NoticeBubble,
    TextBubble,
)
from results.canvas.scene import CanvasScene
from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.core.drawn import shape_of
from results.figure_builder.core.images import picture_panel
from results.figure_builder.ui.clipboard import copied_images
from tests.test_ai_dialog import ScriptedWorker, _of, _pump, dialog  # noqa: F401

DRAW = ("Fe by sample.\n```python\nfig, ax = plt.subplots(figsize=(6, 4))\nax.hist(np.log10(df[col('counts', 'Fe')].dropna()), bins=20)\n"
        "ax.set_xlabel('log10 Fe (counts)')\nax.set_ylabel('Particles')\nax.set_title('Iron')\n"
        "show_table(df.groupby('sample').size().reset_index(name='n'), 'Particles')\n```")


def events(seconds=0.3):
    end = time.time() + seconds
    while time.time() < end:
        QApplication.processEvents()


def ask(dialog, question, *replies):  # noqa: F811
    ScriptedWorker.script = list(replies)
    dialog._input.setText(question)
    dialog._send()
    _pump(dialog)


def opened(saved):
    """A window of a node that a project brought back."""
    node = AIAssistantNode(None)
    node.saved_chats = pickle.loads(pickle.dumps(saved))
    node.process_data(make_dataset()[0])
    node.configure(None)
    node.chat_dialog._cfg.update(model="test", backend="ollama")
    events()
    return node


def test_a_conversation_comes_back_as_it_was(dialog):  # noqa: F811
    ask(dialog, "How is the iron?", DRAW, "The iron is spread widely.")
    dialog._new_conversation()
    ask(dialog, "What is a detection limit?", "The smallest signal that counts as a particle.")
    dialog._new_conversation()
    dialog._switch_conversation(dialog._conversations[0].id)
    before = [type(widget) for widget in dialog._widgets]
    saved = dialog.saved_chats()
    assert [chat["title"] for chat in saved["chats"]] == ["How is the iron?", "What is a detection limit?"]
    node = opened(saved)
    again = node.chat_dialog
    try:
        assert [chat.title for chat in again._conversations] == ["How is the iron?", "What is a detection limit?"]
        assert again._current_idx == 0 and len(again._conv_items) == 2
        shown = [type(widget) for widget in again._widgets]
        for kind in (InteractiveTableBubble, CheckedFigure, CodeBubble):
            assert shown.count(kind) == before.count(kind) == 1
        [figure], [first] = _of(again, CheckedFigure), _of(dialog, CheckedFigure)
        assert figure.theirs._fig is not None and figure.theirs._title == "Iron"
        assert figure.line.label.text() == first.line.label.text() and (figure.ours is None) == (first.ours is None)
        assert again._history[:-1] == dialog._conversations[0].history[:-1]
        assert not again._conversations[1].widgets and again._conversations[1].waiting
        again._switch_conversation(again._conversations[1].id)
        events()
        assert len(_of(again, TextBubble)) == 2 and not again._conversations[1].waiting
        assert "detection limit" in build_html("Report", again._cur.transcript)
        assert node.saved_chats["chats"][0]["records"] == saved["chats"][0]["records"]
    finally:
        again.shutdown()
        again.close()


def test_a_question_can_follow_in_a_conversation_of_a_project(dialog, monkeypatch):  # noqa: F811
    ask(dialog, "How is the iron?", DRAW, "The iron is spread widely.")
    node = opened(dialog.saved_chats())
    again = node.chat_dialog
    try:
        ask(again, "And in one word?", "Wide.")
        sent = [message["content"] for message in ScriptedWorker.requests[-1].msgs]
        assert any("spread widely" in text for text in sent) and "one word" in sent[-1]
        kinds = [record["kind"] for record in again._cur.transcript]
        assert kinds.count("user") == 2 and kinds[-1] == "assistant"
        assert isinstance(again._widgets[-1], (TextBubble, D.StreamBubble))
    finally:
        again.shutdown()
        again.close()


def test_the_window_need_not_be_opened_to_keep_the_conversations():
    node = AIAssistantNode(None)
    assert node.saved_chats == {}
    node.saved_chats = {"version": 1, "current": 0, "chats": [{"title": "a", "history": [], "records": []}]}
    assert node.saved_chats["chats"][0]["title"] == "a"


def test_the_project_file_keeps_them_and_a_copy_of_the_node_does_not(monkeypatch):
    from save_export.project_manager import ProjectManager
    QApplication.instance() or QApplication([])
    manager = ProjectManager.__new__(ProjectManager)
    node = AIAssistantNode(None)
    node.saved_chats = {"version": 1, "current": 0, "chats": [{"title": "a", "history": [], "records": []}]}
    data = {}
    manager._serialize_node_config(node, data)
    other = AIAssistantNode(None)
    manager._deserialize_node_config(other, data)
    assert other.saved_chats == node.saved_chats
    scene = CanvasScene()
    _, item = scene.add_node(node, QPointF(0, 0))
    assert scene.duplicate_node(item).workflow_node.saved_chats == {}


def test_only_plain_values_go_in_a_project():
    import numpy as np
    odd = {"a": np.float64(1.5), "b": (np.int64(2), {"c": Figure}), 3: b"x", "d": None}
    kept = plain(odd)
    assert kept["a"] == 1.5 and type(kept["a"]) is float and kept["b"][0] == 2 and kept["3"] == b"x"
    assert type(kept["b"][1]["c"]) is str


@pytest.mark.parametrize("saved", [None, {}, [], {"chats": 3}, {"chats": [1, {"title": "x"}]},
                                   {"chats": [{"records": [{"kind": "user", "text": "hi"}, 4],
                                               "history": [{"role": "system", "content": "x"}, 1]}], "current": 9}])
def test_a_broken_entry_does_not_stop_the_window(saved):
    chats, current = unpack_chats(saved)
    assert current == 0 and all(chat["history"] == [] for chat in chats)


def test_a_damaged_part_is_told_and_the_rest_is_shown():
    QApplication.instance() or QApplication([])
    node = opened({"version": 1, "current": 0, "chats": [{"title": "t", "history": [], "records": [
        {"kind": "user", "text": "hi", "files": 5}, {"kind": "assistant", "text": "hello"}]}]})
    try:
        kinds = [type(widget) for widget in node.chat_dialog._widgets]
        assert kinds == [NoticeBubble, TextBubble]
    finally:
        node.chat_dialog.close()


def a_figure():
    figure = Figure(figsize=(6, 4))
    FigureCanvasAgg(figure)
    figure.add_subplot().plot([1, 2, 3])
    return figure


def test_a_figure_is_kept_as_a_figure_or_as_a_picture(monkeypatch):
    QApplication.instance() or QApplication([])
    from results.ai.figures import render_png
    figure = a_figure()
    again = unpack_figure(pack_figure(figure))
    assert render_png(again) == render_png(figure)
    assert unpack_figure(b"nonsense") is None and unpack_figure(None) is None
    monkeypatch.setattr(saved_chats, "MOST_BYTES", 10)
    assert pack_figure(figure) is None
    figure.unfit = lambda: None
    assert pack_figure(figure) is None
    bubble = FigureBubble(None, "Old", png=render_png(figure))
    assert not bubble._pix.isNull() and bubble._btns[0].isHidden() and bubble.panels()[0]["image"]["size"] == pytest.approx([6.0, 4.0], rel=0.2)
    bubble.apply_theme()


def test_an_exploration_comes_back_with_its_steps_and_findings():
    QApplication.instance() or QApplication([])
    records = [{"kind": "user", "text": "Explore: Fe", "explore": True},
               {"kind": "code", "text": "1", "step": 1, "why": "first"}, {"kind": "text", "text": "one"},
               {"kind": "code", "text": "2", "step": 3, "why": "then"}, {"kind": "text", "text": "two"},
               {"kind": "exploration", "question": "Fe", "summary": "Done well.", "findings": "1. x", "plan": ["a", "b"],
                "items": [{"claim": "Fe differs", "p": 0.001, "turn": 1}]},
               {"kind": "notice", "text": "careful", "level": "warn"}, {"kind": "user", "text": "next"}]
    assert [len(others) for _, others in parts_of(records)] == [5, 0, 0]
    node = opened({"version": 1, "current": 0, "chats": [{"title": "t", "history": [], "records": records}]})
    try:
        panel = _of(node.chat_dialog, ExplorationBubble)[0]
        assert panel._steps == 2 and panel._summary == "Done well." and panel._plan == ["a", "b"]
        assert items_of(panel._ledger)[0]["claim"] == "Fe differs" and panel._badge.text() == "Done"
    finally:
        node.chat_dialog.close()


def test_the_findings_keep_their_numbers():
    items = [{"claim": "a", "n": 5.0, "p": 0.01, "effect": 2.0, "evidence": "e", "turn": 2}, {"claim": "b", "turn": 4}]
    again = items_of(ledger_of(items))
    assert again[0] == items[0] and again[1]["claim"] == "b" and "p" not in again[1]


def test_answers_and_removed_conversations_ask_to_save_the_project(dialog):  # noqa: F811
    window = dialog.parent_window = SimpleNamespace(unsaved_changes=False)
    ask(dialog, "Why?", "Because.")
    assert window.unsaved_changes
    window.unsaved_changes = False
    dialog._clear_chat()
    assert window.unsaved_changes and dialog.saved_chats() == {}


def test_an_empty_conversation_is_not_kept():
    empty = SimpleNamespace(title="New chat", history=[], transcript=[])
    full = SimpleNamespace(title="a", history=[], transcript=[{"kind": "user", "text": "x"}])
    assert pack_chats([empty]) == {} and pack_chats([empty, full], 1)["current"] == 0


# ── Figure Builder ─────────────────────────────────────────────────────


@pytest.fixture
def on_canvas(monkeypatch):
    """An AI node with data on a canvas, fed by a Single Sample node, and a figure in its window."""
    QApplication.instance() or QApplication([])
    monkeypatch.setattr(D.AIChatDialog, "_start_autodetect", lambda self: None)
    from results.canvas.kinds import NODE_KINDS
    scene = CanvasScene()
    source = NODE_KINDS["multiple_sample_selector"](None)
    scene.add_node(source, QPointF(0, 0))
    node = AIAssistantNode(None)
    scene.add_node(node, QPointF(300, 0))
    with scene.restoring():
        assert scene.add_link(source, "output", node, "input")
    node.configure(None)
    window = node.chat_dialog
    bubble = window._add_widget(FigureBubble(a_figure(), "Lines"))
    yield scene, node, window, bubble
    for other in scene.workflow_nodes:
        if getattr(other, "_figure_dialog", None) is not None:
            from results.canvas.figure_windows import close_for_good
            close_for_good(other._figure_dialog)
    window.shutdown()
    window.close()


def test_a_figure_goes_to_a_new_figure_builder(on_canvas):
    scene, node, window, bubble = on_canvas
    bubble._btns[3].click()
    builder = next(other for other in scene.workflow_nodes if other.node_type == "figure_builder")
    assert bubble._btns[3].text() == "✓ Sent"
    panel, = builder.config["panels"]
    assert panel["drawn"]["size"] == [6.0, 4.0] and panel["rect"] == [0.0, 0.0, 1.0, 1.0]
    assert [builder.config["figure"]["width"], builder.config["figure"]["height"]] == [6.0, 4.0]
    links = [link.ends() for link in scene.workflow_links if link.sink_node is builder]
    assert len(links) == 1 and links[0][0] is scene.workflow_nodes[0]
    assert builder.position.y() > node.position.y() and builder._figure_dialog.isVisible()


def test_a_second_figure_joins_the_page_that_is_chosen(on_canvas, monkeypatch):
    scene, node, window, bubble = on_canvas
    bubble._btns[3].click()
    offered = []
    monkeypatch.setattr(window, "_ask_builder", lambda there, _: offered.extend(choices(there)) or 0)
    bubble._to_builder()
    builders = [other for other in scene.workflow_nodes if other.node_type == "figure_builder"]
    assert len(builders) == 1 and len(builders[0].config["panels"]) == 2 and len(offered) == 2
    first, second = (panel["rect"] for panel in builders[0].config["panels"])
    assert first[1] + first[3] <= second[1] + 1e-6 and builders[0].config["figure"]["height"] == pytest.approx(
        2 * 4.0, abs=0.01)
    monkeypatch.setattr(window, "_ask_builder", lambda *_: None)
    bubble._to_builder()
    assert len(builders[0].config["panels"]) == 2


def test_a_copied_figure_can_be_pasted_in_the_figure_builder(on_canvas):
    bubble = on_canvas[3]
    bubble._copy_image()
    panel, = copied_images()
    assert shape_of(panel) == 1.5 and QApplication.clipboard().mimeData().hasImage()


def test_a_picture_is_drawn_in_its_own_shape():
    from results.ai.figures import render_png
    spec = E.default_spec()
    spec["panels"] = [E.make_panel(**picture_panel(render_png(a_figure(), dpi=150), 150), rect=[0, 0, 1, 1])]
    spec["panels"][0]["title"] = "From the assistant"
    figure = Figure()
    FigureCanvasAgg(figure)
    report = E.render(figure, spec, ParticleTable.from_input(None, "Counts"))
    ax = report.artists[spec["panels"][0]["id"]]["ax"]
    figure.savefig(io.BytesIO(), format="pdf")
    assert not report.errors and not ax.axison and ax.get_aspect() == 1.0 and len(ax.images) == 1


def test_a_new_conversation_has_the_background_of_the_theme(dialog):  # noqa: F811
    dialog._new_conversation()
    first, second = (chat.cw.styleSheet() for chat in dialog._conversations)
    assert first == second and "background" in second


def test_a_window_without_a_canvas_says_so(dialog):  # noqa: F811
    bubble = dialog._add_widget(FigureBubble(a_figure(), "Lines"))
    bubble._to_builder()
    assert "Results Canvas" in dialog._widgets[-1]._text and bubble._btns[3].text() != "✓ Sent"
    assert isinstance(bubble._pix, QPixmap)


def test_a_saved_figure_is_drawn_when_it_is_on_screen():
    app = QApplication.instance() or QApplication([])
    from results.ai.figures import render_png
    figure = a_figure()
    bubble = FigureBubble(figure, "Lines", png=render_png(figure), later=True)
    small = bubble._pix.width()
    bubble._draw_waiting()
    assert bubble._later and bubble._pix.width() == small
    bubble.resize(800, 600)
    bubble.show()
    events(0.5)
    assert not bubble._later and bubble._pix.width() > 1.5 * small
    bubble.close()
    app.processEvents()
