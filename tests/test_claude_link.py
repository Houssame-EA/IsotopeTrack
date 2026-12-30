"""The open data for Claude Desktop: what it gets, what the user sees, and what stays here."""
from __future__ import annotations

import base64
import copy
import json
import socket
import threading
import time

import pytest
from PySide6.QtWidgets import QApplication

import results.ai.dialog as D
from results.ai import claude_link as L
from results.ai.claude_chat import AskLine
from results.ai.claude_link import small_pictures
from results.ai.data import Dataset
from results.ai.node import AIAssistantNode
from results.ai.private_names import Names, PrivateDataset, with_real_names
from results.ai.prompts import guide_for_claude
from results.ai.sandbox import execute
from results.ai.synthetic import make_dataset
from results.ai.check_view import CheckedFigure
from results.ai.widgets import OutputBubble
from tools import claude_bridge as B
from tools.claude_desktop import ASK, ENABLED, PRIVATE, SHOWN

REAL = ("River_A", "River_B", "Spiked_C")
FIGURE = """fig, ax = plt.subplots()
m = df.groupby('sample')[col('mass_fg', 'Ti')].median()
ax.bar(list(m.index), m.values, label='Sample 2 and others')
ax.set_title('Ti in Sample 1'); ax.legend()
print(samples)"""


@pytest.fixture(scope="module")
def stream():
    QApplication.instance() or QApplication([])
    return make_dataset(seed=11)[0]


@pytest.fixture
def app(monkeypatch, tmp_path, stream):
    """The link and a node with data, with choices of its own."""
    kept = {ENABLED: False, PRIVATE: True, ASK: True, SHOWN: True}
    where = tmp_path / "claude_link.json"
    monkeypatch.setattr(L, "chosen", kept.__getitem__)
    monkeypatch.setattr(L, "choose", kept.__setitem__)
    monkeypatch.setattr(L, "link_file", lambda: where)
    monkeypatch.setattr(D.AIChatDialog, "_start_autodetect", lambda self: None)
    monkeypatch.setattr(D.AIChatDialog, "_arm_idle_timer", lambda self: None)
    node = AIAssistantNode(None)
    node.process_data(copy.copy(stream))
    link = L.ClaudeLink()
    monkeypatch.setattr(L, "_link", link)
    assert link.start()
    yield Desk(link, node, kept, where)
    link.stop()
    if node.chat_dialog:
        node.chat_dialog.shutdown()
        node.chat_dialog.close()
        node.chat_dialog.deleteLater()
        node.chat_dialog = None
    node.input_data = None


class Desk:
    """What the tests use of the app."""

    def __init__(self, link, node, kept, where):
        self.link, self.node, self.kept, self.where = link, node, kept, where

    @property
    def window(self):
        return self.node.chat_dialog

    def until(self, there, seconds=30):
        end = time.time() + seconds
        while time.time() < end:
            QApplication.processEvents()
            if there():
                return
            time.sleep(0.005)
        raise AssertionError("it did not happen in time")

    def ask(self, tool, **given):
        """Ask without the connection; the answers are added to a list."""
        answers = []
        self.link._ask(tool, given, answers.append)
        return answers

    def wants(self, code="print(1)", purpose="to see"):
        """Ask for an analysis, and wait until the user is asked."""
        answers = self.ask("run_analysis", code=code, purpose=purpose)
        self.until(lambda: isinstance(self.window._claude_line, AskLine))
        return answers

    def click(self, words):
        self.window._claude_line.buttons[words].click()


def words(answer):
    return "\n".join(part["text"] for part in answer["content"] if part["type"] == "text")


def test_over_the_connection(app):
    """As the bridge does it: from another thread, with the secret of the file."""
    given = []
    thread = threading.Thread(target=lambda: given.append(B.ask_app("describe_data", {}, app.where)))
    thread.start()
    app.until(lambda: given)
    assert not given[0]["isError"] and "13,085 particles" in words(given[0]) and app.link.was_asked


def test_without_the_secret_nothing_comes(app):
    link = json.loads(app.where.read_text())
    assert app.where.stat().st_mode & 0o077 == 0
    for sent in (json.dumps({"token": "x", "tool": "describe_data"}), "nothing", json.dumps({"tool": "describe_data"})):
        with socket.create_connection(("127.0.0.1", link["port"]), timeout=5) as one:
            one.sendall(sent.encode() + b"\n")
            one.settimeout(0.02)
            got = []

            def closed():
                try:
                    got.append(one.recv(100))
                except TimeoutError:
                    return False
                except ConnectionError:
                    got.append(b"")
                return True
            app.until(closed, 5)
            assert got == [b""]
    assert not app.link.was_asked and app.window is None


