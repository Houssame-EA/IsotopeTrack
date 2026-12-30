"""The part of the chat window that works for Claude Desktop: its conversation, and the analyses that it asks for."""
from __future__ import annotations

import logging
from html import escape

import shiboken6
from PySide6.QtCore import QTimer, Signal
from PySide6.QtWidgets import (
    QApplication,
    QLabel,
)

from results.ai.claude_link import (
    DONE,
    NO_DATA,
    REFUSED,
    RUNNING,
    answer_of,
    link,
    turn,
)
from results.ai.lines import Line
from results.ai.private_names import Names, PrivateDataset, with_real_names
from results.ai.prompts import guide_for_claude
from results.ai.reopen_chats import result_widgets
from results.ai.servers import park_thread
from results.ai.streaming import CodeWorker
from results.ai.widgets import CodeBubble, Conversation, NoticeBubble
from tools.claude_bridge import text_result
from tools.claude_desktop import SHOWN, chosen, open_claude

_itk_log = logging.getLogger("IsotopeTrack.results.ai.claude_chat")

LOOK_AGAIN = 100
"""Milliseconds until the window looks again whether it is free."""

NAMED = 6
"""Samples that the line about hidden names lists; all are in its tooltip."""

NO_NAMES = ("The names of the samples are hidden from you: \"Sample 1\" stands for a real name that the user sees in IsotopeTrack. "
            "Use the names as they are here. Ask the user when it matters what a sample is, such as a blank or a repeat.")

CHANGED = "NOTE: the user opened other data since you looked at it. Call describe_data again before you go on."


class AskLine(Line):
    """Asks the user whether an analysis may run, with its code.

    Attributes:
        answered (Signal): Whether it may.
    """

    answered = Signal(bool)

    def __init__(self, purpose, code):
        super().__init__(f"<b>Claude wants to run an analysis</b>: {escape(purpose)}", "fa6s.circle-question", "accent",
                         [("Show code", self._show_code, False), ("No", lambda: self.answered.emit(False), False),
                          ("Run", lambda: self.answered.emit(True), True)])
        self._code = CodeBubble(code, expanded=True)
        self._code.hide()
        self.layout().addWidget(self._code)

    def _show_code(self):
        self._code.setVisible(self._code.isHidden())
        self.buttons["Show code"].setText("Show code" if self._code.isHidden() else "Hide code")

    def apply_theme(self):
        """Restyle for the current theme."""
        super().apply_theme()
        if hasattr(self, "_code"):
            self._code.apply_theme()


class Footer(Line):
    """Below the conversation of Claude, where the box for a question is in the others."""

    def __init__(self):
        super().__init__("", "fa6s.link", "accent", [("Open Claude Desktop", self._open, False), ("Disconnect", self._turn, False)])
        link().changed.connect(self.tell)
        self.tell()

    def tell(self):
        """Say whether Claude can ask."""
        if not shiboken6.isValid(self):
            return
        on = link().is_on
        self.say("Type your questions in <b>Claude Desktop</b>. What Claude does with your data shows here." if on else
                 "The link with Claude Desktop is off.", "fa6s.link" if on else "fa6s.link-slash", "accent" if on else "text_tertiary")
        self.buttons["Disconnect"].setText("Disconnect" if on else "Connect")
        for button in self.buttons.values():
            button.setVisible(chosen(SHOWN))

    def _open(self):
        if not open_claude():
            self.say("Claude Desktop could not be opened. Is it on this computer?")

    @staticmethod
    def _turn():
        turn(not link().is_on)


