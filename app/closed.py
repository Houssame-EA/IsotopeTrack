"""Finding the times that the autoblanker closed, in the runs of a project or of a calibration."""
from __future__ import annotations

from core.checks.closed import closed_together


class ClosedSearch:
    """Goes through runs in small steps, as :class:`app.drift.DriftSearch` does."""

    def run(self, source):
        """Look at every run. The one that is open always comes next.

        Args:
            source (app.drift.SampleSignals): Where the signals are.

        Yields:
            tuple[object, list[core.checks.closed.Closed]] | None: A run with
            what was found when it is done; None after each isotope.
        """
        waiting = source.runs()
        while waiting:
            run = source.first()
            run = run if run in waiting else waiting[0]
            waiting.remove(run)
            clock = source.clock(run)
            if clock is None:
                continue
            signals = ((name, source.signal(run, name, used=False)) for name in source.isotopes(run))
            for found in closed_together((one for one in signals if one[1] is not None), *clock):
                yield None if found is None else (run, found)

    def forget(self):
        """Nothing is remembered."""
