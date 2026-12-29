"""The second tab: the table of the groups, and what is known about the chosen one."""

from __future__ import annotations

import logging
from html import escape

import numpy as np
from PySide6.QtCore import QMarginsF, QPoint, QRect, QSizeF, Qt
from PySide6.QtGui import QGuiApplication, QImage, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QMenu,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QSplitter,
    QVBoxLayout,
    QWidget,
)

from results.cluster.groups import groups_of, joined, size_bins, summary
from results.cluster.names import element_of
from results.cluster.output import NAME_MODES, USUAL
from results.cluster.palette import cluster_color
from results.cluster.window.group_charts import (
    ElementChart,
    SampleChart,
    SizeChart,
    raised,
)
from results.cluster.window.group_table import PLAIN_SIZE, GroupTable, text_font
from results.figures.base.fonts import FAMILIES
from results.figures.base.palette import get_sample_color, isotope_colors
from results.particle_reader import particle_values, take_particles
from results.utils_sort import sort_elements_by_mass
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.cluster.window.groups")

ELEMENTS, SMALLEST_PART = 6, 0.4
"""Elements shown for each group, and the percentage of the signal below which one is left out, until they are changed."""

APP_FONT, RAISED = "Font of the app", "¹²⁰Sn"
WRITTEN = {RAISED: raised, "120Sn": str, "Sn": element_of}
"""How isotopes are written at the right."""

SIDE = 430
"""Width of the part at the right, in pixels."""