class WorksForClaude:
    """The methods of :class:`results.ai.dialog.AIChatDialog` for the questions of Claude Desktop."""

    _claude_worker = None
    _claude_now = None
    _claude_line = None
    _claude_seen = None

    def _build_claude(self, layout, toolbar):
        """Make what is only seen in the conversation of Claude.

        Args:
            layout (QLayout): Gets the footer.
            toolbar (QLayout): Gets the status.
        """
        self._claude_jobs = []
        self._claude_footer = Footer()
        self._claude_footer.hide()
        layout.addWidget(self._claude_footer)
        self._claude_status = QLabel()
        self._claude_status.setObjectName("fbStatus")
        self._claude_status.hide()
        toolbar.addWidget(self._claude_status)

    def _fit_to_conversation(self):
        """Show the footer in place of the box for a question when the conversation of Claude is on screen."""
        mine = self._cur.of_claude
        for widget in (self._composer, self._resize_handle, self._dot, self._status):
            widget.setVisible(not mine)
        for numbers in (self._usage, self._speed):
            numbers.setVisible(not mine and bool(numbers.text()))
        self._claude_footer.setVisible(mine)
        self._claude_status.setVisible(mine)
        if mine:
            self._claude_status.setText(self._cur.title)
            self._middle.setCurrentWidget(self._chat_stack)
            self._sug.hide()
            self._explore_btn.setEnabled(False)

    def _claude_conversation(self, private):
        """The conversation for Claude, a new one when there is none or when the choice about private was changed.

        Args:
            private (bool): Without the names of the samples, and not kept in the project.
        """
        for conversation in reversed(self._conversations):
            if conversation.of_claude and conversation.private == private:
                return conversation
        conversation = Conversation(title="Claude Desktop · Private" if private else "Claude Desktop")
        conversation.of_claude, conversation.private, conversation._auto_title = True, private, False
        conversation.names = Names() if private else None
        self._conversations.append(conversation)
        self._chat_stack.addWidget(conversation.scroll)
        self._add_conv_list_item(conversation, is_current=False)
        return conversation

    def _show_claude(self, private):
        """Bring the conversation of Claude on screen when nothing else goes on there."""
        conversation = self._claude_conversation(private)
        if conversation is not self._cur and not self._working:
            self._switch_conversation(conversation.id)
        return conversation

    def _put(self, conversation, widget):
        """Add a widget to a conversation, on screen or not."""
        conversation.widgets.append(widget)
        conversation.cl.insertWidget(conversation.cl.count() - 1, widget)
        QTimer.singleShot(50, lambda: shiboken6.isValid(conversation.scroll) and conversation.scroll_to_end(True))
        return widget

    def _note(self, conversation, kind, **data):
        """Keep an entry of a conversation, for the report and, when it is not private, for the project."""
        shown, self._current_idx = self._current_idx, self._conversations.index(conversation)
        try:
            self._record(kind, **data)
        finally:
            self._current_idx = shown

    def _data_for_claude(self, conversation):
        """The data as Claude may see it."""
        if conversation.names is None:
            return self._ds
        known = conversation.private_data
        if known is None or known[0] is not self._ds:
            before = len(conversation.names)
            known = conversation.private_data = self._ds, PrivateDataset(self._ds, conversation.names)
            if len(conversation.names) != before or conversation.names_line is None:
                self._tell_names(conversation)
        elif conversation.names_line is None:
            self._tell_names(conversation)
        return known[1]

    def _tell_names(self, conversation):
        """Say which name stands for which sample."""
        pairs = [f"<b>{hidden}</b> is {escape(real)}" for hidden, real in conversation.names.samples()]
        more = f" and {len(pairs) - NAMED} more" if len(pairs) > NAMED else ""
        text = (f"<b>Private.</b> Claude does not get your sample names: {', '.join(pairs[:NAMED])}{more}. "
                "This conversation is not saved in the project.")
        line = conversation.names_line
        if line is None or not shiboken6.isValid(line):
            line = conversation.names_line = self._put(conversation, Line(text, "fa6s.lock", "accent"))
        line.say(text)
        line.setToolTip("<br>".join(pairs) if more else "")

    def _when_read(self, go_on):
        """Go on once the table of the particles is there."""
        if not shiboken6.isValid(self):
            return
        if self._reading is not None and self._reading.is_alive():
            QTimer.singleShot(LOOK_AGAIN, lambda: self._when_read(go_on))
        else:
            go_on()

    def claude_looks(self, private, answer):
        """Claude asks what the data is.

        Args:
            private (bool): Without the names of the samples.
            answer (Callable[[dict], None]): Takes the answer.
        """
        def look():
            if self._ds is None or not len(self._ds):
                answer(text_result(NO_DATA, failed=True))
                return
            conversation = self._show_claude(private)
            data = self._data_for_claude(conversation)
            guide = guide_for_claude(data)
            if conversation.names is not None:
                guide = conversation.names.hide(f"{NO_NAMES}\n\n{guide}")
            samples, isotopes = len(data.samples), len(data.elements)
            what = f"{samples} sample{'s' * (samples != 1)}, {len(data):,} particles, {isotopes} isotope{'s' * (isotopes != 1)}"
            self._put(conversation, Line(f"<b>Claude looked at the data</b>: {what}", "fa6s.check", "success_dot"))
            self._note(conversation, "notice", text=f"Claude looked at the data: {what}", level="info")
            self._claude_seen = self._ds
            answer(text_result(guide))
        self._when_read(look)

    def claude_wants(self, job, private, ask):
        """Claude asks for an analysis. It waits until those before it, and the model in this window, are done.

        Args:
            job (Job): The analysis.
            private (bool): Without the names of the samples.
            ask (bool): The user must allow it first.
        """
        self._claude_jobs.append((job, private, ask))
        self._claude_next()

    def _claude_next(self):
        """Take the next analysis, when nothing else goes on."""
        if not shiboken6.isValid(self) or self._claude_now is not None or not self._claude_jobs:
            return
        if self._working or (self._reading is not None and self._reading.is_alive()):
            QTimer.singleShot(LOOK_AGAIN, self._claude_next)
            return
        job, private, ask = self._claude_now = self._claude_jobs.pop(0)
        if self._ds is None or not len(self._ds):
            self._claude_end(REFUSED, text_result(NO_DATA, failed=True))
            return
        conversation = self._show_claude(private)
        self._data_for_claude(conversation)
        if not ask:
            self._claude_line = self._put(conversation, Line("", "fa6s.gear", "accent"))
            self._claude_run(conversation)
            return
        purpose = conversation.names.show(job.purpose) if conversation.names else job.purpose
        self._claude_line = line = self._put(conversation, AskLine(purpose, job.code))
        line.answered.connect(lambda yes: self._claude_answered(conversation, yes))
        QApplication.alert(self)

    def _claude_answered(self, conversation, yes):
        """The user clicked Run or No."""
        if self._claude_now is None:
            return
        if yes and self._working:
            self._claude_line.say(self._claude_line.label.text() + "<br>It starts when the present answer is done.")
            QTimer.singleShot(LOOK_AGAIN, lambda: self._claude_start_later(conversation))
            return
        self._drop_line(conversation)
        if not yes:
            job = self._claude_now[0]
            self._put(conversation, Line(f"You did not allow: {escape(self._shown(conversation, job.purpose))}", "fa6s.xmark", "text_tertiary"))
            self._claude_end(REFUSED, text_result("The user did not allow this analysis. Ask them what they want instead.", failed=True))
            return
        self._claude_line = self._put(conversation, Line("", "fa6s.gear", "accent"))
        self._claude_run(conversation)

    def _claude_start_later(self, conversation):
        """Run an analysis that was allowed while the model in this window worked."""
        if not shiboken6.isValid(self) or self._claude_now is None:
            return
        if self._working:
            QTimer.singleShot(LOOK_AGAIN, lambda: self._claude_start_later(conversation))
        else:
            self._claude_answered(conversation, True)

    @staticmethod
    def _shown(conversation, text):
        """A text of Claude with the real names."""
        return conversation.names.show(text) if conversation.names else text

    def _drop_line(self, conversation):
        """Take the line of the present analysis away."""
        line, self._claude_line = self._claude_line, None
        if line is not None and shiboken6.isValid(line):
            if line in conversation.widgets:
                conversation.widgets.remove(line)
            line.hide()
            line.deleteLater()

    def _claude_run(self, conversation):
        """Run the present analysis."""
        job = self._claude_now[0]
        job.state = RUNNING
        if conversation is not self._cur:
            self._switch_conversation(conversation.id)
        purpose = escape(self._shown(conversation, job.purpose))
        self._claude_line.say(f"<b>Claude runs an analysis</b>: {purpose}")
        self._ds.limits()
        data = self._data_for_claude(conversation)
        data.runs()
        self._user_stopped = False
        worker = self._claude_worker = CodeWorker(job.code, data)
        worker.result_ready.connect(lambda _code, result: self._claude_done(conversation, result)
                                    if shiboken6.isValid(self) and self._claude_worker is worker else None)
        self._busy("Running the analysis of Claude…")
        worker.start()

    def _claude_done(self, conversation, result):
        """Show what an analysis gave, and give it to Claude."""
        job = self._claude_now[0]
        given = answer_of(result, conversation.names)
        if self._claude_seen is not None and self._claude_seen is not self._ds:
            given["content"].insert(0, {"type": "text", "text": CHANGED})
        shown = with_real_names(result, conversation.names) if conversation.names else result
        purpose = self._shown(conversation, job.purpose)
        self._claude_line.say(f"<b>Claude ran an analysis</b>: {escape(purpose)}", "fa6s.check", "success_dot")
        self._note(conversation, "notice", text=f"Claude ran an analysis: {purpose}", level="info")
        if result.error:
            reason = self._shown(conversation, result.error).strip().splitlines()[0]
            self._claude_line.say(f"<b>An analysis of Claude did not work</b>: {escape(purpose)}", "fa6s.triangle-exclamation", "warn_dot")
            self._put(conversation, NoticeBubble(f"{reason}\nClaude was told, and can correct its code.", kind="warn"))
            if not shown.produced:
                self._put(conversation, CodeBubble(job.code))
        if shown.produced:
            for widget in result_widgets(job.code, shown):
                self._put(conversation, widget)
            shown_idx, self._current_idx = self._current_idx, self._conversations.index(conversation)
            self._record_result(job.code, shown)
            self._current_idx = shown_idx
        self._claude_line = None
        self._claude_end(DONE, given)

    def _claude_end(self, state, answer):
        """Give the answer, and take the next analysis."""
        (job, _private, _ask), self._claude_now = self._claude_now, None
        worker, self._claude_worker = self._claude_worker, None
        if worker is not None:
            park_thread(worker)
            self._idle()
        job.end(state, answer)
        QTimer.singleShot(0, self._claude_next)

    def _claude_stop(self):
        """Stop the analysis that runs."""
        if self._claude_worker is None:
            return
        self._claude_worker.stop()
        conversation = self._cur
        self._claude_line.say(f"<b>Stopped</b>: {escape(self._shown(conversation, self._claude_now[0].purpose))}", "fa6s.stop", "text_tertiary")
        self._claude_line = None
        self._claude_end(REFUSED, text_result("The user stopped this analysis.", failed=True))

    def claude_gave_up(self, job=None):
        """End what Claude waits for: one analysis, or all of them, such as when the window closes.

        Args:
            job (Job): Which one; None for all.
        """
        self._claude_jobs = [one for one in self._claude_jobs if job is not None and one[0] is not job]
        if self._claude_now is None or (job is not None and self._claude_now[0] is not job):
            return
        if self._claude_worker is not None:
            self._claude_stop()
            return
        for conversation in self._conversations:
            if self._claude_line in conversation.widgets:
                self._drop_line(conversation)
                break
        self._claude_line = None
        self._claude_end(REFUSED, text_result("The user closed the AI window of IsotopeTrack.", failed=True))