def test_the_file_goes_away_with_the_link(app):
    app.link.stop()
    assert not app.where.exists() and not app.link.is_on
    assert B.ask_app("describe_data", {}, app.where)["isError"]


def test_private_no_real_name_leaves(app):
    [look] = app.ask("describe_data")
    assert "Sample 3" in words(look) and "names of the samples are hidden" in words(look)
    got = app.wants(FIGURE)
    app.click("Run")
    app.until(lambda: got)
    assert "['Sample 1', 'Sample 2', 'Sample 3']" in words(got[0]) and [part["type"] for part in got[0]["content"]] == ["text", "image"]
    assert base64.b64decode(got[0]["content"][1]["data"]).startswith(b"\x89PNG")
    for text in (words(look), words(got[0])):
        assert not any(name in text for name in REAL)


def test_the_user_sees_the_real_names_and_the_project_keeps_nothing(app):
    got = app.wants(FIGURE, "Ti of Sample 1")
    assert "Ti of River_A" in app.window._claude_line.label.text()
    app.click("Run")
    app.until(lambda: got)
    chat = app.window._cur
    [bubble] = [widget.theirs for widget in chat.widgets if isinstance(widget, CheckedFigure)]
    axes = bubble._fig.axes[0]
    bubble._fig.canvas.draw()
    assert axes.get_title(loc="left") + axes.get_title() == "Ti in River_A"
    assert [tick.get_text() for tick in axes.get_xticklabels()] == list(REAL)
    assert axes.get_legend().get_texts()[0].get_text() == "River_B and others"
    [said] = [record["text"] for record in chat.transcript if record["kind"] == "text"]
    assert said == "['River_A', 'River_B', 'Spiked_C']" and any(isinstance(widget, OutputBubble) for widget in chat.widgets)
    assert "<b>Sample 1</b> is River_A" in chat.names_line.label.text()
    assert app.window.saved_chats() == {} and chat.transcript


def test_the_numbers_of_the_local_model_are_not_shown_for_claude(app):
    app.wants(FIGURE, "Ti of Sample 1")
    window = app.window
    window._switch_conversation(window._conversations[0].id)
    window._on_usage(6031, 79)
    assert not window._cur.of_claude and not window._usage.isHidden()
    window._switch_conversation(next(one.id for one in window._conversations if one.of_claude))
    assert window._usage.isHidden()
    window._on_usage(7000, 80)
    assert window._usage.isHidden()
    window._switch_conversation(window._conversations[0].id)
    assert not window._usage.isHidden()


def test_not_private(app):
    app.kept[PRIVATE] = False
    [look] = app.ask("describe_data")
    assert "River_A" in words(look)
    got = app.wants()
    app.click("Run")
    app.until(lambda: got)
    [saved] = app.window.saved_chats()["chats"]
    assert saved["title"] == "Claude Desktop" and any(record["kind"] == "code" for record in saved["records"])


def test_the_user_says_no(app):
    got = app.wants("raise SystemExit")
    app.click("No")
    app.until(lambda: got)
    assert got[0]["isError"] and "did not allow" in words(got[0])


def test_without_asking(app):
    app.kept[ASK] = False
    got = app.ask("run_analysis", code="print(len(df))", purpose="count")
    app.until(lambda: got)
    assert "13085" in words(got[0]) and not got[0]["isError"]


def test_a_ticket_when_the_user_takes_long(app, monkeypatch):
    monkeypatch.setattr(L, "ANSWER_WITHIN", 0.05)
    got = app.wants("print(7 * 6)")
    app.until(lambda: got)
    assert "not clicked Run" in words(got[0]) and "ticket 1" in words(got[0]) and not got[0]["isError"]
    app.click("Run")
    app.until(lambda: app.window._claude_now is None)
    assert "42" in words(app.ask("get_result", ticket=1)[0])
    assert app.ask("get_result", ticket=5)[0]["isError"]


