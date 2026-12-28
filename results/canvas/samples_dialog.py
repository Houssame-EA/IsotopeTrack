"""The window of the Multi-Sample node."""

from contextlib import contextmanager

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QApplication,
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
from results.canvas.samples import count_text, suggest_group_name
from results.canvas.style import GROUP_TAG_COLORS, dialog_style, restyle
from results.results_periodic import IsotopeChipSelector
from tools.theme import theme as _app_theme
from widget.dilution_fields import ShowsDilutions
from widget.row_highlight import (
    RowHighlight,
    SampleName,
    checkbox_style,
    style_sample_scroll,
)


def shift_held():
    """Whether Shift is held, for range selection in the sample lists."""
    return bool(QApplication.keyboardModifiers() & Qt.ShiftModifier)


def step_button(text, tip):
    """A small arrow button for stepping through samples."""
    b = QPushButton(text)
    b.setObjectName("sampleStep")
    b.setFixedSize(34, 34)
    b.setToolTip(tip)
    return b


class MultipleSampleSelectorDialog(ShowsDilutions, RowHighlight, QDialog):
    """Multi-sample configurator: sample list with group fields, plus isotope chips.

    Each sample shows its particle count and, once grouped, a colour tag
    shared by its group. Shift-click ticks a range; "Group Checked" gives
    the ticked samples one group name, suggested from their shared name when
    the field is empty.
    """

    def __init__(self, parent, samples, current_selection=None,
                 current_isotopes=None, current_sample_config=None, counts=None,
                 dilutions=None):
        super().__init__(parent)
        self.setWindowTitle("Multi-Sample Configuration")
        self.setModal(True)
        self.resize(1300, 680)
        self.setMinimumSize(860, 480)
        self.setStyleSheet(dialog_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self.parent_window = parent
        self.samples = samples
        self.counts = counts or {}
        self.current_isotopes = current_isotopes or []
        self._last_clicked = None
        self._hl_init()
        self._dilution_init(dilutions)

        if current_sample_config:
            # Pruned to the node's CURRENT sample list — carrying the whole
            # dict forward unpruned let stale keys for samples no longer
            # relevant (e.g. left over from before groups were set up)
            # accumulate forever, resurfacing as phantom 0-particle rows in
            # get_output_data() (see MultipleSampleSelectorNode.get_output_data
            # below, which trusted every key in sample_config unconditionally).
            self.current_sample_config = {
                s: v for s, v in current_sample_config.items() if s in samples}
            for s in samples:
                self.current_sample_config.setdefault(s, {
                    'included': False, 'sum_group': '', 'custom_name': s})
        else:
            self.current_sample_config = {}
            cs = current_selection or []
            for s in samples:
                self.current_sample_config[s] = {
                    'included': s in cs, 'sum_group': '', 'custom_name': s}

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
            "Check samples to include; samples with the same Group name are combined. Click rows to "
            "highlight them (Shift for a range, ⌘/Ctrl to add), then Include, Exclude or Group them "
            "all at once — or right-click. Leave the group blank for individual analysis. The dilution "
            "comes from Tools → Dilution Factor; one typed here is used by this node only.")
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

        self._group_input = QLineEdit()
        self._group_input.setPlaceholderText("Group name…")
        self._group_input.setFixedWidth(170)
        self._group_input.returnPressed.connect(self._apply_group_to_checked)
        top_row.addWidget(self._group_input)

        apply_btn = QPushButton("Group")
        apply_btn.setFixedHeight(32)
        apply_btn.setToolTip("Give the highlighted samples (or the ticked ones when none are\n"
                             "highlighted) this group name; the suggested name when the field is empty")
        apply_btn.clicked.connect(self._apply_group_to_checked)
        top_row.addWidget(apply_btn)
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
        for txt, slot in [
            ("Select All", self._select_all),
            ("Clear All", self._clear_all),
            ("Clear Groups", self._clear_groups),
            ("Auto-Group", self._auto_group),
        ]:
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
        splitter.setSizes([900, 360])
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

        self._row_widgets = {}
        self._tags = {}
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
        self._row_widgets = {}
        self._tags = {}
        p = _app_theme.palette
        for s in samples:
            cfg = self.current_sample_config.get(
                s, {'included': False, 'sum_group': '', 'custom_name': s})

            row_w = QWidget()
            row = QHBoxLayout(row_w)
            row.setContentsMargins(4, 2, 4, 2)
            row.setSpacing(6)

            cb = QCheckBox()
            cb.setChecked(cfg.get('included', False))
            cb.setStyleSheet(checkbox_style(p))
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

            tag = QLabel()
            tag.setFixedSize(10, 10)
            row.addWidget(tag)
            self._tags[s] = tag

            group_edit = QLineEdit()
            group_edit.setPlaceholderText("Group…")
            group_edit.setText(cfg.get('sum_group', ''))
            group_edit.setFixedWidth(120)
            group_edit.setFixedHeight(24)
            row.addWidget(group_edit)

            cb.stateChanged.connect(lambda _, s=s: self._on_change(s))
            cb.clicked.connect(lambda checked, s=s: self._on_clicked(s, checked))
            group_edit.textChanged.connect(lambda _, s=s: self._on_change(s))

            self._row_widgets[s] = (row_w, cb, group_edit)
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
        return [s for s in self.samples if s in self._row_widgets and not self._row_widgets[s][0].isHidden()]

    _held_changes = 0
    _change_waiting = False

    @contextmanager
    def _one_update(self):
        """Refresh the dialog once after changing many samples, not after each."""
        self._held_changes += 1
        try:
            yield
        finally:
            self._held_changes -= 1
            if self._change_waiting and not self._held_changes:
                self._change_waiting = False
                self._update_preview()

    def _on_change(self, sample):
        if self._held_changes:
            self._change_waiting = True
            return
        row_w, cb, group_edit = self._row_widgets[sample]
        self.current_sample_config[sample] = {
            'included': cb.isChecked(),
            'sum_group': group_edit.text().strip(),
            'custom_name': sample,
        }
        self._update_preview()

    def _on_clicked(self, sample, checked):
        """Tick or untick a range when Shift is held."""
        if shift_held() and self._last_clicked in self._row_widgets and self._last_clicked != sample:
            shown = self._visible_samples()
            if sample in shown and self._last_clicked in shown:
                a, b = sorted((shown.index(self._last_clicked), shown.index(sample)))
                with self._one_update():
                    for s in shown[a:b + 1]:
                        self._row_widgets[s][1].setChecked(checked)
        self._last_clicked = sample

    def _filter_samples(self, text):
        q = text.lower()
        for s, (row_w, cb, ge) in self._row_widgets.items():
            row_w.setVisible(q in s.lower())

    def _select_all(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                if not row_w.isHidden():
                    cb.setChecked(True)

    def _clear_all(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                if not row_w.isHidden():
                    cb.setChecked(False)

    def _clear_groups(self):
        with self._one_update():
            for row_w, cb, ge in self._row_widgets.values():
                ge.clear()

    def _group_targets(self):
        """The samples Group acts on: the highlighted ones, else the ticked shown ones."""
        if self._highlighted:
            return self._hl_ordered()
        return [s for s, (row_w, cb, ge) in self._row_widgets.items() if cb.isChecked() and not row_w.isHidden()]

    def _suggestion(self):
        """Suggested group name for the samples Group would act on."""
        if self._highlighted:
            names = self._hl_ordered()
        else:
            names = [s for s, (row_w, cb, ge) in self._row_widgets.items()
                     if cb.isChecked() and not row_w.isHidden() and not ge.text().strip()]
        return suggest_group_name(names) if len(names) >= 2 else ''

    def _apply_group_to_checked(self):
        """Give the highlighted (or ticked) samples one group name and tick them."""
        g = self._group_input.text().strip() or self._suggestion()
        targets = self._group_targets()
        if not g or not targets:
            return
        with self._one_update():
            for s in targets:
                row_w, cb, ge = self._row_widgets[s]
                ge.setText(g)
                cb.setChecked(True)
        self._group_input.clear()

    def _hl_actions(self):
        """What the action bar and right-click menu can do with the highlighted samples."""
        return [*self._dilution_actions(),
                ("Include", self._include_highlighted, "Tick the highlighted samples"),
                ("Exclude", self._exclude_highlighted, "Untick the highlighted samples"),
                ("Group", self._apply_group_to_checked,
                 "Give the highlighted samples one group name (the name field, or the name they share)"),
                ("Ungroup", self._ungroup_highlighted, "Clear the group of the highlighted samples")]

    def _include_highlighted(self):
        """Tick the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][1].setChecked(True)

    def _exclude_highlighted(self):
        """Untick the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][1].setChecked(False)

    def _ungroup_highlighted(self):
        """Clear the group of the highlighted samples."""
        with self._one_update():
            for s in self._hl_ordered():
                self._row_widgets[s][2].clear()

    def _hl_changed(self):
        """Keep the suggested group name in step with the highlight."""
        if hasattr(self, '_group_input'):
            sugg = self._suggestion()
            self._group_input.setPlaceholderText(f"e.g. {sugg}" if sugg else "Group name…")

    def _auto_group(self):
        """Detect sample groups by stripping common replicate suffixes and numeric endings.

        Uses :func:`results.insights.replicates.replicate_root`, the same rule
        Insights uses to recognise replicates. Handles patterns like:
          sample_1, sample_2         → "sample"
          ctrl_R1, ctrl_R2           → "ctrl"
          liver_rep1, liver_rep2     → "liver"
          2024_Au_A, 2024_Au_B       → "2024_Au"
          HgSe_1mg_r1, HgSe_1mg_r2  → "HgSe_1mg"
        """
        from collections import defaultdict

        from results.insights.replicates import replicate_root

        groups = defaultdict(list)
        for s in self.samples:
            root = replicate_root(s)
            groups[root].append(s)

        with self._one_update():
            for root, members in groups.items():
                if len(members) > 1:
                    for s in members:
                        if s in self._row_widgets:
                            _, cb, ge = self._row_widgets[s]
                            ge.setText(root)
                            cb.setChecked(True)

    def _group_colors(self):
        """A colour per group name, in the order the groups first appear."""
        out = {}
        for s in self.samples:
            if s not in self._row_widgets:
                continue
            g = self._row_widgets[s][2].text().strip()
            if g and g not in out:
                out[g] = GROUP_TAG_COLORS[len(out) % len(GROUP_TAG_COLORS)]
        return out

    def _update_preview(self):
        p = _app_theme.palette
        for s, (row_w, cb, ge) in self._row_widgets.items():
            self.current_sample_config[s] = {
                'included': cb.isChecked(),
                'sum_group': ge.text().strip(),
                'custom_name': s,
            }
        colors = self._group_colors()
        for s, (row_w, cb, ge) in self._row_widgets.items():
            g = ge.text().strip()
            c = colors.get(g)
            restyle(self._tags[s],
                     f"background:{c}; border-radius:5px;" if c else "background:transparent;")
            restyle(ge,
                     f"QLineEdit {{ background:{p.bg_tertiary}; color:{p.text_primary};"
                     f" border:1px solid {c or p.border}; border-radius:4px; padding:2px 6px;"
                     f" font-size:11px; }}"
                     f"QLineEdit:focus {{ border-color:{p.accent}; }}")
        sugg = self._suggestion()
        self._group_input.setPlaceholderText(f"e.g. {sugg}" if sugg else "Group name…")
        inc = [s for s in self.samples if self.current_sample_config.get(s, {}).get('included')]
        if not inc:
            txt = "No samples selected"
        else:
            def particles(names):
                """Particle count text for some samples, when counts are known."""
                if not self.counts:
                    return ""
                return f", {sum(self.counts.get(n, 0) for n in names):,} particles"
            indiv = [s for s in inc if not self.current_sample_config[s]['sum_group']]
            grps = {}
            for s in inc:
                g = self.current_sample_config[s]['sum_group']
                if g:
                    grps.setdefault(g, []).append(s)
            parts = [f"{len(indiv)} individual" if indiv else ""] + \
                    [f'group "{g}" ({len(ss)} samples{particles(ss)})' for g, ss in grps.items()]
            parts = [x for x in parts if x]
            txt = f"Will process: {', '.join(parts)}" + self._dilution_text(
                {**{s: [s] for s in indiv}, **grps})
        self._preview.setText(txt)
        self._preview.setStyleSheet(
            f"padding:10px; background:{p.accent_soft}; border:1px solid {p.border_strong};"
            f" border-radius:6px; color:{p.text_primary}; font-size:12px; font-weight:600;")

    def get_selection(self):
        for s, (row_w, cb, ge) in self._row_widgets.items():
            self.current_sample_config[s] = {
                'included': cb.isChecked(),
                'sum_group': ge.text().strip(),
                'custom_name': s,
            }
        sel = [s for s, c in self.current_sample_config.items() if c['included']]
        isotopes = [{'symbol': symbol, 'mass': mass, 'label': Isotope(mass, symbol).name}
                    for symbol, mass in self._chip_selector.get_selected()]
        return sel, isotopes, self.current_sample_config
