"""Questions that wait, Stop, another model or effort in the middle, and models that misbehave."""
import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import QObject, Signal
from PySide6.QtWidgets import QApplication

import results.ai.dialog as D
from results.ai import model_side, streaming
from results.ai.effort import (
    CHECK_PREFIX,
    EFFORTS,
    context_for,
    effort_of,
    room_for_reply,
)
from results.ai.model_menu import EffortButton, ModelButton, ModelFinder, short_name
from results.ai.prompts import alternate, ends_in_code, fit_messages
from results.ai.queue_panel import EXPLORE, QueuePanel, Waiting
from results.ai.streaming import StreamWorker
from results.ai.synthetic import make_dataset
from results.ai.widgets import NoticeBubble
from tests.test_ai_dialog import ScriptedWorker, _of, _pump, dialog  # noqa: F401

COUNT = "Counting.\n```python\nprint(len(df))\n```"


class HeldWorker(QObject):
    """A model that answers only when the test says so."""

    token_received = Signal(str)
    stream_done = Signal(str)
    error_occurred = Signal(str)
    stats_update = Signal(int, float)
    usage_update = Signal(int, int)
    made = []

    def __init__(self, backend, messages, system, cfg, attachments=None):
        super().__init__()
        self.backend, self.messages, self.cfg, self.attachments = backend, messages, cfg, attachments
        self.stopped = False
        HeldWorker.made.append(self)

    def start(self):
        """Wait."""

    def isFinished(self):
        """Always finished."""
        return True

    def stop(self):
        """Remember it."""
        self.stopped = True


def events(count=5):
    for _ in range(count):
        QApplication.processEvents()


def until(ready, timeout=20.0):
    end = time.time() + timeout
    while not ready():
        assert time.time() < end, "it did not happen in time"
        events(1)
        time.sleep(0.003)


@pytest.fixture
def held(dialog, monkeypatch):  # noqa: F811
    HeldWorker.made = []
    monkeypatch.setattr(D, "StreamWorker", HeldWorker)
    return dialog


def ask(window, text):
    window._input.setText(text)
    window._send()


def test_a_question_waits_until_the_one_before_is_done(held):
    ask(held, "First?")
    ask(held, "Second?")
    ask(held, "Third?")
    assert held._input.isEnabled() and held._input.text() == ""
    assert len(HeldWorker.made) == 1 and [one.text for one in held._queue.waiting] == ["Second?", "Third?"]
    assert held._queue.isVisibleTo(held) and held._queue.title.text() == "Next  ·  2 questions"
    HeldWorker.made[0].stream_done.emit("It is a method.")
    until(lambda: len(HeldWorker.made) == 2)
    assert HeldWorker.made[1].messages[-1]["content"] == "Second?"
    assert [message["role"] for message in HeldWorker.made[1].messages] == ["user", "assistant", "user"]
    HeldWorker.made[1].stream_done.emit("Yes.")
    until(lambda: len(HeldWorker.made) == 3)
    HeldWorker.made[2].stream_done.emit("Not at all.")
    until(lambda: not held._working)
    assert not held._queue.isVisibleTo(held) and held._stop.isHidden()


def test_stop_keeps_the_line_but_does_not_ask_it(held):
    ask(held, "First?")
    ask(held, "Second?")
    HeldWorker.made[0].token_received.emit("Half an ans")
    held._do_stop()
    events()
    assert HeldWorker.made[0].stopped and len(HeldWorker.made) == 1 and not held._working
    assert held._queue.is_held and held._queue.title.text().startswith("Paused")
    assert held._history[-1] == {"role": "assistant", "content": "Half an ans\n\n[Stopped by the user]"}
    ask(held, "Another one?")
    assert HeldWorker.made[1].messages[-1]["content"] == "Another one?", "a new question goes first"
    HeldWorker.made[1].stream_done.emit("Fine.")
    until(lambda: not held._working)
    events()
    assert len(HeldWorker.made) == 2, "the line is still held"
    held._queue.go_on.click()
    until(lambda: len(HeldWorker.made) == 3)
    assert HeldWorker.made[2].messages[-1]["content"] == "Second?"


