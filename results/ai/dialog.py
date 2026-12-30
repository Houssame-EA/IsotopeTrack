"""The AI Data Assistant chat window.

A question goes through three steps. The model writes code; the sandbox runs
it on the full particle table and the tables and figures appear in the
chat. If the code fails or a figure comes out empty, the model is shown the
problem and fixes it. Finally the model sees the exact results and writes
the takeaway, and any figure in that text that the code did not produce is
flagged.

Explore runs the same loop for several turns, keeping a plan and a ledger
of findings outside the chat history so nothing is lost when old messages
are trimmed, and writes its summary from that ledger.
"""
from widget.windows import release_window
import logging
import os
import threading

import shiboken6
from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QCursor, QKeySequence
from PySide6.QtGui import QIcon
from PySide6.QtWidgets import (
    QDialog, QFileDialog, QFrame, QHBoxLayout, QLabel, QMenu, QProgressBar, QPushButton,
    QScrollArea, QSizePolicy, QSplitter, QStackedWidget, QToolButton, QVBoxLayout, QWidget,
)

from results.ai.attachments import (
    IMAGE_EXTS, extract_pdf_text, read_image_b64, read_text_file,
)
from results.ai.claude_chat import WorksForClaude
from results.ai.data import Dataset
from results.ai.effort import check_request, context_for, effort_of, room_for_reply
from results.ai.exploration import (
    ExplorationState, compact_messages, first_look, is_done, parse_plan, repeat_request,
)
from results.ai.prompts import (
    alternate, build_system_prompt, code_first_request, correction_request, cut_reply_request, empty_reply_request,
    ends_in_code, explore_fix_request,
    figure_fix_request, first_exploration_message, fit_messages, interpretation_request, is_empty_reply,
    needs_code, reply_reserve, suggest_questions, summary_request, turn_feedback,
)
from results.ai.model_menu import EffortButton, ModelButton, ModelFinder
from results.ai.model_side import ModelSide, _settings, runs_here
from results.ai.queue_panel import EXPLORE, QueuePanel, Waiting
from results.ai.reopen_chats import SavedChats, result_widgets
from results.ai.report import build_html
from results.ai.sandbox import result_digest, unverified_numbers
from results.ai.servers import (
    MLX_BASE, OLLAMA_BASE, install_server_shutdown_hooks,
    note_model_in_use, park_thread, retire_thread, shutdown_launched_servers,
)
from results.ai.settings import CustomizeDialog
from results.ai.check import request
from results.ai.start_page import StartPage
from results.ai.streaming import CodeWorker, StreamWorker
from results.ai.theme import CODE_RE, Theme, cut_after_code, fs, strip_thinking
from results.ai.to_builder import SendsFigures
from results.ai.widgets import (
    AttachmentChip, AttachmentPreview, AutoGrowTextEdit, ComposerResizeHandle,
    Conversation, ConversationListItem, ExplorationBubble, NoticeBubble, StreamBubble, TextBubble,
)
from tools import window_glass
from tools.theme import theme as global_theme

_itk_log = logging.getLogger("IsotopeTrack.results.ai.dialog")


def _icon(name, color):
    """A qtawesome icon, or an empty icon when qtawesome is unavailable."""
    try:
        import qtawesome as qta
        return qta.icon(name, color=color)
    except Exception:
        return QIcon()


MANY_PARTICLES = 20_000
"""From here the particle table is made in a thread before the first question."""

NOT_SAVED = ('custom_api_key',)
"""Settings that are never kept on the disk."""

DEFAULT_QUESTION = (
    "Explore the dataset for anything surprising: molar ratios that differ between samples or are "
    "fixed, isotope ratios away from natural, element ratios far from the upper crust, element pairs "
    "that scale differently with size, and combinations found in one sample only.")

CHIPS = 4
"""Questions that stay above a conversation once it began."""


