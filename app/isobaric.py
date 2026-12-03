"""Isobaric interference corrections applied to a project's samples.

:class:`IsobaricCorrector` derives the corrections that apply to the selected
isotopes, previews them, writes the corrected signals into the samples and
restores the raw signals on revert. The correction science (reference table,
abundance-based factors, equations) is in :mod:`utils.isobaric_correction`;
the dialog is ``widget.isobaric_correction_dialog.IsobaricCorrectionDialog``,
opened through :mod:`ui.dialogs.isobaric`.
"""
from __future__ import annotations

import weakref

import numpy as np

import utils.isobaric_correction as isobaric


class IsobaricCorrector:
    """Isobaric corrections of one main window's samples.

    The raw signal of every corrected channel is kept, per sample, in the
    window's ``_isobaric_raw_backup`` (the samples' ``signals.isobaric_backup``)
    so that a revert restores it exactly.

    A correction can be applied to some samples only; :meth:`applied_samples`
    lists the samples that currently hold corrected signals.
    """

    def __init__(self, window):
        """Create the corrector of *window*, with no correction applied.

        Args:
            window: The main window whose samples are corrected.
        """
        self._window_ref = weakref.ref(window)

    @property
    def _window(self):
        """The main window, held weakly so the corrector never keeps a closed window alive."""
        return self._window_ref()

    def applied_samples(self):
        """Samples that currently hold corrected signals.

        Returns:
            list[str]: Sample names, in backup order.
        """
        w = self._window
        if w is None:
            return []
        return [s for s, channels in w._isobaric_raw_backup.items() if channels]

    @property
    def applied(self):
        """bool: Whether any sample currently holds corrected signals."""
        return bool(self.applied_samples())

    def corrections(self):
        """Every correction that applies to the selected isotopes.

        Overlaps come from the reference table
        (``data/interference_corrections.json``), the known list of isobaric
        interferences, with any saved user overrides (custom R factor or
        monitor isotope) applied on top. A correction is enabled only when its
        monitor channel is among the measured channels.

        Returns:
            list: Correction objects; empty when no isotope is selected.
        """
        w = self._window
        if not getattr(w, 'selected_isotopes', None):
            return []
        all_channels = sorted({m for sd in getattr(w, "data_by_sample", {}).values() for m in sd})
        return isobaric.build_table_corrections(
            w.selected_isotopes,
            available_masses=all_channels or None,
            overrides=isobaric.load_overrides(),
        )

    def preview(self, sample_name=None, corrections=None):
        """Raw and corrected signals of one sample, without changing anything.

        Args:
            sample_name (str | None): Sample; the current one when None.
            corrections (list | None): Corrections to use; :meth:`corrections`
                when None. Only enabled ones are applied.

        Returns:
            dict: ``{analyte_mass: {'raw', 'corrected', 'equation', 'label'}}``;
            empty when there is nothing to preview (no overlap, or monitor
            missing).
        """
        w = self._window
        sample_name = sample_name or getattr(w, 'current_sample', None)
        if sample_name is None or sample_name not in w.data_by_sample:
            return {}
        if corrections is None:
            corrections = self.corrections()
        corrections = [c for c in corrections if c.enabled]
        if not corrections:
            return {}
        sample_data = w.data_by_sample[sample_name]
        corrected_channels = isobaric.correct_sample_channels(
            sample_data, corrections, w.find_closest_isotope)
        eqs_by_channel = {}
        labels_by_channel = {}
        for c in corrections:
            akey = w.find_closest_isotope(c.analyte_mass)
            eqs_by_channel.setdefault(akey, []).append(c.equation_text())
            labels_by_channel[akey] = c.analyte_label
        return {
            akey: {
                'raw': np.asarray(sample_data[akey], dtype=float),
                'corrected': corrected,
                'equation': "\n".join(eqs_by_channel.get(akey, [])),
                'label': labels_by_channel.get(akey, str(akey)),
            }
            for akey, corrected in corrected_channels.items()
        }

    def apply(self, sample_names=None, corrections=None):
        """Replace the working signals with the corrected ones.

        The original raw channel is kept the first time a channel is
        corrected, so revert restores it. All loaded samples are corrected by
        default. Detection results computed on the previous signals of the
        corrected samples are cleared.

        Args:
            sample_names (list | None): Samples to correct; all when None.
            corrections (list | None): Corrections to use; :meth:`corrections`
                when None. Only enabled ones are applied.

        Returns:
            tuple[int, bool]: Channels changed, and whether earlier detection
            results were cleared.
        """
        w = self._window
        if corrections is None:
            corrections = self.corrections()
        corrections = [c for c in corrections if c.enabled]
        if not corrections:
            return 0, False
        if sample_names is None:
            sample_names = list(w.data_by_sample.keys())
        changed = 0
        for sname in sample_names:
            sample_data = w.data_by_sample.get(sname)
            if not sample_data:
                continue
            corrected_channels = isobaric.correct_sample_channels(
                sample_data, corrections, w.find_closest_isotope)
            if not corrected_channels:
                continue
            backup = w._isobaric_raw_backup.setdefault(sname, {})
            for akey, corrected in corrected_channels.items():
                if akey not in backup:
                    backup[akey] = np.asarray(sample_data[akey], dtype=float).copy()
                sample_data[akey] = corrected
                changed += 1
            if sname == getattr(w, 'current_sample', None):
                w.data = sample_data
        cleared = False
        if changed:
            cleared = w._invalidate_particle_detection(sample_names)
        return changed, cleared

    def revert(self, sample_names=None):
        """Restore the raw signals of the samples where a correction was applied.

        Detection results computed on the corrected signals are cleared too,
        so the plot and the result tables never show peaks that no longer
        match the visible signal.

        Args:
            sample_names (list | None): Samples to restore; every corrected
                sample when None. Samples without a correction are skipped.

        Returns:
            bool: Whether earlier detection results were cleared.
        """
        w = self._window
        backup = w._isobaric_raw_backup
        if sample_names is None:
            sample_names = list(backup.keys())
        reverted_samples = [s for s in sample_names if s in backup]
        for sname in reverted_samples:
            channels = backup.pop(sname)
            sample_data = w.data_by_sample.get(sname)
            if not sample_data:
                continue
            for akey, raw in channels.items():
                sample_data[akey] = raw
            if sname == getattr(w, 'current_sample', None):
                w.data = sample_data
        return bool(reverted_samples) and w._invalidate_particle_detection(reverted_samples)


def install_window_attributes(cls):
    """Class decorator: give *cls* its old ``isobaric_applied`` attribute, backed by ``isobaric_corrector``.

    Args:
        cls (type): The main window class.

    Returns:
        type: *cls*.
    """
    def fget(obj):
        return obj.isobaric_corrector.applied

    cls.isobaric_applied = property(fget, doc="``isobaric_corrector.applied``.")
    return cls
