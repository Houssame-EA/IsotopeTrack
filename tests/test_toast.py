"""The small messages over a window, which go away by themselves."""
from __future__ import annotations

import time

import pytest
from PySide6.QtCore import QCoreApplication, QEvent
from PySide6.QtWidgets import QApplication, QMainWindow, QWidget

from tools.toast import Toast, ToastManager


def wait_for(done, seconds=6.0):
    until = time.monotonic() + seconds
    while not done() and time.monotonic() < until:
        QApplication.processEvents()
        time.sleep(0.002)
    assert done()


@pytest.fixture
def window():
    QApplication.instance() or QApplication([])
    shown = QMainWindow()
    shown.setCentralWidget(QWidget())
    shown.resize(900, 700)
    shown.show()
    yield shown
    shown.close()
    shown.deleteLater()


def test_messages_that_end_together_all_go_away(window):
    toasts = ToastManager(window)
    for number in range(8):
        toasts.info(f"message {number}", 1200)
    wait_for(lambda: not toasts._toasts)
    QCoreApplication.sendPostedEvents(None, QEvent.Type.DeferredDelete)
    assert window.findChildren(Toast) == []


def test_a_message_that_is_coming_in_becomes_fully_visible(window):
    toasts = ToastManager(window)
    first, second = toasts.info("first", 1200), toasts.info("second", 4000)
    first.dismiss()
    toasts._reflow()
    wait_for(lambda: second._opacity.opacity() == 1.0 and second.pos() == toasts._target_for(0))
    assert toasts._toasts == [second]


def test_a_message_moves_up_when_the_one_above_is_closed(window):
    toasts = ToastManager(window)
    first, second = toasts.info("first", 5000), toasts.info("second", 5000)
    wait_for(lambda: second.pos() == toasts._target_for(1))
    place = first.pos()
    first.dismiss()
    wait_for(lambda: second.pos() == place)
