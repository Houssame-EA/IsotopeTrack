"""A kind of warning that is looked for in the signals of runs."""
from __future__ import annotations

import weakref

from ui.warnings.board import Kind


class RunKind(Kind):
    """Looks at the runs of a window, one after the other. Each window says where its signals are.

    Attributes:
        found (dict[object, list]): What was found in each run.

    Args:
        window (QWidget): The window; held weakly.
        search (app.drift.DriftSearch): Finds it, or a class with the same
            methods.
    """

    def __init__(self, window, search):
        self._window = weakref.ref(window)
        self._search = search
        self._seen = set()
        self.found = {}

    def signals(self):
        """Where the signals are.

        Returns:
            app.drift.SampleSignals: Or a class with the same methods.
        """
        raise NotImplementedError

    def clear(self):
        """Forget everything."""
        self._search.forget()
        self.found = {}

    def steps(self):
        """Look at every run again.

        Returns:
            Iterator: For :class:`ui.warnings.steps.InSteps`.
        """
        self._seen = set()
        return self._search.run(self.signals())

    def take(self, result):
        """Keep what was found in a run.

        Args:
            result (tuple[object, list]): Run, and what was found.

        Returns:
            object: The run.
        """
        run, found = result
        self._seen.add(run)
        if found:
            self.found[run] = found
        else:
            self.found.pop(run, None)
        return run

    def end(self):
        """Forget the runs that are gone."""
        for run in set(self.found) - self._seen:
            del self.found[run]
