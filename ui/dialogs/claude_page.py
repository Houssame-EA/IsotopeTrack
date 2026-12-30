"""The page "Claude Desktop" of the Settings: the link, what is private, and what is sent."""
from __future__ import annotations

import shiboken6
from PySide6.QtCore import QObject, Qt, QTimer
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QWidget

from results.ai import claude_link
from tools import claude_desktop
from tools.claude_desktop import ASK, ENABLED, INSTALLED, MISSING, NO_CLAUDE, OTHER, PRIVATE, READY
from tools.theme import theme
from widget.modern_controls import ToggleSwitch

SET_UP = {
    READY: "Claude Desktop knows IsotopeTrack.",
    INSTALLED: "Claude Desktop knows IsotopeTrack. To take it out, open Settings, Desktop app, Extensions in Claude Desktop.",
    MISSING: "Once on this computer: click Set up, then Install in Claude Desktop.",
    OTHER: "Claude Desktop starts another IsotopeTrack, such as an older one. Set it up again.",
    NO_CLAUDE: "Claude Desktop was not found on this computer. Install it and open it once.",
    claude_desktop.BROKEN: "The settings file of Claude Desktop cannot be read, so it is not changed.",
}
"""What the row "Set up Claude Desktop" says."""

LOOK_AGAIN = 1000
"""Milliseconds between two looks whether the user has clicked Install."""


class ClaudePage(QObject):
    """Fills the page and keeps it up to date.

    Args:
        page (_Page): The empty page of the Settings.
        parent (QObject): Owns this.
    """

    def __init__(self, page, parent):
        super().__init__(parent)
        card = page.section()
        self.switch = self._switch(ENABLED)
        card.add_row("Let Claude Desktop use the open data", "Off until you turn it on. Claude sees only the data of an AI Data Assistant "
                     "node, and only while IsotopeTrack is open.", self.switch)
        both = QWidget()
        row = QHBoxLayout(both)
        row.setContentsMargins(0, 0, 0, 0)
        self.other = self._button("Other way", self._set_up_by_file)
        self.other.setToolTip("Adds IsotopeTrack to the settings file of Claude Desktop. Claude Desktop must then be closed and opened again.")
        self.other.hide()
        self.button = self._button("Set up", self._set_up)
        row.addWidget(self.other)
        row.addWidget(self.button)
        self.known = self._hint_of(card.add_row("Set up Claude Desktop", " ", both))
        self._wait = QTimer(self)
        self._wait.setInterval(LOOK_AGAIN)
        self._wait.timeout.connect(self._look_again)
        self.status = QLabel()
        self.data = self._hint_of(card.add_row("Status", " ", self.status))
        card = page.section("Privacy")
        self.private = self._switch(PRIVATE)
        card.add_row("Private", "Claude gets \"Sample 1\", \"Sample 2\" in place of your sample names, and the conversation is not saved in the "
                     "project. IsotopeTrack still shows the real names.", self.private)
        self.ask = self._switch(ASK)
        card.add_row("Ask me before each analysis", "IsotopeTrack shows the code first, and runs it when you click Run.", self.ask)
        card = page.section("What is sent to Anthropic")
        card.add_row("Sent", "Names of isotopes and of particle classes, and the results that Claude asks for: short tables, numbers and figures. "
                     "Sample names only when Private is off.")
        card.add_row("Stays here", "Your files, the project and the full particle table.")
        claude_link.link().changed.connect(self.tell)
        self.tell()

    def _switch(self, key):
        """A switch for one of the choices."""
        switch = ToggleSwitch()
        switch.toggled.connect(self._turn if key == ENABLED else lambda on: claude_desktop.choose(key, on))
        return switch

    @staticmethod
    def _button(text, slot):
        """A button of the row that sets it up."""
        button = QPushButton(text)
        button.setObjectName("settingsSecondary")
        button.setCursor(Qt.CursorShape.PointingHandCursor)
        button.setAutoDefault(False)
        button.clicked.connect(slot)
        return button

    @staticmethod
    def _hint_of(row):
        """The small text of a row."""
        return row.findChild(QLabel, "settingsRowHint")

    def _turn(self, on):
        claude_link.turn(on)
        self.tell()

    def _set_up(self):
        """Give IsotopeTrack to Claude Desktop and turn the link on, or take it out."""
        if claude_desktop.state() == READY:
            self._say(claude_desktop.take_out())
            return
        done = claude_desktop.set_up()
        self._turn_on(done)
        if done.words == claude_desktop.INSTALL:
            self.other.show()
            self._wait.start()

    def _set_up_by_file(self):
        """Use the settings file of Claude Desktop, for when its question to install does not come."""
        self._turn_on(claude_desktop.set_up_by_file())

    def _turn_on(self, done):
        """Turn the link on after it was set up."""
        if done.worked and not claude_link.link().is_on:
            claude_link.turn(True)
        self._say(done)

    def _say(self, done):
        """Tell how it went."""
        self._wait.stop()
        self.other.hide()
        self.tell()
        self.known.setText(done.words)

    def _look_again(self):
        """Notice that Claude Desktop has started IsotopeTrack, which it does as soon as it is installed."""
        if claude_desktop.state() in (INSTALLED, READY):
            self._wait.stop()
            self.other.hide()
            self.tell()

    def tell(self):
        """Show how things are now."""
        if not shiboken6.isValid(self) or not shiboken6.isValid(self.status):
            return
        link = claude_link.link()
        for switch, on in ((self.switch, link.is_on), (self.private, claude_desktop.chosen(PRIVATE)), (self.ask, claude_desktop.chosen(ASK))):
            switch.blockSignals(True)
            switch.setChecked(on)
            switch.blockSignals(False)
        state = claude_desktop.state()
        if not self._wait.isActive():
            self.known.setText(SET_UP[state])
        self.button.setText("Remove" if state == READY else "Set up again" if state == INSTALLED else "Set up")
        self.button.setEnabled(state not in (NO_CLAUDE, claude_desktop.BROKEN))
        words, color = (("Off", theme.palette.text_muted) if not link.is_on else ("Connected", theme.palette.success) if link.was_asked else
                        ("Waits for Claude", theme.palette.text_secondary))
        self.status.setText(f"●  {words}")
        self.status.setStyleSheet(f"color:{color};font-weight:600;background:transparent;")
        self.data.setText(link.about_data())
