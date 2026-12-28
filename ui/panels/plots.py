"""The panel with the plots of the open sample, and the buttons to choose what they show."""
from __future__ import annotations

import logging
import weakref

from PySide6.QtCore import QSize, Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QFrame,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSizePolicy,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from app.window_attributes import forward_attributes
from tools.element_picker import ElementPicker
from tools.theme import element_chip_qss, groupbox_qss, theme, view_switch_qss
from ui.panels.count_plot import CountPlot
from ui.panels.signal_plot import SignalPlot
from ui.panels.spectrum_plot import SpectrumPlot

_itk_log = logging.getLogger("IsotopeTrack.ui.panels.plots")

VIEWS = {
    "time": ("Time", ""),
    "count": ("Count", "Mean counts of each selected isotope"),
    "spectrum": ("Spectrum", "Resolved mass spectrum from the instrument's raw snapshots, "
                             "with the integration window of the selected isotope"),
}
"""The views, with the text and the tooltip of their buttons."""

install_window_attributes = forward_attributes("plot_panel", {
    "plot_widget": "signal_plot",
    "element_picker": "element_picker",
})
"""Class decorator: the widgets of the panel that the main window shows by name."""


LEAST_HEIGHT = 400
"""Least height of a plot, in pixels, unless the user makes it lower."""


class PlotStack(QStackedWidget):
    """Stack of the plots with a fixed preferred size.

    A plot's own preferred size follows its current size, so inside the
    scrolling page the frame grew a little every time the view was switched.
    """

    def sizeHint(self):
        """Return a constant preferred size so switching views never resizes the frame."""
        return QSize(640, 500)


class PlotPanel(QWidget):
    """The signal over time, the mean counts or the spectrum of the open sample.

    The signal is always kept up to date. The other two views are drawn when
    they are shown, and again after a change while they are shown.
    """

    def __init__(self, window):
        """Build the panel, still without a sample.

        Args:
            window (MainWindow): Window that the panel is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)
        self.view = "time"
        self.signal_plot = SignalPlot(window)
        self.count_plot = CountPlot(window)
        self.spectrum_plot = SpectrumPlot(window)
        self._plots = {"time": self.signal_plot, "count": self.count_plot,
                       "spectrum": self.spectrum_plot}
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        layout.addLayout(self._build_header())
        layout.addWidget(self._build_card())

    def _build_header(self):
        header = self._header = QHBoxLayout()
        header.setContentsMargins(14, 0, 8, 0)
        header.setSpacing(8)
        self._title = QLabel("Data Visualization")
        self._title.setObjectName("dataVizTitle")
        self.element_picker = ElementPicker(columns=7)
        self.element_picker.setFixedHeight(28)
        self.element_picker.elementActivated.connect(self._element_picked)
        header.addWidget(self._title, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addStretch()
        header.addWidget(self.element_picker, 0, Qt.AlignmentFlag.AlignVCenter)
        header.addWidget(self._build_switch(), 0, Qt.AlignmentFlag.AlignVCenter)
        return header

    def add_to_header(self, widget):
        """Put a widget above the plot, before the choice of the isotope.

        Args:
            widget (QWidget): Taken by the panel.
        """
        self._header.insertWidget(self._header.indexOf(self.element_picker), widget, 0,
                                  Qt.AlignmentFlag.AlignVCenter)

    def _build_switch(self):
        """The buttons of the views, next to each other like one switch."""
        self._switch = QFrame()
        self._switch.setObjectName("viewSwitch")
        self._switch.setFixedHeight(30)
        row = QHBoxLayout(self._switch)
        row.setContentsMargins(2, 2, 2, 2)
        row.setSpacing(2)
        group = QButtonGroup(self)
        self.view_buttons = {}
        for view, (text, tip) in VIEWS.items():
            button = QPushButton(text)
            button.setToolTip(tip)
            button.setCheckable(True)
            button.setChecked(view == self.view)
            button.setFixedHeight(24)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _checked=False, chosen=view: self.show_view(chosen))
            group.addButton(button)
            row.addWidget(button)
            self.view_buttons[view] = button
        return self._switch

    def _build_card(self):
        self._card = QGroupBox()
        self._card.setObjectName("plotCard")
        layout = QVBoxLayout(self._card)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(4)
        self._stack = PlotStack()
        for plot in self._plots.values():
            plot.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
            plot.setMinimumHeight(LEAST_HEIGHT)
            self._stack.addWidget(plot)
        layout.addWidget(self._stack)
        return self._card

    def allow_low(self, low):
        """Let the user make the plot lower than its usual least height.

        Args:
            low (bool): Whether that is allowed.
        """
        for plot in self._plots.values():
            plot.setMinimumHeight(0 if low else LEAST_HEIGHT)

    def apply_theme(self):
        """Use the colours of the current theme."""
        p = theme.palette
        self._title.setStyleSheet(
            f"font-weight: bold; font-size: 14px; color: {p.text_secondary};")
        self._switch.setStyleSheet(view_switch_qss(p))
        self._card.setStyleSheet(groupbox_qss(p))
        self.element_picker.set_chip_style(element_chip_qss(p))
        self.element_picker.apply_button_style(p)
        self._refresh_view()

    def refresh(self):
        """Show the open isotope of the open sample, after they or their results changed."""
        isotope = self._window().open_isotope
        if isotope is not None:
            self.element_picker.set_current_key(isotope.name, emit=False)
        self._draw("time")
        self._refresh_view()

    def _refresh_view(self):
        """Draw the view on screen again, unless it is the signal."""
        if self.view != "time":
            self._draw(self.view)

    def _draw(self, view):
        """Draw a view again. What goes on, such as a detection, is not stopped by an error in it."""
        try:
            self._plots[view].refresh()
        except Exception:
            _itk_log.exception("Could not draw the %s view", view)

    def show_view(self, view):
        """Show another view.

        Args:
            view (str): ``"time"``, ``"count"`` or ``"spectrum"``.
        """
        window = self._window()
        window.user_action_logger.log_action(
            "CLICK", f"Switched plot view to {view!r}",
            {"mode": view, "sample": window.current_sample})
        self.view = view
        self.view_buttons[view].setChecked(True)
        self._stack.setCurrentWidget(self._plots[view])
        self._refresh_view()

    def show_together(self, signals):
        """Show signals of several isotopes and samples in the view of the time.

        Args:
            signals (list[ui.widgets.overlay.Overlay]): The signals.
        """
        if self.view != "time":
            self.show_view("time")
        self.signal_plot.show_together(signals)

    def _element_picked(self, name):
        """Open the isotope that the user chose above the plot.

        Args:
            name (str): Such as ``"56Fe"``.
        """
        self._window().open_isotope_named(name)
