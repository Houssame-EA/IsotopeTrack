"""The Batch Windows node, which takes the samples of several main windows."""


from PySide6.QtWidgets import QDialog

from results.canvas.batch_dialog import BatchSampleSelectorDialog
from results.canvas.node import WorkflowNode
from results.canvas.node_item import warn_before_changes
from results.canvas.samples import (
    concentration_meta_of,
    main_windows,
    project_key,
    window_label,
)
from results.canvas.selectors import NO_PARTICLES, SharesParticles
from results.particle_reader import (
    join_particles,
    particle_values,
    split_particles,
    with_values,
)
from utils.garbage import no_garbage_collection
from widget.windows import release_window


class BatchSampleSelectorNode(SharesParticles, WorkflowNode):
    """Combines the samples of several main windows into one batch.

    Each window contributes a *part* (its samples, particles and means,
    labelled ``W<n> (<project>)``). When a selected window is closed, its
    last part is kept so the batch and everything downstream keep their data;
    the dialog lists it as a closed window, and it leaves the batch only when
    the user unticks or removes it. A batch reopened from a saved project is
    split back into one kept part per window in the same way.
    """

    def __init__(self, parent_window=None):
        super().__init__("Batch Windows", "batch_sample_selector")
        self.parent_window = parent_window
        self._has_output = True
        self.output_channels = ["output"]
        self.selected_windows = []
        self._saved_output_snapshot = None
        self._kept_parts = {}
        self._window_parts = {}



    @staticmethod
    def _window_part(w, before=None):
        """Samples, particles and means one live window adds to the batch.

        Args:
            w: An open main window.
            before (dict | None): The part this window gave last time. Its
                particle copies are used again when nothing changed since.

        Returns:
            dict: The part. ``taken_from`` tells what its particles were
            copied from.
        """
        lbl = window_label(w)
        part = {'label': lbl, 'names': [], 'particles': [], 'data': {},
                'isos': {}, 'concentration_meta': {}, 'mean_signal': {}}
        if hasattr(w, 'selected_isotopes'):
            for el, il in w.selected_isotopes.items():
                part['isos'].setdefault(el, set()).update(il)
        if hasattr(w, 'data_by_sample'):
            for sn, sd in w.data_by_sample.items():
                dn = f"{sn} [{lbl}]"
                part['names'].append(dn)
                part['data'][dn] = sd
                part['concentration_meta'][dn] = concentration_meta_of(w, sn)
                part['mean_signal'][dn] = dict(
                    (getattr(w, 'sample_mean_signal', None) or {}).get(sn) or {})
        held = getattr(w, 'sample_particle_data', None) or {}
        names = list(getattr(w, 'data_by_sample', None) or {})
        sources = [held.get(sn) or NO_PARTICLES for sn in names]
        key = (lbl, tuple(names))
        part['taken_from'] = (key, sources)
        old_key, old_sources = (before or {}).get('taken_from') or (None, [])
        if old_key == key and all(a is b for a, b in zip(old_sources, sources)):
            part['particles'] = before['particles']
            return part
        with no_garbage_collection():
            copies = []
            for sn, source in zip(names, sources):
                dn = f"{sn} [{lbl}]"
                n = len(source)
                copies.append(with_values(source, {
                    'source_sample': [dn] * n, 'source_window': [lbl] * n,
                    'original_sample': [sn] * n}))
            part['particles'] = join_particles(copies)
        return part

    @staticmethod
    def split_snapshot(snap):
        """Split a saved batch output into one kept part per source window."""
        import re as _re
        parts = {}
        isos = {k: set(v) for k, v in (snap.get('available_isotopes') or {}).items()}

        def part_for(label):
            return parts.setdefault(label, {
                'label': label, 'names': [], 'particles': [], 'data': {},
                'isos': {k: set(v) for k, v in isos.items()},
                'concentration_meta': {}, 'mean_signal': {}})

        label_of = {}
        for name in snap.get('sample_names') or []:
            m = _re.search(r"\[([^\[\]]+)\]\s*$", str(name))
            label = m.group(1) if m else "Saved batch"
            label_of[name] = label
            part = part_for(label)
            part['names'].append(name)
            part['concentration_meta'][name] = (snap.get('concentration_meta') or {}).get(name)
            part['mean_signal'][name] = (snap.get('mean_signal') or {}).get(name) or {}
        particles = snap.get('particle_data') or []
        labels = [window or label_of.get(sample, "Saved batch") for window, sample in zip(
            particle_values(particles, 'source_window'),
            particle_values(particles, 'source_sample'))]
        for label, mine in split_particles(particles, labels).items():
            part_for(label)['particles'] = mine
        return parts

    @staticmethod
    def _is_open(w):
        """Whether a window is still an open main window."""
        try:
            return w in main_windows()
        except Exception:
            return False

    def _sync_closed(self):
        """Keep the data of selected windows that have been closed since."""
        if self._saved_output_snapshot and not self._kept_parts:
            self._kept_parts = self.split_snapshot(self._saved_output_snapshot)
            self._saved_output_snapshot = None
        still_open = []
        for w in self.selected_windows:
            if self._is_open(w):
                still_open.append(w)
                continue
            part = self._window_parts.pop(id(w), None)
            if part:
                part.pop('taken_from', None)
                self._kept_parts[part['label']] = part
        self.selected_windows = still_open

    def kept_parts(self):
        """Parts kept from closed windows or a saved project, by window label."""
        self._sync_closed()
        return dict(self._kept_parts)

    def has_data(self):
        """Whether the batch holds any window, open or kept."""
        return bool(self.selected_windows or self._kept_parts or self._saved_output_snapshot)

    def apply_selection(self, windows, kept_labels):
        """Use these open windows plus the kept parts named in *kept_labels*."""
        self._sync_closed()
        self.selected_windows = list(windows)
        self._kept_parts = {k: v for k, v in self._kept_parts.items() if k in set(kept_labels)}
        self._saved_output_snapshot = None
        live = {id(w) for w in self.selected_windows}
        self._window_parts = {k: v for k, v in self._window_parts.items() if k in live}

    def get_output_data(self):
        """Combined dataset of the open windows and the kept closed windows.

        Returns None when the batch holds no window at all.
        """
        self._sync_closed()
        parts = []
        live_labels = set()
        live_keys = set()
        for w in self.selected_windows:
            part = self._window_part(w, self._window_parts.get(id(w)))
            cached = dict(part)
            cached['data'] = {}
            self._window_parts[id(w)] = cached
            key = project_key(part['label'])
            if key is not None and key in live_keys:
                continue
            live_keys.add(key)
            live_labels.add(part['label'])
            parts.append(part)
        parts = [p for lbl, p in self._kept_parts.items()
                 if lbl not in live_labels
                 and (project_key(lbl) is None or project_key(lbl) not in live_keys)] + parts
        if not parts:
            return None
        particles = self._share_particles(
            tuple(part['label'] for part in parts), [part['particles'] for part in parts],
            lambda: join_particles([part['particles'] for part in parts]))
        names, data, isos = [], {}, {}
        concentration_meta, mean_signal = {}, {}
        for part in parts:
            names.extend(part['names'])
            data.update(part.get('data') or {})
            for el, il in (part.get('isos') or {}).items():
                isos.setdefault(el, set()).update(il)
            concentration_meta.update(part.get('concentration_meta') or {})
            mean_signal.update(part.get('mean_signal') or {})
        return {
            'type': 'batch_sample_list', 'sample_names': names,
            'particle_data': particles, 'data': data,
            'available_isotopes': {k: list(v) for k, v in isos.items()},
            'concentration_meta': concentration_meta,
            'mean_signal': mean_signal,
            'is_batch': True, 'source_windows': len(parts),
            'parent_window': self.parent_window,
        }

    def configure(self, parent_window):
        """Open the window selector. The amounts of the chosen windows are worked out with their calibration of now.

        Open windows can be ticked; windows closed since they were added (or
        restored from a saved project) are listed with their kept data and
        stay in the batch until they are unticked or removed.
        """
        dlg = BatchSampleSelectorDialog(
            parent_window,
            previously_selected=self.selected_windows,
            kept_parts=self.kept_parts())
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            if not warn_before_changes(parent_window, self):
                return False
            windows, kept = dlg.get_selection()
            for window in windows:
                window.results_canvas.work_out()
            before = (list(self.selected_windows), sorted(self._kept_parts))
            self.apply_selection(windows, kept)
            if self.has_data() or (list(self.selected_windows), sorted(self._kept_parts)) != before:
                self.configuration_changed.emit()
                return True
        return False
