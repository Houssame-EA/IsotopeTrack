"""Highlighting sample rows like files in the Finder, and acting on all of them at once."""
from __future__ import annotations

from PySide6.QtCore import QEvent, Qt
from PySide6.QtGui import QKeySequence, QPainter
from PySide6.QtWidgets import (
    QFrame, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QSizePolicy,
)

from tools.theme import theme as _app_theme


def checkbox_style(p):
    """Checkbox look shared by both sample lists."""
    return (f"QCheckBox {{ padding:6px 8px; border-radius:5px; color:{p.text_primary};"
            f" background:transparent; }}"
            f"QCheckBox:hover {{ background:{p.bg_hover}; }}"
            f"QCheckBox::indicator {{ width:16px; height:16px; border-radius:3px; }}"
            f"QCheckBox::indicator:unchecked {{ border:2px solid {p.border};"
            f" background:{p.bg_secondary}; }}"
            f"QCheckBox::indicator:checked {{ border:2px solid {p.accent};"
            f" background:{p.accent}; }}")


class RowHighlight:
    """Finder-style highlighting of sample rows, shared by every list of samples.

    Click highlights a row, Shift-click a range, Cmd/Ctrl-click adds or
    removes one, Cmd/Ctrl+A highlights every shown row and Esc clears. The
    dialog then acts on the highlighted rows from its action bar or the
    right-click menu. A dialog using it provides ``_visible_samples()``,
    ``self._hl_row`` (``{sample: row widget}``) and ``_hl_actions()``.
    """

    def _hl_init(self):
        """Start with nothing highlighted."""
        self._highlighted = []
        self._hl_anchor = None
        self._hl_row = {}
        self._hl_owner = {}
        self._hl_fields = set()
        self._hl_buttons = {}

    def _hl_track(self, sample, row_w, *parts):
        """Make clicks on a row (outside its checkbox and fields) highlight it."""
        row_w.setObjectName("sampleRow")
        row_w.setAttribute(Qt.WA_StyledBackground, True)
        row_w.setContextMenuPolicy(Qt.CustomContextMenu)
        row_w.customContextMenuRequested.connect(
            lambda pos, s=sample, w=row_w: self._hl_menu(s, w.mapToGlobal(pos)))
        self._hl_row[sample] = row_w
        for w in (row_w,) + parts:
            self._hl_owner[w] = sample
            w.installEventFilter(self)

    def _hl_track_field(self, sample, field):
        """Make clicks in a text field of a row highlight that row too."""
        self._hl_owner[field] = sample
        self._hl_fields.add(field)
        field.installEventFilter(self)

    def eventFilter(self, obj, event):
        """Highlight on a left click on a tracked row.

        A click in a text field highlights its row and starts typing as
        usual; with Shift or Cmd/Ctrl it only highlights.
        """
        sample = self._hl_owner.get(obj) if hasattr(self, '_hl_owner') else None
        if (sample is not None and event.type() == QEvent.MouseButtonPress
                and event.button() == Qt.LeftButton):
            self._hl_click(sample, event.modifiers())
            if obj in self._hl_fields and event.modifiers() & (Qt.ShiftModifier
                                                               | Qt.ControlModifier):
                return True
        return super().eventFilter(obj, event)

    def _hl_click(self, sample, modifiers):
        """Apply one click with its modifier keys."""
        shown = self._visible_samples()
        if modifiers & Qt.ShiftModifier and self._hl_anchor in shown and sample in shown:
            a, b = sorted((shown.index(self._hl_anchor), shown.index(sample)))
            self._highlighted = shown[a:b + 1]
        elif modifiers & Qt.ControlModifier:
            if sample in self._highlighted:
                self._highlighted.remove(sample)
            else:
                self._highlighted.append(sample)
            self._hl_anchor = sample
        else:
            self._highlighted = [sample]
            self._hl_anchor = sample
        self._hl_refresh()

    def _hl_set(self, samples):
        """Highlight exactly *samples*."""
        self._highlighted = list(samples)
        self._hl_refresh()

    def _hl_ordered(self):
        """Highlighted samples in list order."""
        return [s for s in self.samples if s in self._highlighted]

    def _hl_refresh(self):
        """Repaint the rows that look different now, and update the action bar.

        A new style takes long for each row, and there can be hundreds of them.
        """
        p, highlighted = _app_theme.palette, set(self._highlighted)
        styles = {on: f"#sampleRow {{ border-radius:5px; background:{p.bg_selected if on else 'transparent'};"
                      f" border:1px solid {p.accent if on else 'transparent'};"
                      f" border-left:5px solid {p.accent if on else 'transparent'}; }}"
                      f"#sampleRow:hover {{ background:{p.bg_selected if on else p.bg_hover}; }}"
                  for on in (False, True)}
        for s, row_w in self._hl_row.items():
            style = styles[s in highlighted]
            if row_w.styleSheet() != style:
                row_w.setStyleSheet(style)
        n = len(self._highlighted)
        self._hl_bar.setVisible(n > 0)
        self._hl_label.setText(f"{n} highlighted")
        self._hl_changed()

    def _hl_changed(self):
        """Hook for dialogs that update other text when the highlight changes."""

    def _hl_widgets(self):
        """Widgets shown in the action bar before its buttons."""
        return []

    def _hl_build_bar(self):
        """The action bar shown under the list while rows are highlighted."""
        p = _app_theme.palette
        bar = QFrame()
        bar.setObjectName("sampleActions")
        bar.setStyleSheet(
            f"#sampleActions {{ background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; }}"
            f"QPushButton#sampleAction:disabled {{ color:{p.text_muted};"
            f" background:transparent; border:1px dashed {p.border_strong}; }}")
        lay = QHBoxLayout(bar)
        lay.setContentsMargins(8, 4, 6, 4)
        lay.setSpacing(6)
        self._hl_label = QLabel()
        self._hl_label.setStyleSheet(
            f"color:{p.text_primary}; font-weight:600; font-size:12px; background:transparent;")
        lay.addWidget(self._hl_label)
        lay.addStretch()
        for widget in self._hl_widgets():
            lay.addWidget(widget)
        for text, slot, tip in self._hl_actions():
            b = QPushButton(text)
            b.setObjectName("sampleAction")
            b.setFixedHeight(28)
            b.setToolTip(tip)
            b.setFocusPolicy(Qt.TabFocus)
            b.clicked.connect(slot)
            self._hl_buttons[text] = b
            lay.addWidget(b)
        clear = QPushButton("✕")
        clear.setFixedSize(28, 28)
        clear.setObjectName("sampleStep")
        clear.setStyleSheet("min-width:28px; max-width:28px; padding:0;")
        clear.setToolTip("Clear the highlight (Esc)")
        clear.clicked.connect(lambda: self._hl_set([]))
        lay.addWidget(clear)
        self._hl_bar = bar
        bar.setVisible(False)
        return bar

    def _hl_menu(self, sample, global_pos):
        """Right-click menu with the same actions; a click outside the highlight highlights that row."""
        if sample not in self._highlighted:
            self._hl_set([sample])
            self._hl_anchor = sample
        menu = QMenu(self)
        self._hl_menu_top(menu, sample)
        for text, slot, tip in self._hl_actions():
            act = menu.addAction(f"{text} ({len(self._highlighted)})")
            act.setToolTip(tip)
            act.setEnabled(self._hl_buttons[text].isEnabled())
            act.triggered.connect(slot)
        menu.exec(global_pos)

    def _hl_menu_top(self, menu, sample):
        """Hook for entries shown first in the right-click menu of *sample*."""

    def keyPressEvent(self, event):
        """Cmd/Ctrl+A highlights every shown row; Esc clears the highlight before closing."""
        if event.matches(QKeySequence.SelectAll) and not isinstance(self.focusWidget(), QLineEdit):
            self._hl_set(self._visible_samples())
            return
        if event.key() == Qt.Key_Escape and self._highlighted:
            self._hl_set([])
            return
        super().keyPressEvent(event)


class SampleName(QLabel):
    """A sample's name, shortened in the middle when there is no room for all of it."""

    def __init__(self, name):
        """Show a name; the whole of it is in the tooltip."""
        super().__init__(name)
        self.setToolTip(name)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.setStyleSheet(f"color:{_app_theme.palette.text_primary}; background:transparent;")

    def minimumSizeHint(self):
        """Allow the name to get narrow, so what is beside it stays visible."""
        hint = super().minimumSizeHint()
        hint.setWidth(min(hint.width(), 120))
        return hint

    def paintEvent(self, _event):
        """Draw as much of the start and the end of the name as fits."""
        area = self.contentsRect()
        painter = QPainter(self)
        painter.setPen(self.palette().color(self.foregroundRole()))
        painter.drawText(area, Qt.AlignVCenter | Qt.AlignLeft, self.fontMetrics().elidedText(
            self.text(), Qt.ElideMiddle, area.width()))


def style_sample_scroll(scroll, container):
    """Let the sample list paint the themed background set in the dialog style."""
    container.setAttribute(Qt.WA_StyledBackground, True)
    scroll.viewport().setObjectName("sampleViewport")
    scroll.viewport().setAttribute(Qt.WA_StyledBackground, True)
