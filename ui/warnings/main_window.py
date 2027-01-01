"""The warnings of a main window: about the open sample, looked for in all samples."""
from __future__ import annotations

from PySide6.QtCore import QObject

from ui.warnings.board import WarningBoard
from ui.warnings.closed import SampleClosedKind
from ui.warnings.drift import DriftKind
from ui.warnings.saturation import SaturationKind
from ui.warnings.spikes import SpikeKind
from ui.warnings.steps import InSteps


class MainWarnings(QObject):
    """Looks for problems in the samples of a main window, and warns about them.

    Attributes:
        closed (SampleClosedKind): Isotopes that the autoblanker closed.
        drift (DriftKind): Backgrounds that change.
        spikes (SpikeKind): Backgrounds that go up for a moment.
        saturation (SaturationKind): Particles that are too high.
        board (WarningBoard): What shows them.

    Args:
        window (MainWindow): The window.
    """

    def __init__(self, window):
        super().__init__(window)
        self.closed, self.drift, self.spikes, self.saturation = (
            kind(window) for kind in (SampleClosedKind, DriftKind, SpikeKind, SaturationKind))
        self.board = WarningBoard(window, window.toasts, window.plot_panel.add_to_header,
                                  [self.closed, self.drift, self.spikes, self.saturation])
        self._searches = {kind: InSteps(self, kind.steps, lambda result, kind=kind: self._take(kind, result),
                                        lambda kind=kind: self._end(kind))
                          for kind in self.board.buttons}
        self._asked = False
        window.plot_widget.sigRangeChanged.connect(self.board.card.look_behind_soon)

    @property
    def is_looking(self):
        """bool: Whether a search goes on."""
        return any(search.is_running for search in self._searches.values())

    def look(self):
        """Look at all samples again, as soon as the app is not busy."""
        for search in self._searches.values():
            search.start()

    def look_again(self):
        """Look at all samples, open the card, and say so when the open sample is fine."""
        window = self.parent()
        if not window.data_by_sample:
            window.notify("There are no signals to look at yet", "info")
            return
        self._asked = True
        self.look()

    def refresh(self):
        """Show what is wrong with the open sample."""
        self.board.refresh()

    def clear(self):
        """Forget everything, such as when the project is closed."""
        self._asked = False
        for kind, search in self._searches.items():
            search.stop()
            kind.clear()
        self.board.clear()

    def _take(self, kind, result):
        if kind.take(result) == self.parent().current_sample:
            self.refresh()

    def _end(self, kind):
        kind.end()
        self.refresh()
        if self._asked and not self.is_looking:
            self._asked = False
            self._answer()

    def _answer(self):
        """Open the card, or tell that the open sample is fine."""
        window = self.parent()
        kind = next((kind for kind in self.board.buttons if kind.messages()), None)
        if kind is not None:
            self.board.open(kind)
            return
        for kind in (self.drift, self.spikes):
            others = [sample for sample in kind.found if sample != window.current_sample]
            if others:
                window.notify(f"Nothing found in this sample, but a {kind.title.lower()} in {len(others)} other"
                              f"{'s' if len(others) > 1 else ''}, such as {others[0]}", "info", 7000)
                return
        window.notify("Nothing found in the signals of this sample", "success")
