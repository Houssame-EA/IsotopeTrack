from __future__ import annotations

import collections
import contextvars
import json
import logging
import logging.handlers
import os
import sys
import time
import traceback
from contextlib import contextmanager
from datetime import datetime
from functools import wraps
from pathlib import Path

from PySide6.QtCore import QObject, QSize, Qt, QTimer, Signal
from PySide6.QtGui import (
    QColor, QFont, QFontDatabase, QTextBlockFormat, QTextCharFormat, QTextCursor,
)
from PySide6.QtWidgets import (
    QApplication, QButtonGroup, QComboBox, QDialog, QFrame, QHBoxLayout,
    QLabel, QLineEdit, QPushButton, QSplitter, QTextEdit, QVBoxLayout,
    QWidget,
)
import qtawesome as qta
_itk_log = logging.getLogger("IsotopeTrack.tools.logging_utils")


_LOG_CONTEXT: contextvars.ContextVar[dict] = contextvars.ContextVar(
    "isotopetrack_log_context", default={}
)


def push_log_context(**fields) -> contextvars.Token:
    """Merge domain fields into the active logging context.

    Args:
        **fields: Context key/values to attach to subsequent log records,
            such as sample, isotope, element, or method. None values are
            ignored.
    Returns:
        contextvars.Token: Token to pass to reset_log_context to undo this push.
    """
    current = dict(_LOG_CONTEXT.get())
    current.update({k: v for k, v in fields.items() if v is not None})
    return _LOG_CONTEXT.set(current)


def reset_log_context(token: contextvars.Token) -> None:
    """Restore the logging context to the state captured by a push token.

    Args:
        token (contextvars.Token): Token returned by push_log_context.
    """
    try:
        _LOG_CONTEXT.reset(token)
    except (ValueError, LookupError):
        pass


@contextmanager
def log_context(**fields):
    """Stamp domain context onto every log record emitted inside the block.

    Args:
        **fields: Context key/values such as sample, isotope, element, method.
    """
    token = push_log_context(**fields)
    try:
        yield
    finally:
        reset_log_context(token)


def set_current_window(window_id) -> None:
    """Set or clear the window identifier stamped on every log record.

    Unlike log_context, this persists for the GUI thread until changed, so all
    activity from the active window is attributed to it.

    Args:
        window_id: Identifier for the active window, or None to clear it.
    """
    current = dict(_LOG_CONTEXT.get())
    if window_id is None:
        current.pop("window", None)
    else:
        current["window"] = window_id
    _LOG_CONTEXT.set(current)


class _ContextFilter(logging.Filter):
    """Attaches the active domain context to every log record."""

    def filter(self, record: logging.LogRecord) -> bool:
        """Set record.context and record.context_str from the active context.

        Returns:
            bool: Always True so the record is never dropped.
        """
        ctx = _LOG_CONTEXT.get()
        own = getattr(record, "context", None)
        record.context = {**ctx, **own} if isinstance(own, dict) else dict(ctx)
        record.context_str = (
            "  " + " ".join(f"[{k}={v}]" for k, v in ctx.items()) if ctx else ""
        )
        return True


# ---------------------------------------------------------------------------
#  Log directory
# ---------------------------------------------------------------------------

def _get_log_dir() -> Path:
    """Return a writable log directory for all platforms and packaging modes."""
    if getattr(sys, 'frozen', False):
        if sys.platform == "darwin":
            log_dir = Path.home() / "Library" / "Logs" / "IsotopeTrack"
        elif sys.platform == "win32":
            local = os.environ.get("LOCALAPPDATA", str(Path.home()))
            log_dir = Path(local) / "IsotopeTrack" / "logs"
        else:
            xdg = os.environ.get("XDG_DATA_HOME", str(Path.home() / ".local" / "share"))
            log_dir = Path(xdg) / "IsotopeTrack" / "logs"
    else:
        # Anchor to the project root (parent of tools/) so the location does not
        # depend on the current working directory.
        log_dir = Path(__file__).resolve().parent.parent / "logs"
    try:
        log_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        # Last-resort fallback if the project directory is not writable.
        log_dir = Path.home() / ".isotopetrack" / "logs"
        log_dir.mkdir(parents=True, exist_ok=True)
    return log_dir


LOG_DIR = _get_log_dir()


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

_ACTION_FG: dict[str, dict[str, str]] = {
    "dark": {
        "CLICK":            "#00bcd4",
        "MENU":             "#ff9800",
        "DIALOG_OPEN":      "#b39ddb",
        "FILE_OP":          "#81c784",
        "DATA_OP":          "#64b5f6",
        "ANALYSIS":         "#f48fb1",
        "PERFORMANCE":      "#ff8a65",
        "STARTUP":          "#aed581",
        "SAMPLE_SELECT":    "#4db6ac",
        "PARAMETER_CHANGE": "#7986cb",
        "NEW_WINDOW":       "#90a4ae",
        "ERROR":            "#f44747",
    },
    "light": {
        "CLICK":            "#0097a7",
        "MENU":             "#e65100",
        "DIALOG_OPEN":      "#7b1fa2",
        "FILE_OP":          "#2e7d32",
        "DATA_OP":          "#1565c0",
        "ANALYSIS":         "#ad1457",
        "PERFORMANCE":      "#bf360c",
        "STARTUP":          "#558b2f",
        "SAMPLE_SELECT":    "#00695c",
        "PARAMETER_CHANGE": "#283593",
        "NEW_WINDOW":       "#37474f",
        "ERROR":            "#c0392b",
    },
}

_MAX_GUI_ENTRIES = 5_000
_GUI_REFRESH_MS  = 80


# ---------------------------------------------------------------------------
#  Thread-safe Qt signal bridge
# ---------------------------------------------------------------------------

class _LogSignaller(QObject):
    log_record = Signal(dict)


# ---------------------------------------------------------------------------
#  Qt GUI log handler
# ---------------------------------------------------------------------------

class EnhancedQtLogHandler(logging.Handler):
    """Routes Python log records to the GUI log window via Qt signals."""

    def __init__(self, log_window: EnhancedLogWindow | None = None):
        super().__init__()
        self._signaller  = _LogSignaller()
        self._log_window = log_window
        if log_window:
            self._signaller.log_record.connect(log_window._receive_entry)

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._signaller.log_record.emit(_build_entry(record))
        except RuntimeError:
            # Qt signal source already deleted (app teardown) — drop the GUI
            # echo silently; file/console handlers still receive the record.
            pass
        except Exception:
            self.handleError(record)


# ---------------------------------------------------------------------------
#  Entry builder
# ---------------------------------------------------------------------------

