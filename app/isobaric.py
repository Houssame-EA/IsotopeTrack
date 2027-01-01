"""Isobaric interference corrections applied to a project's samples.

:class:`IsobaricCorrector` derives the corrections that apply to the selected
isotopes, previews them, writes the corrected signals into the samples and
restores the raw signals on revert. The correction science (reference table,
abundance-based factors, equations) is in :mod:`utils.isobaric_correction`;
the dialog is ``ui.dialogs.isobaric_window.IsobaricCorrectionDialog``,
opened through :mod:`ui.dialogs.isobaric`.
"""
from __future__ import annotations

import weakref

import numpy as np

import utils.isobaric_correction as isobaric
from app import detection
from app.window_attributes import forward_attributes
from core.model import Isotope, Signals, isotope_at, part_of


def measured_masses(window):
    """The masses of the isotopes that the samples have signals of.

    Args:
        window (MainWindow): Window holding the project.

    Returns:
        list[float]: From the lightest to the heaviest.
    """
    return sorted({Isotope.named(name).mass for signals in window.data_by_sample.values()
                   for name in signals})


def measured_signals(window, sample):
    """The signals of a sample as they were measured, without any correction.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Its name.

    Returns:
        Mapping[str, np.ndarray]: The signal of each isotope.
    """
    found = Signals(window.data_by_sample.get(sample) or {})
    measured = window._isobaric_raw_backup.get(sample) or {}
    found.update(part_of(measured, found.keys() & measured.keys()))
    return found


def corrected(signals, corrections):
    """The signals that corrections change in a sample, with the corrections applied.

    Args:
        signals (dict[str, np.ndarray]): Output of :func:`measured_signals`.
        corrections (list): The corrections, see
            :func:`utils.isobaric_correction.correct_sample_channels`.

    Returns:
        dict[str, np.ndarray]: The corrected signals, by isotope.
    """
    return isobaric.correct_sample_channels(
        signals, corrections, lambda mass: isotope_at(mass, signals))


class IsobaricCorrector:
    """Isobaric corrections of one main window's samples.

    The measured signal of every corrected isotope is kept, per sample, in the
    window's ``_isobaric_raw_backup`` (the samples' ``signals.isobaric_backup``)
    and in the project, so that a revert restores it exactly and a correction
    never starts from a signal that is corrected already.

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
        return [sample for sample, measured in w._isobaric_raw_backup.items()
                if any(name in (w.data_by_sample.get(sample) or ()) for name in measured)]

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
        return isobaric.build_table_corrections(
            w.selected_isotopes,
            available_masses=measured_masses(w) or None,
            overrides=isobaric.load_overrides(),
        )

    def preview(self, sample_name=None, corrections=None):
        """Raw and corrected signals of one sample, without changing anything.

        Args:
            sample_name (str | None): Sample; the current one when None.
            corrections (list | None): Corrections to use; :meth:`corrections`
                when None. Only enabled ones are applied.

        Returns:
            dict: ``{isotope: {'raw', 'corrected', 'equation', 'label'}}``;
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
        signals = measured_signals(w, sample_name)
        equations, labels = {}, {}
        for c in corrections:
            name = isotope_at(c.analyte_mass, signals)
            equations.setdefault(name, []).append(c.equation_text())
            labels[name] = c.analyte_label
        return {
            name: {
                'raw': np.asarray(signals[name], dtype=float),
                'corrected': signal,
                'equation': "\n".join(equations[name]),
                'label': labels[name],
            }
            for name, signal in corrected(signals, corrections).items()
        }

    def apply(self, sample_names=None, corrections=None):
        """Replace the working signals with the corrected ones.

        The corrections start from the measured signals, and take the place of
        those that were applied to a sample before. All loaded samples are
        corrected by default. Detection results computed on the previous
        signals of the corrected samples are cleared.

        Args:
            sample_names (list | None): Samples to correct; all when None.
            corrections (list | None): Corrections to use; :meth:`corrections`
                when None. Only enabled ones are applied.

        Returns:
            tuple[int, list[str]]: Channels changed, and the samples whose
            earlier detection results were cleared.
        """
        w = self._window
        if corrections is None:
            corrections = self.corrections()
        corrections = [c for c in corrections if c.enabled]
        if not corrections:
            return 0, []
        if sample_names is None:
            sample_names = list(w.data_by_sample.keys())
        changed = {}
        for sample in sample_names:
            measured = measured_signals(w, sample)
            found = corrected(measured, corrections)
            if found:
                changed[sample] = len(found)
                w.data_by_sample[sample].update(measured)
                w.data_by_sample[sample].update(found)
                before = Signals(w._isobaric_raw_backup.get(sample, {}))
                for name in before.keys() & measured.keys():
                    del before[name]
                before.update(part_of(measured, found))
                w._isobaric_raw_backup[sample] = before
        return sum(changed.values()), detection.clear(w, changed)

    def revert(self, sample_names=None):
        """Restore the raw signals of the samples where a correction was applied.

        Detection results computed on the corrected signals are cleared too,
        so the plot and the result tables never show peaks that no longer
        match the visible signal.

        Args:
            sample_names (list | None): Samples to restore; every corrected
                sample when None. Samples without a correction are skipped.

        Returns:
            list[str]: The samples whose earlier detection results were cleared.
        """
        w = self._window
        backup = w._isobaric_raw_backup
        if sample_names is None:
            sample_names = list(backup.keys())
        reverted_samples = [s for s in sample_names if s in backup]
        for sample in reverted_samples:
            measured = backup.pop(sample)
            for held in (w.data_by_sample, w.session_reserve):
                signals = held.get(sample) or {}
                signals.update(part_of(measured, measured.keys() & signals.keys()))
        return detection.clear(w, reverted_samples)


install_window_attributes = forward_attributes(
    "isobaric_corrector", {"isobaric_applied": "applied"})
"""Class decorator: the main window's old ``isobaric_applied``, backed by ``isobaric_corrector``."""
