"""The search in the background."""

from __future__ import annotations

import numpy as np
from PySide6.QtCore import QObject, QThread, Signal

from results.insights.context import build_context_from, focused
from results.insights.scope import AnalysisScope
from results.insights.search import best_findings, findings_by_search
from results.insights.suggestion import Suggestion


class SearchWorker(QThread):
    """Background thread that turns particle data into :class:`~results.insights.suggestion.Suggestion` cards.

    The worker is handed plain data rather than the scene, so it never touches
    Qt objects owned by the GUI thread. It is single-use: construct one per
    analysis and discard it when finished.

    Signals:
        results_ready: Emitted once with the final list of suggestions. Named
            to avoid shadowing ``QThread.finished``, which the panel relies on
            to know when a cancelled thread has actually exited.
        partial: Emitted after each detector with its suggestions and its
            key, so the panel can show findings as soon as they exist.
        progress: Emitted with a short status string as each stage begins.
    """

    results_ready = Signal(list)
    partial = Signal(list, str)
    progress = Signal(str)

    def __init__(self, scope: AnalysisScope, particles: list[dict],
                 sample_idx: np.ndarray, categories=None, node_types=None,
                 dedupe: bool = True, focus: str = ""):
        """Prepare an analysis run.

        Args:
            scope: The resolved scope these particles were gathered for.
            particles: Particle dicts to analyse.
            sample_idx: Index into ``scope.sample_names`` for each particle.
            categories: Detector keys to run. All of them when omitted.
            node_types: Plot nodes to search for. All of them when omitted.
            dedupe: De-duplicate before emitting. The panel passes ``False``
                and de-duplicates for whichever view is showing.
            focus: Element symbol to search around, e.g. ``"Fe"``; every
                detector then looks only at findings naming it and keeps
                many more of them. Empty searches everything.
        """
        super().__init__()
        self._scope = scope
        self._particles = particles
        self._sample_idx = sample_idx
        self._categories = tuple(categories) if categories else None
        self._node_types = tuple(node_types) if node_types is not None else None
        self._dedupe = dedupe
        self._focus = focus
        self._abort = False

    def cancel(self) -> None:
        """Ask the run to stop at the next stage boundary.

        ``QThread.quit()`` only ends a thread running an event loop, and
        :meth:`run` here is a plain blocking method, so cancellation has to be
        a flag the analysis checks as it goes. A cancelled run emits nothing.
        """
        self._abort = True

    def _stop(self) -> bool:
        """Return whether :meth:`cancel` has been called."""
        return self._abort

    def run(self):
        """Analyse the particles and emit the resulting suggestions.

        Builds the shared context, which is cached so that running a second
        category over the same scope reuses the element matrix, then runs the
        requested analysers.

        Emits an empty list when there is too little data to say anything.
        Returns without emitting if cancelled part way.
        """
        if len(self._particles) < 5:
            self.results_ready.emit([])
            return

        self.progress.emit("Building element matrix…")
        ctx = build_context_from(self._scope, self._particles, self._sample_idx)
        if self._focus:
            ctx = focused(ctx, self._focus)

        if self._stop():
            return

        if ctx.n < 5 or not ctx.matrix:
            self.results_ready.emit([])
            return

        found: list[Suggestion] = []
        for key, some in findings_by_search(ctx, self._categories, self._node_types,
                                            self.progress.emit, self._stop):
            found.extend(some)
            self.partial.emit(some, key)

        ctx.forget(everything=True)
        if self._stop():
            return
        self.results_ready.emit(best_findings(found) if self._dedupe else found)


class _WorkerKeeper(QObject):
    """Holds every analysis worker until its thread has ended.

    A panel can be freed while a search is still running, for example when
    its window closes. The worker must outlive it: freeing a QThread whose
    thread is still running makes Qt abort the application.
    """

    def __init__(self):
        super().__init__()
        self._workers = []

    def keep(self, worker):
        """Hold *worker* until it reports that its thread has finished."""
        self._workers.append(worker)
        worker.finished.connect(self._release)

    def _release(self):
        """Drop the worker that just finished, once its thread has fully exited."""
        worker = self.sender()
        if worker in self._workers:
            worker.wait(2000)
            self._workers.remove(worker)


_worker_keeper = None


def keep_worker(worker):
    """Hold *worker* on the GUI thread until its thread has ended (see :class:`_WorkerKeeper`)."""
    global _worker_keeper
    if _worker_keeper is None:
        _worker_keeper = _WorkerKeeper()
    _worker_keeper.keep(worker)