def _build_entry(record: logging.LogRecord) -> dict:
    """Convert a LogRecord to a rich entry dict used by the GUI and JSONL."""
    ts      = datetime.fromtimestamp(record.created)
    context = getattr(record, "context", {}) or {}
    exc_text = ""
    if record.exc_info:
        exc_text = "".join(traceback.format_exception(*record.exc_info))
    elif record.exc_text:
        exc_text = record.exc_text

    return {
        "timestamp":      ts.strftime("%H:%M:%S.%f")[:-3],
        "timestamp_full": ts.isoformat(),
        "level":          record.levelname,
        "logger":         record.name,
        "module":         record.module,
        "funcName":       record.funcName,
        "lineno":         record.lineno,
        "message":        record.getMessage(),
        "context":        context,
        "exc_text":       exc_text,
        "is_user_action": "[USER ACTION]" in record.getMessage(),
    }


# ---------------------------------------------------------------------------
#  JSONL file handler
# ---------------------------------------------------------------------------

class JsonlFileHandler(logging.Handler):
    """Appends structured JSON-lines to a .jsonl log file."""

    def __init__(self, filepath: Path):
        super().__init__()
        self._fp = open(filepath, "a", encoding="utf-8")

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._fp.write(json.dumps(_build_entry(record), default=str) + "\n")
            self._fp.flush()
        except Exception:
            self.handleError(record)

    def close(self) -> None:
        try:
            self._fp.close()
        except Exception:
            pass
        super().close()


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------

class _BufferHandler(logging.Handler):
    """Fills a shared buffer with entry dicts until the GUI window takes over."""

    def __init__(self, buffer):
        super().__init__()
        self._buffer = buffer

    def emit(self, record: logging.LogRecord) -> None:
        try:
            self._buffer.append(_build_entry(record))
        except Exception:
            self.handleError(record)


# ---------------------------------------------------------------------------
#  Level filter with live counts
# ---------------------------------------------------------------------------

class _LevelChips(QFrame):
    """Segmented level filter that also shows how many entries of each level arrived."""

    currentTextChanged = Signal(str)

    _SPECS = (
        ("ALL", "All"),
        ("DEBUG", "Debug"),
        ("INFO", "Info"),
        ("WARNING", "Warnings"),
        ("ERROR", "Errors"),
        ("USER", "User"),
    )

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("LogLevelChips")
        lay = QHBoxLayout(self)
        lay.setContentsMargins(3, 3, 3, 3)
        lay.setSpacing(2)
        self._group = QButtonGroup(self)
        self._group.setExclusive(True)
        self._buttons: dict[str, QPushButton] = {}
        self._counts: dict[str, int] = {k: 0 for k, _ in self._SPECS if k != "ALL"}
        self._current = "ALL"
        for key, text in self._SPECS:
            btn = QPushButton(text)
            btn.setObjectName("LogChip")
            btn.setCheckable(True)
            btn.setCursor(Qt.PointingHandCursor)
            btn.setFixedHeight(26)
            btn.clicked.connect(lambda _=False, k=key: self._select(k))
            self._group.addButton(btn)
            self._buttons[key] = btn
            lay.addWidget(btn)
        self._buttons["ALL"].setChecked(True)
        self._refresh_labels()

    def currentText(self) -> str:
        """Return the selected level key (ALL, DEBUG, INFO, WARNING, ERROR or USER)."""
        return self._current

    def matches(self, entry: dict) -> bool:
        """Return True when *entry* passes the selected level."""
        key = self._current
        if key == "ALL":
            return True
        if key == "USER":
            return bool(entry["is_user_action"])
        if key == "ERROR":
            return entry["level"] in ("ERROR", "CRITICAL")
        return entry["level"] == key and not entry["is_user_action"]

    def increment(self, entry: dict) -> None:
        """Count *entry* under its level."""
        if entry["is_user_action"]:
            key = "USER"
        elif entry["level"] == "CRITICAL":
            key = "ERROR"
        else:
            key = entry["level"] if entry["level"] in self._counts else "INFO"
        self._counts[key] += 1
        self._refresh_label(key)

    def reset(self) -> None:
        """Set every count back to zero."""
        for k in self._counts:
            self._counts[k] = 0
        self._refresh_labels()

    def apply_icons(self, colors: dict[str, str]) -> None:
        """Give each level button a small coloured dot of its level colour."""
        for key, btn in self._buttons.items():
            if key == "ALL":
                continue
            btn.setIcon(qta.icon("fa6s.circle", color=colors[key]))
            btn.setIconSize(QSize(7, 7))

    def _select(self, key: str) -> None:
        if key != self._current:
            self._current = key
            self.currentTextChanged.emit(key)

    def _refresh_label(self, key: str) -> None:
        text = dict(self._SPECS)[key]
        n = self._counts.get(key, 0)
        self._buttons[key].setText(f" {text}  {n}" if n else f" {text}")

    def _refresh_labels(self) -> None:
        for key in self._counts:
            self._refresh_label(key)


# ---------------------------------------------------------------------------
#  Details panel
# ---------------------------------------------------------------------------

class _ContextPanel(QFrame):
    """Card showing the context and stack trace of the selected log entry."""

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("LogCard")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 8, 8, 8)
        layout.setSpacing(4)

        title_row = QHBoxLayout()
        self._title_lbl = QLabel("DETAILS")
        self._title_lbl.setObjectName("LogCardTitle")
        title_row.addWidget(self._title_lbl)
        title_row.addStretch()

        self._copy_btn = QPushButton()
        self._copy_btn.setObjectName("LogIconBtn")
        self._copy_btn.setToolTip("Copy details")
        self._copy_btn.setFixedSize(26, 26)
        self._copy_btn.setCursor(Qt.PointingHandCursor)
        self._copy_btn.clicked.connect(self._copy_text)
        title_row.addWidget(self._copy_btn)
        layout.addLayout(title_row)

        self._text = QTextEdit()
        self._text.setObjectName("LogDetailsText")
        self._text.setReadOnly(True)
        self._text.setFont(_mono_font(11))
        self._text.setPlaceholderText("Click a line to see its context and stack trace.")
        layout.addWidget(self._text)

    def apply_theme(self, p) -> None:
        """Recolour the copy icon for palette *p*."""
        self._copy_btn.setIcon(qta.icon("fa6s.copy", color=p.text_secondary))

    def show_entry(self, entry: dict) -> None:
        lines: list[str] = []
        lines.append(
            f"{entry.get('level', '')}  ·  {entry.get('timestamp_full', '')}  ·  "
            f"{entry.get('module', '?')}.{entry.get('funcName', '?')}:{entry.get('lineno', 0)}"
        )
        lines.append(entry.get("message", ""))
        ctx = entry.get("context") or {}
        if ctx:
            lines.append("")
            lines.append("Context")
            for k, v in ctx.items():
                if isinstance(v, dict):
                    lines.append(f"  {k}:")
                    for sk, sv in v.items():
                        lines.append(f"      {sk}: {sv}")
                else:
                    lines.append(f"  {k}: {v}")

        exc = entry.get("exc_text", "")
        if exc:
            lines.append("")
            lines.append("Stack trace")
            lines.extend(exc.rstrip().splitlines())

        self._text.setPlainText("\n".join(lines))

    def clear(self) -> None:
        self._text.clear()

    def _copy_text(self) -> None:
        QApplication.clipboard().setText(self._text.toPlainText())


