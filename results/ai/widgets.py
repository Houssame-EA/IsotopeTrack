"""Chat window building blocks: message bubbles, tables, figures and inputs."""
import base64
import logging
import os
import re
import time
import uuid

import numpy as np
import shiboken6
from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtGui import QColor, QCursor, QPixmap
from PySide6.QtWidgets import (
    QApplication, QComboBox, QFileDialog, QFrame, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QPlainTextEdit, QProgressBar, QPushButton, QScrollArea,
    QSizePolicy, QTextEdit, QVBoxLayout, QWidget,
)

from widget.results_table_view import ResultsTableView

from results.ai.sandbox import to_float
from results.ai.theme import CODE_RE, UI_PREFS, Theme, fs, inline_markdown, md_to_html, strip_thinking

_itk_log = logging.getLogger("IsotopeTrack.results.ai.widgets")

STREAM_RENDER_INTERVAL = 80


class AttachmentChip(QFrame):
    """Visual file-attachment card on the user side. No thumbnail — just icon + name + info."""
    _ICONS = {'image': '🖼', 'pdf': '📄', 'text': '📝',
              'csv': '📊', 'json': '{}', 'default': '📎'}
    _TYPE_LABELS = {
        '.pdf':'PDF', '.txt':'Text', '.csv':'CSV', '.json':'JSON',
        '.md':'Markdown', '.tsv':'TSV', '.png':'Image', '.jpg':'Image',
        '.jpeg':'Image', '.bmp':'Image', '.tiff':'Image', '.webp':'Image',
    }

    def __init__(self, name, kind, info=''):
        """Create the card.

        Args:
            name (str): File name.
            kind (str): ``image``, ``pdf`` or ``text``.
            info (str): Extra detail such as the size.
        """
        super().__init__()
        self.setObjectName('aiRow')
        ext = os.path.splitext(name)[1].lower()
        type_label = self._TYPE_LABELS.get(ext, kind.upper())
        self.setContentsMargins(0, 3, 0, 3)

        root = QHBoxLayout(self); root.setContentsMargins(0,0,0,0)
        root.addStretch()

        self._card = QFrame()
        self._card.setMaximumWidth(300)
        cl = QHBoxLayout(self._card); cl.setContentsMargins(12, 10, 14, 10); cl.setSpacing(11)

        icon_w = QLabel(self._ICONS.get(kind, self._ICONS['default']))
        icon_w.setAlignment(Qt.AlignCenter)
        icon_w.setFixedSize(40, 40)
        icon_w.setStyleSheet("font-size:24px;border:none;background:transparent;")
        cl.addWidget(icon_w)

        text_col = QVBoxLayout(); text_col.setSpacing(3)
        display_name = name if len(name) <= 26 else name[:23] + '…'
        self._name_lbl = QLabel(display_name)
        self._name_lbl.setToolTip(name)
        parts = [type_label]
        if info: parts.append(info)
        self._info_lbl = QLabel('  •  '.join(parts))
        text_col.addWidget(self._name_lbl)
        text_col.addWidget(self._info_lbl)
        cl.addLayout(text_col, stretch=1)
        root.addWidget(self._card)
        self.apply_theme()

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs(); fs2 = fs(-2)
        if Theme.is_dark():
            bg, bd, fg, fg2 = '#1C2E4A', '#2D4A6E', '#CBD5E1', '#64748B'
        else:
            bg, bd, fg, fg2 = '#EFF6FF', '#BFDBFE', '#1E3A5F', '#4B6282'
        self._card.setStyleSheet(
            f"QFrame{{background:{bg};border:1px solid {bd};"
            f"border-radius:14px;border-bottom-right-radius:4px;}}")
        self._name_lbl.setStyleSheet(
            f"color:{fg};font-size:{size}px;font-weight:600;"
            f"background:transparent;border:none;")
        self._info_lbl.setStyleSheet(
            f"color:{fg2};font-size:{fs2}px;"
            f"background:transparent;border:none;")


class AttachmentPreview(QFrame):
    """
    with an image thumbnail (or file icon), filename, and a remove (×) button
    overlaid on the top-right corner.
    """
    removed = Signal(object)  
    _ICONS  = {'image':'🖼','pdf':'📄','text':'📝','csv':'📊','json':'{}','default':'📎'}

    def __init__(self, name, kind, image_b64=None):
        """Create the preview.

        Args:
            name (str): File name.
            kind (str): ``image``, ``pdf`` or ``text``.
            image_b64 (str): Image data for a thumbnail.
        """
        super().__init__()
        self._name = name
        self.setFixedHeight(58)
        self.setMinimumWidth(160)
        lo = QHBoxLayout(self); lo.setContentsMargins(8, 10, 28, 8); lo.setSpacing(8)

        self._thumb = QLabel(); self._thumb.setFixedSize(38, 38)
        self._thumb.setAlignment(Qt.AlignCenter)
        if kind == 'image' and image_b64:
            try:
                pix = QPixmap()
                pix.loadFromData(base64.b64decode(image_b64))
                scaled = pix.scaled(38, 38, Qt.KeepAspectRatioByExpanding,
                                    Qt.SmoothTransformation)
                self._thumb.setPixmap(scaled)
                self._thumb.setScaledContents(True)
                self._thumb.setStyleSheet("border-radius:6px;background:transparent;")
            except Exception:
                _itk_log.exception("Handled exception in __init__")
                self._thumb.setText(self._ICONS['image'])
                self._thumb.setStyleSheet("font-size:20px;background:transparent;")
        else:
            self._thumb.setText(self._ICONS.get(kind, self._ICONS['default']))
            self._thumb.setStyleSheet("font-size:20px;background:transparent;")
        lo.addWidget(self._thumb)

        disp = name if len(name) <= 18 else name[:15] + '…'
        self._lbl = QLabel(disp); self._lbl.setToolTip(name)
        lo.addWidget(self._lbl, stretch=1)

        self._x = QPushButton("✕", self)
        self._x.setFixedSize(22, 22)
        self._x.setCursor(QCursor(Qt.PointingHandCursor))
        self._x.setToolTip("Remove this file")
        self._x.clicked.connect(lambda: self.removed.emit(self))
        self._x.raise_()

        self.apply_theme()

    def resizeEvent(self, event):
        """Keep the remove button in the top-right corner."""
        super().resizeEvent(event)
        if hasattr(self, '_x'):
            self._x.move(self.width() - self._x.width() - 4, 4)

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs(-2)
        if Theme.is_dark():
            bg, bd, fg = '#243449', '#34506E', '#CBD5E1'
            x_bg, x_fg, x_hover_bg, x_hover_fg = '#334155', '#E2E8F0', '#DC2626', '#FFFFFF'
        else:
            bg, bd, fg = '#F1F5F9', '#CBD5E1', '#334155'
            x_bg, x_fg, x_hover_bg, x_hover_fg = '#FFFFFF', '#475569', '#EF4444', '#FFFFFF'
        self.setStyleSheet(
            f"AttachmentPreview{{background:{bg};border:1px solid {bd};border-radius:10px;}}")
        self._lbl.setStyleSheet(
            f"color:{fg};font-size:{size}px;font-weight:500;background:transparent;border:none;")
        self._x.setStyleSheet(
            f"QPushButton{{background:{x_bg};color:{x_fg};border:1px solid {bd};"
            f"border-radius:11px;font-size:12px;font-weight:700;padding:0;}}"
            f"QPushButton:hover{{background:{x_hover_bg};color:{x_hover_fg};"
            f"border-color:{x_hover_bg};}}")