def test_an_error_holds_the_line_and_gives_the_question_back(held):
    ask(held, "First?")
    ask(held, "Second?")
    HeldWorker.made[0].error_occurred.emit("Cannot connect to Ollama")
    events()
    assert len(HeldWorker.made) == 1 and held._queue.is_held and not held._working
    assert held._input.text() == "First?" and held._history == []
    assert "Cannot connect" in _of(held, NoticeBubble)[-1]._lbl.text()


def test_a_waiting_question_can_be_changed_or_removed(held):
    ask(held, "First?")
    ask(held, "Second?")
    held._explore()
    assert [one.kind for one in held._queue.waiting] == ["ask", EXPLORE]
    held._queue._edit(held._queue.waiting[0])
    assert held._input.text() == "Second?" and len(held._queue.waiting) == 1
    held._queue.clear_button.click()
    assert held._queue.waiting == [] and held._working


def test_a_click_on_a_question_keeps_what_is_written(held):
    held._input.setText("half written")
    held._ask("Is Ti bigger?")
    assert HeldWorker.made[0].messages[-1]["content"] == "Is Ti bigger?" and held._input.text() == "half written"


def test_another_model_and_effort_begin_with_the_next_question(held, monkeypatch):
    freed = []
    monkeypatch.setattr(model_side, "unload_ollama_model", lambda model, *_a, **_k: freed.append(model))
    ask(held, "First?")
    held._pick_model({"backend": "ollama", "model": "other:9b", "bytes": 0, "context": 20000})
    held._pick_effort("High")
    assert held._cfg["model"] == "scripted" and "(next)" in held._model_pick.text()
    assert held._effort_pick.text().startswith("High")
    ask(held, "Second?")
    HeldWorker.made[0].stream_done.emit("Fine.")
    until(lambda: len(HeldWorker.made) == 2)
    cfg = HeldWorker.made[1].cfg
    assert cfg["model"] == "other:9b" and cfg["thinking"] and cfg["num_ctx"] == 16384
    assert not HeldWorker.made[0].cfg["thinking"]
    until(lambda: freed == ["scripted"])
    assert "(next)" not in held._model_pick.text()


def test_other_data_arrive_after_the_answer(held):
    before, other = held._ds, make_dataset(seed=5)[0]
    ask(held, "First?")
    held.update_data_context(other)
    assert held._ds is before
    HeldWorker.made[0].stream_done.emit("Fine.")
    until(lambda: held._ds is not before)
    assert held.current_data is other


def test_the_buttons_of_the_sidebar_do_not_move_a_running_answer(held):
    ask(held, "First?")
    held._new_conversation()
    assert len(held._conversations) == 1
    held._clear_chat()
    events()
    assert HeldWorker.made[0].stopped and held._history == [] and not held._working
    assert held._middle.currentWidget() is held._start


def test_stop_while_a_model_loads(held, monkeypatch):
    class Program:
        returncode = None

        def poll(self):
            return self.returncode

    program = Program()
    monkeypatch.setattr(model_side, "mlx_model_folder", lambda model: "/m")
    monkeypatch.setattr(model_side, "fetch_openai_models", lambda host, timeout=0: ([], False, ""))
    monkeypatch.setattr(model_side, "mlx_server_command", lambda model, port: ["x"])
    monkeypatch.setattr(model_side.subprocess, "Popen", lambda *a, **k: program)
    monkeypatch.setattr(model_side, "register_launched_server", lambda proc: None)
    ended = threading.Event()
    monkeypatch.setattr(D, "shutdown_launched_servers", lambda: ended.set())
    held._cfg.update(backend="mlx", model="/m")
    ask(held, "First?")
    assert held._working and "Loading" in held._tlbl.text()
    held._do_stop()
    assert not held._working and held._input.text() == "First?" and ended.wait(5)
    held._send()
    assert held._loading is not None, "it can be asked again after Stop"
    program.returncode = 1
    held._loading["told"].write(b"Traceback\nMemoryError: too large\n")
    held._poll_loading()
    events()
    assert not held._working and held._input.text() == "First?"
    assert "MemoryError: too large" in _of(held, NoticeBubble)[-1]._lbl.text()