def _mono_font(size: int) -> QFont:
    """Return the system fixed-width font at *size* points."""
    font = QFontDatabase.systemFont(QFontDatabase.FixedFont)
    font.setPointSize(size)
    return font


def _log_colors(p) -> dict[str, str]:
    """Level colours that sit well on the app's light or dark palette *p*."""
    if p.name == "dark":
        return {
            "DEBUG": "#858585", "INFO": "#4ec9b0", "WARNING": "#e2c08d",
            "ERROR": "#f48771", "CRITICAL": "#ff6b6b", "USER": "#4fa3e0",
            "window": "#c5a44e", "source": "#6f8aa3", "time": "#6a6a6a",
        }
    return {
        "DEBUG": "#8796a5", "INFO": "#1a7f6f", "WARNING": "#a86a00",
        "ERROR": "#c0392b", "CRITICAL": "#8e0000", "USER": p.accent,
        "window": "#8a6d00", "source": "#7a9ab0", "time": "#9aa7b4",
    }


def _log_row_tints(p) -> dict[str, str]:
    """Soft background tints that mark warning and error lines."""
    if p.name == "dark":
        return {"WARNING": "#2c2818", "ERROR": "#3a201d", "CRITICAL": "#4a1818"}
    return {"WARNING": "#fff7e6", "ERROR": "#fdeeee", "CRITICAL": "#fbe1e1"}


def _log_window_qss(p) -> str:
    """Style sheet of the Application Log window for palette *p*."""
    from widget.modern_controls import chevron_icon, mix_colors

    dark = p.name == "dark"
    window_bg = p.bg_primary if dark else p.bg_secondary
    card_bg = p.bg_secondary if dark else "#ffffff"
    header_bg = p.bg_sidebar_alt if dark else p.bg_tertiary
    input_bg = p.bg_tertiary if dark else "#ffffff"
    chip_track = mix_colors(header_bg, p.text_primary, 0.06).name()
    chip_on = p.bg_tertiary if dark else "#ffffff"
    hover = mix_colors(header_bg, p.text_primary, 0.08).name()
    danger_bg = _log_row_tints(p)["ERROR"]
    down = chevron_icon(p.text_secondary, False)
    return f"""
        QDialog#LogWindow {{
            background: {window_bg};
        }}
        QFrame#LogHeader {{
            background: {header_bg};
            border: none;
            border-bottom: 1px solid {p.border};
        }}
        QLabel#LogTitle {{
            color: {p.text_primary};
            font-size: 17px;
            font-weight: 700;
        }}
        QLabel#LogSubtitle {{
            color: {p.text_secondary};
            font-size: 12px;
        }}
        QLabel#LogMuted {{
            color: {p.text_secondary};
            font-size: 12px;
        }}
        QFrame#LogLevelChips {{
            background: {chip_track};
            border: 1px solid {p.border};
            border-radius: 9px;
        }}
        QPushButton#LogChip {{
            background: transparent;
            color: {p.text_secondary};
            border: none;
            border-radius: 7px;
            padding: 0 12px;
            font-size: 12px;
            font-weight: 500;
        }}
        QPushButton#LogChip:hover {{
            color: {p.text_primary};
        }}
        QPushButton#LogChip:checked {{
            background: {chip_on};
            color: {p.text_primary};
            font-weight: 600;
            border: 1px solid {p.border};
        }}
        QPushButton#LogPill {{
            background: {card_bg};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 5px 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton#LogPill:hover {{
            background: {hover};
            border-color: {p.text_muted};
        }}
        QPushButton#LogDangerPill {{
            background: {danger_bg};
            color: {p.danger};
            border: 1px solid {mix_colors(danger_bg, p.danger, 0.35).name()};
            border-radius: 8px;
            padding: 5px 12px;
            font-size: 12px;
            font-weight: 600;
        }}
        QPushButton#LogDangerPill:hover {{
            border-color: {p.danger};
        }}
        QPushButton#LogIconBtn {{
            background: transparent;
            border: none;
            border-radius: 7px;
        }}
        QPushButton#LogIconBtn:hover {{
            background: {hover};
        }}
        QLineEdit#LogSearch, QComboBox#LogCombo {{
            background: {input_bg};
            color: {p.text_primary};
            border: 1px solid {p.border};
            border-radius: 8px;
            padding: 4px 8px;
            min-height: 20px;
            font-size: 12px;
            selection-background-color: {p.accent};
        }}
        QLineEdit#LogSearch:focus, QComboBox#LogCombo:focus {{
            border-color: {p.accent};
        }}
        QComboBox#LogCombo::drop-down {{
            border: none;
            width: 22px;
        }}
        QComboBox#LogCombo::down-arrow {{
            image: url({down});
            width: 10px;
            height: 10px;
        }}
        QComboBox#LogCombo QAbstractItemView {{
            background: {card_bg};
            color: {p.text_primary};
            border: 1px solid {p.border};
            selection-background-color: {p.accent_soft};
            selection-color: {p.text_primary};
            outline: 0;
        }}
        QFrame#LogCard {{
            background: {card_bg};
            border: 1px solid {p.border};
            border-radius: 12px;
        }}
        QLabel#LogCardTitle {{
            color: {p.text_muted};
            font-size: 11px;
            font-weight: 700;
            letter-spacing: 0.6px;
        }}
        QTextEdit#LogText, QTextEdit#LogDetailsText {{
            background: {card_bg};
            color: {p.text_primary};
            border: none;
            selection-background-color: {p.accent_soft if dark else p.bg_selected};
            selection-color: {p.text_primary};
        }}
        QSplitter::handle {{
            background: transparent;
        }}
        QScrollBar:vertical {{
            background: transparent;
            width: 10px;
            margin: 2px;
        }}
        QScrollBar::handle:vertical {{
            background: {p.border if not dark else p.disabled};
            border-radius: 3px;
            min-height: 24px;
        }}
        QScrollBar:horizontal {{
            background: transparent;
            height: 10px;
            margin: 2px;
        }}
        QScrollBar::handle:horizontal {{
            background: {p.border if not dark else p.disabled};
            border-radius: 3px;
            min-width: 24px;
        }}
        QScrollBar::add-line, QScrollBar::sub-line,
        QScrollBar::add-page, QScrollBar::sub-page {{
            background: none;
            width: 0;
            height: 0;
        }}
    """