class TextBubble(QFrame):
    """A chat message, from the user or the assistant."""
    def __init__(self, text, is_user=False, at=None):
        """Create the message.

        Args:
            text (str): Plain text for the user, markdown for the assistant.
            is_user (bool): Whether the user wrote it.
            at (float): When it was written, in seconds since 1970; now when None.
        """
        super().__init__()
        self.setObjectName('aiRow')
        self._text = text; self._iu = is_user
        written = time.localtime(at)
        today = written[:3] == time.localtime()[:3]
        self._ts = time.strftime("%H:%M" if today else "%Y-%m-%d %H:%M", written)
        self.setContentsMargins(0, 2, 0, 2)

        root = QVBoxLayout(self); root.setContentsMargins(0,0,0,0); root.setSpacing(0)
        row  = QHBoxLayout(); row.setContentsMargins(0,0,0,0); row.setSpacing(6)

        self._b = QFrame()
        bl = QVBoxLayout(self._b); bl.setSpacing(4)

        if is_user:
            self._b.setMaximumWidth(UI_PREFS['bubble_max_width'])
            bl.setContentsMargins(16, 10, 16, 10)
        else:
            self._b.setMaximumWidth(16_777_215)
            bl.setContentsMargins(0, 4, 8, 4)

        self._l = QLabel(); self._l.setWordWrap(True)
        self._l.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        if not is_user:
            self._l.setTextFormat(Qt.RichText)
            self._l.setOpenExternalLinks(True)
            self._l.setTextInteractionFlags(
                Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        else:
            self._l.setTextInteractionFlags(Qt.TextSelectableByMouse)
        bl.addWidget(self._l)

        if not is_user:
            footer = QHBoxLayout(); footer.setContentsMargins(0,3,0,0); footer.setSpacing(6)
            self._ts_lbl = QLabel(self._ts)
            self._ts_lbl.setVisible(UI_PREFS['show_timestamps'])
            footer.addWidget(self._ts_lbl)
            self._copy_btn = QPushButton("\u2398 Copy")
            self._copy_btn.setFixedHeight(20)
            self._copy_btn.setCursor(QCursor(Qt.PointingHandCursor))
            self._copy_btn.clicked.connect(self._copy_text)
            footer.addWidget(self._copy_btn)
            footer.addStretch()
            bl.addLayout(footer)
        else:
            self._ts_lbl = None; self._copy_btn = None

        if is_user:
            row.addStretch(); row.addWidget(self._b)
        else:
            row.addWidget(self._b, stretch=1)

        root.addLayout(row)
        self.apply_theme()

    def _copy_text(self):
        """Copy the message text to the clipboard."""
        plain = re.sub(r'<[^>]+>', '', self._text)
        QApplication.clipboard().setText(plain.strip())
        if self._copy_btn:
            self._copy_btn.setText("\u2713 Copied")
            QTimer.singleShot(1500, lambda: self._copy_btn.setText("\u2398 Copy")
                              if self._copy_btn else None)

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs(); fs2 = fs(-2)
        if self._iu:
            self._b.setStyleSheet(
                f"QFrame{{background:{Theme.c('user_bubble')};"
                f"border-radius:18px;border-bottom-right-radius:4px;}}")
            self._l.setStyleSheet(
                f"color:{Theme.c('user_text')};font-size:{size}px;line-height:1.5;")
            self._l.setText(self._text)
        else:
            self._b.setStyleSheet("QFrame{background:transparent;border:none;}")
            self._l.setStyleSheet(
                f"color:{Theme.c('text')};font-size:{size}px;line-height:1.65;")
            self._l.setText(md_to_html(self._text))
            if self._ts_lbl:
                self._ts_lbl.setStyleSheet(
                    f"color:{Theme.c('text_tertiary')};font-size:{fs2}px;")
                self._ts_lbl.setVisible(UI_PREFS['show_timestamps'])
            if self._copy_btn:
                self._copy_btn.setStyleSheet(
                    f"QPushButton{{background:transparent;border:none;"
                    f"color:{Theme.c('text_tertiary')};font-size:{fs2}px;padding:0 2px;}}"
                    f"QPushButton:hover{{color:{Theme.c('accent')};}}")


class StreamBubble(QFrame):
    """The assistant's reply while it is being written."""
    def __init__(self):
        """Create an empty reply that renders at a steady rate."""
        super().__init__()
        self.setObjectName('aiRow')
        self._raw = ""; self._pend = []
        self.setContentsMargins(0, 2, 0, 2)
        lo = QVBoxLayout(self); lo.setContentsMargins(0,0,0,0)
        w = QHBoxLayout(); w.setContentsMargins(0,0,0,0)
        self._b = QFrame()
        self._b.setMaximumWidth(16_777_215) 
        bl = QVBoxLayout(self._b); bl.setContentsMargins(0, 4, 8, 4)
        self._l = QLabel(); self._l.setWordWrap(True); self._l.setTextFormat(Qt.RichText)
        self._l.setTextInteractionFlags(
            Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        self._l.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        bl.addWidget(self._l); w.addWidget(self._b, stretch=1); lo.addLayout(w)
        self._t = QTimer(self); self._t.setInterval(STREAM_RENDER_INTERVAL)
        self._t.timeout.connect(self._flush); self.apply_theme()

    def append(self, tok):
        """Queue a streamed token.

        Args:
            tok (str): Token text.
        """
        self._pend.append(tok)
        if not self._t.isActive(): self._t.start()

    def _flush(self):
        """Render the tokens received so far."""
        if not self._pend: self._t.stop(); return
        self._raw += ''.join(self._pend); self._pend.clear()
        d = strip_thinking(self._raw).strip()
        self._l.setText(md_to_html(d) + f'<span style="color:{Theme.c("accent")};">▊</span>')

    def finalise(self, full=None):
        """Stop streaming and show the final text without code blocks.

        Args:
            full (str): The complete reply, which replaces what was streamed.
        """
        self._t.stop()
        if self._pend: self._raw += ''.join(self._pend); self._pend.clear()
        if full is not None:
            self._raw = full
        d = strip_thinking(self._raw).strip()
        d = CODE_RE.sub('', d)
        self._l.setText(md_to_html(d.strip()))

    def get_text(self):
        """Return the raw text received."""
        return self._raw

    def text(self):
        """str: What was received so far, without the thinking of the model."""
        return strip_thinking(self._raw + ''.join(self._pend)).strip()

    @property
    def has_text(self):
        """bool: Whether something of it can be read, beside code."""
        return bool(CODE_RE.sub('', self.text()).strip())

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs()
        self._b.setStyleSheet("QFrame{background:transparent;border:none;}")
        self._l.setStyleSheet(
            f"color:{Theme.c('text')};font-size:{size}px;line-height:1.65;")


class ExplorationBubble(QFrame):
    """Panel that follows an exploration: plan, live findings, steps and summary.

    Styled like the app's other panels. The plan and the findings stay
    visible while the model works; each turn's code, tables and figures sit
    in a folded list of steps; the summary appears at the bottom.
    """

    def __init__(self, question):
        """Create the panel.

        Args:
            question (str): What the user asked to explore.
        """
        super().__init__()
        self.setObjectName('aiCard')
        self._question = question
        self._steps = 0
        self._expanded = False
        self._plan = []
        self._ledger = None
        self._summary = ''
        self._rich = []
        self._children = []
        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 12)
        root.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(8)
        self._title_lbl = QLabel("Exploration")
        self._title_lbl.setObjectName('aiCardTitle')
        head.addWidget(self._title_lbl)
        head.addStretch()
        self._badge = QLabel("Turn 0")
        self._badge.setObjectName('aiBadge')
        head.addWidget(self._badge)
        root.addLayout(head)
        self._q_lbl = QLabel(question)
        self._q_lbl.setObjectName('aiNote')
        self._q_lbl.setWordWrap(True)
        root.addWidget(self._q_lbl)
        prog_row = QHBoxLayout()
        prog_row.setSpacing(8)
        self._prog_lbl = QLabel("Starting…")
        self._prog_lbl.setObjectName('aiNote')
        self._prog_lbl.setWordWrap(True)
        prog_row.addWidget(self._prog_lbl, 1)
        self._prog_bar = QProgressBar()
        self._prog_bar.setRange(0, 0)
        self._prog_bar.setFixedWidth(120)
        self._prog_bar.setMaximumHeight(4)
        self._prog_bar.setTextVisible(False)
        prog_row.addWidget(self._prog_bar)
        root.addLayout(prog_row)
        self._plan_hdr, self._plan_lbl = self._section(root, "Plan")
        self._findings_hdr, self._findings_lbl = self._section(root, "Findings")
        self._summary_hdr, self._summary_lbl = self._section(root, "Summary")
        self._toggle_btn = QPushButton("Show steps")
        self._toggle_btn.setObjectName('aiLink')
        self._toggle_btn.setCursor(QCursor(Qt.PointingHandCursor))
        self._toggle_btn.clicked.connect(self._toggle_expand)
        self._toggle_btn.setVisible(False)
        root.addWidget(self._toggle_btn, alignment=Qt.AlignLeft)
        self._steps_frame = QFrame()
        self._steps_frame.setObjectName('aiPlain')
        self._steps_lo = QVBoxLayout(self._steps_frame)
        self._steps_lo.setContentsMargins(0, 2, 0, 2)
        self._steps_lo.setSpacing(8)
        self._steps_frame.setVisible(False)
        root.addWidget(self._steps_frame)
        self.apply_theme()

    def _section(self, layout, title):
        """Add a hidden section header and its rich-text body."""
        hdr = QLabel(title)
        hdr.setObjectName('aiSection')
        body = QLabel("")
        body.setWordWrap(True)
        body.setTextFormat(Qt.RichText)
        body.setTextInteractionFlags(Qt.TextSelectableByMouse | Qt.LinksAccessibleByMouse)
        hdr.setVisible(False)
        body.setVisible(False)
        layout.addWidget(hdr)
        layout.addWidget(body)
        return hdr, body

    def set_progress(self, turn, max_turns, text=""):
        """Show the current turn and what the model is doing.

        Args:
            turn (int): Current turn.
            max_turns (int): Turn budget.
            text (str): Status line.
        """
        self._badge.setText(f"Turn {turn} of {max_turns}")
        if text:
            self._prog_lbl.setText(text)

    def set_plan(self, items):
        """Show the model's hypotheses.

        Args:
            items (list): Hypotheses in order.
        """
        if not items:
            return
        self._plan = list(items)
        self._render_plan()
        self._plan_hdr.setVisible(True)
        self._plan_lbl.setVisible(True)

    def _render_plan(self):
        """Render the plan as a numbered list."""
        if self._plan:
            self._plan_lbl.setText(md_to_html('\n'.join(f"{i}. {h}" for i, h in enumerate(self._plan, 1))))

    def set_findings(self, ledger):
        """Show the findings recorded so far.

        Args:
            ledger (FindingsLedger): The findings.
        """
        if not len(ledger):
            return
        self._ledger = ledger
        self._render_findings()
        self._findings_hdr.setVisible(True)
        self._findings_lbl.setVisible(True)

    def _render_findings(self):
        """Render the findings with a coloured mark for supported ones."""
        if self._ledger is None:
            return
        ok = Theme.c('success_dot')
        no = Theme.c('text_tertiary')
        fg = Theme.c('text')
        rows = []
        for f in self._ledger.ranked()[:14]:
            mark = (f'<span style="color:{ok};font-weight:700;">✓</span>' if f.supported
                    else f'<span style="color:{no};font-weight:700;">✗</span>')
            rows.append(f'<tr><td style="padding:2px 8px 2px 0;vertical-align:top;">{mark}</td>'
                        f'<td style="padding:2px 0;color:{fg};">{inline_markdown(f.line(), Theme.c("bg_tertiary"))}</td></tr>')
        self._findings_lbl.setText('<table cellspacing="0">' + ''.join(rows) + '</table>')

    def add_step(self, turn_num, rationale, code, result):
        """Add one turn to the list of steps.

        Args:
            turn_num (int): Turn number.
            rationale (str): The model's short reason for the query.
            code (str): The code that ran.
            result (ExecResult): What it produced.
        """
        self._steps += 1
        self._steps_lo.addWidget(self._build_step_widget(turn_num, rationale, code, result))
        self._update_toggle()
        self._toggle_btn.setVisible(True)

    def set_summary(self, summary_md):
        """Show the final summary and stop the progress bar.

        Args:
            summary_md (str): Summary in markdown.
        """
        self._prog_lbl.setText(f"Finished after {self._steps} turn{'s' if self._steps != 1 else ''}")
        self._badge.setText("Done")
        self._prog_bar.setVisible(False)
        self._summary = summary_md or "(no summary provided)"
        self._summary_lbl.setText(md_to_html(self._summary))
        self._summary_hdr.setVisible(True)
        self._summary_lbl.setVisible(True)
        self.apply_theme()

    def mark_cancelled(self, reason="stopped by user"):
        """Show that the exploration ended early.

        Args:
            reason (str): Why it ended.
        """
        self._prog_lbl.setText(f"Ended early — {reason}")
        self._badge.setText("Stopped")
        self._prog_bar.setVisible(False)
        if self._steps:
            self._summary = (f"No summary was written. The {self._steps} step"
                             f"{'s' if self._steps != 1 else ''} and the findings above are still available.")
            self._summary_hdr.setText("Ended early")
            self._summary_lbl.setText(md_to_html(self._summary))
            self._summary_hdr.setVisible(True)
            self._summary_lbl.setVisible(True)
        self.apply_theme()

    def _update_toggle(self):
        """Refresh the show/hide steps button text."""
        n = self._steps
        self._toggle_btn.setText(f"{'Hide' if self._expanded else 'Show'} {n} step{'s' if n != 1 else ''}")

    def _toggle_expand(self):
        """Show or hide the steps."""
        self._expanded = not self._expanded
        self._steps_frame.setVisible(self._expanded)
        self._update_toggle()

    def _build_step_widget(self, turn_num, rationale, code, result):
        """Build the view of one turn."""
        f = QFrame()
        f.setObjectName('aiStep')
        lo = QVBoxLayout(f)
        lo.setContentsMargins(10, 8, 10, 8)
        lo.setSpacing(6)
        hdr = QLabel(f"Turn {turn_num}")
        hdr.setObjectName('aiCardTitle')
        lo.addWidget(hdr)
        if rationale and rationale.strip():
            r = QLabel()
            r.setWordWrap(True)
            r.setTextFormat(Qt.RichText)
            r.setObjectName('aiNote')
            r.setText(md_to_html(rationale.strip()))
            self._rich.append((r, rationale.strip()))
            lo.addWidget(r)
        children = []
        from results.ai.check_view import figure_widget
        if result is not None:
            for tbl in result.tables:
                try:
                    children.append(InteractiveTableBubble(tbl['headers'], tbl['rows'], tbl.get('title', ''),
                                                           note=tbl.get('note', '')))
                except Exception:
                    _itk_log.exception("Could not show an exploration table")
            for fig in result.figures:
                try:
                    children.append(figure_widget(fig, later=True))
                except Exception:
                    _itk_log.exception("Could not show an exploration figure")
            if result.text:
                shown = result.text if len(result.text) <= 1500 else result.text[:1500] + "\n... [truncated]"
                children.append(OutputBubble(shown))
            if result.error:
                children.append(NoticeBubble(result.error, kind='error'))
        if code:
            children.append(CodeBubble(code))
        for w in children:
            lo.addWidget(w)
        self._children.extend(children)
        return f

    def apply_theme(self):
        """Re-render rich text and restyle the nested tables, figures and code."""
        self._render_plan()
        self._render_findings()
        if self._summary:
            self._summary_lbl.setText(md_to_html(self._summary))
        for lbl, text in self._rich:
            try:
                lbl.setText(md_to_html(text))
            except RuntimeError:
                pass
        for w in self._children:
            try:
                w.apply_theme()
            except RuntimeError:
                pass


class InteractiveTableBubble(QFrame):
    """A result table: sortable, filterable, with column statistics and export.

    Figures are left to the model, which draws one designed for the result,
    so the table itself only shows numbers.
    """

    MAX_COL_W = 280

    def __init__(self, headers, rows, title="Query result", note=''):
        """Create the table.

        Args:
            headers (list): Column names.
            rows (list): Rows of display strings.
            title (str): Caption.
            note (str): Test results or caveats shown under the caption.
        """
        super().__init__()
        self.setObjectName('aiCard')
        self._headers = headers
        self._all_rows = rows
        self._title = title
        self.setContentsMargins(0, 4, 0, 4)
        root = QVBoxLayout(self)
        root.setContentsMargins(10, 8, 10, 10)
        root.setSpacing(6)

        top = QHBoxLayout()
        top.setSpacing(6)
        self._title_lbl = QLabel(title)
        self._title_lbl.setObjectName('aiCardTitle')
        top.addWidget(self._title_lbl)
        self._badge = QLabel(f"{len(rows)} rows")
        self._badge.setObjectName('aiBadge')
        top.addWidget(self._badge)
        top.addStretch()
        self._filter = QLineEdit()
        self._filter.setPlaceholderText("Filter…")
        self._filter.setFixedWidth(170)
        self._filter.textChanged.connect(self._apply_filter)
        top.addWidget(self._filter)
        self._stats_btn = QPushButton("Σ Stats")
        self._stats_btn.setObjectName('aiSmall')
        self._stats_btn.setCheckable(True)
        self._stats_btn.toggled.connect(self._toggle_stats)
        top.addWidget(self._stats_btn)
        copy_btn = QPushButton("Copy")
        copy_btn.setObjectName('aiSmall')
        copy_btn.setToolTip("Copy the visible rows, tab-separated, to paste into Excel")
        copy_btn.clicked.connect(self._copy_tsv)
        top.addWidget(copy_btn)
        csv_btn = QPushButton("CSV…")
        csv_btn.setObjectName('aiSmall')
        csv_btn.setToolTip("Save the visible rows as a CSV file")
        csv_btn.clicked.connect(self._export_csv)
        top.addWidget(csv_btn)
        root.addLayout(top)

        self._note_lbl = QLabel(note or '')
        self._note_lbl.setObjectName('aiNote')
        self._note_lbl.setWordWrap(True)
        self._note_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self._note_lbl.setVisible(bool(note))
        root.addWidget(self._note_lbl)

        self._stats_frame = QFrame()
        self._stats_frame.setVisible(False)
        sl = QHBoxLayout(self._stats_frame)
        sl.setContentsMargins(0, 0, 0, 0)
        sl.setSpacing(8)
        sl.addWidget(QLabel("Column"))
        self._stats_col = QComboBox()
        self._numeric_cols = []
        for i, h in enumerate(headers):
            vals = [r[i] for r in rows if i < len(r) and r[i]]
            sample = vals[:10]
            if sample and all(to_float(str(v).replace('%', '')) is not None for v in sample):
                self._numeric_cols.append((i, h))
                self._stats_col.addItem(h)
        sl.addWidget(self._stats_col)
        self._stats_lbl = QLabel("")
        self._stats_lbl.setObjectName('aiNote')
        self._stats_lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        sl.addWidget(self._stats_lbl, stretch=1)
        self._stats_col.currentIndexChanged.connect(self._refresh_stats)
        root.addWidget(self._stats_frame)

        self._table = ResultsTableView()
        self._table.set_display_options(align_numbers=True, tooltips=True)
        self._table.set_table(headers, [])
        self._table.setAlternatingRowColors(True)
        self._table.setWordWrap(False)
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.Interactive)
        self._table.horizontalHeader().setStretchLastSection(False)
        self._table.verticalHeader().setVisible(False)
        self._table.horizontalHeader().sectionClicked.connect(self._on_col_click)
        self._table_h = 120
        root.addWidget(self._table)
        self._populate(rows)
        self._refresh_stats()
        self.apply_theme()

    def _populate(self, rows):
        """Fill the table with rows.

        Args:
            rows (list): Rows to show.
        """
        self._table.set_table(self._headers, [[str(v) for v in row] for row in rows])
        self._fit_columns()
        self._fit_height()
        self._badge.setText(f"{len(rows)} rows")

    def _fit_columns(self):
        """Size columns to their content, within a maximum width."""
        t = self._table
        t.resizeColumnsToContents()
        for c in range(t.columnCount()):
            if t.columnWidth(c) > self.MAX_COL_W:
                t.setColumnWidth(c, self.MAX_COL_W)
            else:
                t.setColumnWidth(c, t.columnWidth(c) + 12)

    def _fit_height(self):
        """Make the table exactly as tall as its rows, up to a limit."""
        t = self._table
        rows = t.verticalHeader().length()
        header = t.horizontalHeader().sizeHint().height()
        scroll = t.horizontalScrollBar().sizeHint().height()
        self._table_h = int(min(rows + header + scroll + 2 * t.frameWidth() + 4, 420))
        t.setFixedHeight(self._table_h)

    def showEvent(self, event):
        """Refit once the table is laid out with its real fonts."""
        super().showEvent(event)
        self._fit_columns()
        self._fit_height()

    def _apply_filter(self, text):
        """Show only rows containing the filter text.

        Args:
            text (str): Filter text.
        """
        text = text.lower()
        filtered = [r for r in self._all_rows if not text or any(text in str(v).lower() for v in r)]
        self._populate(filtered)

    def _on_col_click(self, col_idx):
        """Select the clicked column in the statistics strip."""
        for ci, (idx, _) in enumerate(self._numeric_cols):
            if idx == col_idx:
                self._stats_col.setCurrentIndex(ci)
                break

    def _toggle_stats(self, checked):
        """Show or hide the column statistics.

        Args:
            checked (bool): Show them.
        """
        self._stats_frame.setVisible(checked)
        if checked:
            self._refresh_stats()

    def _refresh_stats(self):
        """Compute statistics of the selected numeric column."""
        if not self._numeric_cols:
            self._stats_lbl.setText("No numeric column")
            return
        ci = self._stats_col.currentIndex()
        if ci < 0:
            return
        col_idx = self._numeric_cols[ci][0]
        vals = [to_float(str(r[col_idx]).replace('%', '')) for r in self._all_rows if col_idx < len(r)]
        vals = [v for v in vals if v is not None]
        if not vals:
            self._stats_lbl.setText("No numeric data")
            return
        a = np.array(vals)
        self._stats_lbl.setText(
            f"N {len(a):,}  ·  mean {np.mean(a):.4g}  ·  median {np.median(a):.4g}  ·  "
            f"SD {np.std(a):.4g}  ·  min {np.min(a):.4g}  ·  max {np.max(a):.4g}")

    def _visible_rows(self):
        """The rows currently shown, in their current order."""
        t = self._table
        return [[t.cell_text(r, c) for c in range(t.columnCount())]
                for r in range(t.rowCount())]

    def _copy_tsv(self):
        """Copy the visible rows as tab-separated text."""
        lines = ['\t'.join(self._headers)] + ['\t'.join(r) for r in self._visible_rows()]
        QApplication.clipboard().setText('\n'.join(lines))

    def _export_csv(self):
        """Save the visible rows as a CSV file."""
        import csv
        safe = re.sub(r'[^\w\- ]+', '', self._title).strip().replace(' ', '_') or 'table'
        path, _ = QFileDialog.getSaveFileName(self, "Export CSV", f"{safe}.csv", "CSV (*.csv)")
        if not path:
            return
        with open(path, "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(self._headers)
            w.writerows(self._visible_rows())

    def apply_theme(self):
        """Refit after a font or theme change; colours come from the window stylesheet."""
        self._fit_columns()
        self._fit_height()


class OutputBubble(QFrame):
    """Fallback plain-text output for non-tabular results."""
    def __init__(self, text):
        """Create the view.

        Args:
            text (str): Printed output.
        """
        super().__init__()
        self.setObjectName('aiRow')
        self.setContentsMargins(0,4,0,4)
        lo = QVBoxLayout(self); lo.setContentsMargins(0,0,0,0); lo.setSpacing(2)
        hdr = QLabel("▶ Query result")
        hdr.setStyleSheet(
            f"color:{Theme.c('text_secondary')};font-size:{fs(-2)}px;padding:0 4px;")
        lo.addWidget(hdr)
        self._te = QTextEdit(); self._te.setReadOnly(True)
        self._te.setPlainText(text)
        lines = text.count('\n') + 1
        self._te.setFixedHeight(min(max(60, lines * (fs() + 4) + 20), 400))
        lo.addWidget(self._te)
        self.apply_theme()

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs(-1)
        self._te.setStyleSheet(
            f"QTextEdit{{background:{Theme.c('output_bg')};color:{Theme.c('output_text')};"
            f"border:0.5px solid {Theme.c('output_border')};border-radius:8px;"
            f"font-family:monospace;font-size:{size}px;padding:8px;}}")


class NoticeBubble(QFrame):
    """A short notice in the app's toast style: an error, a warning or a note."""

    _KINDS = {'error': ('error_dot', '⚠'), 'warn': ('warn_dot', '⚠'), 'info': ('accent', 'ℹ')}

    def __init__(self, text, kind='warn'):
        """Create the notice.

        Args:
            text (str): Message.
            kind (str): ``error``, ``warn`` or ``info``.
        """
        super().__init__()
        self.setObjectName('aiRow')
        self._kind = kind if kind in self._KINDS else 'warn'
        self.setContentsMargins(0, 3, 0, 3)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        self._card = QFrame()
        self._card.setObjectName('aiNotice')
        cl = QHBoxLayout(self._card)
        cl.setContentsMargins(10, 6, 12, 6)
        cl.setSpacing(8)
        self._icon = QLabel(self._KINDS[self._kind][1])
        self._icon.setAlignment(Qt.AlignTop)
        cl.addWidget(self._icon)
        self._lbl = QLabel(text)
        self._lbl.setWordWrap(True)
        self._lbl.setTextInteractionFlags(Qt.TextSelectableByMouse)
        cl.addWidget(self._lbl, 1)
        lo.addWidget(self._card)
        self.apply_theme()

    def apply_theme(self):
        """Restyle for the current theme."""
        accent = Theme.c(self._KINDS[self._kind][0])
        self._card.setStyleSheet(
            f"QFrame#aiNotice{{background:{Theme.c('surface')};border:1px solid {Theme.c('border_light')};"
            f"border-left:3px solid {accent};border-radius:6px;}}")
        self._icon.setStyleSheet(f"color:{accent};font-size:{fs(-1)}px;background:transparent;border:none;")
        self._lbl.setStyleSheet(
            f"color:{Theme.c('text')};font-size:{fs(-2)}px;background:transparent;border:none;")


class CodeBubble(QFrame):
    """The code that produced a result, folded away until asked for."""

    def __init__(self, code, expanded=False):
        """Create the view.

        Args:
            code (str): Python source.
            expanded (bool): Start unfolded.
        """
        super().__init__()
        self.setObjectName('aiRow')
        self._code = code
        self.setContentsMargins(0, 2, 0, 2)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(2)
        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        self._toggle = QPushButton()
        self._toggle.setCursor(QCursor(Qt.PointingHandCursor))
        self._toggle.clicked.connect(self._flip)
        row.addWidget(self._toggle)
        row.addStretch()
        self._copy = QPushButton("⎘ Copy code")
        self._copy.setCursor(QCursor(Qt.PointingHandCursor))
        self._copy.clicked.connect(self._copy_code)
        row.addWidget(self._copy)
        lo.addLayout(row)
        self._view = QPlainTextEdit()
        self._view.setReadOnly(True)
        self._view.setPlainText(code)
        lines = code.count('\n') + 1
        self._view.setFixedHeight(min(max(60, lines * (fs(-2) + 6) + 20), 360))
        self._view.setLineWrapMode(QPlainTextEdit.NoWrap)
        lo.addWidget(self._view)
        self._expanded = expanded
        self._view.setVisible(expanded)
        self._update()
        self.apply_theme()

    def _update(self):
        """Refresh the fold button."""
        self._toggle.setText("▼ Hide code" if self._expanded else "▶ Show code")

    def _flip(self):
        """Fold or unfold the code."""
        self._expanded = not self._expanded
        self._view.setVisible(self._expanded)
        self._update()

    def _copy_code(self):
        """Copy the code to the clipboard."""
        QApplication.clipboard().setText(self._code)
        self._copy.setText("✓ Copied")
        QTimer.singleShot(1500, lambda: self._copy.setText("⎘ Copy code"))

    def apply_theme(self):
        """Restyle for the current theme."""
        link = (f"QPushButton{{background:transparent;border:none;color:{Theme.c('text_tertiary')};"
                f"font-size:{fs(-3)}px;padding:0 2px;text-align:left;}}"
                f"QPushButton:hover{{color:{Theme.c('accent')};}}")
        self._toggle.setStyleSheet(link)
        self._copy.setStyleSheet(link)
        self._view.setStyleSheet(
            f"QPlainTextEdit{{background:{Theme.c('code_bg')};color:{Theme.c('code_text')};"
            f"border:none;border-radius:6px;font-family:Menlo,Consolas,monospace;"
            f"font-size:{fs(-2)}px;padding:6px;}}")


class FigureWindow(QWidget):
    """A figure in its own resizable window, with zoom and pan."""

    def __init__(self, figure, title, parent=None):
        """Open the window.

        Args:
            figure (Figure): The figure to show.
            title (str): Window title.
            parent (QWidget): Owner.
        """
        super().__init__(parent, Qt.Window)
        from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg, NavigationToolbar2QT
        self._fig = figure
        self._size = tuple(figure.get_size_inches())
        self.setWindowTitle(title or "Figure")
        lo = QVBoxLayout(self)
        self._canvas = FigureCanvasQTAgg(figure)
        lo.addWidget(NavigationToolbar2QT(self._canvas, self))
        lo.addWidget(self._canvas, stretch=1)
        self.resize(int(self._size[0] * 110), int(self._size[1] * 110) + 50)

    def closeEvent(self, event):
        """Give the figure back its original size so exports stay as drawn."""
        try:
            from matplotlib.backends.backend_agg import FigureCanvasAgg
            self._fig.set_size_inches(*self._size)
            FigureCanvasAgg(self._fig)
        except Exception:
            _itk_log.exception("Could not restore the figure size")
        super().closeEvent(event)


class FigureBubble(QFrame):
    """A figure the model drew, with copy, save and pop-out.

    The preview is a crisp image of the figure at the size the model chose,
    scaled down only when the window is narrower. Saving always uses the
    original size at publication resolution.
    """

    PREVIEW_DPI = 200
    PICTURE_DPI = 100
    PAGE_DPI = 300
    SETTLED = 200

    def __init__(self, figure, title='', code=None, png=None, later=False):
        """Create the card.

        Args:
            figure (Figure): The figure; None when only its picture is left, as in a project from
                another version of matplotlib.
            title (str): Caption.
            code (str): The code that drew it, shown folded.
            png (bytes): The picture, for when the figure cannot be drawn.
            later (bool): Show the picture now, and draw the figure when it is on screen.
        """
        super().__init__()
        self.setObjectName('aiRow')
        self._fig = figure
        self._png = png or b''
        self._later = bool(later and png and figure is not None)
        self._title = title or 'Figure'
        self._window = None
        self._pix = None
        self._dark = None
        self.setContentsMargins(0, 4, 0, 4)
        lo = QVBoxLayout(self)
        lo.setContentsMargins(0, 0, 0, 0)
        lo.setSpacing(2)
        hdr = QHBoxLayout()
        hdr.setContentsMargins(6, 2, 6, 2)
        self._title_lbl = QLabel(f"▶ {self._title}")
        hdr.addWidget(self._title_lbl)
        hdr.addStretch()
        self._btns, self.live, self.code = [], [], None
        for text, slot, tip in (("⤢ Open", self._pop_out, "Open in a window with zoom and pan"),
                                ("⎘ Copy", self._copy_image, "Copy the image to the clipboard"),
                                ("↓ Save…", self._save, "Save as PNG, SVG, PDF or TIFF"),
                                ("→ Figure Builder", self._to_builder, "Put it on a page of the Figure Builder")):
            b = QPushButton(text)
            b.setToolTip(tip)
            b.setCursor(QCursor(Qt.PointingHandCursor))
            b.clicked.connect(slot)
            hdr.addWidget(b)
            self._btns.append(b)
        lo.addLayout(hdr)
        self._img = QLabel()
        self._img.setAlignment(Qt.AlignLeft | Qt.AlignTop)
        self._img.setMinimumWidth(1)
        lo.addWidget(self._img)
        if code:
            self._code = CodeBubble(code)
            lo.addWidget(self._code)
        else:
            self._code = None
        self._render()
        self.apply_theme()

    def call(self, name):
        """Show another name over the figure; a saved file keeps its title.

        Args:
            name (str): The name.
        """
        self._title_lbl.setText(name)
        self._title_lbl.setToolTip(self._title)

    def paintEvent(self, event):
        """Draw a figure that waits, once it stays on screen."""
        super().paintEvent(event)
        if self._later:
            self._later = False
            QTimer.singleShot(self.SETTLED, self, self._draw_waiting)

    def _draw_waiting(self):
        """Draw the figure in place of its picture, unless it was scrolled away meanwhile."""
        if self.visibleRegion().isEmpty():
            self._later = True
        else:
            self._render()
            self.apply_theme()

    def _render(self):
        """Draw the preview image in the current theme."""
        from results.ai.figures import render_png
        self._dark = Theme.is_dark()
        png, dpi = self._png, self.PICTURE_DPI
        if self._fig is not None and not self._later:
            try:
                png, dpi = render_png(self._fig, dpi=self.PREVIEW_DPI, dark=self._dark), self.PREVIEW_DPI
            except Exception as e:
                _itk_log.exception("Figure preview failed")
                self._fig = None
                self._img.setText(f"⚠ Could not draw the figure: {e}")
        self._btns[0].setVisible(self._fig is not None)
        if not png:
            return
        pix = QPixmap()
        pix.loadFromData(png)
        pix.setDevicePixelRatio(dpi / 100.0)
        self._pix = pix
        self._fit()

    def _fit(self):
        """Scale the preview to the available width."""
        if self._pix is None:
            return
        ratio = self._pix.devicePixelRatio()
        logical_w = self._pix.width() / ratio
        avail = max(200, self.width() - 12) if self.width() > 50 else logical_w
        if logical_w > avail:
            scaled = self._pix.scaledToWidth(int(avail * ratio), Qt.SmoothTransformation)
            scaled.setDevicePixelRatio(ratio)
            self._img.setPixmap(scaled)
        else:
            self._img.setPixmap(self._pix)

    def resizeEvent(self, event):
        """Keep the preview within the chat width."""
        super().resizeEvent(event)
        self._fit()

    def _white(self):
        """The figure in its publication version, as a PNG file and its pixels per inch."""
        from results.ai.figures import render_png
        if self._fig is None:
            return self._png, self.PICTURE_DPI
        return render_png(self._fig, dpi=self.PAGE_DPI), self.PAGE_DPI

    def panels(self):
        """The figure for the Figure Builder: a panel for each plot, whose parts can be changed.

        Returns:
            list[dict]: Their settings. One panel with a finished picture when the figure has something that the
            Figure Builder cannot draw, and none when it cannot be drawn at all.
        """
        import matplotlib
        from results.ai.figures import figure_rc
        from results.figure_builder.core.from_matplotlib import panels_of
        from results.figure_builder.core.images import picture_panel
        try:
            if self._fig is not None:
                with matplotlib.rc_context(figure_rc(self._fig)):
                    panels = panels_of(self._fig)
                if panels:
                    return panels
            return [picture_panel(*self._white())]
        except Exception:
            _itk_log.exception("Could not draw the figure for another window")
            return []

    def draw_live(self, check, own):
        """Take what the Figure Builder needs to draw the figure from the particles.

        Args:
            check (dict): Of the figure, see :func:`results.ai.check.check_result`.
            own (bool): This is the figure of the app. The code of the AI stands for it only when both are the same.
        """
        self.live = list(check.get("live") or []) if own else []
        if check.get("code") and (not own or check.get("state") == "same"):
            self.code = check["code"], int(check.get("number") or 0), check.get("data") or ""
        if any(self.live) or self.code:
            self._btns[3].setToolTip("Put it on a page of the Figure Builder, drawn from your samples")

    def _copy_image(self):
        """Copy the figure for other programs, and for the Figure Builder."""
        from results.figure_builder.ui.clipboard import copy_images
        panels, picture = self.panels(), QPixmap()
        if panels and picture.loadFromData(self._white()[0]):
            copy_images(panels, picture)
            self._say(1, "✓ Copied")

    def _to_builder(self):
        """Put the figure on a page of the Figure Builder."""
        send = getattr(self.window(), 'send_figure', None)
        if send is not None and send(self, self._btns[3]):
            self._say(3, "✓ Sent")

    def _say(self, place, text):
        """Show for a moment on a button that it worked."""
        button = self._btns[place]
        usual = button.text()
        if usual != text:
            button.setText(text)
            QTimer.singleShot(1500, button, lambda: button.setText(usual))

    def _save(self):
        """Save the figure at its original size and publication resolution."""
        import matplotlib
        from results.ai.figures import figure_rc
        kinds = "PNG, 300 dpi (*.png);;SVG (*.svg);;PDF (*.pdf);;TIFF, 300 dpi (*.tiff)"
        if self._fig is None:
            kinds = "PNG (*.png)"
        safe = re.sub(r'[^\w\- ]+', '', self._title).strip().replace(' ', '_') or 'figure'
        path, chosen = QFileDialog.getSaveFileName(
            self, "Save figure", f"{safe}.png", kinds)
        if not path:
            return
        ext = os.path.splitext(path)[1].lower()
        if not ext:
            ext = {'SVG': '.svg', 'PDF': '.pdf', 'TIFF': '.tiff'}.get(chosen.split(' ')[0].rstrip(','), '.png')
            path += ext
        try:
            if self._fig is None:
                with open(path, 'wb') as file:
                    file.write(self._png)
                return
            with matplotlib.rc_context(figure_rc(self._fig)):
                self._fig.savefig(path, dpi=300, bbox_inches='tight', facecolor='white')
        except Exception as e:
            _itk_log.exception("Saving the figure failed")
            self._title_lbl.setText(f"⚠ Could not save: {e}")

    def _pop_out(self):
        """Open the figure in its own window."""
        if self._window is None or not self._window.isVisible():
            self._window = FigureWindow(self._fig, self._title, self.window())
        self._window.show()
        self._window.raise_()

    def apply_theme(self):
        """Restyle for the current theme."""
        self._title_lbl.setStyleSheet(f"color:{Theme.c('text_secondary')};font-size:{fs(-2)}px;font-weight:600;")
        for b in self._btns:
            b.setStyleSheet(
                f"QPushButton{{background:transparent;border:0.5px solid {Theme.c('border')};"
                f"border-radius:5px;padding:2px 8px;font-size:{fs(-3)}px;color:{Theme.c('text_secondary')};}}"
                f"QPushButton:hover{{background:{Theme.c('accent_surface')};color:{Theme.c('accent')};}}")
        from results.ai.figures import DARK_PREVIEW
        paper = DARK_PREVIEW['paper'] if Theme.is_dark() and self._fig is not None else '#ffffff'
        self._img.setStyleSheet(f"background:{paper};border:1px solid {Theme.c('border_light')};"
                                f"border-radius:6px;padding:4px;")
        if getattr(self, '_dark', None) is not None and self._dark != Theme.is_dark():
            self._render()
        if self._code is not None:
            self._code.apply_theme()


class AutoGrowTextEdit(QPlainTextEdit):
    """Text input that grows and shrinks with content. Enter sends; Shift+Enter newline.
    Can also be manually resized via set_forced_height() — when set, auto-grow is
    bypassed and the input stays at the user-chosen height.
    """
    submit       = Signal()
    char_changed = Signal(int)

    _MIN_H = 40
    _MAX_H = 600          
    _AUTO_MAX_H = 240   

    def __init__(self, parent=None):
        """Create the input.

        Args:
            parent (QWidget): Owner.
        """
        super().__init__(parent)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(self._MIN_H)
        self.setFrameShape(QFrame.NoFrame)
        self._forced_h = None  
        self.textChanged.connect(self._on_changed)

    def set_forced_height(self, h):
        """Lock the input to a specific height (in px). Pass None to re-enable
        auto-grow."""
        if h is None:
            self._forced_h = None
        else:
            self._forced_h = max(self._MIN_H, min(int(h), self._MAX_H))
        self._adjust()

    def get_forced_height(self):
        """Return the height the user dragged to, or ``None``."""
        return self._forced_h

    def _on_changed(self):
        """Report the length and resize after an edit."""
        self.char_changed.emit(len(self.toPlainText()))
        self._adjust()

    def _content_height(self):
        """Pixel height the current text needs, wrapped lines included.

        A QPlainTextEdit reports its document height in lines, not pixels,
        so the line count is turned into pixels with the font's line spacing.
        """
        doc = self.document()
        vw = self.viewport().width()
        if vw > 10:
            doc.setTextWidth(vw)
        lines = max(1.0, doc.size().height())
        spacing = self.fontMetrics().lineSpacing()
        margins = self.contentsMargins().top() + self.contentsMargins().bottom()
        vm = self.viewportMargins() if hasattr(self, 'viewportMargins') else None
        extra = (vm.top() + vm.bottom()) if vm is not None else 0
        return int(lines * spacing + 2 * doc.documentMargin() + margins + extra + 2 * self.frameWidth() + 6)

    def _adjust(self):
        """Fit the height to the text, or keep the forced height."""
        h = self._content_height()
        if self._forced_h is not None:
            if self.height() != self._forced_h:
                self.setFixedHeight(self._forced_h)
            self.setVerticalScrollBarPolicy(
                Qt.ScrollBarAsNeeded if h > self._forced_h else Qt.ScrollBarAlwaysOff)
            return
        target = int(min(max(self._MIN_H, h), self._AUTO_MAX_H))
        if self.height() != target:
            self.setFixedHeight(target)
        self.setVerticalScrollBarPolicy(
            Qt.ScrollBarAsNeeded if h > self._AUTO_MAX_H else Qt.ScrollBarAlwaysOff)

    def resizeEvent(self, event):
        """Refit the height when the width changes."""
        super().resizeEvent(event)
        self._adjust()   

    def keyPressEvent(self, event):
        """Send on Enter; Shift+Enter inserts a new line."""
        if event.key() in (Qt.Key_Return, Qt.Key_Enter):
            if event.modifiers() & Qt.ShiftModifier:
                super().keyPressEvent(event)
            else:
                self.submit.emit()
        else:
            super().keyPressEvent(event)

    def text(self):
        """Return the text without surrounding whitespace."""
        return self.toPlainText().strip()

    def setText(self, t):
        """Replace the text.

        Args:
            t (str): New text.
        """
        self.setPlainText(t)

    def clear(self):
        """Remove all text."""
        super().clear()


class ComposerResizeHandle(QFrame):
    """Thin horizontal bar at the top of the composer — drag it up to make the
    input taller, drag down to shrink. Emits delta_y on each drag step."""

    delta_y = Signal(int)   
    reset   = Signal()     

    def __init__(self, parent=None):
        """Create the handle.

        Args:
            parent (QWidget): Owner.
        """
        super().__init__(parent)
        self.setFixedHeight(8)
        self.setCursor(QCursor(Qt.SizeVerCursor))
        self.setMouseTracking(True)
        self._press_y = None
        self.apply_theme()

    def mousePressEvent(self, event):
        """Start a drag."""
        if event.button() == Qt.LeftButton:
            self._press_y = event.globalPosition().y()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        """Report how far the drag moved."""
        if self._press_y is not None:
            cur = event.globalPosition().y()
            dy = cur - self._press_y
            if abs(dy) >= 1:
                self.delta_y.emit(int(dy))
                self._press_y = cur
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        """End the drag."""
        self._press_y = None
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event):
        """Ask for the automatic height back."""
        self.reset.emit()
        super().mouseDoubleClickEvent(event)

    def apply_theme(self):
        """Restyle for the current theme."""
        c1 = Theme.c('border')
        self.setStyleSheet(
            f"ComposerResizeHandle{{background:transparent;}}"
            f"ComposerResizeHandle:hover{{background:{c1};}}")

    def paintEvent(self, event):
        """Draw the grip bar."""
        super().paintEvent(event)
        from PySide6.QtGui import QPainter
        p = QPainter(self)
        p.setRenderHint(QPainter.Antialiasing)
        col = QColor(Theme.c('text_tertiary'))
        p.setPen(Qt.NoPen); p.setBrush(col)
        w = 36; h = 3
        x = (self.width() - w) // 2
        y = (self.height() - h) // 2
        p.drawRoundedRect(x, y, w, h, 1.5, 1.5)
        p.end()


