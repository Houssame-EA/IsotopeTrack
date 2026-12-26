"""The choice of how peaks become particles, above the detection settings.

It is one choice for the project, like the sigma beside it. A change makes the
particles of all samples again from their peaks, see :mod:`app.coincidence`;
nothing is detected again.
"""
from __future__ import annotations

import weakref

import qtawesome as qta
from PySide6.QtCore import QSignalBlocker, QTimer
from PySide6.QtWidgets import QApplication, QHBoxLayout, QLabel, QPushButton, QWidget

from app import coincidence, detection
from tools.theme import theme
from ui.busy_lock import busy
from ui.widgets.no_wheel import NoWheelComboBox, NoWheelSpinBox

WAIT_MS = 500
"""How long the percentage has to stay the same before it is used."""

METHOD_TIP = (
    "Which peaks of different isotopes belong to one particle.\n\n"
    "Overlap: the peaks share enough of their time.\n"
    "Peak centre (Dev new): the peaks arrive at the same moment. The allowed\n"
    "distance is learned from your samples. Better for crowded runs and for\n"
    "dwell times from 0.4 ms on.\n\n"
    "The particles are made again, the peaks are not detected again.")

PERCENTAGE_TIP = ("Two peaks are one particle when they share at least this part of the\n"
                  "time of the peak or of the particle. 70 % in a new project.")

NOTHING_TIP = ("No two elements come together more often than by chance,\n"
               "so every peak is a particle of its own. This is right for a mix of\n"
               "particles with one element each. With fewer than about 15 particles\n"
               "of two elements it cannot be told: use Overlap then.")


def _together(names):
    """Isotope names as one text."""
    return ", ".join(names)


class CoincidenceChoice(QWidget):
    """Label, method, its percentage or what it learned, and the explanation."""

    def __init__(self, window):
        """Build the choice.

        Args:
            window (MainWindow): Window that it is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)
        self.setObjectName("paramToolbarGroup")
        self.setStyleSheet("QWidget#paramToolbarGroup { background: transparent; }")

        self.method = NoWheelComboBox()
        self.method.setToolTip(METHOD_TIP)
        for key, label in coincidence.LABELS.items():
            self.method.addItem(label, key)
        self.method.currentIndexChanged.connect(self._use)

        self.percentage = NoWheelSpinBox()
        self.percentage.setDecimals(0)
        self.percentage.setRange(1, 100)
        self.percentage.setSingleStep(5)
        self.percentage.setSuffix(" %")
        self.percentage.setFixedWidth(80)
        self.percentage.setKeyboardTracking(False)
        self.percentage.setToolTip(PERCENTAGE_TIP)
        self._wait = QTimer(self)
        self._wait.setSingleShot(True)
        self._wait.setInterval(WAIT_MS)
        self._wait.timeout.connect(self._use)
        self.percentage.valueChanged.connect(lambda _: self._wait.start())

        self.learned = QLabel()
        self.explain = QPushButton()
        self.explain.setFixedSize(32, 32)
        self.explain.setToolTip("How the two methods work, with real events to try")
        self.explain.clicked.connect(self._explain)

        layout = QHBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        for widget in (QLabel("Coincidence:"), self.method, self.percentage, self.learned,
                       self.explain):
            layout.addWidget(widget)

    def apply_theme(self):
        """Use the colours of the current theme."""
        self.explain.setIcon(qta.icon("fa6s.circle-info", color=theme.palette.accent))

    def refresh(self):
        """Show the method of the project, and what it learned for the open sample."""
        window = self._window()
        by_centre = window.coincidence_method == coincidence.CENTRE
        with QSignalBlocker(self.method), QSignalBlocker(self.percentage):
            self.method.setCurrentIndex(self.method.findData(window.coincidence_method))
            self.percentage.setValue(window.overlap_threshold_percentage)
        self.percentage.setVisible(not by_centre)
        self.learned.setVisible(by_centre)
        if by_centre:
            text, tip = self._what_was_learned(window)
            self.learned.setText(text)
            self.learned.setToolTip(tip)

    @staticmethod
    def _what_was_learned(window):
        """The allowed distance for the open sample, and how it was found."""
        found = coincidence.learned(window, window.current_sample)
        if found is None:
            if window.sample_detected_peaks.get(window.current_sample):
                return "nothing together", NOTHING_TIP
            return "after detection", "The allowed distance is learned from the detected peaks."
        samples = "this sample" if found.samples == 1 else f"{found.samples} samples"
        tip = (f"The centres of two peaks may be {found.half_width * 1e3:.2f} ms from their usual\n"
               f"distance. Learned from {samples} with a dwell time of {found.dwell * 1e3:.3g} ms.")
        order = sorted(found.offsets, key=found.offsets.get)
        early = [name for name in order[:3] if found.offsets[name] < -found.dwell / 4]
        late = [name for name in order[::-1][:3] if found.offsets[name] > found.dwell / 4]
        if early:
            tip += f"\nUsually a little earlier: {_together(early)}"
        if late:
            tip += f"\nUsually a little later: {_together(late)}"
        return f"± {found.half_width * 1e3:.2f} ms, learned", tip

    def _explain(self):
        self._window().help_manager.show_detection_methods("Coincidence")

    def _use(self):
        """Use what is chosen, and make the particles of all samples again."""
        self._wait.stop()
        window = self._window()
        method, percentage = self.method.currentData(), self.percentage.value()
        total = max(len(window.sample_detected_peaks), 1)

        def show_progress(done):
            window.set_progress(100 * done // total)
            QApplication.processEvents()

        with busy(window, "Making the particles", text="Putting the peaks together again"):
            window.set_progress(0, visible=True)
            samples = detection.use_coincidence(window, method, percentage, show_progress)
            if samples:
                window.show_open_sample()
                window.results_canvas.mark()
            window.set_progress(visible=False)
        self.refresh()
        label = coincidence.LABELS[method]
        if method == coincidence.OVERLAP:
            label += f" {percentage:.0f} %"
        window.user_action_logger.log_action(
            "PARAMETER_CHANGE", "Changed the coincidence method",
            {"method": method, "percentage": percentage, "samples": len(samples)})
        window.status_label.setText(
            f"Coincidence: {label}, particles of {len(samples)} samples made again" if samples
            else f"Coincidence: {label}")