def test_code_that_was_cut_is_asked_again(held):
    ask(held, "First?")
    HeldWorker.made[0].truncated = True
    HeldWorker.made[0].stream_done.emit("Now.\n```python\nprint(1")
    events()
    assert len(HeldWorker.made) == 2 and "too long" in HeldWorker.made[1].messages[-1]["content"]
    assert ends_in_code("a ```python\nb") and not ends_in_code("a ```python\nb\n```")


def test_a_model_that_only_thinks_answers_without_thinking(held):
    held._cfg["effort"] = "High"
    ask(held, "First?")
    HeldWorker.made[0].only_thought = True
    HeldWorker.made[0].error_occurred.emit("no answer")
    assert HeldWorker.made[0].cfg["thinking"] and not HeldWorker.made[1].cfg["thinking"]
    HeldWorker.made[1].stream_done.emit("Fine.")
    until(lambda: not held._working)
    assert held._history[-1]["content"] == "Fine."


def test_extra_effort_checks_the_answer_once(dialog):  # noqa: F811
    dialog._cfg["effort"] = "Extra"
    ScriptedWorker.script += [COUNT, "The dataset holds many particles.", "Another way.\n```python\nprint(df.shape[0])\n```",
                              "The second test agrees."]
    ask(dialog, "How many particles?")
    _pump(dialog)
    assert not ScriptedWorker.script and dialog._history[-1]["content"] == "The second test agrees."
    assert sum(message["content"].startswith(CHECK_PREFIX) for message in dialog._history) == 1


def test_what_an_effort_means():
    assert effort_of({}).name == "Medium" and list(EFFORTS) == ["Low", "Medium", "High", "Extra"]
    assert context_for({"num_ctx": 8192}) == 8192 and context_for({"num_ctx": 8192, "effort": "Extra"}) == 32768
    assert context_for({"effort": "Extra", "model_ctx": 8192}) == 8192 and context_for({"num_ctx": "x"}) == 8192
    assert room_for_reply({"num_ctx": 8192}, 2048) == 2048
    assert room_for_reply({"effort": "High"}, 4096) == 8192


def test_the_user_and_the_model_take_turns():
    def said(role, content):
        return {"role": role, "content": content}
    assert alternate([said("assistant", "a"), said("user", "b"), said("user", "c"), said("assistant", "d")]) == [
        said("user", "b\n\nc"), said("assistant", "d")]
    long = [said("user" if place % 2 == 0 else "assistant", "word " * 300) for place in range(20)]
    kept = alternate(fit_messages(long + [said("user", "now")], "system", 4096))
    assert kept[0]["role"] == "user" and kept[-1]["content"] == "now" and len(kept) < 20


def test_the_line_shows_some_and_counts_the_rest():
    QApplication.instance() or QApplication([])
    panel = QueuePanel()
    for number in range(6):
        panel.add(Waiting(f"Question {number}"))
    assert panel._rows.count() == 4 and "6 questions, 2 not shown" in panel.title.text()
    assert Waiting("", [{"name": "a.pdf"}]).title == "a.pdf" and Waiting("", kind=EXPLORE).title == "Explore: the whole dataset"
    panel.deleteLater()


def test_the_menus_show_and_choose(monkeypatch):
    QApplication.instance() or QApplication([])
    finder = ModelFinder()
    button, chosen = ModelButton(finder), []
    button.chosen.connect(chosen.append)
    button.show_cfg({"backend": "mlx", "model": "/models/Qwen-4bit/"})
    assert button.text().startswith("Qwen-4bit") and short_name("a/b") == "b"
    models = [{"backend": "ollama", "model": "llama:8b", "bytes": 5 * 10 ** 9, "context": 8192},
              {"backend": "mlx", "model": "/models/Qwen-4bit/", "bytes": 0, "context": 0}]
    finder.found.emit(models)
    actions = {action.text().split("   ")[0]: action for action in button.menu().actions() if action.text()}
    assert not actions["MLX"].isEnabled() and actions["Qwen-4bit"].isChecked() and not actions["llama:8b"].isChecked()
    actions["llama:8b"].trigger()
    assert chosen == [models[0]]
    effort, names = EffortButton(), []
    effort.chosen.connect(names.append)
    effort._actions["Extra"].trigger()
    assert names == ["Extra"]
    for widget in (button, effort):
        widget.deleteLater()