class GroupsPart:
    """The table of the groups and the chosen group beside it."""

    def _build_groups_tab(self):
        tab = QWidget()
        column = QVBoxLayout(tab)
        column.setContentsMargins(8, 6, 8, 8)
        column.setSpacing(8)
        column.addLayout(self._groups_row())
        self.summary_label = QLabel("Click “② Cluster”. Particles with about the same elements are put together.")
        self.summary_label.setObjectName("summary")
        self.summary_label.setWordWrap(True)
        self.summary_label.setIndent(0)
        self.summary_label.setTextFormat(Qt.RichText)
        column.addWidget(self.summary_label)

        look = self._look()
        self.table = GroupTable(look)
        self.table.selectionModel().selectionChanged.connect(lambda *_: self._show_group())
        self.side = QFrame()
        self.side.setObjectName("card")
        side = QVBoxLayout(self.side)
        side.setContentsMargins(18, 14, 18, 14)
        side.setSpacing(6)
        self.group_title = QLabel()
        self.group_title.setObjectName("groupTitle")
        self.group_title.setTextFormat(Qt.RichText)
        self.group_said = QLabel()
        self.group_said.setObjectName("said")
        self.group_said.setWordWrap(True)
        self.sample_chart, self.element_chart = SampleChart(look), ElementChart(look)
        self.size_chart = SizeChart(look)
        self.sample_head = self._heading("Where is it?", "% of the particles of each sample")
        self.size_head = self._heading("How large are they?", "")
        for part in (self.group_title, self.group_said, self.sample_head, self.sample_chart,
                     self._heading("What is in it?", "% of its particles that have the isotope"), self.element_chart,
                     self.size_head, self.size_chart):
            side.addWidget(part)
        side.addStretch()
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.rename_btn = self._make_btn("Rename…", self._rename_group)
        self.join_btn = self._make_btn("Join with", lambda: None)
        self.join_btn.setObjectName("menuBtn")
        self.join_btn.setToolTip("Put two groups together that are the same to you")
        menu = QMenu(self.join_btn)
        menu.aboutToShow.connect(self._fill_join_menu)
        self.join_btn.setMenu(menu)
        for button in (self.rename_btn, self.join_btn):
            actions.addWidget(button)
        actions.addStretch()
        side.addLayout(actions)

        scroll = QScrollArea()
        scroll.setObjectName("side")
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        scroll.setWidget(self.side)
        scroll.viewport().setObjectName("clear")
        self.halves = QSplitter(Qt.Horizontal)
        self.halves.setChildrenCollapsible(False)
        self.halves.setHandleWidth(12)
        self.halves.addWidget(self.table)
        self.halves.addWidget(scroll)
        self.halves.setStretchFactor(0, 1)
        self.halves.setSizes([900, SIDE])
        column.addWidget(self.halves, 1)
        self.groups = []
        self.tabs.addTab(tab, "② What is in the groups?")
        self.halves.hide()
        self.waiting = QWidget()
        column.addWidget(self.waiting, 1)
        self._write_sizes()

    def _groups_row(self):
        """The row of buttons above the table."""
        row = QHBoxLayout()
        row.addWidget(QLabel("Algorithm:"))
        self.ov_algo = QComboBox()
        self.ov_algo.setToolTip("The clusters shown here are also the ones sent to connected nodes.")
        self.ov_algo.currentTextChanged.connect(self._draw_overview)
        self.ov_algo.currentTextChanged.connect(lambda _text: self._send_on())
        row.addWidget(self.ov_algo)
        row.addSpacing(12)
        row.addWidget(QLabel("Cluster names:"))
        self.ov_names = QComboBox()
        self.ov_names.setToolTip("How the clusters are named in connected nodes.")
        self._fill_name_modes()
        self.ov_names.currentIndexChanged.connect(self._on_output_names_changed)
        row.addWidget(self.ov_names)
        self.ov_unclassified = QCheckBox("Send unclassified")
        self.ov_unclassified.setChecked(bool(self.node.config.get("output_unclassified", True)))
        self.ov_unclassified.setToolTip(
            "Send the particles the clustering left out (filtered, too rare, noise)\n"
            "to connected nodes as an 'Unclassified' sample, one per sample\n"
            "when the node is fed more than one.")
        self.ov_unclassified.toggled.connect(self._on_output_unclassified_changed)
        row.addWidget(self.ov_unclassified)
        row.addSpacing(12)
        row.addWidget(QLabel("Elements shown:"))
        self.elements_spin = QSpinBox()
        self.elements_spin.setRange(1, 40)
        self.elements_spin.setValue(int(self.node.config.get("groups_elements", ELEMENTS)))
        self.elements_spin.setToolTip("The largest ones have a colour in each bar and a row at the right; the rest is grey")
        self.elements_spin.valueChanged.connect(lambda value: self._set_look(groups_elements=value))
        row.addWidget(self.elements_spin)
        row.addWidget(self._small_button("Edit…", "Font, text size and element labels", self._edit_groups))
        row.addStretch()
        row.addWidget(self._small_button("Copy", "Copy the table as a picture", self._copy_groups))
        row.addWidget(self._small_button("Save picture…", "Save the table as PNG, PDF or SVG", self._save_groups))
        row.addWidget(self._small_button("Strips and heatmap ↗", "The figure from before, in a separate window",
                                         self._open_overview_figure))
        return row

    def _small_button(self, text, tip, slot):
        """A button in the style of the rows above the figures."""
        button = QPushButton(text)
        button.setObjectName("toolBtn")
        button.setFixedHeight(26)
        button.setToolTip(tip)
        button.clicked.connect(lambda: slot())
        return button

    def _fill_name_modes(self):
        """List how clusters can be named; the way of older projects only while it is used."""
        used = self.node.config.get("output_names", USUAL)
        modes = dict(NAME_MODES)
        if used not in modes:
            modes = {used: "Two most common (older project)", **modes}
        self.ov_names.blockSignals(True)
        self.ov_names.clear()
        for key, text in modes.items():
            self.ov_names.addItem(text, key)
        self.ov_names.setCurrentIndex(self.ov_names.findData(used))
        self.ov_names.blockSignals(False)

    def _set_look(self, **settings):
        """Keep settings of this tab and show them."""
        self.node.config.update(settings)
        self._color_groups()

    def _edit_groups(self):
        """Change the font, the text size and how elements are written."""
        look, cfg = self._look(), self.node.config
        dialog = QDialog(self)
        dialog.setWindowTitle("Edit the groups")
        form = QFormLayout(dialog)
        family, size, labels, least = QComboBox(), QSpinBox(), QComboBox(), QDoubleSpinBox()
        family.addItems([APP_FONT, *FAMILIES])
        family.setCurrentText(look["family"] or APP_FONT)
        size.setRange(9, 28)
        size.setSuffix(" px")
        size.setValue(look["size"])
        labels.addItems(list(WRITTEN))
        labels.setCurrentText(cfg.get("groups_labels", RAISED))
        least.setRange(0, 50)
        least.setDecimals(1)
        least.setSuffix(" %")
        least.setValue(look["least"])
        for text, field in (("Font:", family), ("Text size:", size), ("Isotopes at the right:", labels),
                            ("Leave out below:", least)):
            form.addRow(text, field)
        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        done = dialog.exec()
        release_window(dialog)
        if done == QDialog.Accepted:
            self._set_look(groups_font="" if family.currentText() == APP_FONT else family.currentText(),
                           groups_text_size=size.value(), groups_labels=labels.currentText(),
                           groups_smallest_part=least.value())

    def _picture(self, times=3) -> QImage:
        """The whole table as a picture, *times* as large as on the screen."""
        size = self.table.whole_size()
        image = QImage(size * times, QImage.Format_ARGB32)
        painter = QPainter(image)
        painter.scale(times, times)
        self.table.draw_whole(painter)
        painter.end()
        return image

    def _copy_groups(self):
        """Copy the table as a picture."""
        if self.groups:
            QGuiApplication.clipboard().setImage(self._picture())
            self.status.setText("The table is copied as a picture")

    def _save_groups(self):
        """Ask for a file and save the table as a picture."""
        if not self.groups:
            return
        path, _kind = QFileDialog.getSaveFileName(self, "Save picture", "groups.png", "PNG (*.png);;PDF (*.pdf);;SVG (*.svg)")
        if path:
            self._write_picture(path)

    def _write_picture(self, path):
        """Save the table as PNG, or as PDF or SVG that can still be edited."""
        size, kind = self.table.whole_size(), path.lower().rsplit(".", 1)[-1]
        if kind not in ("pdf", "svg"):
            self._picture(4).save(path if kind == "png" else f"{path}.png")
            return
        if kind == "pdf":
            paper = QPdfWriter(path)
            paper.setResolution(96)
            paper.setPageSize(QPageSize(QSizeF(size) * 72 / 96, QPageSize.Point))
            paper.setPageMargins(QMarginsF(0, 0, 0, 0))
        else:
            paper = QSvgGenerator()
            paper.setFileName(path)
            paper.setSize(size)
            paper.setViewBox(QRect(QPoint(0, 0), size))
        painter = QPainter(paper)
        self.table.draw_whole(painter)
        painter.end()

    def _heading(self, text, small) -> QLabel:
        """A question above a chart, with what the chart shows in small letters."""
        label = QLabel()
        label.setObjectName("question")
        label.setIndent(0)
        label.setWordWrap(True)
        label.setTextFormat(Qt.RichText)
        label.setProperty("question", (text, small))
        self._write_heading(label)
        return label

    def _write_heading(self, label):
        """Write a heading in the colours of the window."""
        text, small = label.property("question")
        label.setText(f"<b>{text}</b>&nbsp; <span style='color:{self._pal['text_muted']}; font-weight:400'>{small}</span>")

    def _look(self) -> dict:
        """The colours of the window and the settings of this tab, for all that is painted in it."""
        cfg = self.node.config
        return {**self._pal, "bars": "#5b626a" if self._dark else "#c3cad2", "track": self._pal["surface"],
                "card": self._pal["plot_bg"], "family": cfg.get("groups_font", ""),
                "size": int(cfg.get("groups_text_size", PLAIN_SIZE)), "elements": int(cfg.get("groups_elements", ELEMENTS)),
                "least": float(cfg.get("groups_smallest_part", SMALLEST_PART)),
                "written": WRITTEN.get(cfg.get("groups_labels"), WRITTEN[RAISED]),
                "samples": self._sample_colors() if cfg.get("cluster_color_by") == "Sample" else {}}

    def _sample_colors(self) -> dict:
        """The colour of each sample, as in the other figures."""
        names = (self.node.input_data or {}).get("sample_names") or []
        return {str(name): get_sample_color(name, place, self.node.config) for place, name in enumerate(names)}

    def _color_groups(self):
        """Bring the table and the charts into the colours of the app."""
        look = self._look()
        self.table.painter_of_cells.palette = look
        for chart in (self.sample_chart, self.element_chart, self.size_chart):
            chart.palette_ = look
            chart.update()
        for label in self.side.findChildren(QLabel, "question"):
            self._write_heading(label)
        self._write_sizes()
        if self.groups:
            self._draw_overview()

    def _write_sizes(self):
        """Give the labels the chosen font."""
        look = self._look()
        for label, size in ((self.summary_label, 14), (self.group_said, 13), (self.group_title, 13),
                            *((one, 13) for one in self.side.findChildren(QLabel, "question"))):
            font = text_font(look, size)
            label.setStyleSheet(f"font-size: {font.pixelSize()}px; font-family: '{font.family()}';")
        font = text_font(look, 12)
        self.table.horizontalHeader().setStyleSheet(
            f"QHeaderView::section {{ font-size: {font.pixelSize()}px; font-family: '{font.family()}'; }}")

    def _algorithm(self) -> str:
        """The method whose groups are shown, and sent to the next nodes."""
        return self.ov_algo.currentText()

    def _draw_overview(self, *_):
        """Fill the table with the groups of the shown method."""
        name = self._algorithm()
        if name not in self.characterisation or name not in self.final_results:
            return
        labels = np.asarray(self.final_results[name]["labels"])
        chosen = self.table.chosen()
        self.groups = groups_of(self.characterisation[name], labels, self.fitter.samples, self._runs(),
                                self.given_names.get(name))
        isotopes = sort_elements_by_mass(list(self._elements_cache or []))
        self.table.show_groups(self.groups, isotope_colors(isotopes, self.node.input_data, self.node.config),
                               {group.cluster: cluster_color(group.cluster, self.node.config) for group in self.groups})
        self.halves.show()
        self.waiting.hide()
        self._show_summary()
        if self.table.choose(chosen.cluster if chosen else -1):
            self._show_group()
        self._show_stability()

    def _runs(self):
        """The run of each clustered particle, or None when the node has no particles."""
        particles = (self.node.input_data or {}).get("particle_data") or []
        if self.fitter.samples is None or not len(particles) or self.fitter.rows is None:
            return None
        rows = np.asarray(self.fitter.rows, dtype=np.int64)
        if rows.size and rows.max() >= len(particles):
            return None
        mine = take_particles(particles, rows)
        return np.array([str(run or sample) for run, sample in zip(
            particle_values(mine, "original_sample"), particle_values(mine, "source_sample", "Sample"))])

    def _show_summary(self):
        labels = np.asarray(self.final_results[self._algorithm()]["labels"])
        first, rest = summary(self.groups, len(labels), int(np.count_nonzero(labels < 0)))
        self.summary_label.setText(f"<b>{first}</b> {rest}")

    def _show_group(self):
        """Show what is known about the chosen group at the right."""
        group = self.table.chosen()
        if group is None:
            return
        muted = self._pal["text_muted"]
        self.group_title.setText(
            f"<span style='font-size:{text_font(self._look(), 20).pixelSize()}px; font-weight:700'>{escape(group.name)}</span>&nbsp;&nbsp;"
            f"<span style='color:{muted}'>cluster {group.cluster + 1}, {group.count:,} particles</span>")
        self.group_said.setText(group.said)
        self.group_said.setVisible(bool(group.said))
        several = bool(group.in_samples)
        repeated = max((len(values) for values in group.runs.values()), default=0) >= 2
        self.sample_head.setProperty("question", (
            "Where is it?", "% of the particles of each sample" + (", a dot is one run" if repeated else "")))
        self._write_heading(self.sample_head)
        self.sample_head.setVisible(several)
        self.sample_chart.setVisible(several)
        self.sample_chart.show_group(group)
        self.element_chart.show_group(group)
        totals = self._totals(group.cluster)
        self.size_head.setVisible(totals is not None)
        self.size_chart.setVisible(totals is not None)
        if totals is not None:
            unit = self.node.config.get("data_type_display", "Counts")
            self.size_head.setProperty("question", ("How large are they?", f"all isotopes of a particle together, {unit[0].lower() + unit[1:]}"))
            self._write_heading(self.size_head)
            self.size_chart.show_sizes(*size_bins(totals))
        self.join_btn.setEnabled(len(self.groups) > 1)

    def _totals(self, cluster):
        """The sum of all isotopes in each particle of a cluster, or None when the matrix is not kept."""
        raw, labels = self.fitter.raw, np.asarray(self.final_results[self._algorithm()]["labels"])
        if raw is None or len(raw) != len(labels):
            return None
        return np.nan_to_num(np.asarray(raw)[labels == cluster]).sum(axis=1)

    def _rename_group(self):
        """Give the chosen group a name of the user; an empty one brings the elements back."""
        group = self.table.chosen()
        if group is None:
            return
        text, done = QInputDialog.getText(
            self, "Rename the group", "Name (leave it empty for the elements):", QLineEdit.Normal, group.name)
        if done:
            self._name_group(group.cluster, text)

    def _name_group(self, cluster, text):
        """Keep a name for a cluster, show it and send it on."""
        names = self.given_names.setdefault(self._algorithm(), {})
        names.pop(cluster, None)
        self.given_names[self._algorithm()] = names
        self._draw_overview()
        automatic = next((group.name for group in self.groups if group.cluster == cluster), "")
        if text.strip() and text.strip() != automatic:
            names[cluster] = text.strip()
            self._draw_overview()
        self._persist_results_to_node(self._shown_number)
        self._sync_live_tab()

    def _fill_join_menu(self):
        """List the groups that the chosen one can be joined with, those with the most common elements first."""
        menu, mine = self.join_btn.menu(), self.table.chosen()
        menu.clear()
        if mine is None:
            return
        held = dict(mine.found)

        def unlike(group):
            other = dict(group.found)
            return sum(abs(held.get(label, 0) - other.get(label, 0)) for label in {*held, *other})
        for group in sorted((one for one in self.groups if one is not mine), key=unlike):
            menu.addAction(f"{group.name}   {group.count:,}").triggered.connect(
                lambda _=False, other=group.cluster: self._join(mine.cluster, other))

    def _join(self, one, other):
        """Put two groups together, for the shown method; finding the groups again brings both back."""
        name = self._algorithm()
        result, before = self.final_results[name], np.asarray(self.final_results[name]["labels"])
        after = joined(before, one, other)
        new = {int(old): int(after[np.flatnonzero(before == old)[0]]) for old in np.unique(before) if old >= 0}
        self.given_names[name] = {new[old]: text for old, text in (self.given_names.get(name) or {}).items() if old != other}
        self.final_results[name] = {
            **{key: value for key, value in result.items() if key not in ("proba", "max_proba", "ambiguous")},
            "labels": after, "n_clusters": int(after.max()) + 1}
        self.cluster_stability = {}
        if name == "Hierarchical" and self._tree_info:
            self._tree_info = {**self._tree_info, "leaf_labels": [
                new.get(int(old), -1) for old in self._tree_info["leaf_labels"]]}
        self._characterise(self._elements_cache)
        self._draw_overview()
        self.table.choose(new[one])
        self._persist_results_to_node(self._shown_number)
        self._sync_live_tab()
        self.status.setText("Two groups are joined. Click ② Cluster to have both back.")
