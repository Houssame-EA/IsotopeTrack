"""The results canvas of a main window, and how it is kept up to date."""
from __future__ import annotations

import weakref

from PySide6.QtCore import QElapsedTimer, QTimer
from PySide6.QtWidgets import QApplication

from app.amounts import update_amounts
from app.results import mean_signals
from app.window_attributes import forward_attributes
from results.canvas.window import CanvasResultsDialog
from tools.dilution_utils import maybe_prompt_dilution
from ui.busy_lock import busy, when_free

install_window_attributes = forward_attributes("results_canvas", {"canvas_results_dialog": "dialog"})
"""Class decorator: the canvas under the name that projects, figures and dialogs know it by."""

EVERY_MS = 60
"""How often the bar moves while the results open; more often makes it slower."""


class ResultsCanvas:
    """Opens the canvas, and keeps it up to date.

    The canvas is kept once it was opened. After everything that changes the
    results it reads them again by itself, and only for the samples that
    changed, so that nothing is left to do when the user opens it.

    Attributes:
        dialog (CanvasResultsDialog | None): The canvas, None until it is opened.
    """

    def __init__(self, window):
        """Start without a canvas.

        Args:
            window (MainWindow): Window that the results are from; held weakly.
        """
        self._window = weakref.ref(window)
        self.dialog = None
        self._changed = set()
        self._all_changed = False
        self._means = {}
        self._later = QTimer(window)
        self._later.setSingleShot(True)
        self._later.setInterval(0)
        self._later.timeout.connect(self._when_free)

    @property
    def is_outdated(self):
        """bool: Results changed since the canvas read them."""
        return self._all_changed or bool(self._changed)

    def mark(self, samples=None):
        """Remember that results changed. An open canvas follows as soon as the app is free.

        To be called after everything that changes particles or their amounts.
        Nothing happens while no sample has been detected, because there are no
        results to open.

        Args:
            samples (Iterable[str] | None): Samples whose results changed, None
                when it can be all of them.
        """
        window = self._window()
        if not any(window.sample_detected_peaks.values()):
            return
        if samples is None:
            self._all_changed = True
        else:
            self._changed.update(samples)
        if self.dialog is not None and self.is_outdated:
            self._later.start()

    def _when_free(self):
        """Bring the canvas up to date, after what the app is doing now."""
        when_free("results canvas", self._follow)

    def _follow(self):
        if self.dialog is not None and self.is_outdated:
            self.update()

    def take_changed(self):
        """What the canvas has to read again. It is up to date after that.

        Returns:
            set[str] | None: The samples that changed, None when it can be all
            of them.
        """
        changed = None if self._all_changed else self._changed
        self._changed, self._all_changed = set(), False
        return changed

    def update(self, progress=lambda percent: None):
        """Work out what the canvas shows, and let it read what changed.

        Args:
            progress (callable): Called with how much is done, in percent.
        """
        window = self._window()
        particles = [sample for sample, found in window.sample_particle_data.items() if found]
        steps = max(len(particles) + len(window.data_by_sample), 1)
        for done, sample in enumerate(particles):
            progress(100 * done // steps)
            if update_amounts(window, sample):
                self._changed.add(sample)
        window.sample_mean_signal = mean_signals(
            window, self._means, lambda done: progress(100 * (len(particles) + done) // steps))
        if self.is_outdated:
            changed = self.take_changed()
            if self.dialog is not None:
                self.dialog.refresh_data(changed)

    def show(self):
        """Open the canvas with the results as they are now."""
        window = self._window()
        shown = QElapsedTimer()

        def show_progress(percent):
            if not shown.isValid() or shown.elapsed() >= EVERY_MS:
                window.set_progress(percent)
                QApplication.processEvents()
                shown.start()

        with busy(window, "Opening the results", text="Reading the particles"):
            window.set_progress(0, visible=True)
            self.update(show_progress)
            if self.dialog is None:
                self.dialog = CanvasResultsDialog(window)
            window.set_progress(visible=False)
        self.dialog.showMaximized()
        self.dialog.raise_()
        self.dialog.activateWindow()
        maybe_prompt_dilution(window)

    def close(self):
        """Close the canvas for good, with its window."""
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None
