"""The results canvas of a main window, and what changed since it read the results."""
from __future__ import annotations

import weakref

from app.amounts import update_amounts
from app.results import mean_signals
from app.window_attributes import forward_attributes
from tools.dilution_utils import maybe_prompt_dilution
from widget.canvas_widgets import CanvasResultsDialog

install_window_attributes = forward_attributes("results_canvas", {"canvas_results_dialog": "dialog"})
"""Class decorator: the canvas under the name that projects, figures and dialogs know it by."""


class ResultsCanvas:
    """Opens the canvas, and keeps it up to date.

    The canvas is kept once it was opened. It only reads the results again when
    the user opens it after they changed, and then only for the samples that
    changed. The Results button stands out until then.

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

    @property
    def is_outdated(self):
        """bool: Results changed since the canvas read them."""
        return self._all_changed or bool(self._changed)

    def mark(self, samples=None):
        """Remember that results changed, and let the Results button stand out.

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
        window.sidebar.mark_results(self.is_outdated)

    def take_changed(self):
        """What the canvas has to read again. It is up to date after that.

        Returns:
            set[str] | None: The samples that changed, None when it can be all
            of them.
        """
        changed = None if self._all_changed else self._changed
        self._changed, self._all_changed = set(), False
        self._window().sidebar.mark_results(False)
        return changed

    def show(self):
        """Open the canvas with the results as they are now."""
        window = self._window()
        for sample, particles in list(window.sample_particle_data.items()):
            if particles:
                update_amounts(window, sample)
        window.sample_mean_signal = mean_signals(window)
        if self.dialog is None:
            self.dialog = CanvasResultsDialog(window)
            self.take_changed()
        elif self.is_outdated:
            self.dialog.refresh_data(self.take_changed())
        self.dialog.showMaximized()
        self.dialog.raise_()
        self.dialog.activateWindow()
        maybe_prompt_dilution(window)

    def close(self):
        """Close the canvas for good, with its window."""
        if self.dialog is not None:
            self.dialog.close()
            self.dialog = None
