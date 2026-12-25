"""The sidebar of the main window: the calibrations, the samples and what is done with them.

The user can close it and drag it wider. Both are remembered for the next start.
"""
from __future__ import annotations

import logging
import weakref

import qtawesome as qta
from PySide6.QtCore import (
    QEasingCurve,
    QPoint,
    QSettings,
    QSize,
    Qt,
    QTimer,
    QVariantAnimation,
    Signal,
)
from PySide6.QtWidgets import (
    QGridLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QVBoxLayout,
    QWidget,
)

from app.window_attributes import forward_attributes
from tools import window_glass
from tools.theme import (
    edge_strip_qss,
    sidebar_list_label_qss,
    sidebar_qss,
    sidebar_toggle_button_qss,
    theme,
)
from ui.attention import set_attention
from ui.panels.samples import SampleList

_itk_log = logging.getLogger("IsotopeTrack.ui.sidebar")

USUAL_WIDTH, MIN_WIDTH, MAX_WIDTH = 200, 150, 400
SLIDE_MS = 240
FRAME_MS = 16

CALIBRATION = {
    "Transport Rate": ("fa6s.scale-balanced", lambda window: window.open_transport_rate_calibration()),
    "Sensitivity": ("fa6s.chart-line", lambda window: window.open_ionic_calibration()),
    "Show Calibration Info": ("fa6s.eye", lambda window: window.show_calibration_info()),
}
SAMPLES = {
    "Import Data": ("fa6s.file-import", lambda window: window.select_folder()),
    "Add/Edit Elements": ("fa6s.plus-minus", lambda window: window.show_periodic_table()),
    "Results": ("fa6s.table-list", lambda window: window.show_results()),
    "Export": ("fa6s.file-export", lambda window: window.export_data()),
}
"""The buttons of the two groups: their icon, and what is called with the window."""

install_window_attributes = forward_attributes("sidebar", {
    "sample_table": "samples",
    "sidebar_width": "open_width",
    "sidebar_visible": "is_open",
})
"""Class decorator: the attributes of the main window that belong to the sidebar.

A project keeps the last two for version 1.15 and older.
"""


