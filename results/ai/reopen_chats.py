"""The part of the chat window that keeps the conversations and shows those of a project again."""
from __future__ import annotations

import logging
import time

import shiboken6
from PySide6.QtCore import QTimer

from results.ai.attachments import try_parse_table
from results.ai.check_view import figure_widget
from results.ai.saved_chats import (
    items_of,
    ledger_of,
    pack_chats,
    parts_of,
    record_check,
    record_table,
    result_of,
    unpack_chats,
)
from results.ai.widgets import (
    AttachmentChip,
    CodeBubble,
    Conversation,
    ExplorationBubble,
    InteractiveTableBubble,
    NoticeBubble,
    OutputBubble,
    TextBubble,
)

_itk_log = logging.getLogger("IsotopeTrack.results.ai.reopen_chats")

AT_ONCE = 0.03
"""How long the window may be busy with saved messages before it looks at the mouse again, in seconds."""


def result_widgets(code, result, later=False):
    """The tables, figures and texts that a code gave, and the code.

    Args:
        code (str): The code.
        result (ExecResult): What it gave.
        later (bool): Whether the figures are drawn only when they are on screen.

    Returns:
        list[QWidget]: Top to bottom.
    """
    made = [InteractiveTableBubble(table['headers'], table['rows'], table.get('title') or '',
                                   note=table.get('note') or '')
            for table in result.tables if table.get('headers')]
    made += [figure_widget(figure, later) for figure in result.figures]
    if result.text:
        cells = try_parse_table(result.text)
        made.append(InteractiveTableBubble(cells[0], cells[1]) if cells else OutputBubble(result.text))
    made += [NoticeBubble("Finding: " + found['claim'], kind='info') for found in result.findings]
    return [*made, CodeBubble(code)]


def widgets_of(record, others):
    """What was on screen for one part of a saved conversation.

    Args:
        record (dict): The record that begins it.
        others (list[dict]): What belongs to it, see :func:`results.ai.saved_chats.parts_of`.

    Returns:
        list[QWidget]: Top to bottom.
    """
    kind, text = record.get('kind'), str(record.get('text') or '')
    if kind == 'user':
        made = [AttachmentChip(str(name), str(sort)) for name, sort in record.get('files') or []]
        made += [TextBubble(text, True, record.get('at'))] if text else []
        return made + ([_exploration(record, others)] if record.get('explore') and others else [])
    if kind == 'assistant':
        return [TextBubble(text, False, record.get('at'))] if text else []
    if kind == 'code':
        return result_widgets(text, result_of(others), later=True)
    if kind in ('error', 'notice'):
        return [NoticeBubble(text, kind='error' if kind == 'error' else record.get('level') or 'info')]
    return result_widgets(text, result_of([record]), later=True)[:-1]


def _exploration(question, records):
    """The panel of an exploration that is over."""
    end = records[-1] if records[-1].get('kind') == 'exploration' else {}
    panel = ExplorationBubble(str(end.get('question') or question.get('text') or ''))
    panel.set_plan([str(step) for step in end.get('plan') or []])
    for code, given in parts_of(records):
        if code.get('kind') == 'code':
            panel.add_step(code.get('step') or 0, str(code.get('why') or ''), str(code.get('text') or ''),
                           result_of(given))
    panel.set_findings(ledger_of(end.get('items')))
    if end:
        panel.set_summary(str(end.get('summary') or ''))
    else:
        panel.mark_cancelled("it was not finished")
    return panel


class SavedChats:
    """The methods of :class:`results.ai.dialog.AIChatDialog` for the conversations of a project."""

    def _record(self, kind, **data):
        """Add an entry to what is kept of the conversation, for the project and the report."""
        self._cur.transcript.append({'kind': kind, 'at': int(time.time()), **data})

    def _record_result(self, code, res, **more):
        """Keep a code with what it gave.

        Args:
            code (str): The code.
            res (ExecResult): What it gave, without an error.
            **more: What else is known, such as the turn of an exploration.
        """
        self._record('code', text=code, **more)
        for table in res.tables:
            self._record('table', table=record_table(table))
        for figure in res.figures:
            self._record('figure', png=figure.get('png'), packed=figure.get('packed'), title=figure.get('title', ''),
                         check=record_check(figure.get('check')))
        if res.text:
            self._record('text', text=res.text)
        if not more:
            for found in res.findings:
                self._record('finding', text=found['claim'])

    def _record_exploration(self, summary, findings):
        """Keep what an exploration found.

        Args:
            summary (str): Its summary, or why there is none.
            findings (str): The findings as text.
        """
        state = self._exp
        self._record('exploration', question=state.question, summary=summary, findings=findings,
                     items=items_of(state.ledger), plan=list(state.plan or []))

    def _remark(self, text, kind='info'):
        """Show a remark in the conversation, and keep it."""
        self._add_widget(NoticeBubble(text, kind=kind))
        self._record('notice', text=text, level=kind)

    def _tell_project(self):
        """Ask to save the project, as the conversations changed."""
        if hasattr(self.parent_window, 'unsaved_changes') and not self._cur.private:
            self.parent_window.unsaved_changes = True

    def saved_chats(self):
        """The conversations for the project, see :func:`results.ai.saved_chats.pack_chats`."""
        return pack_chats(list(self._conversations), self._current_idx)

    def _reopen_chats(self, saved):
        """Put the conversations of a project in the list, and show the one that was on screen.

        Args:
            saved (dict | None): What the project has.
        """
        chats, current = unpack_chats(saved)
        if not chats:
            return
        empty = self._conversations[0]
        for chat in chats:
            conversation = Conversation(title=chat['title'])
            conversation._auto_title = False
            conversation.history, conversation.transcript = chat['history'], chat['records']
            conversation.waiting = parts_of(chat['records'])
            self._conversations.append(conversation)
            self._chat_stack.addWidget(conversation.scroll)
            self._add_conv_list_item(conversation)
        self._switch_conversation(self._conversations[1 + current].id)
        self._delete_conversation(empty.id)

    def _show_waiting(self, conversation, place=0):
        """Show what a saved conversation has, a little at a time, so that the window does not stand still.

        Args:
            conversation (Conversation): The conversation.
            place (int): How many of its widgets are there already.
        """
        if not shiboken6.isValid(self) or not shiboken6.isValid(conversation.scroll):
            return
        end = time.monotonic() + AT_ONCE
        while conversation.waiting and time.monotonic() < end:
            record, others = conversation.waiting.pop(0)
            try:
                made = widgets_of(record, others)
            except Exception:
                _itk_log.exception("A part of a saved conversation could not be shown")
                made = [NoticeBubble("This part of the conversation could not be shown.", kind='warn')]
            for widget in made:
                conversation.widgets.insert(place, widget)
                conversation.cl.insertWidget(place, widget)
                place += 1
        if conversation.waiting:
            QTimer.singleShot(0, lambda: self._show_waiting(conversation, place))
        QTimer.singleShot(50, conversation.scroll_to_end)
