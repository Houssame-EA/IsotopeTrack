"""The window of the Single Sample node."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from core.model import Isotope
from results.canvas.samples import count_text
from results.canvas.samples_dialog import shift_held, step_button
from results.canvas.style import dialog_style
from results.results_periodic import IsotopeChipSelector
from tools.theme import theme as _app_theme
from widget.dilution_fields import ShowsDilutions
from widget.row_highlight import (
    RowHighlight,
    SampleName,
    checkbox_style,
    style_sample_scroll,
)

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.sample_dialog")


class SampleSelectorDialog(ShowsDilutions, RowHighlight, QDialog):
    """Single-sample configurator: samples on the left, isotope chips on the right.

    Each sample shows its particle count. Shift-click ticks a range. The
    arrow buttons step to the previous or next sample; when the node passes
    ``on_step``, each step is applied at once so the connected plots update
    while the dialog stays open.
    """

    def __init__(self, parent, samples, current_selection=None,
                 current_isotopes=None, current_sum_replicates=False,
                 current_replicate_samples=None, counts=None, on_step=None,
                 dilutions=None):
        super().__init__(parent)
        self.setWindowTitle("Single Sample Configuration")
        self.setModal(True)
        self.resize(1120, 640)
        self.setMinimumSize(700, 480)
        self.setStyleSheet(dialog_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent
        self.samples = samples
        self.counts = counts or {}
        self.on_step = on_step
        self.current_isotopes = current_isotopes or []
        self.current_replicate_samples = current_replicate_samples or []
        self._last_clicked = None
        self._stepped = None
        self._hl_init()
        self._dilution_init(dilutions)

        self.sample_config = {}
        for s in samples:
            included = False
            if current_sum_replicates and s in self.current_replicate_samples or not current_sum_replicates and s == current_selection:
                included = True
            self.sample_config[s] = included

        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(dialog_style())

    def _build(self):
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(12)

        p = _app_theme.palette
        banner = QLabel(
            "Check one sample for individual analysis, or several to sum them. Click rows to highlight "
            "them (Shift for a range, ⌘/Ctrl to add) and act on all of them at once. "
            "◀ ▶ step through the samples one at a time, or through the highlighted ones. "
            "A dilution typed here is used by this node only.")
        banner.setWordWrap(True)
        banner.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:11px;")
        root.addWidget(banner)

        splitter = QSplitter(Qt.Horizontal)
        splitter.setHandleWidth(1)

        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        lv.setSpacing(6)

        lv.addWidget(self._make_section_label("Samples"))

        top_row = QHBoxLayout()
        self._search = QLineEdit()
        self._search.setPlaceholderText("🔍  Search samples…")
        self._search.setClearButtonEnabled(True)
        self._search.textChanged.connect(self._filter_samples)
        top_row.addWidget(self._search, 1)
        self._prev_btn = step_button("◀", "Previous sample")
        self._prev_btn.clicked.connect(lambda: self._step(-1))
        self._next_btn = step_button("▶", "Next sample")
        self._next_btn.clicked.connect(lambda: self._step(1))
        top_row.addWidget(self._prev_btn)
        top_row.addWidget(self._next_btn)
        lv.addLayout(top_row)

        self._scroll = QScrollArea()
        self._scroll.setObjectName("sampleScroll")
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.NoFrame)
        self._scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self._sample_container = QWidget()
        self._sample_container.setObjectName("sampleList")
        self._sample_layout = QVBoxLayout(self._sample_container)
        self._sample_layout.setContentsMargins(4, 4, 4, 4)
        self._sample_layout.setSpacing(2)
        self._scroll.setWidget(self._sample_container)
        style_sample_scroll(self._scroll, self._sample_container)
        lv.addWidget(self._scroll)
        lv.addWidget(self._hl_build_bar())

        btns = QHBoxLayout()
        for txt, slot in [("Select All", self._select_all), ("Clear", self._clear_all)]:
            b = QPushButton(txt)
            b.setFixedHeight(28)
            b.clicked.connect(slot)
            btns.addWidget(b)
        btns.addStretch()
        lv.addLayout(btns)

        splitter.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(8, 0, 0, 0)
        rv.setSpacing(6)
        rv.addWidget(self._make_section_label("Isotopes"))

        self._chip_selector = IsotopeChipSelector()
        rv.addWidget(self._chip_selector)

        splitter.addWidget(right)
        splitter.setSizes([700, 380])
        root.addWidget(splitter, 1)

        self._preview = QLabel()
        self._preview.setWordWrap(True)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")
        root.addWidget(self._preview)

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self.accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

        self._checkboxes = {}
        self._rows = {}
        self._build_sample_list(self.samples)
        self._load_isotopes()
        self._update_preview()

    def _make_section_label(self, text):
        lbl = QLabel(text.upper())
        lbl.setStyleSheet(
            f"font-size:10px; font-weight:700; letter-spacing:1px;"
            f" color:{_app_theme.palette.text_muted}; padding-bottom:2px;")
        return lbl

    def _build_sample_list(self, samples):
        while self._sample_layout.count():
            child = self._sample_layout.takeAt(0)
            if child.widget():
                child.widget().deleteLater()
        self._checkboxes = {}
        self._rows = {}
        p = _app_theme.palette
        for s in samples:
            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(0, 0, 6, 0)
            row.setSpacing(6)
            cb = QCheckBox()
            cb.setChecked(self.sample_config.get(s, False))
            cb.setStyleSheet(checkbox_style(p))
            cb.stateChanged.connect(lambda _, s=s: self._on_check(s))
            cb.clicked.connect(lambda checked, s=s: self._on_clicked(s, checked))
            row.addWidget(cb)
            name_lbl = SampleName(s)
            row.addWidget(name_lbl, 1)
            parts = [name_lbl]
            if s in self.counts:
                cnt = QLabel(count_text(self.counts[s]))
                cnt.setStyleSheet(f"color:{p.text_muted}; font-size:11px; background:transparent;")
                row.addWidget(cnt)
                parts.append(cnt)
            if s in self.dilution.fields:
                row.addWidget(self.dilution.fields[s])
            self._checkboxes[s] = cb
            self._rows[s] = row_w
            self._hl_track(s, row_w, *parts)
            self._sample_layout.addWidget(row_w)
        self._sample_layout.addStretch()
        self._hl_refresh()

    def _load_isotopes(self):
        if not (self.parent_window and hasattr(self.parent_window, 'selected_isotopes')):
            return
        pairs = []
        for el, isos in self.parent_window.selected_isotopes.items():
            for iso in isos:
                pairs.append((el, iso))
        if not pairs:
            return
        from results.results_periodic import CompactPeriodicTableWidget
        _tmp = CompactPeriodicTableWidget()
        elem_data = _tmp.get_elements()
        _tmp.deleteLater()
        self._chip_selector.set_available_isotopes(elem_data, pairs)
        if self.current_isotopes:
            self._chip_selector.set_selected(self.current_isotopes)

    def _visible_samples(self):
        """Samples shown under the current search, in list order."""
        return [s for s in self.samples if not self._rows[s].isHidden()]

    def _on_check(self, sample):
        self.sample_config[sample] = self._checkboxes[sample].isChecked()
        self._update_preview()

    def _on_clicked(self, sample, checked):
        """Tick or untick a range when Shift is held."""
        if shift_held() and self._last_clicked in self._rows and self._last_clicked != sample:
            shown = self._visible_samples()
            if sample in shown and self._last_clicked in shown:
                a, b = sorted((shown.index(self._last_clicked), shown.index(sample)))
                for s in shown[a:b + 1]:
                    self._checkboxes[s].setChecked(checked)
        self._last_clicked = sample

    def _hl_actions(self):
        """What the action bar and right-click menu can do with the highlighted samples."""
        return [*self._dilution_actions(),
                ("Include", self._include_highlighted, "Tick the highlighted samples (several are summed)"),
                ("Exclude", self._exclude_highlighted, "Untick the highlighted samples")]

    def _include_highlighted(self):
        """Tick the highlighted samples."""
        for s in self._hl_ordered():
            self._checkboxes[s].setChecked(True)

    def _exclude_highlighted(self):
        """Untick the highlighted samples."""
        for s in self._hl_ordered():
            self._checkboxes[s].setChecked(False)

    def _step(self, delta):
        """Show the previous or next sample on its own, and apply it when the node allows.

        With two or more samples highlighted, the arrows step through those only.
        """
        shown = self._visible_samples()
        lit = [s for s in shown if s in self._highlighted]
        if len(lit) >= 2:
            shown = lit
        if not shown:
            return
        ticked = [s for s in shown if self._checkboxes[s].isChecked()]
        here = self._stepped if self._stepped in shown else (ticked[0] if ticked else None)
        if here is None:
            target = shown[0] if delta > 0 else shown[-1]
        else:
            target = shown[(shown.index(here) + delta) % len(shown)]
        previous = {s: cb.isChecked() for s, cb in self._checkboxes.items()}
        for s, cb in self._checkboxes.items():
            cb.blockSignals(True)
            cb.setChecked(s == target)
            cb.blockSignals(False)
            self.sample_config[s] = (s == target)
        self._stepped = target
        self._last_clicked = target
        self._scroll.ensureWidgetVisible(self._rows[target])
        if self.on_step is not None:
            try:
                applied = self.on_step(self)
            except Exception:
                _itk_log.exception("Handled exception in _step")
                applied = False
            if applied is False:
                for s, cb in self._checkboxes.items():
                    cb.blockSignals(True)
                    cb.setChecked(previous[s])
                    cb.blockSignals(False)
                    self.sample_config[s] = previous[s]
                self._stepped = here
        self._update_preview()

    def _filter_samples(self, text):
        q = text.lower()
        for s, row_w in self._rows.items():
            row_w.setVisible(q in s.lower())

    def _select_all(self):
        for s, cb in self._checkboxes.items():
            if not self._rows[s].isHidden():
                cb.setChecked(True)

    def _clear_all(self):
        for s, cb in self._checkboxes.items():
            if not self._rows[s].isHidden():
                cb.setChecked(False)

    def _update_preview(self):
        p = _app_theme.palette
        inc = [s for s in self.samples if self.sample_config.get(s)]
        total = sum(self.counts.get(s, 0) for s in inc)
        count = f" — {total:,} particles" if self.counts and inc else ""
        if not inc:
            txt = "No samples selected"
        elif len(inc) == 1:
            pos = ""
            if self._stepped == inc[0]:
                shown = self._visible_samples()
                lit = [s for s in shown if s in self._highlighted]
                if len(lit) >= 2 and inc[0] in lit:
                    shown = lit
                if inc[0] in shown:
                    pos = f"  ({shown.index(inc[0]) + 1} of {len(shown)})"
            txt = f"Individual analysis of \"{inc[0]}\"{count}{pos}"
        else:
            txt = f"Summed analysis of {len(inc)} samples: {', '.join(inc)}{count}"
        self._preview.setText(txt + self._dilution_text({"Sum": inc} if inc else {}))
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")

    def get_selection(self):
        selected = [s for s in self.samples if self.sample_config.get(s)]
        isotopes = [{'symbol': symbol, 'mass': mass, 'label': Isotope(mass, symbol).name}
                    for symbol, mass in self._chip_selector.get_selected()]
        if not selected:
            return None, isotopes, False
        elif len(selected) == 1:
            return selected[0], isotopes, False
        else:
            return selected, isotopes, True
