"""The log window follows the newest entry and keeps the start of the lines in view."""

import pytest
from PySide6.QtWidgets import QApplication

from tools.logging_utils import EnhancedLogWindow


def _entry(i, message):
    return {"timestamp": f"12:00:{i % 60:02d}", "level": "INFO", "module": "test",
            "funcName": "f", "lineno": i, "message": message, "context": {},
            "is_user_action": False, "exc_text": None}


@pytest.fixture
def window():
    app = QApplication.instance() or QApplication([])
    log = EnhancedLogWindow()
    for i in range(200):
        log._receive_entry(_entry(i, "short" if i % 2 else "long " * 200))
    log._flush_pending()
    log.show()
    app.processEvents()
    yield log
    log.close()
    log.deleteLater()


def _bars(log):
    QApplication.processEvents()
    return log._log_text.horizontalScrollBar(), log._log_text.verticalScrollBar()


def test_it_opens_at_the_newest_entry_and_the_start_of_the_lines(window):
    side, down = _bars(window)
    assert side.maximum() > 0
    assert side.value() == 0
    margin = window._log_text.document().documentMargin()
    assert down.maximum() - down.value() <= margin < down.maximum()


def test_a_new_long_entry_does_not_move_it_sideways(window):
    window._receive_entry(_entry(1, "very long " * 300))
    window._flush_pending()
    side, down = _bars(window)
    assert (side.value(), down.value()) == (0, down.maximum())
    side.setValue(120)
    window._receive_entry(_entry(2, "very long " * 300))
    window._flush_pending()
    assert _bars(window)[0].value() == 120


def test_filtering_and_auto_scroll_stay_at_the_start(window):
    window._apply_filter()
    side, down = _bars(window)
    assert (side.value(), down.value()) == (0, down.maximum())
    window._on_autoscroll_toggled(False)
    down.setValue(0)
    window._receive_entry(_entry(3, "long " * 200))
    window._flush_pending()
    assert _bars(window)[1].value() == 0
    window._on_autoscroll_toggled(True)
    side, down = _bars(window)
    assert (side.value(), down.value()) == (0, down.maximum())
