# `worker.py`

The search in the background.

---

## Classes

### `SearchWorker` *(extends `QThread`)*

Background thread that turns particle data into :class:`~results.insights.suggestion.Suggestion` cards.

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

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, scope: AnalysisScope, particles: list[dict], sample_idx: np.nda` | Prepare an analysis run. |
| `cancel` | `(self) → None` | Ask the run to stop at the next stage boundary. |
| `_stop` | `(self) → bool` | Return whether :meth:`cancel` has been called. |
| `run` | `(self)` | Analyse the particles and emit the resulting suggestions. |

### `_WorkerKeeper` *(extends `QObject`)*

Holds every analysis worker until its thread has ended.

A panel can be freed while a search is still running, for example when
its window closes. The worker must outlive it: freeing a QThread whose
thread is still running makes Qt abort the application.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `keep` | `(self, worker)` | Hold *worker* until it reports that its thread has finished. |
| `_release` | `(self)` | Drop the worker that just finished, once its thread has fully exited. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `keep_worker` | `(worker)` | Hold *worker* on the GUI thread until its thread has ended (see :class:`_WorkerKeeper`). |