class Conversation:
    """One chat session: its history, widgets, and dedicated chat scroll area.
    Each Conversation owns a QScrollArea + content widget so we can keep all
    bubbles alive when switching tabs (no rebuild needed)."""

    def __init__(self, title="New chat"):
        """Start an empty conversation.

        Args:
            title (str): Sidebar title.
        """
        self.id          = uuid.uuid4().hex[:12]
        self.title       = title
        self.history     = []      
        self.widgets     = []      
        self.draft_text  = ""      
        self.draft_files = []
        self.transcript = []
        self.waiting = []
        self.of_claude = False
        self.private = False
        self.names = None
        self.names_line = None
        self.private_data = None
        self._auto_title = True

        self.scroll = QScrollArea()
        self.scroll.setWidgetResizable(True)
        self.scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.cw = QWidget()
        self.cw.setObjectName('chatContent')
        self.cl = QVBoxLayout(self.cw)
        self.cl.setContentsMargins(20, 16, 20, 16)
        self.cl.setSpacing(6)
        self.cl.addStretch()
        self.scroll.setWidget(self.cw)
        self.apply_theme()
        self.follow = True
        bar = self.scroll.verticalScrollBar()
        bar.valueChanged.connect(self._on_scrolled)
        bar.rangeChanged.connect(self._on_range)

    def apply_theme(self):
        """Restyle the page and everything on it for the current theme."""
        from results.figure_builder.ui import look
        self.cw.setStyleSheet(f"QWidget#chatContent{{background:{look.palette().bg_secondary};}}")
        for widget in self.widgets:
            if hasattr(widget, 'apply_theme'):
                widget.apply_theme()

    FOLLOW_MARGIN = 48

    def _on_scrolled(self, value):
        """Follow new output only while the view is at the bottom.

        Scrolling up to read an earlier answer stops the view from jumping
        back down while the model writes; scrolling back to the bottom
        resumes following.
        """
        bar = self.scroll.verticalScrollBar()
        self.follow = value >= bar.maximum() - self.FOLLOW_MARGIN

    def _on_range(self, _minimum, maximum):
        """Keep the newest output in view as it grows, unless the user scrolled away."""
        if self.follow:
            self.scroll.verticalScrollBar().setValue(maximum)

    def scroll_to_end(self, force=False):
        """Show the newest message.

        Args:
            force (bool): Scroll even if the user is reading higher up, as
                after sending a new message.
        """
        if force:
            self.follow = True
        if self.follow and shiboken6.isValid(self.scroll):
            bar = self.scroll.verticalScrollBar()
            bar.setValue(bar.maximum())


