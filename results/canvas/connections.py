"""The window in which the links of a node are changed."""

from PySide6.QtCore import QPointF
from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
)

from results.canvas.kinds import NODE_KINDS
from results.canvas.rules import nodes_after, nodes_before, problem_between
from results.canvas.selectors import TempPassThroughNode
from results.canvas.style import DS, dialog_style
from tools.theme import theme as _app_theme


class ManageConnectionsDialog(QDialog):
    """Right-click "Manage Connections" — one checkbox per current link on
    this node, checked = keep. Everything is staged locally and only
    applied to the scene graph on OK; Cancel touches nothing. "Create Temp
    Node" is the one exception — it's a distinct, deliberate compound
    action (add a node + rewire several links) and commits immediately
    rather than waiting for OK.
    """

    def __init__(self, scene, node, parent=None):
        super().__init__(parent)
        self.scene = scene
        self.node = node
        self.setWindowTitle(f"Manage Connections — {node.title}")
        self.setModal(True)
        self.resize(380, 420)
        self.setStyleSheet(dialog_style())
        _app_theme.themeChanged.connect(self._restyle_base)

        self._output_checks = {}   # WorkflowLink -> QCheckBox
        self._input_checks = {}    # WorkflowLink -> QCheckBox (multi-input only)
        self._single_input_disconnect = None  # QPushButton, if single-input
        self._single_input_link = None
        self._build()

    def _restyle_base(self):
        """Re-apply the dialog's base stylesheet after a theme switch."""
        self.setStyleSheet(dialog_style())

    def _current_output_links(self):
        return [lk for lk in self.scene.workflow_links
                if lk.source_node is self.node]

    def _current_input_links(self):
        return [lk for lk in self.scene.workflow_links
                if lk.sink_node is self.node]

    #: Representative node types probed to describe a Temp Node's current
    #: connectivity in plain language (see _temp_connectivity_summary).
    #: Throwaway instances only — never added to the scene.
    _DISPLAY_CANDIDATE_TYPES = [
        ("Batch Windows", "batch_sample_selector"),
        ("Sample Selector", "sample_selector"),
        ("Multi-Sample Selector", "multiple_sample_selector"),
        ("Particle Filter", "particle_filter"),
        ("Particle Classifier", "particle_classifier"),
        ("Visualization nodes", "histogram_plot"),
    ]

    def _temp_connectivity_summary(self):
        """Human-readable description of this Temp Node's current,
        dynamically-derived connectivity (see
        :mod:`results.canvas.rules`).

        Reflects what's ACTUALLY wired right now, not a fixed label
        recorded when the node was created — disconnecting either side
        changes what the other side can newly accept, and a temp with
        nothing connected at all is an unconstrained blank slate.

        Returns:
            str: Multi-line plain-text summary for display.
        """
        scene = self.scene
        up = nodes_before(scene.workflow_links, self.node)
        down = nodes_after(scene.workflow_links, self.node)
        if not up and not down:
            return ("Not connected to anything yet — a blank-slate temp "
                    "node accepts any input and any output.")
        lines = [
            "Input: " + (", ".join(sorted({p.title for p in up}))
                        if up else "not connected — input slot is open"),
            "Output: " + (", ".join(sorted({p.title for p in down}))
                         if down else "not connected to anything yet"),
        ]
        if up:
            compatible = []
            for label, ntype in self._DISPLAY_CANDIDATE_TYPES:
                factory = NODE_KINDS.get(ntype)
                if not factory:
                    continue
                probe = factory(None)
                if all(problem_between(u, probe) is None for u in up):
                    compatible.append(label)
            lines.append("A new output can be: "
                        + (", ".join(compatible) or "nothing, currently"))
            lines.append("Input slot is full — disconnect it to accept a "
                        "different source.")
        else:
            lines.append("A new output can be: anything, since nothing "
                        "feeds this temp yet.")
            lines.append("A new input can be: anything (input slot is open).")
        return "\n".join(lines)

    def _build(self):
        p = _app_theme.palette
        root = QVBoxLayout(self)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(10)

        title = QLabel(f"Manage Connections — {self.node.title}")
        title.setStyleSheet(
            f"font-size:14px; font-weight:700; color:{p.text_primary};")
        title.setWordWrap(True)
        root.addWidget(title)

        if self.node.node_type == "temp_pass_through":
            summary = QLabel(self._temp_connectivity_summary())
            summary.setWordWrap(True)
            summary.setStyleSheet(
                f"color:{p.text_secondary}; font-size:11.5px; "
                f"padding:8px; background:{p.accent_soft}; "
                f"border:1px solid {p.accent}; border-radius:6px;")
            root.addWidget(summary)

        if getattr(self.node, '_has_input', False):
            root.addWidget(self._section_label("Inputs"))
            in_links = self._current_input_links()
            if not in_links:
                root.addWidget(self._muted_label("Not connected"))
            elif getattr(self.node, 'supports_multi_input', False):
                row = QHBoxLayout()
                sel_btn = QPushButton("Select all inputs")
                sel_btn.clicked.connect(
                    lambda: self._toggle_all(self._input_checks))
                row.addWidget(sel_btn)
                row.addStretch()
                root.addLayout(row)
                for lk in in_links:
                    cb = QCheckBox(lk.source_node.title)
                    cb.setChecked(True)
                    self._input_checks[lk] = cb
                    root.addWidget(cb)
            else:
                lk = in_links[0]
                self._single_input_link = lk
                row = QHBoxLayout()
                row.addWidget(QLabel(f"Connected to {lk.source_node.title}"), 1)
                dbtn = QPushButton("Disconnect")
                dbtn.setCheckable(True)
                dbtn.toggled.connect(
                    lambda checked, b=dbtn: b.setText(
                        "Will disconnect on OK" if checked else "Disconnect"))
                row.addWidget(dbtn)
                self._single_input_disconnect = dbtn
                root.addLayout(row)

        if getattr(self.node, '_has_output', False):
            root.addWidget(self._section_label("Outputs"))
            out_links = self._current_output_links()
            if not out_links:
                root.addWidget(self._muted_label("Not connected to anything"))
            else:
                row = QHBoxLayout()
                sel_btn = QPushButton("Select all outputs")
                sel_btn.clicked.connect(
                    lambda: self._toggle_all(self._output_checks))
                row.addWidget(sel_btn)
                row.addStretch()
                # No "Create Temp Node" on a temp node itself — chaining pure
                # relays (temp → temp) adds no capability and only costs
                # performance, so temp-of-temp is disallowed by construction.
                if self.node.node_type != "temp_pass_through":
                    temp_btn = QPushButton("Create Temp Node")
                    temp_btn.setToolTip(
                        "Inserts a new pass-through node between here and the "
                        "checked outputs, right now — this doesn't wait for OK.")
                    temp_btn.clicked.connect(self._create_temp_node)
                    row.addWidget(temp_btn)
                root.addLayout(row)
                for lk in out_links:
                    cb = QCheckBox(lk.sink_node.title)
                    cb.setChecked(True)
                    self._output_checks[lk] = cb
                    root.addWidget(cb)

        hint = QLabel(
            "Checked = stays connected. Uncheck a row and press OK to "
            "disconnect it.")
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color:{p.text_muted}; font-size:11px;")
        root.addWidget(hint)
        root.addStretch()

        bb = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        bb.accepted.connect(self._apply_and_accept)
        bb.rejected.connect(self.reject)
        root.addWidget(bb)

    @staticmethod
    def _section_label(text):
        p = _app_theme.palette
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"font-size:12px; font-weight:700; color:{p.text_secondary}; "
            f"margin-top:6px;")
        return lbl

    @staticmethod
    def _muted_label(text):
        p = _app_theme.palette
        lbl = QLabel(text)
        lbl.setStyleSheet(
            f"color:{p.text_muted}; font-size:12px; font-style:italic;")
        return lbl

    def _toggle_all(self, checks):
        if not checks:
            return
        all_checked = all(cb.isChecked() for cb in checks.values())
        for cb in checks.values():
            cb.setChecked(not all_checked)

    def _create_temp_node(self):
        """Insert a TempPassThroughNode between this node and the checked
        outputs. Commits immediately (see class docstring) and closes the
        dialog, since the graph shape just changed underneath it.
        """
        selected = [lk for lk, cb in self._output_checks.items()
                   if cb.isChecked()
                   and lk.sink_node.node_type != "temp_pass_through"]
        if not selected:
            return
        pos = self.node.position + QPointF(DS.NODE_W + 60, 0)
        parent_window = (getattr(self.node, 'parent_window', None)
                         or getattr(self.scene, 'parent_window', None))
        temp = TempPassThroughNode(parent_window)
        # No family/type is pinned on the temp itself: a fresh temp with
        # nothing wired to it yet is a blank slate, so this very first link
        # (source -> temp) is always allowed regardless of what family the
        # source is (see results.canvas.rules). The
        # temp's effective connectivity is derived dynamically from there on.
        self.scene.add_node(temp, pos)
        src_ch = selected[0].source_channel

        # Rewire with data flow suppressed: a single-input sink must lose its
        # direct link before it can take the temp's (cardinality), and the
        # brief orphan state would otherwise clear+blank the sink. One push
        # through the temp at the end repopulates every sink exactly once.
        with self.scene.data_held():
            src_to_temp = self.scene.add_link(self.node, src_ch, temp, "input")
            if src_to_temp is None:
                # Couldn't wire the source into the temp — abort without ever
                # deleting a direct link (never remove a connection before its
                # replacement is confirmed in place).
                ni = self.scene.node_items.get(temp)
                if ni:
                    self.scene.delete_node(ni)
                return
            for lk in selected:
                sink_node, sink_ch = lk.sink_node, lk.sink_channel
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
                if self.scene.add_link(
                        temp, "output", sink_node, sink_ch) is None:
                    # Replacement failed — put the direct link back so this
                    # sink isn't left orphaned.
                    self.scene.add_link(self.node, src_ch, sink_node, sink_ch)
        # Push the source's data through the temp to every sink, once.
        if src_to_temp is not None:
            self.scene.send_over(src_to_temp)
        self.accept()

    def _apply_and_accept(self):
        for lk, cb in self._output_checks.items():
            if not cb.isChecked():
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
        for lk, cb in self._input_checks.items():
            if not cb.isChecked():
                li = self.scene.link_items.get(lk)
                if li:
                    self.scene.delete_link(li)
        if (self._single_input_disconnect is not None
                and self._single_input_disconnect.isChecked()
                and self._single_input_link is not None):
            li = self.scene.link_items.get(self._single_input_link)
            if li:
                self.scene.delete_link(li)
        self.accept()
