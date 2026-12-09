"""Run slow clustering work in a helper process that Stop can end at once.

A fit inside scikit-learn is one long call that a thread cannot interrupt, so
Stop used to wait for the fit in progress. The same fit run in a separate
process can be ended instantly: the process is killed, its memory is freed at
once, and the app carries on exactly as before the run started.

The helper runs the app's own fitting code
(:meth:`results.cluster.dialog.ClusteringDisplayDialog._fit_one` and
:func:`results.cluster.prep.apply_reduction`) with the same settings and data,
so results are the same as fitting in the app. Each fit sends back the labels
and the fitted model, which the ③ Clusters tab reads.

One helper is kept ready in the background, so a run does not wait for a new
process to start; after Stop a fresh one is started straight away. Processes
are started with ``spawn`` (fork is unsafe with Qt on macOS), and the packaged
app supports them through ``multiprocessing.freeze_support()`` in ``Run.py``.
"""

import logging
import multiprocessing as mp
import os
import threading
import traceback
import types

_log = logging.getLogger("IsotopeTrack.results.cluster.helper")

POLL_SECONDS = 0.05
READY_TIMEOUT = 120.0


class StopRequested(BaseException):
    """Raised when the user presses Stop.

    A ``BaseException`` so the many ``except Exception`` blocks around single
    fits let it through: the job stops instead of carrying on with the next
    fit or reporting a half-finished result.
    """


class HelperFailed(RuntimeError):
    """The helper process ended or reported an error."""


def _child_main(conn):
    """Serve fit and reduction requests until the app closes the pipe.

    Args:
        conn: The helper's end of the pipe.
    """
    os.environ.setdefault("NUMBA_THREADING_LAYER", "workqueue")
    try:
        from results.cluster import dialog as D
        from results.cluster.prep import apply_reduction
    except BaseException:
        conn.send(("error", traceback.format_exc()))
        return
    host = types.SimpleNamespace(node=types.SimpleNamespace(config={}),
                                 _fit_estimators={}, _last_gmm=None)
    for name in ("_keep_fit", "_fit_one", "_run_som"):
        setattr(host, name, types.MethodType(getattr(D.ClusteringDisplayDialog, name), host))
    conn.send(("ready", os.getpid()))
    while True:
        try:
            kind, payload = conn.recv()
        except (EOFError, OSError):
            return
        try:
            if kind == "fit":
                name, k, data, cfg = payload
                host.node.config = cfg
                host._fit_estimators = {}
                host._last_gmm = None
                labels = host._fit_one(name, k, data)
                reply = (labels, host._fit_estimators.get(name), host._last_gmm)
            elif kind == "reduce":
                method, matrix, params = payload
                fitted = {}
                out = apply_reduction(method, matrix, params, keep=fitted)
                reply = (out, fitted)
            else:
                raise ValueError(f"unknown request {kind!r}")
            try:
                conn.send(("ok", reply))
            except Exception:
                conn.send(("ok", (reply[0],) + (None,) * (len(reply) - 1)))
        except BaseException:
            conn.send(("error", traceback.format_exc()))


class Helper:
    """One helper process and the app's end of its pipe."""

    def __init__(self):
        ctx = mp.get_context("spawn")
        self._conn, child = ctx.Pipe()
        self.proc = ctx.Process(target=_child_main, args=(child,), daemon=True,
                                name="IsotopeTrack clustering helper")
        self.proc.start()
        child.close()
        self._ready = False

    def alive(self):
        """Whether the process is still running."""
        return self.proc.is_alive()

    def _receive(self, stop_event, timeout=None):
        """Wait for the helper's next message, ending it if Stop is pressed.

        Args:
            stop_event (threading.Event or None): Set by the Stop button.
            timeout (float or None): Give up after this many seconds.

        Returns:
            tuple: ``(status, value)`` from the helper.

        Raises:
            StopRequested: Stop was pressed; the helper has been ended.
            HelperFailed: The helper ended or took too long to start.
        """
        waited = 0.0
        while not self._conn.poll(POLL_SECONDS):
            if stop_event is not None and stop_event.is_set():
                self.kill()
                raise StopRequested()
            if not self.proc.is_alive():
                raise HelperFailed("the clustering helper stopped unexpectedly")
            waited += POLL_SECONDS
            if timeout is not None and waited > timeout:
                self.kill()
                raise HelperFailed("the clustering helper did not start")
        try:
            return self._conn.recv()
        except (EOFError, OSError) as exc:
            raise HelperFailed("the clustering helper stopped unexpectedly") from exc

    def call(self, kind, payload, stop_event=None):
        """Run one request in the helper and return its result.

        Args:
            kind (str): ``"fit"`` or ``"reduce"``.
            payload (tuple): The request's arguments.
            stop_event (threading.Event or None): Set by the Stop button.

        Returns:
            tuple: The request's result.

        Raises:
            StopRequested: Stop was pressed; the helper has been ended.
            HelperFailed: The helper ended or reported an error.
        """
        if not self._ready:
            status, value = self._receive(stop_event, READY_TIMEOUT)
            if status != "ready":
                raise HelperFailed(f"the clustering helper could not start:\n{value}")
            self._ready = True
        try:
            self._conn.send((kind, payload))
        except (BrokenPipeError, EOFError, OSError) as exc:
            raise HelperFailed("the clustering helper stopped unexpectedly") from exc
        status, value = self._receive(stop_event)
        if status != "ok":
            raise HelperFailed(value)
        return value

    def kill(self):
        """End the process at once."""
        try:
            self.proc.kill()
            self.proc.join(2)
        except Exception:
            _log.exception("Handled exception ending the clustering helper")
        try:
            self._conn.close()
        except Exception:
            _log.exception("Handled exception closing the clustering helper pipe")


_spare = None
_spare_lock = threading.Lock()


def warm():
    """Start a helper in the background if none is ready."""
    global _spare
    with _spare_lock:
        if _spare is None or not _spare.alive():
            try:
                _spare = Helper()
            except Exception:
                _log.exception("Handled exception starting the clustering helper")
                _spare = None


def acquire():
    """Take the ready helper (or start one) and start the next spare.

    Returns:
        Helper: A helper for one job.
    """
    global _spare
    with _spare_lock:
        h = _spare if _spare is not None and _spare.alive() else None
        _spare = None
    if h is None:
        h = Helper()
    threading.Thread(target=warm, daemon=True).start()
    return h


def release(h):
    """Give a helper back after a job: keep it as the spare, or end it.

    Args:
        h (Helper or None): The helper used for the job.
    """
    global _spare
    if h is None:
        return
    if not h.alive():
        return
    with _spare_lock:
        if _spare is None or not _spare.alive():
            _spare = h
            return
    h.kill()