def test_one_after_the_other(app):
    first, second = app.wants("print('one')"), app.ask("run_analysis", code="print('two')", purpose="2")
    app.click("Run")
    app.until(lambda: first)
    app.until(lambda: isinstance(app.window._claude_line, AskLine))
    assert not second
    app.click("Run")
    app.until(lambda: second)
    assert "one" in words(first[0]) and "two" in words(second[0])


def test_stop(app):
    got = app.wants("while True:\n    x = 1")
    app.click("Run")
    app.until(lambda: app.window._working)
    app.window._do_stop()
    app.until(lambda: got)
    assert "stopped" in words(got[0]) and not app.window._working


@pytest.mark.parametrize("end", ["close", "clear", "off", "delete"])
def test_claude_is_told_when_nobody_can_click(app, end):
    got = app.wants()
    if end == "close":
        app.window.close()
    elif end == "clear":
        app.window._clear_chat()
    elif end == "delete":
        app.window._delete_conversation(app.window._cur.id)
    else:
        app.link.stop()
    app.until(lambda: got)
    assert got[0]["isError"] and app.window._claude_now is None
    if end != "off":
        assert not app.ask("describe_data")[0]["isError"]


def test_the_box_for_questions_is_only_away_with_claude(app):
    app.ask("describe_data")
    window = app.window
    assert window._composer.isHidden() and not window._claude_footer.isHidden()
    other = next(chat for chat in window._conversations if not chat.of_claude)
    window._switch_conversation(other.id)
    assert not window._composer.isHidden() and window._claude_footer.isHidden()


def test_other_data_keeps_the_names(app, stream):
    app.ask("describe_data")
    app.node.process_data({**stream, "sample_names": list(reversed(stream["sample_names"]))})
    got = app.wants("print(samples)")
    app.click("Run")
    app.until(lambda: got)
    assert "['Sample 3', 'Sample 2', 'Sample 1']" in words(got[0]) and "opened other data" in words(got[0])


def test_without_data(app):
    app.node.input_data = None
    assert "AI Data Assistant" in words(app.ask("describe_data")[0])


def test_code_cannot_find_a_real_name(stream):
    """In everything that the sandbox gives to code, and in its errors."""
    source, names = Dataset(stream), Names()
    data = PrivateDataset(source, names)
    data.runs()
    looked = execute("print(samples, runs, limits, per_ml_factor, data_context, sample_name, particles[0], particles[:2], data_quality())\n"
                     "print(df.astype(str).head(3000).to_string())", data)
    assert not looked.error and "Sample 1" in looked.text
    for code in ("lod('Ti', 'mass_fg', 'x')", "signal('nope', 'Ti')", "sample_summary()", "col('mass_fg', 'Zz')"):
        looked.text += execute(code, data).error
    looked.text += guide_for_claude(data) + repr(data.data_context)
    assert not any(name in looked.text for name in REAL)
    assert list(source.df["sample"].unique()) == list(REAL)


def test_the_same_numbers_with_and_without_names(stream):
    source, names = Dataset(stream), Names()
    code = "show_table(compare_samples('Ti', 'mass_fg'))"
    hidden, real = execute(code, PrivateDataset(source, names)), execute(code, source)
    assert with_real_names(hidden, names).tables[0]["rows"] == real.tables[0]["rows"]


def test_names():
    names = Names()
    names.add([("Lake", "Lake"), ("Pond", "Pond_1"), ("Pond", "Pond_2"), ("B", "B")])
    assert names.samples() == [("Sample 1", "Lake"), ("Sample 2", "Pond"), ("Sample 3", "B")]
    assert names.run("Pond_2") == "Sample 2 run 2" and names.real_run("Sample 2 run 2") == "Pond_2"
    assert names.show("Sample 2 run 1, Sample 1 and Sample 12") == "Pond_1, Lake and Sample 12"
    assert names.hide("Lake, Lakes, Pond_1, B") == "Sample 1, Lakes, Sample 2 run 1, B"


def test_pictures_fit_into_an_answer():
    import io

    import numpy as np
    from PIL import Image
    noise = io.BytesIO()
    Image.fromarray(np.random.default_rng(1).integers(0, 255, (900, 1200, 3), dtype=np.uint8)).save(noise, "PNG")
    made = small_pictures([noise.getvalue(), noise.getvalue()], room=300_000)
    assert sum(map(len, made)) <= 300_000 and all(picture.startswith(b"\x89PNG") for picture in made)
