"""The window of the Batch Windows node."""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from results.canvas.samples import main_windows, project_key, window_label
from results.canvas.style import dialog_style
from tools.theme import theme as _app_theme


class BatchSampleSelectorDialog(QDialog):
    """Pick the windows of a batch.

    Open windows are listed with a checkbox. Windows that were in the batch
    and have been closed (or come from a saved project) are listed after them
    as "window closed · data kept", ticked, with a Remove button; their data
    stays in the batch until they are unticked or removed.
    """

    def __init__(self, parent_window, previously_selected=None, kept_parts=None):
        super().__init__(parent_window)
        self.setWindowTitle("Batch Window Selector")
        self.setModal(True)
        self.resize(900, 600)
        self.setStyleSheet(dialog_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent_window
        self.previously_selected = previously_selected or []
        self.kept_parts = dict(kept_parts or {})
        self.all_windows = main_windows()
        self.window_checkboxes = []
        self.kept_checkboxes = {}
        self.kept_rows = {}
        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(dialog_style())

    @staticmethod
    def _part_counts(part):
        return len(part.get('names') or []), len(part.get('particles') or [])

    def _build(self):
        layout = QVBoxLayout(self)
        layout.setSpacing(16)
        layout.setContentsMargins(20, 20, 20, 20)

        p = _app_theme.palette
        hdr = QLabel("Select Windows to Include")
        hdr.setStyleSheet(f"font-size: 18px; font-weight: bold; color: {p.text_primary};")
        layout.addWidget(hdr)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setStyleSheet("QScrollArea { background: transparent; }")
        scroll.viewport().setAutoFillBackground(False)

        sw = QWidget()
        sw.setObjectName("batchWindowList")
        sw.setStyleSheet(
            f"#batchWindowList {{ background: transparent; }}"
            f" QCheckBox {{ color: {p.text_primary}; }}")
        sl = QVBoxLayout(sw)
        sl.setSpacing(8)
        sl.setContentsMargins(12, 12, 12, 12)

        for w in self.all_windows:
            sc = len(getattr(w, 'data_by_sample', {}))
            pc = sum(len(p) for p in getattr(w, 'sample_particle_data', {}).values())
            num = getattr(w, 'window_number', '?')
            fp = getattr(w, '_project_filepath', None)
            proj_name = Path(fp).stem if fp else "Unnamed"
            label = f"Window {num} ({proj_name})  —  {sc} samples, {pc:,} particles"

            cb = QCheckBox(label)
            cb.setChecked(w in self.previously_selected)
            cb.window_ref = w
            cb.project_key = project_key(
                window_label(w))
            cb.stateChanged.connect(lambda _st, c=cb: self._on_ticked(c))
            cb.stateChanged.connect(self._preview)
            sl.addWidget(cb)
            if not self._has_transport_rate(w):
                sl.addWidget(self._no_rate_note())
            self.window_checkboxes.append(cb)

        for lbl, part in self.kept_parts.items():
            ns, npart = self._part_counts(part)
            row = QFrame()
            row.setStyleSheet(
                f"QFrame {{ background:{p.accent_soft}; border:1px solid {p.border};"
                f" border-radius:6px; }}")
            rl = QHBoxLayout(row)
            rl.setContentsMargins(8, 4, 8, 4)
            col = QVBoxLayout()
            col.setSpacing(0)
            cb = QCheckBox(f"Window {lbl[1:]}  —  {ns} samples, {npart:,} particles"
                           if lbl.startswith("W") else f"{lbl}  —  {ns} samples, {npart:,} particles")
            cb.setChecked(True)
            cb.setStyleSheet("QCheckBox { background:transparent; border:none; }")
            cb.project_key = project_key(lbl)
            cb.stateChanged.connect(lambda _st, c=cb: self._on_ticked(c))
            cb.stateChanged.connect(self._preview)
            note = QLabel("window closed · data kept in the batch · untick or remove to drop it")
            note.setStyleSheet(
                f"background:transparent; border:none; color:{p.text_secondary}; font-size:11px;")
            col.addWidget(cb)
            col.addWidget(note)
            if not self._part_has_rate(part):
                col.addWidget(self._no_rate_note())
            rl.addLayout(col, 1)
            rm = QPushButton("Remove")
            rm.setToolTip("Remove this closed window's data from the batch")
            rm.clicked.connect(lambda _=False, k=lbl: self._remove_kept(k))
            rl.addWidget(rm)
            sl.addWidget(row)
            self.kept_checkboxes[lbl] = cb
            self.kept_rows[lbl] = row

        sl.addStretch()
        scroll.setWidget(sw)
        layout.addWidget(scroll)

        self.preview_label = QLabel("No windows selected")
        self.preview_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.preview_label)
        self._resolve_initial_duplicates()
        self._mark_duplicates()
        self._preview()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        layout.addWidget(bb)

    @staticmethod
    def _has_transport_rate(window):
        """Whether the transport rate of an open window is known."""
        known = getattr(window, 'has_transport_rate', None)
        return known is None or bool(known())

    @staticmethod
    def _part_has_rate(part):
        """Whether the transport rate was known in a window whose data is kept."""
        known = [entry for entry in (part.get('concentration_meta') or {}).values() if entry]
        return not known or any(entry.get('te_available') for entry in known)

    @staticmethod
    def _no_rate_note():
        """The line below a window without a transport rate."""
        note = QLabel("No transport rate: its particles have no mass, size or number per mL")
        note.setObjectName("batchNoRate")
        note.setStyleSheet(f"background:transparent; border:none; color:{_app_theme.palette.accent};"
                           " font-size:11px; margin-left:22px;")
        return note

    def _all_checkboxes(self):
        return list(self.window_checkboxes) + list(self.kept_checkboxes.values())

    def _on_ticked(self, cb):
        """Ticking a window unticks the other windows of the same project.

        The same project opened twice (or kept and reopened) holds the same
        samples, so only one of them can be in the batch.
        """
        if not cb.isChecked() or cb.project_key is None:
            return
        for other in self._all_checkboxes():
            if other is not cb and other.project_key == cb.project_key and other.isChecked():
                other.blockSignals(True)
                other.setChecked(False)
                other.blockSignals(False)

    def _mark_duplicates(self):
        """Tooltip on windows that share a project with another listed window."""
        by_key = {}
        for cb in self._all_checkboxes():
            if cb.project_key is not None:
                by_key.setdefault(cb.project_key, []).append(cb)
        for group in by_key.values():
            for cb in group:
                cb.setToolTip(
                    "Same project as another window in this list: only one of them "
                    "can be included, ticking one unticks the others."
                    if len(group) > 1 else "")

    def _resolve_initial_duplicates(self):
        """If two windows of one project start ticked, keep the open one."""
        seen = set()
        for cb in self._all_checkboxes():
            if not cb.isChecked() or cb.project_key is None:
                continue
            if cb.project_key in seen:
                cb.blockSignals(True)
                cb.setChecked(False)
                cb.blockSignals(False)
            seen.add(cb.project_key)

    def _remove_kept(self, label):
        """Drop a closed window from the list; it leaves the batch on OK."""
        row = self.kept_rows.pop(label, None)
        self.kept_checkboxes.pop(label, None)
        if row is not None:
            row.hide()
            row.deleteLater()
        self._preview()

    def _preview(self):
        p = _app_theme.palette
        sel = [cb for cb in self.window_checkboxes if cb.isChecked()]
        kept = [k for k, cb in self.kept_checkboxes.items() if cb.isChecked()]
        if not sel and not kept:
            self.preview_label.setText("No windows selected")
            self.preview_label.setStyleSheet(
                f"padding:12px; background:{p.bg_tertiary}; border:1px solid {p.border};"
                f" border-radius:6px; color:{p.text_secondary}; font-weight:600;")
            return
        ts = sum(len(getattr(cb.window_ref, 'data_by_sample', {})) for cb in sel)
        tp = sum(sum(len(p2) for p2 in getattr(cb.window_ref, 'sample_particle_data', {}).values())
                 for cb in sel)
        for k in kept:
            ns, npart = self._part_counts(self.kept_parts[k])
            ts += ns
            tp += npart
        self.preview_label.setText(
            f"{len(sel) + len(kept)} window(s)  •  {ts} samples  •  {tp:,} particles")
        self.preview_label.setStyleSheet(
            f"padding:12px; background:{p.accent_soft}; border:1px solid {p.accent};"
            f" border-radius:6px; color:{p.text_primary}; font-weight:bold;")

    def get_selection(self):
        """Return ``(open windows ticked, labels of kept windows still ticked)``."""
        windows = [cb.window_ref for cb in self.window_checkboxes if cb.isChecked()]
        kept = [k for k, cb in self.kept_checkboxes.items() if cb.isChecked()]
        return windows, kept