# ---------------------------------------------------------------------------
#  Main log window
# ---------------------------------------------------------------------------

class EnhancedLogWindow(QDialog):
    """
    Application log viewer drawn in the app's own colours.

    Key features
    ------------
    * Follows the app theme (set in Settings) and updates live
    * Level filter with live counts; Errors covers ERROR and CRITICAL
    * Action, module and text filters
    * Warning and error lines are tinted; clicking a line shows its details
    * Rate-limited GUI refresh, so log bursts do not freeze the app
    * Jump to next error, copy, save as .txt, export as .jsonl
    * All entries are kept when the window is hidden or closed
    """

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self.setObjectName("LogWindow")
        self.setWindowTitle("IsotopeTrack — Application Log")
        self.setWindowIcon(qta.icon("fa6s.file-lines", color="#007acc"))
        self.resize(1_200, 760)
        self.setWindowFlags(
            Qt.Window |
            Qt.WindowMinimizeButtonHint |
            Qt.WindowMaximizeButtonHint |
            Qt.WindowCloseButtonHint
        )

        self._entries:        list[dict] = []
        self._shown:          list[dict] = []
        self._pending:        list[dict] = []
        self._auto_scroll     = True
        self._unread_errors   = 0
        self._t0              = datetime.now()

        self._setup_ui()

        try:
            from tools.theme import ThemeManager
            ThemeManager().themeChanged.connect(self._on_theme_changed)
        except Exception:
            _itk_log.exception("Handled exception in __init__")

        self._flush_timer = QTimer(self)
        self._flush_timer.timeout.connect(self._flush_pending)
        self._flush_timer.start(_GUI_REFRESH_MS)

        self._clock = QTimer(self)
        self._clock.timeout.connect(self._update_subtitle)
        self._clock.start(1_000)
        self._update_subtitle()

    # ------------------------------------------------------------------
    #  UI construction
    # ------------------------------------------------------------------

    def _setup_ui(self) -> None:
        from widget.modern_controls import ToggleSwitch

        root = QVBoxLayout(self)
        root.setSpacing(0)
        root.setContentsMargins(0, 0, 0, 0)

        self._toolbar = QFrame()
        self._toolbar.setObjectName("LogHeader")
        head = QVBoxLayout(self._toolbar)
        head.setContentsMargins(20, 16, 20, 14)
        head.setSpacing(12)

        top = QHBoxLayout()
        top.setSpacing(8)
        titles = QVBoxLayout()
        titles.setSpacing(1)
        self._title_lbl = QLabel("Application Log")
        self._title_lbl.setObjectName("LogTitle")
        self._subtitle_lbl = QLabel("")
        self._subtitle_lbl.setObjectName("LogSubtitle")
        titles.addWidget(self._title_lbl)
        titles.addWidget(self._subtitle_lbl)
        top.addLayout(titles)
        top.addStretch()

        self._jump_btn = QPushButton(" Next error")
        self._jump_btn.setObjectName("LogDangerPill")
        self._jump_btn.setToolTip("Jump to the next error (cycles through all of them)")
        self._jump_btn.setCursor(Qt.PointingHandCursor)
        self._jump_btn.clicked.connect(self._jump_to_next_error)
        top.addWidget(self._jump_btn)

        self._copy_sel_btn = QPushButton(" Copy")
        self._copy_sel_btn.setObjectName("LogPill")
        self._copy_sel_btn.setToolTip("Copy the selected log text")
        self._copy_sel_btn.setCursor(Qt.PointingHandCursor)
        self._copy_sel_btn.clicked.connect(self._copy_selected)
        top.addWidget(self._copy_sel_btn)

        top.addSpacing(6)
        self._clear_btn = self._icon_btn("Clear all log entries")
        self._clear_btn.clicked.connect(self._clear)
        top.addWidget(self._clear_btn)
        self._save_btn = self._icon_btn("Save log as .txt")
        self._save_btn.clicked.connect(self._save_txt)
        top.addWidget(self._save_btn)
        self._export_btn = self._icon_btn("Export log as .jsonl")
        self._export_btn.clicked.connect(self._export_jsonl)
        top.addWidget(self._export_btn)
        head.addLayout(top)

        filters = QHBoxLayout()
        filters.setSpacing(10)
        self._level_chips = _LevelChips()
        self._level_chips.currentTextChanged.connect(self._apply_filter)
        filters.addWidget(self._level_chips)
        filters.addSpacing(4)

        self._action_filter = QComboBox()
        self._action_filter.setObjectName("LogCombo")
        self._action_filter.addItem("All actions", "ALL")
        for action in ("CLICK", "MENU", "DIALOG_OPEN", "FILE_OP", "DATA_OP",
                       "ANALYSIS", "PERFORMANCE", "STARTUP", "SAMPLE_SELECT",
                       "PARAMETER_CHANGE"):
            self._action_filter.addItem(action.replace("_", " ").title(), action)
        self._action_filter.setMinimumWidth(140)
        self._action_filter.currentIndexChanged.connect(self._apply_filter)
        filters.addWidget(self._action_filter)

        self._module_filter = QComboBox()
        self._module_filter.setObjectName("LogCombo")
        self._module_filter.addItem("All modules", "ALL")
        self._module_filter.setMinimumWidth(150)
        self._module_filter.currentIndexChanged.connect(self._apply_filter)
        filters.addWidget(self._module_filter)

        self._search = QLineEdit()
        self._search.setObjectName("LogSearch")
        self._search.setPlaceholderText("Search messages…")
        self._search.setClearButtonEnabled(True)
        self._search.setMinimumWidth(220)
        self._search.textChanged.connect(self._apply_filter)
        self._search_action = self._search.addAction(
            qta.icon("fa6s.magnifying-glass", color="#888"),
            QLineEdit.LeadingPosition,
        )
        filters.addWidget(self._search, 1)

        filters.addSpacing(8)
        self._autoscroll_cb = ToggleSwitch()
        self._autoscroll_cb.setChecked(True)
        self._autoscroll_cb.toggled.connect(self._on_autoscroll_toggled)
        filters.addWidget(self._autoscroll_cb)
        filters.addWidget(self._muted_lbl("Auto-scroll"))
        filters.addSpacing(6)
        self._wrap_cb = ToggleSwitch()
        self._wrap_cb.setChecked(False)
        self._wrap_cb.toggled.connect(self._on_wrap_toggled)
        filters.addWidget(self._wrap_cb)
        filters.addWidget(self._muted_lbl("Wrap"))
        head.addLayout(filters)

        root.addWidget(self._toolbar)

        body = QVBoxLayout()
        body.setContentsMargins(16, 14, 16, 16)
        self._splitter = QSplitter(Qt.Vertical)
        self._splitter.setHandleWidth(10)
        self._splitter.setChildrenCollapsible(False)

        log_card = QFrame()
        log_card.setObjectName("LogCard")
        card_lay = QVBoxLayout(log_card)
        card_lay.setContentsMargins(6, 6, 2, 6)
        self._log_text = QTextEdit()
        self._log_text.setObjectName("LogText")
        self._log_text.setReadOnly(True)
        self._log_text.setFont(_mono_font(12))
        self._log_text.setLineWrapMode(QTextEdit.NoWrap)
        self._log_text.document().setDocumentMargin(8)
        self._log_text.cursorPositionChanged.connect(self._on_cursor_moved)
        card_lay.addWidget(self._log_text)
        self._splitter.addWidget(log_card)

        self._ctx_panel = _ContextPanel()
        self._ctx_panel.setMinimumHeight(90)
        self._splitter.addWidget(self._ctx_panel)
        self._splitter.setSizes([560, 160])

        body.addWidget(self._splitter)
        root.addLayout(body, 1)

        self._error_positions: list[int] = []
        self._error_jump_idx  = 0

        self.apply_theme()

    # ------------------------------------------------------------------
    #  Small UI helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _muted_lbl(text: str) -> QLabel:
        lbl = QLabel(text)
        lbl.setObjectName("LogMuted")
        return lbl

    @staticmethod
    def _icon_btn(tooltip: str) -> QPushButton:
        btn = QPushButton()
        btn.setObjectName("LogIconBtn")
        btn.setToolTip(tooltip)
        btn.setFixedSize(30, 30)
        btn.setIconSize(QSize(15, 15))
        btn.setCursor(Qt.PointingHandCursor)
        return btn

    def _update_subtitle(self) -> None:
        elapsed = int((datetime.now() - self._t0).total_seconds())
        h, r = divmod(elapsed, 3600)
        m, s = divmod(r, 60)
        n = len(self._entries)
        self._subtitle_lbl.setText(
            f"Session {h:02d}:{m:02d}:{s:02d}  ·  {n:,} entr{'y' if n == 1 else 'ies'}"
        )

    # ------------------------------------------------------------------
    #  Theme
    # ------------------------------------------------------------------

    def _on_theme_changed(self, name: str) -> None:
        """Called by ThemeManager.themeChanged — re-theme and re-render.
        Args:
            name (str): Name string.
        """
        self.apply_theme()
        self._apply_filter()

    def apply_theme(self, palette=None) -> None:
        """Apply the app palette to every part of the window.

        Accepts an optional Palette object; otherwise reads the live theme.
        """
        if palette is None:
            from tools.theme import theme
            palette = theme.palette
        p = palette
        self._palette = p
        self.setStyleSheet(_log_window_qss(p))
        icon = p.text_secondary
        self._jump_btn.setIcon(qta.icon("fa6s.bolt", color=p.danger))
        self._copy_sel_btn.setIcon(qta.icon("fa6s.copy", color=icon))
        self._clear_btn.setIcon(qta.icon("fa6s.trash-can", color=icon))
        self._save_btn.setIcon(qta.icon("fa6s.floppy-disk", color=icon))
        self._export_btn.setIcon(qta.icon("fa6s.file-export", color=icon))
        self._search_action.setIcon(qta.icon("fa6s.magnifying-glass", color=p.text_muted))
        self._level_chips.apply_icons(_log_colors(p))
        self._ctx_panel.apply_theme(p)
        for toggle in (self._autoscroll_cb, self._wrap_cb):
            toggle.update()

    # ------------------------------------------------------------------
    #  Receiving records (from Qt handler via signal)
    # ------------------------------------------------------------------

    def _receive_entry(self, entry: dict) -> None:
        """Buffer incoming entries; actual rendering is done by rate-limiter."""
        self._pending.append(entry)

    def _flush_pending(self) -> None:
        """Batch-render all buffered entries at most every _GUI_REFRESH_MS."""
        if not self._pending:
            return

        batch, self._pending = self._pending, []

        for entry in batch:
            self._level_chips.increment(entry)
            self._update_module_filter(entry)

        trim = len(self._entries) + len(batch) - _MAX_GUI_ENTRIES
        self._entries.extend(batch)
        if trim > 0:
            self._entries = self._entries[trim:]
            self._apply_filter()
        else:
            cursor = self._log_text.textCursor()
            cursor.movePosition(QTextCursor.End)
            for entry in batch:
                if self._passes_filter(entry):
                    self._render_entry(entry, cursor)
                    self._shown.append(entry)
            if self._auto_scroll:
                self._show_newest()

        self._update_subtitle()
        errors = sum(1 for e in batch if e["level"] in ("ERROR", "CRITICAL"))
        if errors:
            self._unread_errors += errors
            self.setWindowTitle(
                f"IsotopeTrack — Log  [{self._unread_errors} new error(s)]"
            )

    def _show_newest(self) -> None:
        """Scroll down to the newest entry without moving sideways.

        The cursor goes to the start of the line: at its end, a long message
        would pull the view to the right and hide the beginning of every line.
        """
        sideways = self._log_text.horizontalScrollBar().value()
        cursor = self._log_text.textCursor()
        cursor.movePosition(QTextCursor.End)
        cursor.movePosition(QTextCursor.StartOfBlock)
        self._log_text.setTextCursor(cursor)
        down = self._log_text.verticalScrollBar()
        down.setValue(down.maximum())
        self._log_text.horizontalScrollBar().setValue(sideways)

    # ------------------------------------------------------------------
    #  Rendering
    # ------------------------------------------------------------------

    def _render_entry(self, entry: dict, cursor: QTextCursor) -> None:
        """Append one formatted entry at *cursor*."""
        p = getattr(self, "_palette", None)
        if p is None:
            from tools.theme import theme
            p = theme.palette
        colors = _log_colors(p)
        tints = _log_row_tints(p)
        level = entry["level"]
        is_ua = entry["is_user_action"]
        action_type = (entry.get("context") or {}).get("action_type", "")
        loud = level in ("WARNING", "ERROR", "CRITICAL")

        if is_ua:
            action_map = _ACTION_FG["dark" if p.name == "dark" else "light"]
            fg = action_map.get(action_type, colors["USER"])
            badge = "USER"
        else:
            fg = colors.get(level, colors["INFO"])
            badge = level

        if cursor.position() > 0:
            cursor.insertBlock()
        block_fmt = QTextBlockFormat()
        if level in tints:
            block_fmt.setBackground(QColor(tints[level]))
        block_fmt.setTopMargin(1)
        block_fmt.setBottomMargin(1)
        cursor.setBlockFormat(block_fmt)
        pos_before = cursor.position()

        def put(text: str, color: str, bold: bool = False, italic: bool = False) -> None:
            fmt = QTextCharFormat()
            fmt.setForeground(QColor(color))
            fmt.setFontWeight(QFont.DemiBold if bold else QFont.Normal)
            fmt.setFontItalic(italic)
            cursor.setCharFormat(fmt)
            cursor.insertText(text)

        put(f"{entry['timestamp']}  ", colors["time"])
        put(f"{badge:<8} ", fg, bold=True)

        win = (entry.get("context") or {}).get("window")
        if win:
            put(f"{win}  ", colors["window"], bold=True)

        if level == "DEBUG":
            put(f"{entry.get('module', '?')}.{entry.get('funcName', '?')}"
                f":{entry.get('lineno', 0)}  ", colors["source"], italic=True)

        put(entry["message"], fg if loud else p.text_primary)

        if entry.get("exc_text"):
            first_line = entry["exc_text"].splitlines()[0]
            put(f"   ▸ {first_line}", colors["ERROR"])

        if level in ("ERROR", "CRITICAL"):
            self._error_positions.append(pos_before)

    def _full_render(self) -> None:
        """Re-render the visible entries from scratch."""
        self._apply_filter()

    def _update_module_filter(self, entry: dict) -> None:
        mod = entry.get("module", "")
        if mod and self._module_filter.findData(mod) < 0:
            self._module_filter.addItem(mod, mod)

    # ------------------------------------------------------------------
    #  Filtering
    # ------------------------------------------------------------------

    def _passes_filter(self, e: dict) -> bool:
        if not self._level_chips.matches(e):
            return False
        action_sel = self._action_filter.currentData()
        if action_sel not in (None, "ALL"):
            if (e.get("context") or {}).get("action_type", "") != action_sel:
                return False
        module_sel = self._module_filter.currentData()
        if module_sel not in (None, "ALL"):
            if e.get("module", "") != module_sel:
                return False
        search_text = self._search.text().lower()
        if search_text:
            haystack = e["message"].lower() + str(e.get("context", "")).lower()
            if search_text not in haystack:
                return False
        return True

    def _apply_filter(self, *_) -> None:
        self._shown = [e for e in self._entries if self._passes_filter(e)]
        self._log_text.blockSignals(True)
        self._log_text.clear()
        self._error_positions.clear()
        cursor = self._log_text.textCursor()
        for entry in self._shown:
            self._render_entry(entry, cursor)
        self._log_text.blockSignals(False)

        if self._auto_scroll:
            self._show_newest()

    # ------------------------------------------------------------------
    #  Details panel — cursor click
    # ------------------------------------------------------------------

    def _on_cursor_moved(self) -> None:
        line_no = self._log_text.textCursor().blockNumber()
        if 0 <= line_no < len(self._shown):
            self._ctx_panel.show_entry(self._shown[line_no])
        else:
            self._ctx_panel.clear()

    # ------------------------------------------------------------------
    #  Jump-to-error
    # ------------------------------------------------------------------

    def _jump_to_next_error(self) -> None:
        if not self._error_positions:
            return
        pos = self._error_positions[self._error_jump_idx % len(self._error_positions)]
        self._error_jump_idx += 1
        cursor = self._log_text.textCursor()
        cursor.setPosition(pos)
        self._log_text.setTextCursor(cursor)
        self._log_text.ensureCursorVisible()
        self._unread_errors = 0
        self.setWindowTitle("IsotopeTrack — Application Log")

    # ------------------------------------------------------------------
    #  Toolbar actions
    # ------------------------------------------------------------------

    def _on_autoscroll_toggled(self, checked: bool) -> None:
        self._auto_scroll = checked
        if checked:
            self._show_newest()

    def _on_wrap_toggled(self, checked: bool) -> None:
        self._log_text.setLineWrapMode(
            QTextEdit.WidgetWidth if checked else QTextEdit.NoWrap
        )

    def _copy_selected(self) -> None:
        text = self._log_text.textCursor().selectedText()
        if text:
            QApplication.clipboard().setText(text.replace("\u2029", "\n"))

    def _clear(self) -> None:
        self._entries.clear()
        self._shown.clear()
        self._pending.clear()
        self._error_positions.clear()
        self._error_jump_idx = 0
        self._unread_errors  = 0
        self._log_text.clear()
        self._ctx_panel.clear()
        self._level_chips.reset()
        self._t0 = datetime.now()
        self._update_subtitle()
        self.setWindowTitle("IsotopeTrack — Application Log")

    def _save_txt(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        fname, _ = QFileDialog.getSaveFileName(
            self, "Save Log",
            f"isotope_track_{datetime.now().strftime('%Y%m%d_%H%M%S')}.txt",
            "Text files (*.txt)",
        )
        if not fname:
            return
        with open(fname, "w", encoding="utf-8") as fh:
            for e in self._entries:
                ctx = e.get("context") or {}
                ctx_str = ("  context: " + json.dumps(ctx, default=str)) if ctx else ""
                exc_str = (
                    "\n  " + e["exc_text"].replace("\n", "\n  ")
                ) if e.get("exc_text") else ""
                fh.write(
                    f"[{e['timestamp_full']}] {e['level']:8} | "
                    f"{e['module']}.{e['funcName']}:{e['lineno']} | "
                    f"{e['message']}{ctx_str}{exc_str}\n"
                )

    def _export_jsonl(self) -> None:
        from PySide6.QtWidgets import QFileDialog
        fname, _ = QFileDialog.getSaveFileName(
            self, "Export JSONL",
            f"isotope_track_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jsonl",
            "JSON Lines (*.jsonl)",
        )
        if not fname:
            return
        with open(fname, "w", encoding="utf-8") as fh:
            fh.writelines(json.dumps(e, default=str) + "\n" for e in self._entries)

    # ------------------------------------------------------------------
    #  Close → hide (preserves every log entry across show/hide cycles)
    # ------------------------------------------------------------------

    def closeEvent(self, event) -> None:
        """Hide instead of destroying so the full log history is always kept."""
        event.ignore()
        self.hide()

    # ------------------------------------------------------------------
    #  Compatibility shim  (kept for any callers using the old API)
    # ------------------------------------------------------------------

    def add_log_message(
        self,
        level: str,
        message: str,
        timestamp: str,
        context: dict | None = None,
    ) -> None:
        """Compatibility shim — prefer connecting to _receive_entry via signal.
        Args:
            level (str): The level.
            message (str): Message string.
            timestamp (str): The timestamp.
            context (dict | None): The context.
        """
        self._receive_entry({
            "timestamp":      timestamp,
            "timestamp_full": timestamp,
            "level":          level,
            "logger":         "IsotopeTrack",
            "module":         "",
            "funcName":       "",
            "lineno":         0,
            "message":        message,
            "context":        context or {},
            "exc_text":       "",
            "is_user_action": "[USER ACTION]" in message,
        })


# ---------------------------------------------------------------------------
#  User Action Logger
# ---------------------------------------------------------------------------

class UserActionLogger:
    """Tracks user interactions and analysis workflow steps."""

    def __init__(self, logger: logging.Logger):
        self._logger        = logger
        self._session_start = datetime.now()
        self._action_count  = 0
        self._listeners     = []

    def add_listener(self, listener) -> None:
        """Call *listener(action_type, description)* after every logged action.

        Adding the same listener again has no effect. A listener that raises
        is logged and does not stop the others.

        Args:
            listener (callable): Function taking the action type and description.
        """
        if listener not in self._listeners:
            self._listeners.append(listener)

    # -- generic -----------------------------------------------------------

    def log_action(
        self,
        action_type: str,
        description: str,
        context: dict | None = None,
    ) -> None:
        self._action_count += 1
        ctx = dict(context or {})
        ctx.update(
            action_type   = action_type,
            session_time  = str(datetime.now() - self._session_start),
            action_number = self._action_count,
        )
        record = logging.LogRecord(
            name=self._logger.name, level=logging.INFO,
            pathname="", lineno=0,
            msg=f"[USER ACTION] {action_type}: {description}",
            args=(), exc_info=None,
        )
        record.context = ctx
        self._logger.handle(record)
        for listener in list(self._listeners):
            try:
                listener(action_type, description)
            except Exception:
                _itk_log.exception("User action listener failed")

    # -- convenience wrappers ──────────────────────────────────────────

    def log_click(self, widget_name: str, widget_type: str = "", extra: dict | None = None) -> None:
        self.log_action("CLICK", f"Clicked {widget_name}",
                        {"widget_name": widget_name, "widget_type": widget_type, **(extra or {})})

    def log_menu_action(self, menu: str, action: str) -> None:
        self.log_action("MENU", f"{menu} → {action}", {"menu": menu, "action": action})

    def log_dialog_open(self, name: str, kind: str = "") -> None:
        self.log_action("DIALOG_OPEN", f"Opened {name}", {"dialog_name": name, "dialog_type": kind})

    def log_file_operation(self, op: str, path: str | Path, success: bool = True) -> None:
        self.log_action("FILE_OP", f"{op}: {path}",
                        {"operation": op, "file": str(path), "success": success})

    def log_data_operation(self, op: str, details: dict | None = None) -> None:
        self.log_action("DATA_OP", f"Data op: {op}",
                        {"operation": op, "details": details or {}})

    def log_analysis_step(
        self,
        step: str,
        parameters: dict | None = None,
        results: dict | None = None,
    ) -> None:
        self.log_action(
            "ANALYSIS", f"Analysis: {step}",
            {"step": step, "parameters": parameters or {}, "results": results or {}},
        )


# ---------------------------------------------------------------------------
#  Central logging manager
# ---------------------------------------------------------------------------

class EnhancedLoggingManager:
    """
    Creates and manages the root logger, file handlers, and the GUI log window.

    Pre-window buffer
    -----------------
    All log records emitted before ``create_log_window`` is called are
    stored in ``_pre_window_buffer``.  When the window is first opened the
    buffer is replayed so no startup messages are ever lost. It keeps the
    same number of entries the window shows, so a session that never opens
    the window does not hold every log record in memory.
    """

    _pre_window_buffer: collections.deque = collections.deque(maxlen=_MAX_GUI_ENTRIES)

    def __init__(self) -> None:
        self._log_window:         EnhancedLogWindow | None  = None
        self._qt_handler:         EnhancedQtLogHandler | None = None
        self._buffer_handler:     _BufferHandler | None     = None
        self._user_action_logger: UserActionLogger | None   = None
        self._setup_logging()
        self._install_exception_hook()

    # -- setup ─────────────────────────────────────────────────────────

    def _setup_logging(self) -> None:
        self._logger = logging.getLogger("IsotopeTrack")
        self._logger.setLevel(logging.DEBUG)
        self._logger.handlers.clear()

        self._context_filter = _ContextFilter()

        # Windows consoles default to a narrow codepage (e.g. cp1252) that
        # can't encode characters like the arrow used in connection-log
        # messages ("A -> B"). Without this, every such message raises
        # inside Handler.emit(), caught by logging's own handleError() (so
        # it doesn't crash), but it dumps a full traceback to stderr on
        # every occurrence -- pure noise, and wasted work on the logging
        # hot path. reconfigure() only affects how unencodable characters
        # are handled, not the file's actual data.
        try:
            sys.stdout.reconfigure(errors="backslashreplace")
        except (AttributeError, ValueError):
            pass

        ch = logging.StreamHandler(sys.stdout)
        ch.setLevel(logging.INFO)
        ch.setFormatter(logging.Formatter(
            "%(asctime)s  %(levelname)-8s  %(name)s  %(message)s%(context_str)s"
        ))
        ch.addFilter(self._context_filter)
        self._logger.addHandler(ch)

        stamp    = datetime.now().strftime("%Y-%m-%d_%H-%M-%S")
        log_path = LOG_DIR / f"isotope_track_{stamp}.log"
        try:
            fh = logging.handlers.RotatingFileHandler(
                str(log_path), maxBytes=5 * 1024 * 1024, backupCount=20, encoding="utf-8"
            )
            fh.setLevel(logging.DEBUG)
            fh.setFormatter(logging.Formatter(
                "%(asctime)s  %(levelname)-8s  %(name)s  "
                "%(module)s.%(funcName)s:%(lineno)d  %(message)s%(context_str)s"
            ))
            fh.addFilter(self._context_filter)
            self._logger.addHandler(fh)
        except Exception as exc:
            _itk_log.exception("Handled exception in _setup_logging")
            _itk_log.error(f"[logging_utils] Could not create rotating log file: {exc}")

        jsonl_path = LOG_DIR / f"isotope_track_{stamp}.jsonl"
        try:
            jsonl_handler = JsonlFileHandler(jsonl_path)
            jsonl_handler.addFilter(self._context_filter)
            self._logger.addHandler(jsonl_handler)
        except Exception as exc:
            _itk_log.exception("Handled exception in _setup_logging")
            _itk_log.error(f"[logging_utils] Could not create JSONL log file: {exc}")

        self._buffer_handler = _BufferHandler(self._pre_window_buffer)
        self._buffer_handler.setLevel(logging.DEBUG)
        self._buffer_handler.addFilter(self._context_filter)
        self._logger.addHandler(self._buffer_handler)

        self._prune_old_logs(keep=50)
        self._user_action_logger = UserActionLogger(self._logger)

    def _install_exception_hook(self) -> None:
        _orig = sys.excepthook

        def _hook(exc_type, exc_value, exc_tb):
            if issubclass(exc_type, KeyboardInterrupt):
                _orig(exc_type, exc_value, exc_tb)
                return
            tb_text = "".join(traceback.format_exception(exc_type, exc_value, exc_tb))
            record  = logging.LogRecord(
                name=self._logger.name, level=logging.CRITICAL,
                pathname="", lineno=0,
                msg=f"Unhandled exception: {exc_type.__name__}: {exc_value}",
                args=(), exc_info=(exc_type, exc_value, exc_tb),
            )
            record.context = {"exception_type": exc_type.__name__, "traceback": tb_text}
            self._logger.handle(record)
            _orig(exc_type, exc_value, exc_tb)

        sys.excepthook = _hook

    @staticmethod
    def _prune_old_logs(keep: int = 50) -> None:
        try:
            files = sorted(
                list(LOG_DIR.glob("isotope_track_*.log")) +
                list(LOG_DIR.glob("isotope_track_*.jsonl")),
                key=os.path.getmtime,
            )
            while len(files) > keep * 2:
                files.pop(0).unlink(missing_ok=True)
        except Exception:
            _itk_log.exception("Handled exception in _prune_old_logs")

    # -- public API ────────────────────────────────────────────────────

    def get_logger(self, name: str | None = None) -> logging.Logger:
        if name:
            return logging.getLogger(f"IsotopeTrack.{name}")
        return self._logger

    def get_user_action_logger(self) -> UserActionLogger:
        return self._user_action_logger

    def _log_window_is_alive(self) -> bool:
        """Return whether the cached log window exists and its Qt object is still valid.

        Returns:
            bool: True if the log window can still be shown and updated.
        """
        if self._log_window is None:
            return False
        try:
            self._log_window.objectName()
            return True
        except RuntimeError:
            return False

    def _discard_log_window(self) -> None:
        """Drop the cached log window and detach its Qt log handler."""
        if self._qt_handler is not None:
            try:
                self._logger.removeHandler(self._qt_handler)
            except (ValueError, RuntimeError):
                pass
        self._qt_handler = None
        self._log_window = None

    def create_log_window(self, parent: QWidget | None = None) -> EnhancedLogWindow:
        """Return the shared log window, rebuilding it if it was destroyed.

        The window is created top-level (no parent) so it outlives any single
        MainWindow; the parent argument is accepted for compatibility only.

        Args:
            parent (QWidget | None): Ignored; retained for call-site compatibility.
        Returns:
            EnhancedLogWindow: The live log window instance.
        """
        if not self._log_window_is_alive():
            self._discard_log_window()
            self._log_window = EnhancedLogWindow(None)
            self._log_window.destroyed.connect(self._discard_log_window)

            self._qt_handler = EnhancedQtLogHandler(self._log_window)
            self._qt_handler.setLevel(logging.DEBUG)
            self._qt_handler.setFormatter(logging.Formatter("%(name)s — %(message)s"))
            self._qt_handler.addFilter(self._context_filter)
            self._logger.addHandler(self._qt_handler)

            if self._buffer_handler:
                self._logger.removeHandler(self._buffer_handler)
                self._buffer_handler = None
                for entry in self._pre_window_buffer:
                    self._log_window._receive_entry(entry)
                self._pre_window_buffer.clear()

        return self._log_window

    def show_log_window(self, parent: QWidget | None = None) -> EnhancedLogWindow:
        win = self.create_log_window(parent)
        win.show()
        win.raise_()
        win.activateWindow()
        return win


# ---------------------------------------------------------------------------
#  Module-level singleton
# ---------------------------------------------------------------------------

logging_manager = EnhancedLoggingManager()


# ---------------------------------------------------------------------------
#  Decorators
# ---------------------------------------------------------------------------

def log_user_action(action_type: str, description: str | None = None):
    """Decorator: automatically log a user action when the decorated method is called.

    Usage::

        @log_user_action('CLICK', 'Detect Peaks button')
        def detect_particles(self): ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            ual: UserActionLogger | None = getattr(self, "user_action_logger", None)
            if ual:
                ctx: dict = {}
                if getattr(self, "current_sample", None):
                    ctx["current_sample"] = self.current_sample
                if getattr(self, "selected_isotopes", None):
                    ctx["selected_elements"] = list(self.selected_isotopes.keys())
                ual.log_action(action_type, description or func.__name__, ctx)
            return func(self, *args, **kwargs)
        return wrapper
    return decorator


def log_performance(threshold_ms: float = 0):
    """Decorator: log wall-clock execution time.

    Only logs if elapsed time >= *threshold_ms* (default 0 = always log).

    Usage::

        @log_performance(threshold_ms=200)
        def detect_particles(self): ...
    """
    def decorator(func):
        @wraps(func)
        def wrapper(self, *args, **kwargs):
            t0 = time.perf_counter()
            try:
                result = func(self, *args, **kwargs)
            finally:
                elapsed_ms = (time.perf_counter() - t0) * 1_000
                if elapsed_ms >= threshold_ms:
                    ual: UserActionLogger | None = (
                        getattr(self, "user_action_logger", None)
                        or logging_manager.get_user_action_logger()
                    )
                    if ual:
                        ctx = {
                            "function":   func.__qualname__,
                            "elapsed_ms": f"{elapsed_ms:.1f}",
                        }
                        if getattr(self, "current_sample", None):
                            ctx["sample"] = self.current_sample
                        ual.log_action(
                            "PERFORMANCE",
                            f"{func.__qualname__} finished in {elapsed_ms:.1f} ms",
                            ctx,
                        )
            return result
        return wrapper
    return decorator