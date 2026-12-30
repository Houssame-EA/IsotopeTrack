"""The open data for Claude Desktop: takes its questions, and gives them to the AI window.

Claude Desktop starts :mod:`tools.claude_bridge`, which connects here for each question. The connection is only for
this computer, on a port that the system chooses, and a question without the secret of :func:`~tools.claude_bridge.link_file`
is not answered. Only the user of the computer can read that file.

A question must be answered within a minute or two, or Claude Desktop gives it up. So an analysis that waits for a
click of the user, or that takes long, is answered with a ticket after :data:`ANSWER_WITHIN` seconds, and Claude asks for the
result later.
"""

from __future__ import annotations

import base64
import hmac
import io
import json
import logging
import os
import secrets
import socketserver
import tempfile
import threading
from dataclasses import dataclass, field
from pathlib import Path

import shiboken6
from PySide6.QtCore import QCoreApplication, QObject, Qt, QTimer, Signal

from tools.claude_bridge import NOT_OPEN, link_file, text_result
from tools.claude_desktop import ASK, ENABLED, PRIVATE, SHOWN, choose, chosen

_itk_log = logging.getLogger("IsotopeTrack.results.ai.claude_link")

ANSWER_WITHIN = 40.0
"""Seconds until an analysis that is not done is answered with a ticket."""

LONGEST_QUESTION = 2_000_000
"""Bytes of a question. A longer one is not read."""

READ_WITHIN = 5.0
"""Seconds that a question may need to come in."""

GIVE_UP = 85.0
"""Seconds after which nobody waits for an answer any more."""

PICTURE_BYTES = 650_000
"""All pictures of an answer together. Claude Desktop does not take an answer of more than 1 MB."""

MOST_TEXT = 12_000
MOST_ROWS = 40
KEPT = 20
"""Results that are kept until Claude asks for them."""

NO_DATA = ("No data is ready for you in IsotopeTrack. Ask the user to put an \"AI Data Assistant\" node on the results canvas and to "
           "connect a sample to it.")

ASKING, RUNNING, DONE, REFUSED = "asking", "running", "done", "refused"


@dataclass
class Job:
    """An analysis that Claude asked for.

    Attributes:
        ticket (int): Its number.
        code (str): The code.
        purpose (str): What it finds out, in the words of Claude.
        state (str): :data:`ASKING`, :data:`RUNNING`, :data:`DONE` or :data:`REFUSED`.
        answer (dict): What Claude gets, once it is there.
        waiting (list[Callable]): Those who want to know when it is.
    """

    ticket: int
    code: str
    purpose: str
    state: str = ASKING
    answer: dict | None = None
    waiting: list = field(default_factory=list)

    def end(self, state, answer):
        """Keep the answer, and tell those who wait."""
        self.state, self.answer = state, answer
        waiting, self.waiting = self.waiting, []
        for tell in waiting:
            tell()


def small_pictures(pictures, room=PICTURE_BYTES) -> list[bytes]:
    """Pictures that are together not larger than an answer can be.

    Args:
        pictures (list[bytes]): PNG files.
        room (int): Bytes for all of them.
    """
    from PIL import Image
    made = []
    for place, picture in enumerate(pictures):
        share = (room - sum(map(len, made))) // (len(pictures) - place)
        while len(picture) > share:
            with Image.open(io.BytesIO(picture)) as image:
                if min(image.size) < 200:
                    break
                factor = max(0.4, min(0.9, (share / len(picture)) ** 0.5))
                smaller = image.convert("RGB").resize([max(1, int(side * factor)) for side in image.size], Image.Resampling.LANCZOS)
            kept = io.BytesIO()
            smaller.save(kept, "PNG", optimize=True)
            picture = kept.getvalue()
        made.append(picture)
    return made


def answer_of(result, names=None) -> dict:
    """What Claude gets of a result: the text, short tables and the pictures.

    Args:
        result (ExecResult): What the code gave.
        names (Names): Puts "Sample 1" in place of a real name that is still there.
    """
    from results.ai.sandbox import result_digest
    text = result_digest(result, max_rows=MOST_ROWS, max_text=MOST_TEXT)
    content = [{"type": "text", "text": names.hide(text) if names else text}]
    content += [{"type": "image", "data": base64.b64encode(picture).decode("ascii"), "mimeType": "image/png"}
                for picture in small_pictures([figure["png"] for figure in result.figures if figure.get("png")])]
    return {"content": content, "isError": bool(result.error)}