class Server(BaseHTTPRequestHandler):
    """An Ollama that sends what the test wants, one line after the other."""

    chunks, pause = [], 0.0

    def log_message(self, *args):
        """Keep test output quiet."""

    def do_POST(self):
        """Send the chunks."""
        self.rfile.read(int(self.headers.get("Content-Length", 0)))
        self.send_response(200)
        self.end_headers()
        try:
            for chunk in Server.chunks:
                self.wfile.write((chunk + "\n").encode())
                self.wfile.flush()
                time.sleep(Server.pause)
        except OSError:
            return


@pytest.fixture
def server(monkeypatch):
    Server.chunks, Server.pause = [], 0.0
    running = ThreadingHTTPServer(("127.0.0.1", 0), Server)
    threading.Thread(target=running.serve_forever, daemon=True).start()
    monkeypatch.setattr(streaming, "OLLAMA_BASE", f"http://127.0.0.1:{running.server_address[1]}")
    yield f"http://127.0.0.1:{running.server_address[1]}"
    running.shutdown()
    running.server_close()


def answer_of(backend, cfg):
    QApplication.instance() or QApplication([])
    worker, done, errors = StreamWorker(backend, [{"role": "user", "content": "hi"}], "sys", cfg), [], []
    worker.stream_done.connect(done.append)
    worker.error_occurred.connect(errors.append)
    worker.run()
    return worker, done, errors


def test_a_reply_that_is_only_thinking_says_so(server):
    Server.chunks = [json.dumps({"message": {"thinking": "x" * 500}}), json.dumps({"done": True, "done_reason": "length"})]
    worker, done, errors = answer_of("ollama", {"model": "m"})
    assert worker.only_thought and done == [] and "lower effort" in errors[0]


def test_an_error_in_the_stream_is_told(server):
    Server.chunks = ['data: {"choices": [{"delta": {"content": "a"}}]}', 'data: {"error": {"message": "out of memory"}}']
    _, done, errors = answer_of("custom", {"custom_base_url": f"{server}/v1", "model": "m"})
    assert done == [] and errors == ["out of memory"]


def test_the_chosen_mlx_model_is_asked_and_not_the_running_one(monkeypatch):
    monkeypatch.setattr(streaming, "fetch_openai_models", lambda host, timeout=4: (["running"], True, ""))
    monkeypatch.setattr(streaming, "mlx_model_folder", lambda model: "/m/new" if model == "/m/new" else "")
    QApplication.instance() or QApplication([])
    asked = [StreamWorker("mlx", [], "s", {"model": model})._mlx_request()[1]["model"] for model in ("/m/new", "gone")]
    assert asked == ["/m/new", "running"]


def test_nothing_of_a_stopped_answer_lands_in_the_next(dialog, server, monkeypatch):  # noqa: F811
    """With a real model thread: Stop in the middle, then ask again at once, ten times."""
    monkeypatch.setattr(D, "StreamWorker", StreamWorker)
    for turn in range(10):
        Server.chunks = [json.dumps({"message": {"content": f"old{turn} "}})] * 400
        Server.pause = 0.0005
        ask(dialog, "First?")
        until(lambda: dialog._sb is not None and "old" in dialog._sb.text())
        dialog._do_stop()
        Server.chunks = [json.dumps({"message": {"content": f"New{turn}."}}), json.dumps({"done": True})]
        ask(dialog, "Second?")
        until(lambda: not dialog._working)
        assert dialog._history[-1]["content"] == f"New{turn}."