class AIChatDialog(ModelSide, SavedChats, SendsFigures, WorksForClaude, QDialog):
    """Chat window of the AI Assistant node."""

    COMPOSER_HINT = "Enter to send · Shift+Enter for a new line"

    def __init__(self, ai_node, pw=None):
        """Build the window.

        Args:
            ai_node (AIAssistantNode): The node that owns the window.
            pw: The main window, used for detection limits.
        """
        super().__init__(pw)
        self.node = ai_node
        self.parent_window = pw
        self.current_data = None
        self._ds = None
        self._worker = None
        self._code_worker = None
        self._code_queue = []
        self._code_results = []
        self._code_done = None
        self._sb = None
        self._pending_files = []
        self._user_stopped = False
        self._interpreting = False
        self._code_cache = {}
        self._sys_cache = {}
        self._turn = None
        self._autoconfigured = False
        self._probe = None
        self._exp = None
        self._exp_mode = False
        self._exp_session = None
        self._conversations = [Conversation(title="New chat")]
        self._current_idx = 0
        self._conv_items = {}
        self._cfg = {'backend': 'ollama', 'model': '', 'mlx_host': MLX_BASE,
                     'temperature': 0.2, 'num_ctx': 8192, 'explore_max_turns': 10,
                     'interpret_results': True, 'verify_numbers': True, 'fix_figures': True,
                     'effort': str(_settings().value("ai/effort", "Medium")),
                     'idle_unload_min': 10, 'unload_on_close': True}
        self._next_cfg = None
        self._next_data = None
        self._finder = ModelFinder(self)
        self._finder.found.connect(self._models_found)
        self._idle_timer = QTimer(self)
        self._idle_timer.setSingleShot(True)
        self._idle_timer.timeout.connect(self._on_idle_timeout)
        self._loading = None
        self.setWindowTitle("AI Data Assistant")
        self.setMinimumSize(900, 650)
        self.resize(1240, 780)
        self.setObjectName("aiChatDialog")
        window_glass.attach(self, self._on_glass_active)
        self._build_ui()
        self._reopen_chats(getattr(ai_node, 'saved_chats', None))
        self._start_autodetect()
        install_server_shutdown_hooks()

    @property
    def _cur(self):
        """The conversation on screen."""
        return self._conversations[self._current_idx]

    @property
    def _history(self):
        """Chat history of the conversation on screen."""
        return self._cur.history

    @property
    def _widgets(self):
        """Widgets of the conversation on screen."""
        return self._cur.widgets

    @property
    def _cl(self):
        """Layout holding the conversation's bubbles."""
        return self._cur.cl

    @property
    def _cw(self):
        """Widget holding the conversation's bubbles."""
        return self._cur.cw

    @property
    def _scroll(self):
        """Scroll area of the conversation on screen."""
        return self._cur.scroll

    @property
    def _num_ctx(self):
        """Context window of the configured model, large enough for the chosen effort."""
        return context_for(self._cfg)

    @property
    def _reply_room(self):
        """Tokens kept free for a reply and the thinking before it."""
        return room_for_reply(self._cfg, reply_reserve(self._num_ctx))

    @property
    def _working(self):
        """Whether a question, an exploration or the start of a model is going on."""
        return bool(self._turn is not None or self._worker or self._code_worker or self._exp_mode or self._loading
                    or self._claude_worker)

    def _worker_cfg(self):
        """Backend settings for one request, with the reply budget set."""
        cfg = dict(self._cfg)
        cfg.update(num_ctx=self._num_ctx, max_reply_tokens=self._reply_room,
                   thinking=effort_of(cfg).thinks and not (self._turn or {}).get('no_thinking')
                   and not getattr(self._exp, 'no_thinking', False))
        return cfg

    def _fit(self, messages, system, pinned=0):
        """The messages that fit beside the system prompt and the reply."""
        return alternate(fit_messages(messages, system, self._num_ctx, pinned=pinned, reserve=self._reply_room))

    def _system_prompt(self, mode='chat'):
        """System prompt for the current data, cached until the data changes."""
        turns = int(self._cfg.get('explore_max_turns', 10))
        key = (mode, self._num_ctx, turns, id(self._ds))
        if key not in self._sys_cache:
            try:
                self._sys_cache[key] = build_system_prompt(self._ds, self._num_ctx, mode, turns)
            except Exception:
                _itk_log.exception("Could not build the dataset brief")
                self._sys_cache[key] = build_system_prompt(None, self._num_ctx, mode, turns)
        return self._sys_cache[key]

    def _add_widget(self, w):
        """Append a widget to the conversation on screen."""
        self._widgets.append(w)
        self._cl.insertWidget(self._cl.count() - 1, w)
        return w

    def _busy(self, label):
        """Show that the model works. Another question can be written and waits in the line."""
        self._idle_timer.stop()
        self._set_sidebar_enabled(False)
        self._stop.setVisible(True)
        self._input.setPlaceholderText("Ask the next question, it waits until this one is done…")
        self._think.setVisible(True)
        self._tlbl.setText(label)

    def _idle(self):
        """Release the worker after the model finished, take over what waited, and go on with the line."""
        park_thread(self._worker)
        self._worker = None
        self._loading = None
        self._interpreting = False
        self._tell_project()
        self._think.setVisible(False)
        self._stop.setVisible(False)
        self._speed.setVisible(False)
        self._enable()
        self._arm_idle_timer()
        if self._next_cfg is not None:
            cfg, self._next_cfg = self._next_cfg, None
            self._use_cfg(cfg)
        if self._next_data is not None:
            (data,), self._next_data = self._next_data, None
            self.update_data_context(data)
        QTimer.singleShot(0, self._next_question)

    def _next_question(self):
        """Ask the first question of the line, when nothing else is going on."""
        if not shiboken6.isValid(self) or self._working:
            return
        waiting = self._queue.take()
        if waiting is not None:
            self._begin(waiting)

    def _begin(self, waiting):
        """Start with a question: with the model running and the particles read.

        Args:
            waiting (Waiting): The question.
        """
        if not self._ensure_backend_ready():
            self._put_back(waiting)
            self._open_settings()
            return
        if self._mlx_needs_start():
            self._start_mlx_then(lambda: self._begin(waiting), waiting)
            return
        if self._reading is not None and self._reading.is_alive():
            self._user_stopped = False
            self._busy("Reading your particles…")
            self._loading = {'waiting': waiting}
            QTimer.singleShot(60, lambda state=self._loading: self._await_particles(state))
            return
        if waiting.kind == EXPLORE:
            self._start_exploration(waiting.text)
        else:
            self._start_question(waiting.text, waiting.files)

    def _await_particles(self, state):
        """Go on with a question once the particle table is there."""
        if self._loading is not state:
            return
        if self._reading is not None and self._reading.is_alive():
            QTimer.singleShot(60, lambda: self._await_particles(state))
            return
        self._loading = None
        self._begin(state['waiting'])

    def _put_back(self, waiting):
        """Put a question that could not be asked back: in the box, or at the start of the line."""
        if not self._input.text() and not self._pending_files:
            self._edit_waiting(waiting)
        else:
            self._queue.waiting.insert(0, waiting)
            self._queue.hold()

    def _edit_waiting(self, waiting):
        """Put a question of the line into the box, to change it."""
        self._input.setText("\n".join(filter(None, (self._input.text(), waiting.text))))
        for entry in waiting.files:
            self._pending_files.append(entry)
            kind = entry.get('type', 'text')
            self._add_preview(entry.get('name', '?'), kind, entry, image_b64=entry.get('data') if kind == 'image' else None)
        self._input.setFocus()

    def _start_worker(self, messages, system, on_done, on_error=None, stream_to_bubble=True):
        """Start one streaming request.

        Args:
            messages (list): Chat messages, already fitted to the window.
            system (str): System prompt.
            on_done (callable): Slot receiving the full reply.
            on_error (callable): Slot receiving an error message.
            stream_to_bubble (bool): Show tokens live in a stream bubble.
        """
        park_thread(self._worker)
        backend = self._cfg.get('backend', '')
        host = self._cfg.get('mlx_host', MLX_BASE) if backend == 'mlx' else OLLAMA_BASE
        note_model_in_use(backend, self._cfg.get('model', ''), host)
        attachments = self._turn.get('attachments', []) if self._turn and stream_to_bubble else []
        self._mark_reloaded()
        worker = self._worker = StreamWorker(self._cfg.get('backend', ''), messages, system,
                                             self._worker_cfg(), attachments)

        def mine(slot):
            """Ignore what this worker sent before it was stopped: it can still wait in the event loop."""
            return lambda *args: slot(*args) if shiboken6.isValid(self) and self._worker is worker else None
        if self._turn is not None:
            self._turn['attachments'] = []
        if stream_to_bubble:
            self._sb = StreamBubble()
            self._add_widget(self._sb)
            worker.token_received.connect(mine(self._on_tok))
        worker.stats_update.connect(mine(self._on_stats))
        worker.usage_update.connect(mine(self._on_usage))
        if hasattr(worker, 'thinking_update'):
            worker.thinking_update.connect(mine(self._on_thought))
        worker.stream_done.connect(mine(on_done))
        worker.error_occurred.connect(mine(on_error or self._on_err))
        self._speed.setText('')
        self._speed.setVisible(True)
        self._worker.start()

    def _send(self):
        """Send the composer text as a question about the data, or put it in the line while the model works."""
        text = self._input.text().strip()
        if not text and not self._pending_files:
            return
        waiting = Waiting(text, list(self._pending_files))
        self._input.clear()
        self._clear_attachments()
        self._submit(waiting)

    def _submit(self, waiting):
        """Ask a question now, or after those before it. A line that is held stays held.

        Args:
            waiting (Waiting): The question.
        """
        if self._working or (self._queue.waiting and not self._queue.is_held):
            self._queue.add(waiting)
            return
        self._begin(waiting)

    def _start_question(self, text, attachments):
        """Ask the model a question.

        Args:
            text (str): The question.
            attachments (list[dict]): Files that belong to it.
        """
        self._user_stopped = False
        self._maybe_set_conv_title(text)
        for a in attachments:
            self._add_widget(AttachmentChip(a['name'], a.get('type', 'text')))
        if text:
            self._add_user(text)
        self._record('user', text=text, files=[[a['name'], a.get('type', 'text')] for a in attachments])
        self._history.append({"role": "user", "content": text or "(see attached file)"})
        self._turn = {'fixes': 0, 'figure_fixes': 0, 'numbers': [], 'attempt_widgets': [],
                      'attachments': attachments, 'question': text}
        self._busy("Thinking…")
        self._request_answer()

    def _request_answer(self):
        """Ask the model for an answer to the latest message."""
        system = self._system_prompt('chat')
        self._start_worker(self._fit(list(self._history), system), system, self._on_done)

    def _run_codes(self, codes, on_done):
        """Run code blocks one after the other in the background.

        Args:
            codes (list): Code blocks to run.
            on_done (callable): Receives ``[(code, ExecResult), ...]`` when all have run.
        """
        self._code_queue = list(codes)
        self._code_results = []
        self._code_done = on_done
        self._next_code()

    def _next_code(self):
        """Start the next queued code block, or hand all results on."""
        if self._user_stopped:
            return
        if not self._code_queue:
            done, results = self._code_done, self._code_results
            self._code_done = None
            self._code_results = []
            if done is not None:
                done(results)
            return
        code = self._code_queue.pop(0)
        hit = self._code_cache.get((code, id(self._ds)))
        if hit is not None:
            self._code_results.append((code, hit))
            QTimer.singleShot(0, self._next_code)
            return
        self._tlbl.setText("Running the code on your particles…")
        try:
            self._ds.limits()
            self._ds.runs()
        except Exception:
            _itk_log.exception("Could not prepare the detection limits")
        park_thread(self._code_worker)
        worker = self._code_worker = CodeWorker(code, self._ds)
        worker.result_ready.connect(
            lambda code, res: self._on_code_result(code, res)
            if shiboken6.isValid(self) and self._code_worker is worker else None)
        self._code_worker.start()

    def _hold_focus(self):
        """Keep the chat window in front while results are being added.

        On macOS, adding results could hand the focus to the main window.
        If the chat window was active just before, it takes the focus back
        right away; a window the user switched to on purpose is left alone.
        """
        was_active = self.isActiveWindow()

        def restore():
            """Bring the chat window back if something took the focus."""
            if not shiboken6.isValid(self):
                return
            if was_active and self.isVisible() and not self.isActiveWindow():
                self.raise_()
                self.activateWindow()
        QTimer.singleShot(0, restore)
        QTimer.singleShot(150, restore)

    def _on_code_result(self, code, res):
        """Keep one code block's result and move on to the next."""
        if self._user_stopped or self._code_done is None:
            return
        self._hold_focus()
        park_thread(self._code_worker)
        self._code_worker = None
        if not res.error:
            if len(self._code_cache) > 64:
                self._code_cache.clear()
            self._code_cache[(code, id(self._ds))] = res
        self._code_results.append((code, res))
        self._next_code()

    def _show_result(self, code, res):
        """Put a result's tables, figures and text in the chat.

        Returns:
            list: The widgets added, so a failed attempt can be removed.
        """
        return [self._add_widget(widget) for widget in result_widgets(code, res)]

    def _on_done(self, full):
        """Handle the model's answer: run its code, fix problems, then explain."""
        if self._user_stopped or self._turn is None:
            return
        cut = getattr(self._worker, 'truncated', False)
        clean = cut_after_code(strip_thinking(full).strip())
        if self._sb:
            self._sb.finalise(clean)
            self._turn['attempt_widgets'].append(self._sb)
            self._sb = None
        self._history.append({"role": "assistant", "content": clean})
        codes = [c.strip() for c in CODE_RE.findall(clean) if c.strip()]
        prose = CODE_RE.sub('', clean).strip()
        if not codes and self._turn.get('kept'):
            self._after_codes(self._turn.pop('kept'), shown=True)
            return
        if not codes:
            has_data = self._ds is not None and len(self._ds) > 0
            turn = self._turn or {}
            if cut and not turn.get('cut') and ends_in_code(clean):
                turn['cut'] = True
                self._history.append({"role": "user", "content": cut_reply_request()})
                turn['attempt_widgets'].append(self._add_widget(NoticeBubble(
                    "The reply was too long and its code was cut — asking for a shorter one.", kind='warn')))
                self._tlbl.setText("Asking again…")
                self._request_answer()
                return
            if turn.get('checking'):
                self._record('assistant', text=prose)
                self._finish_turn()
                return
            if turn and not turn.get('emptied') and is_empty_reply(prose):
                turn['emptied'] = True
                self._history.append({"role": "user", "content": empty_reply_request()})
                self._tlbl.setText("Asking again…")
                self._request_answer()
                return
            if (has_data and turn and not turn.get('attachments') and not turn.get('code_nudged')
                    and needs_code(prose, self._system_prompt('chat'))):
                turn['code_nudged'] = True
                self._history.append({"role": "user", "content": code_first_request()})
                turn['attempt_widgets'].append(self._add_widget(NoticeBubble(
                    "That answer was not computed from your data — asking the model to run the code first.",
                    kind='warn')))
                self._tlbl.setText("Computing from the data…")
                self._request_answer()
                return
            if has_data and turn.get('code_nudged') and needs_code(prose, self._system_prompt('chat')):
                self._remark("This answer was not computed from your data; check its numbers before using them.",
                             'warn')
            self._record('assistant', text=prose)
            self._finish_turn()
            return
        if self._ds is None or not len(self._ds):
            self._add_widget(NoticeBubble("Connect particle data to the AI node to run the analysis.", kind='warn'))
            self._finish_turn()
            return
        current_bubble = self._turn['attempt_widgets'].pop() if self._turn['attempt_widgets'] else None
        intro = self._turn.get('intro_bubble')
        if intro is None or current_bubble is None:
            intro = current_bubble
            self._turn['intro_bubble'] = intro
            self._turn['intro_prose'] = prose
        elif current_bubble is not intro:
            self._turn['attempt_widgets'].append(current_bubble)
        for w in self._turn['attempt_widgets']:
            if w is intro:
                continue
            w.setParent(None)
            w.deleteLater()
            if w in self._widgets:
                self._widgets.remove(w)
        self._turn['attempt_widgets'] = [intro] if intro is not None else []
        self._turn['prose'] = self._turn.get('intro_prose', prose)
        self._run_codes(codes, self._after_codes)

    def _after_codes(self, results, shown=False):
        """Show the results, ask for fixes when needed, then ask for the takeaway.

        Args:
            results (list[tuple[str, ExecResult]]): Each code with what it gave.
            shown (bool): Whether they are on screen already, as when the model did not change its figure.
        """
        if self._turn is None:
            return
        self._hold_focus()
        prose = self._turn.get('prose', '')
        for code, res in results if not shown else ():
            self._turn['attempt_widgets'].extend(self._show_result(code, res))
        self._scrollb()
        errors = [r.error for _, r in results if r.error]
        effort = effort_of(self._cfg)
        if errors and self._turn['fixes'] < effort.fixes:
            self._turn['fixes'] += 1
            digest = '\n\n'.join(result_digest(r, 6) for _, r in results if r.produced)
            self._history.append({"role": "user", "content": correction_request(errors[0], digest)})
            self._turn['attempt_widgets'].append(self._add_widget(NoticeBubble(
                f"{errors[0].splitlines()[0]} — asking the model to fix it "
                f"(attempt {self._turn['fixes']}/{effort.fixes})", kind='warn')))
            self._tlbl.setText("Fixing the code…")
            self._request_answer()
            return
        warns = [w for _, r in results for w in r.warnings]
        if (warns and not errors and self._cfg.get('fix_figures', True)
                and self._turn['figure_fixes'] < effort.figure_fixes):
            self._turn['figure_fixes'] += 1
            self._history.append({"role": "user", "content": figure_fix_request(warns)})
            self._turn['attempt_widgets'].append(self._add_widget(NoticeBubble(
                "The figure has problems (" + warns[0] + ") — asking the model to redraw it.", kind='info')))
            self._tlbl.setText("Improving the figure…")
            self._request_answer()
            return
        if errors and self._turn.get('kept'):
            self._add_widget(NoticeBubble("The corrected code did not work. This is the figure from before.", kind='warn'))
            self._after_codes(self._turn.pop('kept'))
            return
        asked = '' if errors or not self._cfg.get('fix_figures', True) else request([figure for _, r in results for figure in r.figures])
        if asked and effort.figure_fixes and not self._turn.get('check_asked'):
            self._turn['check_asked'], self._turn['kept'] = True, results
            self._turn['figure_fixes'] += 1
            self._history.append({"role": "user", "content": asked})
            self._turn['attempt_widgets'].append(self._add_widget(NoticeBubble(
                "IsotopeTrack could not confirm the figure. The model is asked once to correct it.", kind='info')))
            self._tlbl.setText("Checking the figure again…")
            self._request_answer()
            return
        if errors:
            self._add_widget(NoticeBubble(errors[0], kind='error'))
            self._record('error', text=errors[0])
        elif self._turn['fixes'] or self._turn['figure_fixes']:
            n = self._turn['fixes'] + self._turn['figure_fixes']
            self._remark(f"The model corrected its code {n} time{'s' if n != 1 else ''} before this result.")
        if prose:
            self._record('assistant', text=prose)
        for code, res in results:
            self._turn['numbers'].extend(res.numbers)
            if not res.error:
                self._record_result(code, res)
        if prose:
            if self._cfg.get('verify_numbers', True):
                bad = unverified_numbers(prose, self._turn['numbers'])
                if bad:
                    self._remark("Figures written before the results, not produced by the code: "
                                 + ", ".join(bad[:8]), 'warn')
        produced = [r for _, r in results if r.produced]
        if produced and self._cfg.get('interpret_results', True):
            digest = '\n\n'.join(result_digest(r, 15) for r in produced)
            self._turn['digest'] = digest
            self._history.append({"role": "user", "content": interpretation_request(digest)})
            self._interpreting = True
            self._tlbl.setText("Reading the results…")
            system = self._system_prompt('chat')
            self._start_worker(self._fit(list(self._history), system), system, self._on_interpret_done)
            return
        self._finish_turn()

    def _on_interpret_done(self, full):
        """Show the grounded takeaway and check its numbers."""
        self._interpreting = False
        if self._user_stopped or self._turn is None:
            return
        prose = CODE_RE.sub('', strip_thinking(full)).strip()
        if self._sb:
            self._sb.finalise(prose)
            self._sb = None
        digest = (self._turn or {}).get('digest', '')
        if self._history and self._history[-1]['role'] == 'user':
            self._history[-1] = {"role": "user", "content": "[Results of the code above]\n" + digest[:3000]}
        if prose:
            self._history.append({"role": "assistant", "content": prose})
            self._record('assistant', text=prose)
            if self._cfg.get('verify_numbers', True):
                bad = unverified_numbers(prose, (self._turn or {}).get('numbers', []))
                if bad:
                    self._remark("Not found in the computed results: " + ", ".join(bad[:8]), 'warn')
        if effort_of(self._cfg).checks and not self._turn.get('checking') and self._ds is not None and len(self._ds):
            self._check_answer()
            return
        self._finish_turn()

    def _check_answer(self):
        """Let the model test its own answer once with other code, for the effort Extra."""
        numbers = self._turn['numbers']
        self._turn = {'fixes': 0, 'figure_fixes': 0, 'numbers': numbers, 'attempt_widgets': [],
                      'attachments': [], 'checking': True}
        self._remark("Checking the answer with a second test…")
        self._history.append({"role": "user", "content": check_request()})
        self._tlbl.setText("Checking the answer…")
        self._request_answer()

    def _finish_turn(self):
        """End a question: scroll, unlock the input."""
        self._turn = None
        self._scrollb()
        self._idle()

    def _on_err(self, err):
        """Show a backend error and unlock the input. The question goes back to the box."""
        if self._user_stopped:
            return
        if self._sb:
            self._sb.finalise()
            if not self._sb.has_text:
                self._drop_widget(self._sb)
            self._sb = None
        if getattr(self._worker, 'only_thought', False) and self._turn is not None and not self._turn.get('no_thinking'):
            self._turn['no_thinking'] = True
            self._tlbl.setText("Answering without more thinking…")
            system = self._system_prompt('chat')
            self._start_worker(self._fit(list(self._history), system), system,
                               self._on_interpret_done if self._interpreting else self._on_done)
            return
        self._queue.hold()
        if self._interpreting:
            self._interpreting = False
            if self._history and self._history[-1]['role'] == 'user':
                digest = (self._turn or {}).get('digest', '')
                self._history[-1] = {"role": "user", "content": "[Results of the code above]\n" + digest[:3000]}
            self._show_error(f"The results are complete, but the model could not explain them: {err}")
            self._finish_turn()
            return
        turn, question = self._turn or {}, ''
        if self._history and self._history[-1]['role'] == 'user':
            question = self._history.pop()['content']
        self._show_error(str(err))
        if turn.get('question') and turn['question'] == question and not self._input.text():
            self._input.setText(question)
        self._finish_turn()

    def _show_error(self, text):
        """Show what went wrong in the conversation, and in its report."""
        self._add_widget(NoticeBubble(text, kind='error'))
        self._record('error', text=text)
        self._show_start()
        self._scrollb()

    def _drop_widget(self, widget):
        """Take a widget out of the conversation."""
        if widget in self._widgets:
            self._widgets.remove(widget)
        widget.setParent(None)
        widget.deleteLater()

    def _do_stop(self):
        """Stop what is going on, wherever it is. The questions in the line are kept, but not asked."""
        if not self._working:
            return
        if self._claude_worker is not None:
            self._claude_stop()
            return
        self._user_stopped = True
        self._queue.hold()
        if self._loading is not None:
            state, self._loading = self._loading, None
            if state.get('proc') is not None:
                threading.Thread(target=shutdown_launched_servers, daemon=True).start()
            if state.get('waiting') is not None:
                self._put_back(state['waiting'])
            if self._turn is None and not self._worker and not self._code_worker and not self._exp_mode:
                self._idle()
                return
        self._interpreting = False
        for w in (self._worker, self._code_worker):
            if w is None:
                continue
            try:
                w.stop()
            except Exception:
                _itk_log.exception("Handled exception in _do_stop")
        if self._code_worker is not None:
            try:
                self._code_worker.result_ready.disconnect()
            except Exception:
                pass
            park_thread(self._code_worker)
            self._code_worker = None
        self._code_queue = []
        self._code_done = None
        self._code_results = []
        written = ''
        if self._sb:
            written = self._sb.text()
            self._sb.finalise()
            if not self._sb.has_text:
                self._drop_widget(self._sb)
            self._sb = None
        if not self._exp_mode and self._history and self._history[-1]['role'] == 'user':
            self._history.append({"role": "assistant", "content": f"{written}\n\n[Stopped by the user]".strip()})
        for sig in ('token_received', 'stats_update', 'usage_update', 'stream_done', 'error_occurred'):
            try:
                getattr(self._worker, sig).disconnect()
            except Exception:
                pass
        park_thread(self._worker)
        self._worker = None
        if written:
            self._record('assistant', text=written)
        if self._exp_mode:
            self._add_widget(NoticeBubble("Stopped.", kind='info'))
        else:
            self._remark("Stopped.")
        if self._exp_mode:
            if self._exp_session:
                self._exp_session.mark_cancelled("stopped by user")
            self._keep_unfinished_exploration("it was stopped")
            self._teardown_exploration()
        self._turn = None
        self._idle()

    def _clear_chat(self):
        """Empty the conversation on screen."""
        if self._working:
            self._do_stop()
        if self._cur.of_claude:
            self.claude_gave_up()
            self._cur.names_line = None
        self._queue.clear()
        for w in list(self._widgets):
            w.setParent(None)
            w.deleteLater()
        self._widgets.clear()
        self._history.clear()
        self._cur.transcript.clear()
        self._cur.waiting.clear()
        self._tell_project()
        self._show_start()

    def _explore(self):
        """Start a multi-turn exploration of the data."""
        if self._ds is None or not len(self._ds):
            self._add_ai("⚠ Connect particle data first — exploration needs it.")
            return
        waiting = Waiting(self._input.text().strip(), kind=EXPLORE)
        self._input.clear()
        self._submit(waiting)

    def _start_exploration(self, question):
        """Begin an exploration.

        Args:
            question (str): What to look for; empty for anything surprising.
        """
        question = question or DEFAULT_QUESTION
        self._user_stopped = False
        self._exp_mode = True
        self._exp = ExplorationState(question=question, max_turns=int(self._cfg.get('explore_max_turns', 10)))
        self._maybe_set_conv_title(f"Explore: {question}")
        self._add_user(f"Explore: {question}")
        self._record('user', text=f"Explore: {question}", explore=True)
        self._exp_session = self._add_widget(ExplorationBubble(question))
        self._exp_session.set_progress(0, self._exp.max_turns, "Taking a first look at the data…")
        self._scrollb()
        self._busy("Exploring…")
        holder = {}

        def screen(ds=self._ds, question=question):
            """Compute the first look off the GUI thread."""
            try:
                holder['look'] = first_look(ds, question)
            except Exception:
                _itk_log.exception("First look failed")
                holder['look'] = ''

        thread = threading.Thread(target=screen, daemon=True)
        thread.start()
        self._await_first_look(thread, holder, self._exp)

    def _await_first_look(self, thread, holder, state):
        """Start the first turn once the first look is ready.

        Args:
            thread (threading.Thread): The thread computing it.
            holder (dict): Receives ``look``.
            state (ExplorationState): The exploration it belongs to.
        """
        if self._user_stopped or not self._exp_mode or self._exp is not state:
            return
        if thread.is_alive():
            QTimer.singleShot(50, lambda: self._await_first_look(thread, holder, state))
            return
        state.messages = [{"role": "user", "content": first_exploration_message(state.question, holder.get('look', ''))}]
        self._exp_session.set_progress(0, state.max_turns, "Planning…")
        self._run_exploration_turn()

    def _run_exploration_turn(self):
        """Ask the model for its next query."""
        if self._user_stopped or not self._exp_mode:
            return
        st = self._exp
        fixing = st.retry
        if not st.begin_turn():
            self._finalize_exploration("turn limit reached")
            return
        what = "fixing the code…" if fixing else "choosing what to test…"
        self._exp_session.set_progress(st.turn, st.max_turns, f"Turn {st.turn}: {what}")
        self._tlbl.setText(f"Exploring — turn {st.turn}/{st.max_turns}…")
        system = self._system_prompt('explore')
        msgs = self._fit(compact_messages(st.messages), system, pinned=1)
        self._start_worker(msgs, system, self._on_exp_turn_done, self._on_exp_err, stream_to_bubble=False)

    def _on_exp_turn_done(self, full):
        """Run the turn's code, record findings and continue or finish."""
        if self._user_stopped or not self._exp_mode:
            return
        st = self._exp
        clean = strip_thinking(full).strip()
        done = is_done(clean)
        if not st.plan:
            st.plan = parse_plan(clean)
            self._exp_session.set_plan(st.plan)
        clean = cut_after_code(clean)
        st.messages.append({"role": "assistant", "content": clean})
        m = CODE_RE.search(clean)
        if not m:
            if done or st.turn >= st.max_turns:
                self._finalize_exploration("the model finished")
                return
            st.failures += 1
            if st.failures >= 2:
                self._finalize_exploration("the model stopped writing code")
                return
            st.messages.append({"role": "user", "content":
                                "Write one line naming the hypothesis, then ONE ```python block — or EXPLORATION DONE."})
            QTimer.singleShot(50, self._run_exploration_turn)
            return
        code = m.group(1).strip()
        earlier = st.repeated(code)
        if earlier:
            if st.too_many_repeats():
                self._finalize_exploration("the model kept repeating its code")
                return
            st.messages.append({"role": "user", "content": repeat_request(earlier)})
            self._exp_session.set_progress(st.turn, st.max_turns, f"Turn {st.turn}: repeated turn {earlier}, asking for a new test…")
            QTimer.singleShot(50, self._run_exploration_turn)
            return
        rationale = clean[:m.start()].strip()
        rationale = rationale.split('PLAN:')[0].strip() if st.turn == 1 and 'PLAN:' in rationale else rationale
        self._exp_session.set_progress(st.turn, st.max_turns, f"Turn {st.turn}: running the code…")
        self._run_codes([code], lambda results, r=rationale, d=done: self._on_exp_code_done(results, r, d))

    def _on_exp_code_done(self, results, rationale, done):
        """Record a turn's result and continue or finish the exploration."""
        if self._user_stopped or not self._exp_mode:
            return
        self._hold_focus()
        st = self._exp
        code, res = results[0]
        st.vet_findings(code, res)
        st.ledger.add(res.findings, st.turn)
        st.numbers.extend(res.numbers)
        action = st.after_code(res.error, done)
        if action != 'fix':
            self._exp_session.add_step(st.turn, rationale[-400:], code, res)
        self._exp_session.set_findings(st.ledger)
        if not res.error:
            self._record_result(code, res, step=st.turn, why=rationale[-400:])
        self._scrollb()
        if action == 'finish':
            self._finalize_exploration("the code kept failing" if res.error else "the model finished")
            return
        if action == 'fix':
            st.messages.append({"role": "user", "content": explore_fix_request(res.error, result_digest(res, 6))})
        else:
            st.messages.append({"role": "user", "content": turn_feedback(
                result_digest(res, 12), st.turn, st.max_turns, st.ledger.as_text(), st.plan_text())})
        park_thread(self._worker)
        self._worker = None
        QTimer.singleShot(50, self._run_exploration_turn)

    def _on_exp_err(self, err):
        """Handle a backend error during exploration."""
        if self._user_stopped or not self._exp_mode:
            return
        if getattr(self._worker, 'only_thought', False) and not self._exp.no_thinking:
            self._exp.no_thinking = True
            system = self._system_prompt('explore')
            self._start_worker(self._fit(compact_messages(self._exp.messages), system, pinned=1), system,
                               self._on_exp_turn_done, self._on_exp_err, stream_to_bubble=False)
            return
        self._queue.hold()
        if self._exp.turn <= 1:
            self._exp_session.mark_cancelled(f"backend error: {err}")
            self._teardown_exploration()
            self._idle()
            return
        self._finalize_exploration(f"backend error on turn {self._exp.turn}")

    def _finalize_exploration(self, reason=""):
        """Ask for the final summary, written from the recorded findings."""
        if self._user_stopped or not self._exp_mode:
            return
        st = self._exp
        self._exp_session.set_progress(st.turn, st.max_turns, f"Writing the summary… ({reason})")
        self._tlbl.setText("Writing the summary…")
        st.messages.append({"role": "user", "content": summary_request(st.ledger.as_text(), st.question)})
        system = self._system_prompt('explore')
        msgs = self._fit(compact_messages(st.messages), system, pinned=1)
        self._start_worker(msgs, system, self._on_exp_summary_done, self._on_exp_summary_err,
                           stream_to_bubble=False)

    def _on_exp_summary_done(self, full):
        """Show the summary, check its numbers and keep it in the chat history."""
        if self._user_stopped or not self._exp_mode:
            return
        st = self._exp
        clean = CODE_RE.sub('', strip_thinking(full)).strip()
        self._exp_session.set_summary(clean)
        warned = ''
        if self._cfg.get('verify_numbers', True):
            bad = unverified_numbers(clean, st.numbers + st.ledger.numbers())
            if bad:
                warned = "Summary figures not found in any result: " + ", ".join(bad[:8])
                self._add_widget(NoticeBubble(warned, kind='warn'))
        findings = st.ledger.as_text()
        self._history.append({"role": "user", "content": f"Explore: {st.question}"})
        self._history.append({"role": "assistant", "content":
                              f"[Ran a {st.turn}-turn exploration]\n\n{clean}\n\nRecorded findings:\n{findings}"})
        self._record_exploration(clean, findings)
        if warned:
            self._record('notice', text=warned, level='warn')
        self._teardown_exploration()
        self._idle()
        self._scrollb()

    def _on_exp_summary_err(self, err):
        """Handle a failed summary request."""
        if self._user_stopped or not self._exp_mode:
            return
        if self._exp_session:
            self._exp_session.mark_cancelled(f"summary failed: {err}")
        self._queue.hold()
        self._keep_unfinished_exploration(f"the summary request failed ({str(err)[:120]})")
        self._teardown_exploration()
        self._idle()

    def _keep_unfinished_exploration(self, reason):
        """Keep what an exploration found when it ends before its summary.

        The findings recorded so far go into the export and the chat history,
        so they are not lost and a follow-up question can build on them.

        Args:
            reason (str): Why it ended, e.g. "it was stopped".
        """
        st = self._exp
        if st is None or st.turn == 0:
            return
        findings = st.ledger.as_text()
        summary = (f"The exploration ended after {st.turn} turn{'s' if st.turn != 1 else ''} because {reason}, "
                   "before its summary was written. " + ("The findings it recorded are listed below."
                                                         if findings else "It recorded no findings."))
        self._history.append({"role": "user", "content": f"Explore: {st.question}"})
        self._history.append({"role": "assistant", "content":
                              f"[Unfinished {st.turn}-turn exploration]\n\n{summary}\n\nRecorded findings:\n{findings}"})
        self._record_exploration(summary, findings)

    def _teardown_exploration(self):
        """Forget the exploration state."""
        self._exp_mode = False
        self._exp_session = None
        self._exp = None
        self._worker = None

    def update_data_context(self, data):
        """Receive new particle data from the node.

        The particle table is built in the background so the first question
        does not wait for it.

        Args:
            data (dict): The node's input data.
        """
        if self._working:
            self._next_data = (data,)
            return
        same, self.current_data = data is self.current_data, data
        self._code_cache.clear()
        self._sys_cache.clear()
        self._ds = Dataset(data, self.parent_window) if data else None
        self._reading = None
        if self._ds is not None and len(self._ds) > MANY_PARTICLES:
            self._reading = threading.Thread(target=self._read_particles, args=(self._ds,), daemon=True)
            self._reading.start()
            QTimer.singleShot(60, lambda thread=self._reading: self._particles_read(thread))
        self._update_sug(data)
        if data and self._history and not same:
            dt = data.get('type', '')
            n = len(data.get('particle_data', []) or [])
            if dt == 'sample_data':
                self._add_ai(f"**Data loaded:** {data.get('sample_name', '?')} — {n:,} particles.")
            elif dt == 'multiple_sample_data':
                self._add_ai(f"**Multi-sample:** {len(data.get('sample_names', []))} samples, {n:,} particles total.")

    @staticmethod
    def _read_particles(ds):
        """Make the particle table. Runs in a thread."""
        try:
            ds.df
        except Exception:
            _itk_log.exception("Could not read the particles")

    def _particles_read(self, thread):
        """Offer questions about the data once the particle table is there."""
        if not shiboken6.isValid(self) or self._reading is not thread:
            return
        if thread.is_alive():
            QTimer.singleShot(60, lambda: self._particles_read(thread))
            return
        self._reading = None
        self._update_sug(self.current_data)

    def _update_sug(self, data):
        """Rebuild the suggestion chips for the current data and enable Explore."""
        while self._sug_lo.count():
            item = self._sug_lo.takeAt(0)
            w = item.widget()
            if w:
                w.setParent(None)
        b = self._cfg.get('backend', '')
        ready = bool(b) and not (b == 'ollama' and not self._cfg.get('model'))
        has_data = bool(data) and self._ds is not None and len(self._ds) > 0
        self._explore_btn.setEnabled(ready and has_data)
        self._show_cfg()
        if has_data and self._reading is not None and self._reading.is_alive():
            self._start.show_data(f"{len(self._ds):,} particles  ·  reading them…", [], ready, local=runs_here(self._cfg))
            self._ready = ready
            self._show_start()
            return
        try:
            items = suggest_questions(self._ds) if has_data else [("What can you do?", "What can you do?")]
        except Exception:
            _itk_log.exception("Could not build suggestions")
            items = [("Element table", "Element frequency and size table")]
        self._start.show_data(self._about_data() if has_data else "Connect a sample to this node to begin.", items, ready,
                              local=runs_here(self._cfg))
        self._ready = ready
        if not ready:
            self._show_start()
            return
        items = items[:CHIPS]
        for label, question in items:
            btn = QPushButton(label)
            btn.setToolTip(question)
            self._style_sug_btn(btn)
            btn.setCursor(QCursor(Qt.PointingHandCursor))
            btn.clicked.connect(lambda _, t=question: self._ask(t))
            self._sug_lo.addWidget(btn)
        self._sug_lo.addStretch()
        self._show_start()

    def _about_data(self):
        """str: What is connected, in a line."""
        samples, elements = len(self._ds.samples), len(self._ds.elements)
        return (f"{samples} sample{'s' if samples != 1 else ''}  ·  {len(self._ds):,} particles  ·  "
                f"{elements} isotope{'s' if elements != 1 else ''}")

    def _show_start(self):
        """Show the start page while the conversation has no messages, else the messages and the chips."""
        empty = not self._widgets
        self._middle.setCurrentWidget(self._start if empty else self._chat_stack)
        self._sug.setVisible(self._ready and not empty)
        self._fit_to_conversation()

    def _ask(self, question):
        """Send a question that was clicked. What is written in the box stays there."""
        self._submit(Waiting(question))

    def _export_report(self):
        """Save the conversation on screen as an HTML report."""
        if not self._cur.transcript:
            self._add_ai("Nothing to export yet — ask a question first.")
            return
        safe = ''.join(c if c.isalnum() or c in ' -_' else '_' for c in self._cur.title).strip() or 'AI report'
        path, _ = QFileDialog.getSaveFileName(self, "Export conversation", f"{safe}.html", "HTML report (*.html)")
        if not path:
            return
        if not path.lower().endswith('.html'):
            path += '.html'
        line = ''
        if self.node is not None:
            try:
                line = self.node.get_data_summary()
            except Exception:
                line = ''
        try:
            with open(path, 'w', encoding='utf-8') as f:
                f.write(build_html(self._cur.title, self._cur.transcript, line))
            self._add_ai(f"✓ Report saved to `{os.path.basename(path)}`.")
        except Exception as e:
            _itk_log.exception("Report export failed")
            self._add_ai(f"⚠ Could not save the report: {e}")

    def _tool(self, text, icon, tip, slot):
        """A toolbar button in the Figure Builder style."""
        b = QToolButton()
        b.setText(text)
        b.setToolTip(tip)
        b.setToolButtonStyle(Qt.ToolButtonTextBesideIcon if text else Qt.ToolButtonIconOnly)
        b.setAutoRaise(True)
        b.setCursor(QCursor(Qt.PointingHandCursor))
        b.clicked.connect(slot)
        self._icon_buttons.append((b, icon, False))
        return b

    def _sep(self):
        """A thin vertical separator for the toolbar."""
        line = QFrame()
        line.setObjectName('fbSep')
        line.setFrameShape(QFrame.VLine)
        return line

    def _build_ui(self):
        """Build the toolbar, conversation list, chat panel and composer."""
        self._icon_buttons = []
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        toolbar = QFrame()
        toolbar.setObjectName('fbToolbar')
        bar = QHBoxLayout(toolbar)
        bar.setContentsMargins(6, 4, 6, 4)
        bar.setSpacing(2)
        self._sidebar_btn = self._tool('', 'mdi6.dock-left', 'Show or hide the conversations',
                                       self._toggle_sidebar)
        self._sidebar_btn.setCheckable(True)
        self._sidebar_btn.setChecked(True)
        bar.addWidget(self._sidebar_btn)
        self._sidebar_sep = self._sep()
        bar.addWidget(self._sidebar_sep)
        self._toolbar_layout = bar
        self._new_chat_btn = self._tool('New chat', 'fa6s.pen-to-square', 'Start a new conversation (Ctrl+N)',
                                        lambda: self._new_conversation(switch_to=True))
        bar.addWidget(self._new_chat_btn)
        self._clear_btn = self._tool('Clear', 'fa6s.eraser', 'Clear this conversation (Ctrl+K)', self._clear_chat)
        bar.addWidget(self._clear_btn)
        bar.addWidget(self._sep())
        self._explore_btn = self._tool(
            'Explore data', 'fa6s.wand-magic-sparkles',
            'Let the model plan and test hypotheses over several turns, recording what it finds.\n'
            'Type a question first to focus it. The number of turns is set in Settings.', self._explore)
        bar.addWidget(self._explore_btn)
        bar.addWidget(self._sep())
        self._sbtn = self._tool('Model', 'fa6s.microchip', 'Choose the model, context window and checks',
                                self._open_settings)
        bar.addWidget(self._sbtn)
        self._eject_btn = self._tool('', 'fa6s.eject', 'Unload the model from memory now.\n'
                                     'It is also unloaded when IsotopeTrack closes.', self._eject_model)
        bar.addWidget(self._eject_btn)
        self._cust_btn = self._tool('', 'fa6s.font', 'Font size, preview quality, timestamps', self._open_customize)
        bar.addWidget(self._cust_btn)
        self._overflow_items = [bar.itemAt(i).widget() for i in range(bar.count())
                                if bar.itemAt(i).widget() is not None]
        self._overflow_btn = QToolButton()
        self._overflow_btn.setText('»')
        self._overflow_btn.setToolTip('More tools')
        self._overflow_btn.setAutoRaise(True)
        self._overflow_btn.setPopupMode(QToolButton.InstantPopup)
        self._overflow_menu = QMenu(self)
        self._overflow_menu.aboutToShow.connect(self._fill_overflow_menu)
        self._overflow_btn.setMenu(self._overflow_menu)
        self._overflow_btn.hide()
        bar.addWidget(self._overflow_btn)
        bar.addStretch()
        self._speed = QLabel("")
        self._speed.setObjectName('fbStatus')
        self._speed.setVisible(False)
        bar.addWidget(self._speed)
        self._usage = QLabel("")
        self._usage.setObjectName('fbStatus')
        self._usage.setVisible(False)
        bar.addWidget(self._usage)
        bar.addSpacing(8)
        self._dot = QLabel("●")
        bar.addWidget(self._dot)
        self._status = QLabel("Not connected")
        self._status.setObjectName('fbStatus')
        bar.addWidget(self._status)
        bar_right = QHBoxLayout()
        bar.addLayout(bar_right)
        bar.addSpacing(8)
        self._export_btn = QPushButton(' Export report…')
        self._export_btn.setObjectName('fbPrimary')
        self._export_btn.setToolTip("Save this conversation, with its tables, figures and code, as an HTML report")
        self._export_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._export_btn.clicked.connect(self._export_report)
        bar.addWidget(self._export_btn)
        self._hdr = toolbar
        self._toolbar_right = [self._speed, self._usage, self._dot, self._status, self._export_btn]
        for w in self._overflow_items:
            if isinstance(w, QToolButton):
                w.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Fixed)
        toolbar.installEventFilter(self)

        split = QSplitter(Qt.Horizontal)
        split.setObjectName('aiSplit')
        split.setChildrenCollapsible(False)
        split.setHandleWidth(1)
        self._split = split
        self._sidebar = QFrame()
        self._sidebar.setObjectName('aiPanel')
        self._sidebar.setMinimumWidth(190)
        sb = QVBoxLayout(self._sidebar)
        sb.setContentsMargins(8, 10, 8, 8)
        sb.setSpacing(6)
        self._sb_top = QWidget()
        self._sb_top.setObjectName('aiPlain')
        self._sb_top.setFixedHeight(0)
        sb.addWidget(self._sb_top)
        self._conv_hdr = QLabel("Conversations")
        self._conv_hdr.setObjectName('aiSection')
        sb.addWidget(self._conv_hdr)
        self._conv_list_sc = QScrollArea()
        self._conv_list_sc.setObjectName('aiPlain')
        self._conv_list_sc.setWidgetResizable(True)
        self._conv_list_sc.setFrameShape(QFrame.NoFrame)
        self._conv_list_sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._conv_list_w = QWidget()
        self._conv_list_w.setObjectName('aiPlain')
        self._conv_list_lo = QVBoxLayout(self._conv_list_w)
        self._conv_list_lo.setContentsMargins(0, 0, 0, 0)
        self._conv_list_lo.setSpacing(2)
        self._conv_list_lo.addStretch()
        self._conv_list_sc.setWidget(self._conv_list_w)
        sb.addWidget(self._conv_list_sc, stretch=1)
        split.addWidget(self._sidebar)

        main_wrap = QWidget()
        main = QVBoxLayout(main_wrap)
        main.setContentsMargins(0, 0, 0, 0)
        main.setSpacing(6)
        self._sug = QFrame()
        self._sug.setObjectName('aiPlain')
        self._sug_lo = QHBoxLayout(self._sug)
        self._sug_lo.setContentsMargins(2, 0, 2, 0)
        self._sug_lo.setSpacing(6)
        main.addWidget(self._sug)

        self._chat_panel = QFrame()
        self._chat_panel.setObjectName('fbPreview')
        cp = QVBoxLayout(self._chat_panel)
        cp.setContentsMargins(1, 1, 1, 1)
        cp.setSpacing(0)
        self._chat_stack = QStackedWidget()
        self._chat_stack.addWidget(self._conversations[0].scroll)
        self._start = StartPage()
        self._start.asked.connect(self._ask)
        self._start.model_wanted.connect(self._open_settings)
        self._middle = QStackedWidget()
        self._middle.addWidget(self._chat_stack)
        self._middle.addWidget(self._start)
        self._ready = False
        cp.addWidget(self._middle, stretch=1)
        self._think = QFrame()
        self._think.setObjectName('aiThink')
        self._think.setVisible(False)
        tl = QHBoxLayout(self._think)
        tl.setContentsMargins(14, 5, 14, 5)
        tl.setSpacing(8)
        self._tlbl = QLabel("Thinking…")
        self._tlbl.setObjectName('fbStatus')
        tl.addWidget(self._tlbl)
        prog = QProgressBar()
        prog.setRange(0, 0)
        prog.setFixedHeight(3)
        prog.setTextVisible(False)
        tl.addWidget(prog)
        cp.addWidget(self._think)
        main.addWidget(self._chat_panel, stretch=1)

        outer = QWidget()
        outer_l = QVBoxLayout(outer)
        outer_l.setContentsMargins(0, 0, 0, 0)
        outer_l.setSpacing(2)
        self._resize_handle = ComposerResizeHandle()
        self._resize_handle.setToolTip("Drag to resize the input — double-click to reset")
        self._resize_handle.delta_y.connect(self._on_composer_resize)
        self._resize_handle.reset.connect(self._reset_composer_height)
        outer_l.addWidget(self._resize_handle)
        self._composer = QFrame()
        self._composer.setObjectName('aiComposer')
        comp_l = QVBoxLayout(self._composer)
        comp_l.setContentsMargins(12, 10, 10, 8)
        comp_l.setSpacing(4)
        self._preview_row = QWidget()
        self._preview_lo = QHBoxLayout(self._preview_row)
        self._preview_lo.setContentsMargins(2, 2, 2, 2)
        self._preview_lo.setSpacing(6)
        self._preview_lo.addStretch()
        self._preview_row.setVisible(False)
        comp_l.addWidget(self._preview_row)
        self._previews = []
        self._input = AutoGrowTextEdit()
        self._input.setObjectName('aiInput')
        self._input.setPlaceholderText("Ask about your data…")
        self._input.submit.connect(self._send)
        self._input.installEventFilter(self)
        comp_l.addWidget(self._input)
        bottom = QHBoxLayout()
        bottom.setContentsMargins(0, 0, 0, 0)
        bottom.setSpacing(8)
        self._attach_btn = QToolButton()
        self._attach_btn.setObjectName('aiAttach')
        self._model_pick = ModelButton(self._finder)
        self._model_pick.chosen.connect(self._pick_model)
        self._model_pick.settings_wanted.connect(self._open_settings)
        self._effort_pick = EffortButton()
        self._effort_pick.chosen.connect(self._pick_effort)
        self._attach_btn.setToolTip("Attach an image, PDF or text file")
        self._attach_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._attach_btn.clicked.connect(self._attach_file)
        self._icon_buttons.append((self._attach_btn, 'fa6s.plus', False))
        bottom.addWidget(self._attach_btn)
        bottom.addWidget(self._model_pick)
        bottom.addWidget(self._effort_pick)
        bottom.addStretch()
        self._counter = QLabel(self.COMPOSER_HINT)
        self._counter.setObjectName('aiHint')
        self._input.char_changed.connect(self._update_counter)
        bottom.addWidget(self._counter)
        self._stop = QPushButton()
        self._stop.setObjectName('aiStopRound')
        self._stop.setToolTip("Stop the model and any running code now (Esc)")
        self._stop.setCursor(QCursor(Qt.PointingHandCursor))
        self._stop.setVisible(False)
        self._stop.clicked.connect(self._do_stop)
        self._icon_buttons.append((self._stop, 'fa6s.stop', True))
        bottom.addWidget(self._stop)
        self._sendb = QPushButton()
        self._sendb.setObjectName('aiSend')
        self._sendb.setToolTip("Send (Enter)")
        self._sendb.setCursor(QCursor(Qt.PointingHandCursor))
        self._sendb.clicked.connect(self._send)
        self._icon_buttons.append((self._sendb, 'fa6s.arrow-up', True))
        bottom.addWidget(self._sendb)
        comp_l.addLayout(bottom)
        self._queue = QueuePanel()
        self._queue.edited.connect(self._edit_waiting)
        self._queue.resumed.connect(self._next_question)
        outer_l.addWidget(self._queue)
        outer_l.addWidget(self._composer)
        self._build_claude(outer_l, bar_right)
        main.addWidget(outer)
        self._inp_frame = outer
        right_col = QWidget()
        right_col.setObjectName('aiMain')
        right_lo = QVBoxLayout(right_col)
        self._right_lo = right_lo
        right_lo.setContentsMargins(8, 8, 8, 8)
        right_lo.setSpacing(6)
        right_lo.addWidget(toolbar)
        right_lo.addWidget(main_wrap, stretch=1)
        split.addWidget(right_col)
        split.setStretchFactor(0, 0)
        split.setStretchFactor(1, 1)
        split.setSizes([220, 1000])
        root.addWidget(split, stretch=1)
        split.splitterMoved.connect(lambda *_: self._save_sidebar_state())

        self._attach_bar = self._preview_row
        self._attach_lbl = self._counter

        from PySide6.QtGui import QShortcut
        QShortcut(QKeySequence("Ctrl+K"), self).activated.connect(self._clear_chat)
        QShortcut(QKeySequence("Ctrl+N"), self).activated.connect(
            lambda: self._new_conversation(switch_to=True))
        QShortcut(QKeySequence("Escape"), self).activated.connect(
            lambda: self._do_stop() if self._working else None)

        self._add_conv_list_item(self._conversations[0], is_current=True)

        self._restore_sidebar_state()
        self._apply_theme()
        global_theme.themeChanged.connect(self._on_global_theme_change)
        self._update_sug(None)

    _SIDEBAR_VISIBLE_KEY = "ui/ai_sidebar_visible"
    _SIDEBAR_WIDTH_KEY = "ui/ai_sidebar_width"

    def _toggle_sidebar(self):
        """Show or hide the conversation list, and remember the choice."""
        self._sidebar.setVisible(self._sidebar_btn.isChecked())
        self._update_toolbar_inset()
        self._save_sidebar_state()

    def _save_sidebar_state(self):
        """Remember whether the conversation list is shown and how wide it is."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        settings.setValue(self._SIDEBAR_VISIBLE_KEY, self._sidebar_btn.isChecked())
        if self._sidebar.isVisible() and self._sidebar.width() > 0:
            settings.setValue(self._SIDEBAR_WIDTH_KEY, self._sidebar.width())

    def _restore_sidebar_state(self):
        """Apply the conversation list width and visibility chosen last time."""
        settings = QSettings("IsotopeTrack", "IsotopeTrack")
        try:
            width = int(settings.value(self._SIDEBAR_WIDTH_KEY, 220))
        except (TypeError, ValueError):
            width = 220
        visible = str(settings.value(self._SIDEBAR_VISIBLE_KEY, True)).lower() not in ("false", "0")
        total = sum(self._split.sizes()) or 1220
        self._split.setSizes([max(190, width), max(1, total - width)])
        self._sidebar_btn.setChecked(visible)
        self._sidebar.setVisible(visible)
        self._update_toolbar_inset()

    def _on_glass_active(self, inset):
        """Frosted backdrop is on: the conversation list runs up under the window buttons.

        The show/hide button moves into the title row, next to the window buttons.
        """
        self._glass_inset = inset
        self._sb_top.setFixedHeight(max(0, inset - 6))
        if inset:
            size = 28
            self._sidebar_btn.setFixedSize(size, size)
            self._sidebar_btn.setIconSize(QSize(20, 20))
            x, y = 78, max(0, (inset - size) // 2)
            geo = window_glass.window_buttons_geometry(self)
            if geo is not None:
                x = int(round(geo[0] + 12))
                y = max(0, int(round(geo[1] - size / 2)))
            self._sidebar_btn.setParent(self)
            self._sidebar_btn.move(x, y)
            self._sidebar_btn.show()
            self._sidebar_btn.raise_()
            self._sidebar_sep.hide()
            center = y + size / 2
            bar_h = self._hdr.sizeHint().height()
            self._right_lo.setContentsMargins(8, max(0, int(round(center - bar_h / 2))), 8, 8)
        self._update_toolbar_inset()
        self._apply_theme()

    def _update_toolbar_inset(self):
        """Keep the toolbar clear of the window buttons when the list is hidden."""
        bar = getattr(self, '_toolbar_layout', None)
        if bar is None:
            return
        inset = getattr(self, '_glass_inset', 0)
        left = 6
        if inset and not self._sidebar.isVisible():
            left = self._sidebar_btn.x() + self._sidebar_btn.width()
        bar.setContentsMargins(left, 4, 6, 4)
        QTimer.singleShot(0, self, self._fit_toolbar)

    def _fit_toolbar(self):
        """Hide toolbar tools from the right when they do not fit, behind a » menu.

        Runs from a zero-delay timer, so the window may already be deleted when
        it fires (a last resize as the window closes); it then does nothing.
        """
        import shiboken6
        if not shiboken6.isValid(self):
            return
        bar = getattr(self, '_toolbar_layout', None)
        if bar is None:
            return
        items = [w for w in self._overflow_items if w is not self._sidebar_btn]
        margins = bar.contentsMargins()
        spacing = bar.spacing()
        room = self._hdr.width() - margins.left() - margins.right() - 24
        room -= sum(w.sizeHint().width() + spacing for w in self._toolbar_right if not w.isHidden())
        if self._sidebar_btn.parent() is self._hdr:
            room -= self._sidebar_btn.sizeHint().width() + spacing
        total = sum(w.sizeHint().width() + spacing for w in items)
        hidden = []
        if total > room:
            room -= self._overflow_btn.sizeHint().width() + spacing
            used = 0
            for w in items:
                width = w.sizeHint().width() + spacing
                if hidden or used + width > room:
                    hidden.append(w)
                else:
                    used += width
        visible = [w for w in items if w not in hidden]
        while hidden and visible and visible[-1].objectName() == 'fbSep':
            hidden.insert(0, visible.pop())
        for w in items:
            w.setVisible(w not in hidden)
        self._overflow_hidden = hidden
        self._overflow_btn.setVisible(bool(hidden))

    def _fill_overflow_menu(self):
        """List the tools that did not fit in the toolbar."""
        menu = self._overflow_menu
        menu.clear()
        for w in getattr(self, '_overflow_hidden', []):
            if isinstance(w, QToolButton):
                label = w.text() or w.toolTip().split('\n')[0].split(' (')[0]
                menu.addAction(w.icon(), label, w.click)
            elif w.objectName() == 'fbSep' and menu.actions():
                menu.addSeparator()

    def _tell(self, text):
        """Write a remark into the conversation; an empty one keeps its start page."""
        if self._widgets:
            self._add_ai(text)

    def _open_customize(self):
        """Open the appearance settings."""
        d = CustomizeDialog(self)
        d.applied.connect(self._apply_theme) 
        d.exec()
        release_window(d)

    def _update_counter(self, n_chars):
        """Show the composer's character count and token estimate.

        Args:
            n_chars (int): Characters typed.
        """
        if not n_chars:
            self._counter.setText(self.COMPOSER_HINT)
            return
        tokens = max(0, round(n_chars / 3.5))
        self._counter.setText(f"{n_chars:,} characters · ~{tokens:,} tokens")

    def eventFilter(self, obj, event):
        """Outline the message box while typing; re-fit the toolbar when it resizes."""
        from PySide6.QtCore import QEvent
        if obj is getattr(self, '_hdr', None) and event.type() == QEvent.Resize:
            QTimer.singleShot(0, self, self._fit_toolbar)
        if obj is getattr(self, '_input', None) and event.type() in (QEvent.FocusIn, QEvent.FocusOut):
            self._composer.setProperty('focused', event.type() == QEvent.FocusIn)
            self._composer.style().unpolish(self._composer)
            self._composer.style().polish(self._composer)
        return super().eventFilter(obj, event)

    def _add_conv_list_item(self, conv, is_current=False):
        """Create the sidebar entry for an existing Conversation."""
        item = ConversationListItem(conv.id, conv.title, is_current=is_current)
        item.selected.connect(self._switch_conversation)
        item.deleted.connect(self._delete_conversation)
        self._conv_list_lo.insertWidget(self._conv_list_lo.count() - 1, item)
        self._conv_items[conv.id] = item

    def _new_conversation(self, switch_to=True):
        """Create a new conversation, add it to the stack and sidebar."""
        if self._working:
            return   
        existing_titles = {c.title for c in self._conversations}
        if "New chat" not in existing_titles:
            title = "New chat"
        else:
            n = 2
            while f"New chat {n}" in existing_titles:
                n += 1
            title = f"New chat {n}"
        conv = Conversation(title=title)
        self._conversations.append(conv)
        self._chat_stack.addWidget(conv.scroll)
        self._add_conv_list_item(conv, is_current=False)
        if switch_to:
            self._switch_conversation(conv.id)

    def _switch_conversation(self, conv_id):
        """Switch to the conversation with the given id. Saves the current draft
        (composer text + attachments) and restores the target's draft."""
        if self._working:
            return  
        target_idx = None
        for i, c in enumerate(self._conversations):
            if c.id == conv_id:
                target_idx = i; break
        if target_idx is None or target_idx == self._current_idx:
            return

        cur = self._cur
        cur.draft_text  = self._input.toPlainText()
        cur.draft_files = list(self._pending_files)

        old_item = self._conv_items.get(cur.id)
        if old_item: old_item.set_current(False)

        self._current_idx = target_idx
        self._chat_stack.setCurrentWidget(self._cur.scroll)

        new_item = self._conv_items.get(self._cur.id)
        if new_item: new_item.set_current(True)

        self._clear_attachments()
        self._input.setPlainText(self._cur.draft_text or "")
        for entry in (self._cur.draft_files or []):
            self._pending_files.append(entry)
            kind = entry.get('type', 'text')
            img_b64 = entry.get('data') if kind == 'image' else None
            self._add_preview(entry.get('name', '?'), kind, entry, image_b64=img_b64)

        self._update_sug(self.current_data)
        self._show_waiting(self._cur)
        self._scrollb()

    def _delete_conversation(self, conv_id):
        """Delete a conversation. If it's the current one, switch to a neighbour.
        If it's the last conversation, replace it with a fresh empty one."""
        if self._working:
            return
        idx = None
        for i, c in enumerate(self._conversations):
            if c.id == conv_id:
                idx = i; break
        if idx is None: return

        if len(self._conversations) == 1:
            self._clear_chat()
            return

        conv = self._conversations[idx]
        if conv.of_claude:
            self.claude_gave_up()
        was_current = (idx == self._current_idx)

        item = self._conv_items.pop(conv_id, None)
        if item:
            item.setParent(None); item.deleteLater()

        self._chat_stack.removeWidget(conv.scroll)
        conv.scroll.setParent(None); conv.scroll.deleteLater()

        del self._conversations[idx]

        if was_current:
            new_idx = max(0, idx - 1)
            self._current_idx = new_idx
            self._chat_stack.setCurrentWidget(self._cur.scroll)
            new_item = self._conv_items.get(self._cur.id)
            if new_item: new_item.set_current(True)
            self._clear_attachments()
            self._input.setPlainText(self._cur.draft_text or "")
            for entry in (self._cur.draft_files or []):
                self._pending_files.append(entry)
                kind = entry.get('type', 'text')
                img_b64 = entry.get('data') if kind == 'image' else None
                self._add_preview(entry.get('name','?'), kind, entry, image_b64=img_b64)
            self._update_sug(self.current_data)
            self._show_waiting(self._cur)
            self._scrollb()
        elif idx < self._current_idx:
            self._current_idx -= 1
        self._tell_project()

    def _maybe_set_conv_title(self, text):
        """If the current conversation still has its auto-generated title and
        the user just sent their first message, derive a short title from it."""
        conv = self._cur
        if not conv._auto_title: return
        if not text: return
        title = text.strip().split('\n', 1)[0]
        if len(title) > 32: title = title[:30].rstrip() + '…'
        conv.title       = title
        conv._auto_title = False
        item = self._conv_items.get(conv.id)
        if item: item.set_title(title)

    def _set_sidebar_enabled(self, enabled):
        """Enable/disable conversation switching (used during streaming)."""
        self._new_chat_btn.setEnabled(enabled)
        for item in self._conv_items.values():
            item.setEnabled(enabled)

    def _attach_file(self):
        """Let the user attach an image, PDF or text file to the next message."""
        path, _ = QFileDialog.getOpenFileName(
            self, "Attach File", "",
            "Supported files (*.png *.jpg *.jpeg *.bmp *.tiff *.webp "
            "*.pdf *.txt *.csv *.json *.md *.tsv);;"
            "Images (*.png *.jpg *.jpeg *.bmp *.tiff *.webp);;"
            "Documents (*.pdf *.txt *.csv *.json *.md *.tsv)")
        if not path: return
        ext  = os.path.splitext(path)[1].lower()
        name = os.path.basename(path)

        if ext in IMAGE_EXTS:
            data, mime = read_image_b64(path)
            entry = {'type':'image','name':name,'data':data,'mime':mime}
            self._pending_files.append(entry)
            self._add_preview(name, 'image', entry, image_b64=data)

        elif ext == '.pdf':
            text = extract_pdf_text(path)
            if text == "__MISSING_PYPDF__":
                self._add_ai("PDF reading requires pypdf.\nInstall with:  `pip install pypdf`")
                return
            if not text:
                self._add_ai(f"Could not extract text from **{name}**.")
                return
            entry = {'type':'text','name':name,'content':text}
            self._pending_files.append(entry)
            self._add_preview(name, 'pdf', entry)

        else:
            try:
                content = read_text_file(path)
                entry = {'type':'text','name':name,'content':content}
                self._pending_files.append(entry)
                self._add_preview(name, 'text', entry)
            except Exception as e:
                _itk_log.exception("Handled exception in _attach_file")
                self._add_ai(f"Could not read **{name}**: {e}")

    def _add_preview(self, name, kind, entry, image_b64=None):
        """Show an inline preview chip inside the composer"""
        prev = AttachmentPreview(name, kind, image_b64=image_b64)
        prev._entry = entry  
        prev.removed.connect(self._remove_preview)
        self._preview_lo.insertWidget(self._preview_lo.count() - 1, prev)
        self._previews.append(prev)
        self._preview_row.setVisible(True)

    def _remove_preview(self, prev):
        """Remove one preview chip and its pending file."""
        entry = getattr(prev, '_entry', None)
        if entry in self._pending_files:
            self._pending_files.remove(entry)
        if prev in self._previews:
            self._previews.remove(prev)
        prev.setParent(None); prev.deleteLater()
        if not self._previews:
            self._preview_row.setVisible(False)

    def _clear_attachments(self):
        """Remove every pending attachment from the composer."""
        for prev in list(self._previews):
            prev.setParent(None); prev.deleteLater()
        self._previews.clear()
        self._pending_files.clear()
        self._preview_row.setVisible(False)

    def _on_composer_resize(self, dy):
        """User dragged the resize handle. dy > 0 = drag down (shrink),
        dy < 0 = drag up (grow)."""
        cur = self._input.get_forced_height() or self._input.height()
        new_h = cur - dy
        self._input.set_forced_height(new_h)

    def _reset_composer_height(self):
        """Double-click on the handle → back to auto-grow."""
        self._input.set_forced_height(None)

    def _on_tok(self, t):
        """Append a streamed token to the live reply.

        Args:
            t (str): Token text.
        """
        if self._user_stopped: return
        if self._sb: self._sb.append(t); self._scrollb()

    def _on_usage(self, prompt_tokens, completion_tokens):
        """Show the token counts reported by the backend for the last reply.

        Args:
            prompt_tokens (int): Tokens the server consumed for the prompt.
            completion_tokens (int): Tokens the server generated.
        """
        if not (prompt_tokens or completion_tokens):
            return
        self._session_tokens = getattr(self, '_session_tokens', 0) + \
            prompt_tokens + completion_tokens
        limit = int(self._cfg.get('num_ctx', 8192) or 8192)
        share = f" · {prompt_tokens * 100 // limit}% of {limit:,} ctx" if limit else ""
        self._usage.setVisible(not self._cur.of_claude)
        self._usage.setText(
            f"{prompt_tokens:,} in · {completion_tokens:,} out{share} · "
            f"session {self._session_tokens:,}")
        self._usage.setToolTip(
            "Tokens reported by the model server for the last message, and the "
            "running total for this session.")

    def _on_thought(self, characters):
        """Show that the model is thinking, and how much it thought.

        Args:
            characters (int): Length of its thoughts so far.
        """
        if not self._user_stopped:
            self._tlbl.setText(f"Thinking… {characters // 5:,} words")

    def _on_stats(self, n, el):
        """Show the generation speed.

        Args:
            n (int): Tokens so far.
            el (float): Seconds elapsed.
        """
        if self._user_stopped: return
        if el > 0: self._speed.setText(f"{n/el:.1f} tok/s")

    MAX_AI_RETRIES = 3

    def _enable(self):
        """Re-enable the composer and the sidebar."""
        self._stop.setVisible(False)
        self._input.setPlaceholderText("Ask about your data…")
        self._set_sidebar_enabled(True)
        self._input.setFocus()

    def _style_sug_btn(self, btn):
        """Mark a suggestion chip for the window stylesheet.

        Args:
            btn (QPushButton): The chip.
        """
        btn.setObjectName('aiChip')

    def _update_sug_style(self):
        """Kept for callers; chips are styled by the window stylesheet."""

    def _on_global_theme_change(self, name):
        """Follow the application theme.

        Args:
            name (str): ``light`` or ``dark``.
        """
        self._apply_theme()

    def _window_qss(self):
        """The Figure Builder stylesheet plus the chat window's own pieces."""
        from results.figure_builder.ui import look
        p = look.palette()
        size = fs()
        if getattr(self, '_glass_active', False):
            from tools.theme import glass_rgba
            panel_bg = glass_rgba(p, p.bg_secondary)
            dialog_bg = "transparent"
        else:
            panel_bg = p.bg_secondary
            dialog_bg = p.bg_primary
        return look.window_qss(p) + f"""
        QFrame#aiPanel {{
            background: {panel_bg};
            border: none;
            border-right: 1px solid {p.border_subtle};
            border-radius: 0px;
        }}
        QDialog#aiChatDialog {{ background: {dialog_bg}; }}
        QWidget#aiMain {{ background: {p.bg_primary}; }}
        QSplitter#aiSplit::handle {{ background: {p.border_subtle}; }}
        QLabel#aiSection {{
            color: {p.text_muted}; font-size: {fs(-3)}px; font-weight: 700;
            letter-spacing: 0.6px; text-transform: uppercase; padding-left: 4px;
        }}
        QScrollArea#aiPlain, QWidget#aiPlain, QFrame#aiPlain {{ background: transparent; border: none; }}
        QFrame#fbPreview QScrollArea {{ background: transparent; border: none; }}
        QFrame#aiThink {{ background: {p.bg_secondary}; border-top: 1px solid {p.border_subtle}; }}
        QFrame#aiComposer {{
            background: {p.bg_secondary};
            border: 1px solid {p.border};
            border-radius: 16px;
        }}
        QFrame#aiComposer[focused="true"] {{ border: 1px solid {p.accent}; }}
        QLabel#aiHint {{ color: {p.text_muted}; font-size: {fs(-3)}px; background: transparent; }}
        QToolButton#aiAttach {{
            background: transparent; border: 1px solid {p.border}; border-radius: 15px;
            min-width: 30px; max-width: 30px; min-height: 30px; max-height: 30px; padding: 0;
        }}
        QFrame#aiThink QProgressBar {{ background: {p.border_subtle}; border: none; border-radius: 1px;
            min-height: 3px; max-height: 3px; }}
        QFrame#aiThink QProgressBar::chunk {{ background: {p.accent}; border-radius: 1px; }}
        QToolButton#aiPick {{
            background: transparent; border: none; border-radius: 6px; color: {p.text_secondary};
            font-size: {fs(-2)}px; padding: 5px 8px;
        }}
        QToolButton#aiPick:hover {{ background: {p.bg_hover}; color: {p.text_primary}; }}
        QToolButton#aiPick::menu-indicator {{ image: none; width: 0; }}
        QFrame#aiQueue {{ background: {p.bg_secondary}; border: 1px solid {p.border_subtle}; border-radius: 12px; }}
        QLabel#aiWaiting {{ color: {p.text_primary}; font-size: {fs(-1)}px; background: transparent; }}
        QToolButton#aiRowTool {{
            background: transparent; border: none; border-radius: 5px; color: {p.text_secondary};
            font-size: {fs(-3)}px; padding: 3px 7px;
        }}
        QToolButton#aiRowTool:hover {{ background: {p.bg_hover}; color: {p.text_primary}; }}
        QToolButton#aiAttach:hover {{ background: {p.accent_soft}; border-color: {p.accent}; }}
        QPushButton#aiSend, QPushButton#aiStopRound {{
            border: none; border-radius: 17px; padding: 0;
            min-width: 34px; max-width: 34px; min-height: 34px; max-height: 34px;
        }}
        QPushButton#aiSend {{ background: {p.accent}; }}
        QPushButton#aiSend:hover {{ background: {p.accent_hover}; }}
        QPushButton#aiSend:disabled {{ background: {p.disabled}; }}
        QPushButton#aiStopRound {{ background: {p.danger}; }}
        QPushButton#aiStopRound:hover {{ background: {p.danger_border}; }}
        QPlainTextEdit#aiInput {{
            border: none; background: transparent; color: {p.text_primary};
            font-size: {size}px; padding: 6px 4px;
        }}
        QPushButton#aiChip {{
            background: {p.bg_secondary};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 13px;
            padding: 4px 12px;
            font-weight: 500;
            font-size: {fs(-2)}px;
        }}
        QPushButton#aiChip:hover {{ background: {p.accent_soft}; border-color: {p.accent}; }}
        QPushButton#aiStop {{
            background: {p.danger};
            color: {p.text_inverse};
            border: none;
            padding: 6px 14px;
        }}
        QPushButton#aiStop:hover {{ background: {p.danger_border}; }}
        QPushButton#fbPrimary:disabled {{ background: {p.disabled}; }}
        QFrame#fbPreview {{ background: {p.bg_secondary}; }}
        QLabel#aiHello {{ color: {p.text_primary}; font-size: {fs(7)}px; font-weight: 600; background: transparent; }}
        QLabel#aiAbout {{ color: {p.text_secondary}; font-size: {size}px; background: transparent; }}
        QFrame#aiQuestion {{ background: {p.bg_primary}; border: 1px solid {p.border_subtle}; border-radius: 10px; }}
        QFrame#aiQuestion:hover, QFrame#aiQuestion:focus {{ background: {p.accent_soft}; border-color: {p.accent}; }}
        QFrame#aiQuestion QLabel {{ background: transparent; }}
        QFrame#aiQuestion[off="true"] QLabel {{ color: {p.text_muted}; }}
        QFrame#aiRow {{ background: transparent; border: none; }}
        QFrame#aiCard QHeaderView {{ background: {p.bg_tertiary}; border: none; }}
        QFrame#aiCard QTableWidget, QFrame#aiCard QTableView {{ border-radius: 4px; }}
        QFrame#aiCard {{
            background: {p.bg_secondary};
            border: 1px solid {p.border_subtle};
            border-radius: 8px;
        }}
        QFrame#aiStep {{
            background: {p.bg_tertiary};
            border: 1px solid {p.border_subtle};
            border-radius: 6px;
        }}
        QLabel#aiCardTitle {{ color: {p.text_primary}; font-weight: 600; font-size: {fs(-1)}px; }}
        QLabel#aiNote {{ color: {p.text_secondary}; font-size: {fs(-2)}px; }}
        QLabel#aiBadge {{
            color: {p.text_secondary}; background: {p.bg_tertiary};
            border: 1px solid {p.border_subtle}; border-radius: 9px;
            padding: 1px 8px; font-size: {fs(-3)}px;
        }}
        QPushButton#aiSmall {{
            padding: 2px 9px; font-weight: 500; font-size: {fs(-3)}px; border-radius: 5px;
        }}
        QPushButton#aiSmall:checked {{ background: {p.accent_soft}; border-color: {p.accent}; }}
        QPushButton#aiLink {{
            background: transparent; border: none; color: {p.accent};
            padding: 2px 0; font-weight: 600; font-size: {fs(-2)}px; text-align: left;
        }}
        QPushButton#aiLink:hover {{ color: {p.accent_hover}; }}
        QFrame#aiCard QProgressBar {{ background: {p.border_subtle}; border: none; border-radius: 2px; }}
        QFrame#aiCard QProgressBar::chunk {{ background: {p.accent}; border-radius: 2px; }}
        """

    def _set_dot(self, kind):
        """Colour the connection dot.

        Args:
            kind (str): ``success_dot``, ``error_dot`` or another colour name.
        """
        self._dot_kind = kind
        self._dot.setStyleSheet(f"color:{Theme.c(kind)};font-size:10px;background:transparent;")

    def _apply_theme(self):
        """Restyle the whole window for the current theme and font size."""
        from results.figure_builder.ui import look
        p = look.palette()
        self.setStyleSheet(self._window_qss())
        if hasattr(self, '_sidebar_btn'):
            self._sidebar_btn.setStyleSheet(
                "QToolButton { border: none; border-radius: 6px; padding: 2px; background: transparent; }"
                "QToolButton:checked { background: transparent; }"
                f"QToolButton:hover {{ background: {p.bg_hover}; }}")
        for button, name, inverse in getattr(self, '_icon_buttons', []):
            try:
                button.setIcon(_icon(name, p.text_inverse if inverse else look.icon_color()))
            except RuntimeError:
                pass
        self._set_dot(getattr(self, '_dot_kind', 'text_tertiary'))
        for conv in self._conversations:
            conv.apply_theme()
        for it in self._conv_items.values():
            it.apply_theme()
        for prev in getattr(self, '_previews', []):
            prev.apply_theme()
        if hasattr(self, '_start'):
            self._start.show_icon(_icon('fa6s.wand-magic-sparkles', p.accent))
        if hasattr(self, '_resize_handle'):
            self._resize_handle.apply_theme()
            self._resize_handle.update()

    def _add_user(self, t):
        """Show a user message.

        Args:
            t (str): Message text.
        """
        b = TextBubble(t, True); self._widgets.append(b)
        self._show_start()
        self._cl.insertWidget(self._cl.count()-1, b); self._scrollb(force=True)

    def _add_ai(self, t):
        """Show an assistant message.

        Args:
            t (str): Markdown text.
        """
        b = TextBubble(t, False); self._widgets.append(b)
        self._show_start()
        self._cl.insertWidget(self._cl.count()-1, b); self._scrollb()

    def _scrollb(self, force=False):
        """Scroll the chat to the newest message, unless the user scrolled up to read.

        Args:
            force (bool): Scroll even then, as after the user sends a message.
        """
        conv = self._cur
        QTimer.singleShot(50, lambda c=conv, f=force: c.scroll_to_end(f))

    def shutdown(self, release=False):
        """Stop background work, and optionally free the model's memory.

        Args:
            release (bool): Also unload the models used and stop servers the
                app started. The application does this when it quits.
        """
        self._queue.clear()
        self.claude_gave_up()
        self._next_cfg = self._next_data = None
        if self._working:
            try:
                self._do_stop()
            except Exception:
                _itk_log.exception("Handled exception stopping the request")
        for name in ('_probe', '_worker', '_code_worker'):
            thread = getattr(self, name, None)
            if thread is None:
                continue
            setattr(self, name, None)
            retire_thread(thread)
        if release:
            from results.ai.servers import release_models
            release_models()

    def closeEvent(self, event):
        """Stop any running request when the window closes, and free the model's memory if set to."""
        try:
            self.shutdown(release=False)
            self._loading = None
            if self._cfg.get('unload_on_close', True):
                self._free_model_memory("when the AI window closed")
        except Exception:
            _itk_log.exception("Handled exception in closeEvent")
        super().closeEvent(event)

