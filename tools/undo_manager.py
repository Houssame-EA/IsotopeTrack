"""In-session undo/redo for IsotopeTrack's editable analysis state.

Captures the user-editable inputs — isotope selection, per-element detection
parameters (including parameters-table edits), time ranges that are left out,
calibration values, dilution, mass-fraction and density settings — as small
pickled snapshots, so Ctrl/Cmd+Z steps back through setting changes and
Ctrl/Cmd+Shift+Z steps forward again.

The loaded raw signal and everything that a detection finds, with its
thresholds, are deliberately not captured: a threshold always belongs to the
peaks that were found with it. So snapshots stay in the kilobyte range and undo
is fast even with a multi-gigabyte dataset open. After an undo the inputs
revert and the UI refreshes; the isotopes that have other settings than in
their last detection wait for the next one. Only the linear-range filter and
the coincidence method are applied at once.

Changes are detected by polling rather than by instrumenting every mutation
site, so no other code needs to know undo exists. What the app sets by itself,
such as an alpha or the settings of a sample that is opened, is no step. The
history resets when the loaded sample set changes, matching the rule that
whole-sample changes are not undoable.
"""
from __future__ import annotations

import logging
import pickle
from typing import TYPE_CHECKING

import numpy as np
from PySide6.QtCore import QObject, QTimer

from app import calibration, isotopes
from core.detection.settings import OFTEN_MISSING, default_settings
from core.model import Isotope
from ui.busy_lock import is_busy
from ui.dialogs import saturation as saturation_ui

if TYPE_CHECKING:
    from ui.main_window import MainWindow

_itk_log = logging.getLogger("IsotopeTrack.undo")

_LINEAR_RANGE_FIELDS = (
    'saturation_filter_enabled',
    'saturation_remove',
    'saturation_on_curve',
    'saturation_shapes',
    'saturation_limit_overrides',
    'saturation_sample_limits',
)
_COINCIDENCE_FIELDS = ('coincidence_method', 'overlap_threshold_percentage')
_MASS_FRACTION_SERVICE_FIELDS = (
    'element_mass_fractions',
    'element_densities',
    'element_molecular_weights',
    'sample_mass_fractions',
    'sample_densities',
    'sample_molecular_weights',
    'element_formulas',
    'sample_formulas',
)
_CALIBRATION_FIELDS = (
    'isotope_method_preferences',
    'calibration_results',
    'average_transport_rate',
    'selected_transport_rate_methods',
    'transport_rate_methods',
)
_NAMES = {
    "isotopes": ('selected_isotopes',),
    "detection settings": ('sample_parameters',),
    "sigma": ('_global_sigma', '_sigma_mode'),
    "left-out time": ('_exclusion_regions_by_sample',),
    "linear-range filter": _LINEAR_RANGE_FIELDS,
    "coincidence": _COINCIDENCE_FIELDS,
    "dilution": ('sample_dilutions',),
    "mass fractions": _MASS_FRACTION_SERVICE_FIELDS,
    "calibration": _CALIBRATION_FIELDS,
}
"""What the user reads about a step, and the fields that belong to it. All fields together are a snapshot."""

_FIELDS = tuple(field for fields in _NAMES.values() for field in fields)
_FOR_AMOUNTS = {"dilution", "mass fractions", "calibration"}

MAX_DEPTH = 40
POLL_MS = 1200
SOON_MS = 250
"""After a change of the project, so that Undo can be used right away and a slider that is moved is one step."""


def _own_settings(state):
    """The detection settings that the user chose, without those that the app set by itself.

    Args:
        state (dict): A snapshot.

    Returns:
        dict: The settings that are not the usual ones, by sample and isotope.
    """
    usual = {**OFTEN_MISSING, **default_settings(state['_global_sigma'])}
    own = {}
    for sample, mine in (state['sample_parameters'] or {}).items():
        for isotope, settings in mine.items():
            found = {name: value for name, value in settings.items() if name not in usual or usual[name] != value}
            if not settings.get("alpha_user_set"):
                found.pop("alpha", None)
            if found:
                own[sample, isotope] = found
    return own


def _differs(one, other):
    """Whether two values are different; a number that is missing (NaN) is the same as another one."""
    return pickle.dumps(one) != pickle.dumps(other) and bool(np.any(one != other))


def _what_changed(before, after):
    """What is different in two snapshots.

    Args:
        before (dict): One of them.
        after (dict): The other one.

    Returns:
        list[str]: Names of :data:`_NAMES`; empty when only the app itself
        changed something.
    """
    found = [name for name, fields in _NAMES.items() if any(_differs(before[field], after[field]) for field in fields)]
    if "detection settings" in found and _own_settings(before) == _own_settings(after):
        found.remove("detection settings")
    return found


def _in_words(before, after):
    """The change between two snapshots as a short text, such as ``"detection settings of ⁵⁶Fe"``."""
    names = _what_changed(before, after)
    if "sigma" in names and "detection settings" in names:
        names.remove("detection settings")
    if "mass fractions" in names and "calibration" in names:
        names.remove("calibration")
    if names == ["detection settings"]:
        one, other = _own_settings(before), _own_settings(after)
        moved = {isotope for sample, isotope in one.keys() | other.keys()
                 if one.get((sample, isotope)) != other.get((sample, isotope))}
        if len(moved) == 1:
            return f"detection settings of {Isotope.named(moved.pop()).superscript}"
    return " and ".join(names)