class Question:
    """A question that came in; its connection waits in a thread of its own.

    Args:
        tool (str): One of :data:`tools.claude_bridge.TOOLS`.
        given (dict): What Claude gave with it.
    """

    def __init__(self, tool, given):
        self.tool, self.given = tool, given
        self._answer, self._there = None, threading.Event()

    def answer(self, result):
        """Give the answer; only the first one counts."""
        if not self._there.is_set():
            self._answer = result
            self._there.set()

    def wait(self) -> dict:
        """The answer, once it is there."""
        self._there.wait(GIVE_UP)
        return self._answer or text_result("IsotopeTrack is busy and did not answer in time. Try again.", failed=True)


class _Connection(socketserver.StreamRequestHandler):
    """One question. Without the secret there is no answer, and the app does not hear of it."""

    timeout = READ_WITHIN

    def handle(self):
        """Read the question, hand it over, and write the answer."""
        try:
            line = self.rfile.readline(LONGEST_QUESTION)
            asked = json.loads(line)
            if not hmac.compare_digest(str(asked["token"]).encode(), self.server.secret.encode()):
                return
            given = asked.get("arguments")
            question = Question(str(asked["tool"]), given if isinstance(given, dict) else {})
        except (OSError, ValueError, KeyError, TypeError):
            return
        self.server.hand_over(question)
        try:
            self.wfile.write(json.dumps(question.wait()).encode("utf-8") + b"\n")
        except OSError:
            _itk_log.debug("Claude Desktop did not wait for the answer")


class _Server(socketserver.ThreadingTCPServer):
    """Listens on this computer only."""

    daemon_threads = True
    block_on_close = False

    def __init__(self, hand_over):
        super().__init__(("127.0.0.1", 0), _Connection)
        self.secret, self.hand_over = secrets.token_urlsafe(32), hand_over

    def handle_error(self, request, client_address):
        """Put a problem in the log, not on the screen."""
        _itk_log.warning("A connection for Claude Desktop failed", exc_info=True)