class ConversationListItem(QFrame):
    """Sidebar entry: clickable title row with a hover-revealed delete button."""

    selected = Signal(str)  
    deleted  = Signal(str)  

    def __init__(self, conv_id, title, is_current=False):
        """Create the entry.

        Args:
            conv_id (str): Conversation id.
            title (str): Title shown.
            is_current (bool): Whether it is on screen.
        """
        super().__init__()
        self.conv_id  = conv_id
        self._is_cur  = is_current
        self._x_shown = False
        self.setFixedHeight(34)
        self.setCursor(QCursor(Qt.PointingHandCursor))

        lo = QHBoxLayout(self); lo.setContentsMargins(10, 4, 6, 4); lo.setSpacing(6)
        self._title_lbl = QLabel(title)
        self._title_lbl.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self._title_lbl.setToolTip(title)
        self._title_lbl.setMinimumWidth(0)
        lo.addWidget(self._title_lbl, stretch=1)
        self.set_title(title)

        self._x = QPushButton("✕"); self._x.setFixedSize(18, 18)
        self._x.setCursor(QCursor(Qt.PointingHandCursor))
        self._x.setToolTip("Delete this conversation")
        self._x.setVisible(False)  
        self._x.clicked.connect(self._on_delete)
        lo.addWidget(self._x)

        self.apply_theme()

    def set_title(self, t):
        """Change the title shown.

        Args:
            t (str): New title.
        """
        self._title = t
        self._title_lbl.setToolTip(t)
        self._cut_title()

    def _cut_title(self):
        """End a title that is too long with three points."""
        width = self.width() - 22 - (24 if self._x_shown else 0)
        self._title_lbl.setText(self._title_lbl.fontMetrics().elidedText(
            self._title, Qt.TextElideMode.ElideRight, max(width, 40)))

    def resizeEvent(self, event):
        """Cut the title to the new width."""
        super().resizeEvent(event)
        self._cut_title()

    def set_current(self, is_current):
        """Mark the entry as the conversation on screen, or not.

        Args:
            is_current (bool): On screen.
        """
        self._is_cur = is_current
        self.apply_theme()

    def enterEvent(self, event):
        """Reveal the delete button on hover."""
        self._x.setVisible(True)
        self._x_shown = True
        self._cut_title()
        super().enterEvent(event)

    def leaveEvent(self, event):
        """Hide the delete button."""
        self._x.setVisible(False)
        self._x_shown = False
        self._cut_title()
        super().leaveEvent(event)

    def mousePressEvent(self, event):
        """Select the conversation unless the delete button was hit."""
        if event.button() == Qt.LeftButton and not self._x.geometry().contains(event.pos()):
            self.selected.emit(self.conv_id)
        super().mousePressEvent(event)

    def _on_delete(self):
        """Ask for the conversation to be deleted."""
        self.deleted.emit(self.conv_id)

    def apply_theme(self):
        """Restyle for the current theme."""
        size = fs(-1)
        fg  = Theme.c('text');           fg2 = Theme.c('text_secondary')
        bd  = Theme.c('border_light')
        if self._is_cur:
            bg     = Theme.c('accent_surface')
            self.setStyleSheet(
                f"ConversationListItem{{background:{bg};border:1px solid transparent;"
                f"border-radius:8px;}}")
            self._title_lbl.setStyleSheet(
                f"color:{fg};font-size:{size}px;font-weight:600;"
                f"background:transparent;border:none;")
        else:
            self.setStyleSheet(
                f"ConversationListItem{{background:transparent;border:1px solid transparent;"
                f"border-radius:8px;}}"
                f"ConversationListItem:hover{{background:{Theme.c('surface_hover')};"
                f"border-color:{bd};}}")
            self._title_lbl.setStyleSheet(
                f"color:{fg};font-size:{size}px;font-weight:500;"
                f"background:transparent;border:none;")
        self._x.setStyleSheet(
            f"QPushButton{{background:transparent;border:none;color:{fg2};"
            f"font-size:11px;border-radius:9px;}}"
            f"QPushButton:hover{{background:{Theme.c('error_bg')};"
            f"color:{Theme.c('error_text')};}}")