class UndoManager(QObject):
    """Polling, snapshot-based undo/redo for one ``MainWindow``."""

    def __init__(self, main_window: MainWindow):
        """Create the manager and its change-detection timer."""
        super().__init__(main_window)
        self.mw: MainWindow = main_window
        self._stack = []
        self._index = -1
        self._restoring = False
        self._sample_sig = None

        self._timer = QTimer(self)
        self._timer.setInterval(POLL_MS)
        self._timer.timeout.connect(self._maybe_record)
        self._soon = QTimer(self)
        self._soon.setSingleShot(True)
        self._soon.setInterval(SOON_MS)
        self._soon.timeout.connect(self._maybe_record)

    def start(self):
        """Begin watching for input changes."""
        self._timer.start()

    def stop(self):
        """Stop watching for input changes."""
        self._timer.stop()
        self._soon.stop()

    def look_soon(self):
        """Look for a new step a moment after the last change."""
        if self._timer.isActive():
            self._soon.start()

    def look_now(self):
        """Look for a new step, such as before the Edit menu opens."""
        self._maybe_record()

    def forget(self):
        """Forget all steps, as after a new import."""
        self._sample_sig = None

    def _holder(self, field):
        """What has a field: the main window, or its mass fraction service."""
        return self.mw.mass_fraction_service if field in _MASS_FRACTION_SERVICE_FIELDS else self.mw

    def _snapshot(self):
        """Return the current editable inputs pickled, or None on failure."""
        state = {field: getattr(self._holder(field), field, None) for field in _FIELDS}
        try:
            return pickle.dumps(state, protocol=pickle.HIGHEST_PROTOCOL)
        except Exception:
            _itk_log.exception("Undo snapshot failed")
            return None

    def _has_data(self):
        """True when at least one sample is loaded."""
        return bool(getattr(self.mw, 'data_by_sample', None))

    def _current_sample_sig(self):
        """Signature of the loaded sample set."""
        d = getattr(self.mw, 'data_by_sample', None) or {}
        return tuple(sorted(d.keys()))

    def _maybe_record(self):
        """Push a new undo step when the inputs changed since the last one.

        Not while the app works: what a detection has changed so far is no step.
        """
        if self._restoring or is_busy() or not self._has_data():
            return
        sig = self._current_sample_sig()
        if sig != self._sample_sig:
            self._sample_sig = sig
            self._stack = []
            self._index = -1
        snap = self._snapshot()
        if snap is None:
            return
        if self._index >= 0 and self._stack[self._index] == snap:
            return
        if self._index >= 0 and not _what_changed(pickle.loads(self._stack[self._index]), pickle.loads(snap)):
            self._stack[self._index] = snap
            return
        del self._stack[self._index + 1:]
        self._stack.append(snap)
        if len(self._stack) > MAX_DEPTH:
            self._stack.pop(0)
        self._index = len(self._stack) - 1
        self._update_actions()

    def can_undo(self):
        """True when there is an earlier state to return to."""
        return self._index > 0

    def can_redo(self):
        """True when there is a later state to move forward to."""
        return -1 < self._index < len(self._stack) - 1

    def undo(self):
        """Step back to the previous editable-input state."""
        self._maybe_record()
        if not self.can_undo():
            self._notify("Nothing to undo")
            return
        self._go_to(self._index - 1, "Undone")

    def redo(self):
        """Step forward again after an undo."""
        self._maybe_record()
        if not self.can_redo():
            self._notify("Nothing to redo")
            return
        self._go_to(self._index + 1, "Done again")

    def _go_to(self, index, done):
        """Restore a step, and say what it changed.

        Args:
            index (int): Its place in the history.
            done (str): How the text begins.
        """
        before, after = (pickle.loads(self._stack[place]) for place in (self._index, index))
        self._index = index
        self._apply(before, after)
        self._notify(f"{done}: {_in_words(before, after)}")

    def _apply(self, before, state):
        """Restore a snapshot's inputs and refresh the UI to match.

        Args:
            before (dict): The snapshot of now.
            state (dict): The one to restore.
        """
        changed = _what_changed(before, state)
        self._restoring = True
        try:
            chosen = self.mw.selected_isotopes
            for field in _FIELDS:
                setattr(self._holder(field), field, state[field])
            isotopes.follow_selection(self.mw, chosen)
            if "linear-range filter" in changed:
                saturation_ui.apply_again(self.mw)
            elif "coincidence" in changed:
                saturation_ui.refresh_all(self.mw)
            self._refresh_ui()
            if _FOR_AMOUNTS & set(changed):
                calibration.update(self.mw)
                self.mw.amounts_changed()
            elif "isotopes" in changed:
                self.mw.results_canvas.mark()
            self.mw.unsaved_changes = True
        finally:
            self._restoring = False
        self._update_actions()

    def _refresh_ui(self):
        """Rebuild the input-facing UI from restored state without side effects."""
        mw = self.mw
        try:
            mw.detection_panel.show_choices()
            mw.isotope_chooser.mark_selection()
            mw.sample_table.refresh()
            mw.sample_table.open()
            mw.detection_panel.update_attention()
            mw.warnings.refresh()
        except Exception:
            _itk_log.exception("Undo UI refresh failed")

    def _notify(self, msg):
        """Show a brief toast for the undo/redo outcome if supported."""
        try:
            notify = getattr(self.mw, 'notify', None)
            if callable(notify):
                notify(msg, "info", 2000)
        except Exception:
            _itk_log.debug("Undo toast skipped")

    def _update_actions(self):
        """Keep the Edit-menu Undo/Redo actions' enabled state in sync."""
        self.mw.menus.allow_undo(self.can_undo(), self.can_redo())