class ClaudeLink(QObject):
    """Takes the questions of Claude Desktop while the user allows it.

    There is one for the app, see :func:`link`.

    Attributes:
        changed (Signal): It was turned on or off, or Claude asked something.
    """

    changed = Signal()
    _came = Signal(object)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._server = None
        self._came.connect(self._take, Qt.ConnectionType.QueuedConnection)
        self._jobs = {}
        self._last = 0
        self.was_asked = False

    @property
    def is_on(self) -> bool:
        """Whether Claude Desktop can ask."""
        return self._server is not None

    def start(self) -> bool:
        """Take questions from now on."""
        if self._server is not None:
            return True
        try:
            server = _Server(self._came.emit)
        except OSError as problem:
            _itk_log.warning("The link with Claude Desktop could not be opened: %s", problem)
            return False
        try:
            _write_privately(link_file(), {"port": server.server_address[1], "token": server.secret})
        except OSError as problem:
            _itk_log.warning("The link with Claude Desktop could not be written: %s", problem)
            server.server_close()
            return False
        threading.Thread(target=server.serve_forever, kwargs={"poll_interval": 0.2}, name="Claude link", daemon=True).start()
        self._server, self.was_asked = server, False
        self.changed.emit()
        return True

    def stop(self):
        """Take no more questions, and end those that wait."""
        if self._server is None:
            return
        server, self._server = self._server, None
        for job in list(self._jobs.values()):
            if job.answer is None:
                self._leave(job)
        self._jobs.clear()
        try:
            if json.loads(link_file().read_text("utf-8")).get("token") == server.secret:
                link_file().unlink()
        except (OSError, ValueError):
            pass
        threading.Thread(target=lambda: (server.shutdown(), server.server_close()), daemon=True).start()
        self.changed.emit()

    def _leave(self, job):
        """End an analysis because the link ends."""
        job.end(REFUSED, text_result("The user closed the link with IsotopeTrack.", failed=True))
        window = self._window(make=False)
        if window is not None:
            window.claude_gave_up(job)

    def _take(self, question):
        """Answer a question."""
        if self._server is None:
            question.answer(text_result(NOT_OPEN, failed=True))
            return
        self.was_asked = True
        self.changed.emit()
        try:
            self._ask(question.tool, question.given, question.answer)
        except Exception:
            _itk_log.exception("A question of Claude Desktop could not be answered")
            question.answer(text_result("IsotopeTrack could not do this. Its log says why.", failed=True))

    def _ask(self, tool, given, answer):
        """Give a question to the AI window.

        Args:
            tool (str): The tool of :data:`tools.claude_bridge.TOOLS`.
            given (dict): What Claude gave with it.
            answer (Callable[[dict], None]): Takes the answer.
        """
        if tool == "get_result":
            job = self._jobs.get(given.get("ticket"))
            if job is None:
                answer(text_result("There is no such ticket. Run the analysis again.", failed=True))
            else:
                self._answer_in_time(job, answer)
            return
        window = self._window()
        if window is None:
            answer(text_result(NO_DATA, failed=True))
        elif tool == "describe_data":
            window.claude_looks(chosen(PRIVATE), answer)
        elif tool == "run_analysis":
            self._run(window, str(given.get("code") or ""), str(given.get("purpose") or ""), answer)
        else:
            answer(text_result(f"Unknown tool: {tool}", failed=True))

    def _run(self, window, code, purpose, answer):
        """Let the window run a code."""
        if not code.strip():
            answer(text_result("There was no code.", failed=True))
            return
        self._last += 1
        job = self._jobs[self._last] = Job(self._last, code, purpose.strip()[:300] or "an analysis")
        for old in [ticket for ticket, one in self._jobs.items() if one.answer is not None][:-KEPT]:
            del self._jobs[old]
        window.claude_wants(job, chosen(PRIVATE), chosen(ASK))
        self._answer_in_time(job, answer)

    def _answer_in_time(self, job, answer):
        """Give the result when it is there, or a ticket when that takes too long."""
        given = []

        def tell():
            if given:
                return
            given.append(True)
            answer(job.answer if job.answer is not None else text_result(_not_yet(job)))
        if job.answer is not None:
            tell()
            return
        job.waiting.append(tell)
        QTimer.singleShot(int(ANSWER_WITHIN * 1000), self, tell)

    def _window(self, make=True):
        """The AI window that Claude works in: of the node that was used last and has data.

        Args:
            make (bool): Open it when it is not open.
        """
        from results.ai.node import nodes_with_data
        there = nodes_with_data()
        if not there:
            return None
        node = there[-1]
        if not make:
            return node.chat_dialog
        return node.open_behind()

    def about_data(self) -> str:
        """What Claude can see now, in a line."""
        from results.ai.node import nodes_with_data
        there = nodes_with_data()
        return there[-1].get_data_summary() if there else "No AI Data Assistant node with data"


def _not_yet(job) -> str:
    """What Claude is told while an analysis is not done."""
    if job.state == ASKING:
        why = "The user has not clicked Run in IsotopeTrack yet. Tell them that IsotopeTrack waits for their click in the AI window"
    else:
        why = "The analysis still runs. Tell the user that it takes longer"
    return f"{why}, and then call get_result with ticket {job.ticket}."


def _write_privately(path, value):
    """Write a small file that only the user can read, all at once."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    number, new = tempfile.mkstemp(dir=path.parent, prefix=path.name)
    try:
        with os.fdopen(number, "w", encoding="utf-8") as file:
            json.dump(value, file)
        os.replace(new, path)
    except OSError:
        Path(new).unlink(missing_ok=True)
        raise


_link = None


def link() -> ClaudeLink:
    """The link of the app."""
    global _link
    if _link is None or not shiboken6.isValid(_link):
        _link = ClaudeLink(QCoreApplication.instance())
        QCoreApplication.instance().aboutToQuit.connect(_link.stop)
    return _link


def turn(on) -> bool:
    """Turn the link on or off, and keep that for the next start.

    Returns:
        bool: Whether it is on now.
    """
    if on:
        on = link().start()
    else:
        link().stop()
    choose(ENABLED, on)
    return on


def start_if_wanted():
    """Open the link when the user turned it on before, and it is not hidden."""
    if chosen(SHOWN) and chosen(ENABLED):
        link().start()
