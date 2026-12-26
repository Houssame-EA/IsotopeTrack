"""The line at the bottom of the window: what runs, how long it still takes, and Stop."""

from __future__ import annotations

import logging

from results.cluster import eta
from results.cluster.window.workers import PROGRESS_RESOLUTION

_itk_log = logging.getLogger('IsotopeTrack.results.cluster.window.progress')


class ProgressPart:
    """The progress of the running step and the Stop button."""

    def _start_job(self, label, prior=None, show_detail=False, message=None):
        """Put a new job in the toolbar bar.

        The job's step messages ("Fitting HDBSCAN…") already show in the
        status line, so by default the bar keeps to what · done · elapsed ·
        time left and fits the toolbar.

        Args:
            label (str): What is running, for example ``"② Cluster"``.
            prior (float or None): Seconds expected before the start.
            show_detail (bool): Also show the job's messages in the bar.
            message (str or None): First message to show.
        """
        self._job = eta.Progress(label, prior, show_detail=show_detail)
        if message:
            self._job.report(0.0, message)
        self._refresh_bar()

    def _end_job(self, label=None):
        """Take a job off the bar and return it.

        Args:
            label (str or None): Only end the job if it is this one, so a job
                that has already been replaced is left alone.

        Returns:
            eta.Progress or None: The job that ended.
        """
        job = getattr(self, '_job', None)
        if job is not None and (label is None or job.label == label):
            self._job = None
            self._refresh_bar()
            return job
        self._refresh_bar()
        return None

    def _set_progress(self, pct):
        """Set the toolbar progress bar from a 0-100 percentage.

        The underlying bar runs on a high-resolution integer scale
        (``PROGRESS_RESOLUTION`` steps) so fractional percentages from the
        evaluation and bootstrap workers render smoothly with one decimal of
        precision rather than snapping to whole percents.

        Args:
            pct (float): Completion percentage in the range 0-100.
        """
        pct = max(0.0, min(100.0, float(pct)))
        job = getattr(self, '_job', None)
        if job is not None:
            job.report(pct / 100.0)
        self._refresh_bar()

    def _refresh_bar(self):
        """Redraw the toolbar bar from the running job, or the idle estimate."""
        bar = getattr(self, 'progress', None)
        if bar is None or not self.isVisible():
            return
        try:
            job = getattr(self, '_job', None)
            stop = getattr(self, 'stop_btn', None)
            if stop is not None:
                stop.setEnabled(job is not None and not self.fitter.stop_event.is_set())
            if job is None:
                bar.setValue(0)
                bar.setFormat(self._idle_text())
            else:
                bar.setValue(int(round(job.fraction() * PROGRESS_RESOLUTION)))
                bar.setFormat(job.text())
        except Exception:
            _itk_log.exception("Handled exception refreshing the progress bar")

    def _idle_text(self):
        """What the bar says when nothing runs: how long ② Cluster would take."""
        cfg = getattr(getattr(self, 'node', None), 'config', None)
        if not cfg:
            return "Ready"
        n = self.fitter.particle_count()
        algos = cfg.get('enabled_algorithms', ['K-Means', 'Hierarchical', 'DBSCAN'])
        if not n or not algos:
            return "Ready"
        plan = eta.cluster_plan(algos, n, cfg.get('dim_reduction', 'None'),
                                prepare=getattr(self.fitter, 'matrix', None) is None)
        what = algos[0] if len(algos) == 1 else f"{len(algos)} algorithms"
        return (f"Ready · ② Cluster with {what} on {n:,} particles: "
                f"{eta.rough_text(eta.plan_seconds(plan))}")

    def _stop_current(self):
        """Stop whatever clustering work is running, from the one Stop button."""
        job = getattr(self, '_job', None)
        if job is None:
            return
        self.fitter.stop_event.set()
        self.stop_btn.setEnabled(False)
        job.report(job.done, "Stopping")
        if getattr(self, '_bootstrap_worker', None) is not None:
            self._cancel_bootstrap()
        elif getattr(self, '_stability_worker', None) is not None:
            self._cancel_stability()
        elif job.label in ("② Cluster", "① Evaluate K", "③ Clusters"):
            self.status.setText("Stopping…")
        else:
            self.status.setText("Stopping after the current fit…")
        self._stopped_after = job.elapsed()
        self._refresh_bar()

    def _after_stop(self):
        """Tell the user the work stopped, once its thread has ended."""
        if self.fitter.stop_event.is_set():
            secs = getattr(self, '_stopped_after', 0.0) or 0.0
            self.status.setText(
                f"Stopped by you after {eta.clock_text(secs)} — earlier results kept")
            self.fitter.stop_event.clear()
