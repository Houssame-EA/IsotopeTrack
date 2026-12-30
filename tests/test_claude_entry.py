"""The link with Claude Desktop is hidden, and off, until its keys are pressed."""
import pytest
from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import QApplication

from results.ai import claude_link as L
from tools import claude_desktop as T
from tools.claude_desktop import DEFAULTS, ENABLED, SHOWN
from tools.guide_content import __file__ as guide
from ui import claude_entry as E
from ui.dialogs.settings_dialog import PAGE_APPEARANCE, PAGE_CLAUDE, SettingsWindow


@pytest.fixture
def link(monkeypatch, tmp_path):
    """A link of its own, and choices of its own."""
    QApplication.instance() or QApplication([])
    kept = QSettings(str(tmp_path / "kept.ini"), QSettings.Format.IniFormat)
    monkeypatch.setattr(T, "_settings", lambda: kept)
    monkeypatch.setattr(L, "link_file", lambda: tmp_path / "claude_link.json")
    made = L.ClaudeLink()
    monkeypatch.setattr(L, "_link", made)
    yield made
    made.stop()


@pytest.fixture
def window(link, new_window):
    return new_window()


@pytest.fixture
def settings(window, monkeypatch):
    made = SettingsWindow(window)
    monkeypatch.setattr(QApplication.instance(), "_settings_window", made, raising=False)
    made.show()
    yield made
    made.close()


def test_nothing_shows_and_nothing_starts(link, window, settings):
    T.choose(ENABLED, True)
    L.start_if_wanted()
    assert not DEFAULTS[SHOWN] and not link.is_on
    assert settings._nav_buttons[PAGE_CLAUDE].isHidden() and settings._claude_page is None
    settings.refresh()
    settings._apply_theme()


def test_the_keys_show_it_and_hide_it_again(link, window, settings):
    said = []
    window.notify = said.append
    E.show_or_hide(window)
    assert not settings._nav_buttons[PAGE_CLAUDE].isHidden() and not link.is_on
    settings.show_page(PAGE_CLAUDE)
    settings._claude_page.switch.setChecked(True)
    assert link.is_on and T.chosen(ENABLED)
    E.show_or_hide(window)
    assert not link.is_on and settings._nav_buttons[PAGE_CLAUDE].isHidden() and T.chosen(ENABLED)
    assert settings._stack.currentIndex() == settings._page_index[PAGE_APPEARANCE]
    E.show_or_hide(window)
    assert link.is_on and settings._claude_page.switch.isChecked() and "hidden" in said[1] and "Settings" in said[2]


def test_it_works_without_the_settings_open(link, window, monkeypatch):
    monkeypatch.setattr(QApplication.instance(), "_settings_window", None, raising=False)
    window.notify = lambda _: None
    E.show_or_hide(window)
    made = SettingsWindow(window)
    assert T.chosen(SHOWN) and not made._nav_buttons[PAGE_CLAUDE].isHidden() and made._claude_page is not None
    made.close()


def test_the_keys_are_there_once(window):
    assert QKeySequence(E.KEYS)[0].keyboardModifiers() == Qt.KeyboardModifier.ControlModifier | Qt.KeyboardModifier.AltModifier | Qt.KeyboardModifier.ShiftModifier
    keys = [one for one in window.findChildren(QShortcut) if one.key() == QKeySequence(E.KEYS)]
    assert len(keys) == 1 and keys[0].context() == Qt.ShortcutContext.WindowShortcut


def test_the_guide_does_not_name_it():
    with open(guide, encoding="utf-8") as file:
        assert "claude" not in file.read().lower()