class Sidebar(QWidget):
    """The buttons of the calibration and of the samples, and the list of the samples.

    Attributes:
        body (QWidget): The part that slides in and out.
        samples (SampleList): The samples of the project.
        buttons (dict[str, QPushButton]): The buttons, by their text.
        toggle_button (QPushButton): Closes the sidebar and opens it again.
        is_open (bool): False once the user closed the sidebar.
        open_width (int): Its width while it is open.
    """

    sliding = Signal(bool)
    """The sidebar starts to open or close (True), or has done so (False)."""

    def __init__(self, window):
        """Build the sidebar, open and as wide as the last time.

        Args:
            window (MainWindow): Window that the sidebar is part of; held weakly.
        """
        super().__init__()
        self.setObjectName("sidebarContainer")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self._window = weakref.ref(window)
        self.buttons = {}
        self.is_open = True
        self.open_width = _last_width()
        self._in_title_bar = False
        self._results_marked = False

        self._strip = _Strip()
        self._strip.hide()
        self._strip.clicked.connect(self.toggle)
        self.body = self._build_body(window)
        self._grip = _Grip()
        self._grip.dragged.connect(self._drag_to)
        self._grip.released.connect(self._remember_width)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        for part in (self._strip, self.body, self._grip):
            layout.addWidget(part)

        self._slide = QVariantAnimation(self)
        self._slide.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._slide.valueChanged.connect(self._set_width)
        self._slide.finished.connect(self._slid)

    def _build_body(self, window):
        body = QWidget()
        body.setObjectName("sidebar")
        body.setFixedWidth(self.open_width)
        layout = QVBoxLayout(body)
        layout.setSpacing(0)
        layout.setContentsMargins(0, 6, 6, 6)
        layout.addWidget(self._build_header())
        layout.addWidget(self._build_group("Calibration", CALIBRATION, (5, 0, 5, 5)))
        samples = self._build_group("Samples", SAMPLES, (0, 10, 0, 0))
        self._list_title = QLabel("Sample List")
        samples.layout().addWidget(self._list_title)
        self.samples = SampleList(window)
        samples.layout().addWidget(self.samples)
        layout.addWidget(samples)
        layout.addStretch()
        return body

    def _build_header(self):
        self._header = QWidget()
        self._header.setFixedHeight(60)
        self.toggle_button = QPushButton()
        self.toggle_button.setIconSize(QSize(24, 24))
        self.toggle_button.setFixedSize(32, 32)
        self.toggle_button.clicked.connect(self.toggle)
        layout = QHBoxLayout(self._header)
        layout.setContentsMargins(5, 0, 5, 0)
        layout.setSpacing(10)
        layout.addStretch()
        layout.addWidget(self.toggle_button, alignment=Qt.AlignmentFlag.AlignVCenter)
        return self._header

    def _build_group(self, title, entries, margins):
        group = QGroupBox(title)
        layout = QVBoxLayout(group)
        layout.setSpacing(0)
        layout.setContentsMargins(*margins)
        for text, (_icon, start) in entries.items():
            button = QPushButton(text)
            button.clicked.connect(lambda *_, start=start: start(self._window()))
            layout.addWidget(button)
            self.buttons[text] = button
        return group

    def apply_theme(self, glass=False):
        """Use the colours of the current theme.

        Args:
            glass (bool): The desktop shows through the sidebar.
        """
        p = theme.palette
        self.body.setStyleSheet(sidebar_qss(p, glass))
        self._strip.setStyleSheet(edge_strip_qss(p))
        self._grip.setStyleSheet(
            "QWidget#sidebarGrip { background-color: transparent; }"
            f"QWidget#gripLine {{ background-color: {p.accent}; }}"
            f"QWidget#gripPill {{ background-color: {p.text_muted}; border-radius: 2px; }}")
        self._list_title.setStyleSheet(sidebar_list_label_qss(p))
        for text, (icon, _start) in {**CALIBRATION, **SAMPLES}.items():
            self.buttons[text].setIcon(qta.icon(icon, color=p.text_on_sidebar))
        self.mark_results(self._results_marked)
        self._color_toggle()
        self.toggle_button.setStyleSheet(sidebar_toggle_button_qss(p))
        self.samples.apply_theme(glass)

    def _color_toggle(self):
        """Keep the button readable, which lies on the page when it is in the title bar and the sidebar closed."""
        p = theme.palette
        on_page = self._in_title_bar and not self.is_open
        self.toggle_button.setIcon(
            qta.icon("mdi6.dock-left", color=p.text_secondary if on_page else p.text_on_sidebar))

    def mark_results(self, waiting):
        """Let the Results button stand out while new results wait to be opened.

        Args:
            waiting (bool): Results changed since they were last opened.
        """
        self._results_marked = waiting
        button, p = self.buttons["Results"], theme.palette
        set_attention(button, waiting)
        style = tip = ""
        if waiting:
            style = (f"QPushButton{{background:{p.accent};color:{p.text_inverse};"
                     f"border:1px solid {p.accent};font-weight:700;}}"
                     f"QPushButton:hover{{background:{p.accent};border-color:{p.accent};}}")
            tip = "Something changed — click Results to update the results in the canvas."
        button.setStyleSheet(style)
        button.setToolTip(tip)

    def toggle(self):
        """Close the sidebar, or open it again."""
        self._slide.stop()
        self.is_open = not self.is_open
        done, action = ("expanded", "expand") if self.is_open else ("collapsed", "collapse")
        self._window().user_action_logger.log_action("CLICK", f"Sidebar {done}", {"action": action})
        _settings().setValue("ui/sidebar_visible", self.is_open)
        if self.is_open:
            self.body.show()
        self._strip.setVisible(not self.is_open)
        self._grip.setVisible(self.is_open)
        self.toggle_button.setVisible(self.is_open or self._in_title_bar)
        self._color_toggle()

        start, end = self.body.maximumWidth(), self.open_width if self.is_open else 0
        self._slide.setStartValue(start)
        self._slide.setEndValue(end)
        self._slide.setDuration(max(SLIDE_MS // 2, int(SLIDE_MS * abs(end - start) / self.open_width)))
        self.sliding.emit(True)
        self._slide.start()

    def _set_width(self, width):
        """One step of the way.

        Never connect a signal to a method of a plain ``QWidget``, such as
        ``self.body.setFixedWidth``: it gives the class a new meta-object, and
        style sheets then do not paint the background of plain widgets any more,
        anywhere in the app.
        """
        self.body.setFixedWidth(width)

    def _slid(self):
        """Take the closed sidebar away, once it is as narrow as it can be."""
        if not self.is_open:
            self.body.hide()
        self.sliding.emit(False)

    def close_as_last_time(self):
        """Close the sidebar when it was closed at the end of the last session."""
        was_open = str(_settings().value("ui/sidebar_visible", True)).lower() not in ("false", "0")
        if self.is_open and not was_open:
            self.toggle()

    def _drag_to(self, x):
        """Make the sidebar as wide as the mouse wants, within limits.

        Args:
            x (int): Where the mouse is, from the left of the screen.
        """
        self.open_width = _within_limits(x - self.body.mapToGlobal(QPoint(0, 0)).x())
        self.body.setFixedWidth(self.open_width)

    def _remember_width(self):
        _settings().setValue("ui/sidebar_width", self.open_width)

    def join_title_bar(self, height):
        """Let the sidebar run up under the title bar, where macOS merges the two.

        The button that closes the sidebar goes next to the buttons of the
        window. It stays there while the sidebar is closed, and the row that it
        had in the sidebar is not needed any more.

        Args:
            height (int): Height of the title bar, in pixels.
        """
        margins = self.body.layout().contentsMargins()
        margins.setTop(margins.top() + height)
        self.body.layout().setContentsMargins(margins)
        self._header.hide()

        window, button, size = self._window(), self.toggle_button, 28
        x, y = 78, max(0, (height - size) // 2)
        beside = window_glass.window_buttons_geometry(window)
        if beside is not None:
            right, middle = beside
            x, y = round(right + 12), max(0, round(middle - size / 2))
        button.setParent(window.centralWidget())
        button.setFixedSize(size, size)
        button.setIconSize(QSize(20, 20))
        button.move(x, y)
        button.setToolTip("Show or hide the sidebar")
        button.show()
        button.raise_()
        self._in_title_bar = True
        self._color_toggle()


class _Strip(QWidget):
    """What is left of the closed sidebar. A click on it opens the sidebar."""

    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(25)
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def mousePressEvent(self, _event):
        """Open the sidebar."""
        self.clicked.emit()


class _Grip(QWidget):
    """The edge of the open sidebar, which the user drags to make it wider or narrower.

    The width follows the mouse once per picture. With each step of the mouse
    the window would be laid out, and the plot drawn, more often than anybody
    can see.
    """

    dragged = Signal(int)
    """Where the mouse is now, from the left of the screen."""

    released = Signal()

    def __init__(self):
        super().__init__()
        self.setObjectName("sidebarGrip")
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground)
        self.setFixedWidth(12)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        layout = QGridLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        line, pill = QWidget(), QWidget()
        line.setObjectName("gripLine")
        line.setFixedWidth(1)
        line.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Expanding)
        layout.addWidget(line, 0, 0, Qt.AlignmentFlag.AlignHCenter)
        pill.setObjectName("gripPill")
        pill.setFixedSize(5, 40)
        layout.addWidget(pill, 0, 0, Qt.AlignmentFlag.AlignCenter)
        for part in (line, pill):
            part.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
        self._x = None
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(FRAME_MS)
        self._timer.timeout.connect(self._follow_mouse)

    def _follow_mouse(self):
        self.dragged.emit(self._x)

    def mouseMoveEvent(self, event):
        """Follow the mouse while its left button is down."""
        if event.buttons() & Qt.MouseButton.LeftButton:
            self._x = int(event.globalPosition().x())
            if not self._timer.isActive():
                self._timer.start()

    def mouseReleaseEvent(self, _event):
        """Stop exactly where the mouse was let go."""
        if self._timer.isActive():
            self._timer.stop()
            self._follow_mouse()
        self.released.emit()


def _settings():
    return QSettings("IsotopeTrack", "IsotopeTrack")


def _within_limits(width):
    return max(MIN_WIDTH, min(MAX_WIDTH, width))


def _last_width():
    """The width that the user gave the sidebar, in this or an earlier session."""
    width = _settings().value("ui/sidebar_width", USUAL_WIDTH)
    try:
        return _within_limits(int(width))
    except (TypeError, ValueError):
        _itk_log.warning("The width of the sidebar is not a number: %r", width)
        return USUAL_WIDTH
