"""Particle Classifier canvas node.

Stage 2 (canvas registration, hard-blocked connectivity restrictions, node
registry entries, minimal placeholder node item) and Stage 3 (real
definition storage + the configuration dialog from
``tools/particle_classifier_dialog.py``) per
the particle classifier design notes §14. Output relabeling (§7) is
still Stage 4 — ``get_output_data`` still passes upstream data through
unmodified.

Connectivity (design §2):
    Upstream:   Particle Filter, Single Sample, Multiple Sample only.
    Downstream: any Visualization-category node except AI Data Assistant
                (permanently excluded). WIP_EXCLUDED_DOWNSTREAM_TYPES was
                emptied 2026-08-24 -- connectivity is unblocked for every
                Visualization node, even though the classifier->viz
                plotting-correctness redesign that would make several of
                them scientifically meaningful is hibernated, not done
                (see the classifier review notes' "Classifier -> viz plotting
                correctness" section).
Invalid link attempts must be hard-blocked at the canvas level (the link
cannot be drawn) with an explicit error dialog — see
``validate_classifier_link`` and its wiring into
``EnhancedCanvasScene.add_link`` in ``widget/canvas_widgets.py``.
"""

from __future__ import annotations

import uuid

from PySide6.QtCore import QObject, QPointF, QSettings, QTimer, Signal
from PySide6.QtWidgets import QCheckBox, QDialog, QMessageBox

from results.shared_plot_utils import release_window
import logging
_itk_log = logging.getLogger("IsotopeTrack.tools.particle_classifier_node")


def _ual():
    """Return the UserActionLogger, or None if logging isn't ready.

    Returns:
        object: The user action logger instance, or None.
    """
    try:
        from tools.logging_utils import logging_manager
        return logging_manager.get_user_action_logger()
    except Exception:
        _itk_log.exception("Handled exception in _ual")
        return None

NODE_TYPE = "particle_classifier"

#: Upstream node types this node accepts a link from (design §2).
ALLOWED_UPSTREAM_TYPES = frozenset({
    "particle_filter", "sample_selector", "multiple_sample_selector",
})

#: Downstream node types temporarily excluded because classifier -> this
#: chart is not yet scientifically meaningful. Emptied 2026-08-24 per user
#: decision: connectivity is unblocked for experimentation even though the
#: underlying plotting-correctness work (the classifier collapses each
#: particle's composition to one bucket-label key, which breaks any node
#: that needs 2+ within-particle composition values at once, or that does
#: its own grouping/aggregation that conflicts with classifier buckets) is
#: hibernated, not resolved -- see the classifier review notes' "Classifier -> viz
#: plotting correctness" section for the full investigation (which node
#: types are actually affected, how, and the proposed fix shape) and
#: the classifier issue notes, #7-#10 for the original issue history. Kept as an
#: empty frozenset (not deleted) so EXCLUDED_DOWNSTREAM_TYPES and the
#: canvas refusal-message branch that checks membership in this set both
#: keep working, and so a real WIP exclusion can be added back here if a
#: specific node type needs one again.
WIP_EXCLUDED_DOWNSTREAM_TYPES = frozenset()

#: Downstream node types explicitly excluded even though they are
#: Visualization-category (design §2, §12). AI Data Assistant is excluded
#: for an unrelated, non-WIP reason (feeding classifier-relabeled particles
#: into a general-purpose LLM assistant isn't a supported use case), so it's
#: kept out of WIP_EXCLUDED_DOWNSTREAM_TYPES and given its own refusal
#: message in validate_classifier_link.
EXCLUDED_DOWNSTREAM_TYPES = WIP_EXCLUDED_DOWNSTREAM_TYPES | frozenset({
    "ai_assistant",
})


def is_allowed_upstream(node_type: str) -> bool:
    """Whether a node type may feed data into a Particle Classifier node.

    Note: a Temp Node is intentionally NOT special-cased here. Its
    connectivity is resolved dynamically, in
    ``EnhancedCanvasScene._direct_link_allowed``/``_temp_real_peers``
    (widget/canvas_widgets.py) — a temp defers to whatever real node is
    currently wired on its other side (or imposes no constraint at all if
    that side is empty), rather than being unconditionally transparent
    here. That is what makes ``classifier -> temp -> classifier`` correctly
    rejected while ``filter -> temp -> classifier`` is correctly allowed.

    Args:
        node_type (str): The candidate upstream node's ``node_type`` string.

    Returns:
        bool: True if the connection is permitted.
    """
    return node_type in ALLOWED_UPSTREAM_TYPES


def is_allowed_downstream(node_type: str, viz_node_types) -> bool:
    """Whether a node type may receive data from a Particle Classifier node.

    Note: see is_allowed_upstream's docstring — a Temp Node is deliberately
    not special-cased here either, for the same reason.

    Args:
        node_type (str): The candidate downstream node's ``node_type``
            string.
        viz_node_types (Iterable[str]): The full set of Visualization-
            category node type strings known to the canvas (the category
            boundary is defined by palette placement, not a runtime field
            on the node class — see design §2/Stage-2 research notes).

    Returns:
        bool: True if the connection is permitted.
    """
    if node_type in EXCLUDED_DOWNSTREAM_TYPES:
        return False
    return node_type in viz_node_types


#: Default neutral-gray color for the "Unclassified" bucket (design §6).
DEFAULT_UNCLASSIFIED_COLOR = "#9CA3AF"


def new_definition_id():
    """Generate a fresh, stable identity for a classifier definition.

    Returns:
        str: A UUID4 hex string.
    """
    return uuid.uuid4().hex


#: QSettings key gating the one-time onboarding modal (design §10). Same
#: app-wide QSettings store used elsewhere for "don't show again" prompts
#: (e.g. tools/dilution_utils.py's "hide_dilution_prompt") -- persists
#: across sessions and projects, keyed by org+app, not by project file.
_HIDE_ONBOARDING_SETTING = "hide_particle_classifier_onboarding"

#: Explains the node's nature and how to use it (design §10/§3/§8), shared
#: verbatim between the one-time onboarding modal (shown on first drag onto
#: the canvas -- see maybe_show_classifier_onboarding) and the configuration
#: dialog's persistent Help button (ParticleClassifierDialog._show_help),
#: so a user who dismissed onboarding can always get the same explanation
#: back later.
CLASSIFIER_HELP_HTML = (
    "<b>What this node does</b><br>"
    "Classifies particles into named buckets based on which isotopes "
    "they contain, then relabels them for every node downstream (charts, "
    "stats, etc.) exactly as if they were another isotope.<br><br>"
    "<b>How to use it</b><br>"
    "Connect a Particle Filter or a Sample node upstream, then "
    "double-click to configure. Pick a sample on the left, define one or "
    "more classification rules for it on the right, then use "
    "<i>Apply to Current Sample</i> or <i>Apply to Selected Samples</i> "
    "to save your changes (or copy the same rules onto other samples).<br><br>"
    "<b>Expression syntax</b><br>"
    "&bull; <code>+</code> = AND (e.g. <code>60Ni+107Ag</code>)<br>"
    "&bull; <code>[a, b]</code> = OR across branches<br>"
    "&bull; <code>{a; b}</code> = one-hot XOR (exactly one branch)<br>"
    "&bull; <code>!(a)</code> = NOT<br>"
    "&bull; Isotopes are written mass-first, correctly cased: "
    "<code>60Ni</code>, <code>208Pb</code><br><br>"
    "<b>Exact vs. Partial match</b><br>"
    "Partial: the formula must hold true using only the isotopes it "
    "references; other isotopes on the particle are ignored.<br>"
    "Exact: same, plus the particle may contain nothing outside the "
    "formula's own isotopes.<br><br>"
    "<b>Groups</b><br>"
    "Give two definitions the same group name to pool their matches into "
    "one shared, colored bucket. Group names and colors are shared across "
    "every sample on this node -- the same group name always means the "
    "same color everywhere.<br><br>"
    "<b>Overlapping definitions</b><br>"
    "If a particle can match more than one definition, choose "
    "<i>Allow double-counting</i> (the particle is counted once per "
    "matching definition) or <i>Priority ordering</i> (only the "
    "highest-priority match wins) under Overlapping Definitions.<br><br>"
    "<b>Unmatched particles</b><br>"
    "Particles matching no definition go to the Unclassified bucket, are "
    "discarded, or pass through unchanged -- your choice under Unmatched "
    "Particles."
)


def maybe_show_classifier_onboarding(parent_window):
    """Show the one-time onboarding modal the first time this node type is
    dragged onto the canvas (design §10).

    Gated by a QSettings flag (see _HIDE_ONBOARDING_SETTING), not any
    per-node-instance state, since the point is "has this USER ever seen
    this explanation," not "does this particular node instance need it" --
    matches the existing app-wide "don't show again" pattern (see
    tools/dilution_utils.py's maybe_prompt_dilution). Must only be called
    from the fresh-drag-onto-canvas code path (widget/canvas_widgets.py's
    EnhancedCanvasView.dropEvent), never from project-load deserialization
    or node duplication -- both of those recreate an EXISTING node the
    user has already configured before, not a first encounter.

    Args:
        parent_window: Parent widget for the modal (may be None).
    """
    settings = QSettings("IsotopeTrack", "IsotopeTrack")
    if settings.value(_HIDE_ONBOARDING_SETTING, False, type=bool):
        return
    box = QMessageBox(parent_window)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle("Particle Classifier")
    box.setText(CLASSIFIER_HELP_HTML)
    dont_show = QCheckBox("Don't show this again")
    box.setCheckBox(dont_show)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.exec()
    release_window(box)
    if dont_show.isChecked():
        settings.setValue(_HIDE_ONBOARDING_SETTING, True)


class ParticleClassifierNode(QObject):
    """Particle Classifier workflow node.

    Duck-types the attributes ``WorkflowNode``/``NodeItem`` expect, matching
    the pattern used by :class:`tools.particle_filter.ParticleFilterNode`.

    Holds the node-wide state edited by ``ParticleClassifierDialog``
    (``tools/particle_classifier_dialog.py``):

    - ``definitions``: one flat, priority-ordered list of definition dicts,
      each scoped to exactly one sample (design §4). Shape::

          {
              'id': str,                     # stable identity, see new_definition_id()
              'target_sample': str,          # sample name this definition is scoped to
              'expression_text': str,        # raw user text, re-parsed on load
              'match_mode': 'partial' | 'exact',
              'group_name': str | None,      # None = auto-named bucket of one
              'color': str | None,           # None = auto-derived from group/palette
          }

      List order *is* the priority order (index 0 = highest priority).
    - ``groups``: ``{group_name: color_hex}`` registry (design §4).
    - ``overlap_mode``: ``'double_count'`` (default) or ``'priority'`` — a
      single node-wide choice, not per-pair (design §5).
    - ``unmatched_mode``: ``'unclassified'`` (default), ``'discard'``, or
      ``'passthrough'`` (design §6).
    - ``unclassified_color``: overridable color for the Unclassified bucket.
    - ``selected_sources``: ``None`` (all connected samples included) or a
      list of sample names — same convention as
      :attr:`tools.particle_filter.ParticleFilterNode.selected_sources`.

    Output relabeling (design §7) is Stage 4 — ``get_output_data`` still
    passes upstream data through unmodified.
    """

    position_changed = Signal(object)
    configuration_changed = Signal()

    def __init__(self, parent_window=None):
        super().__init__()
        self.title = "Particle Classifier"
        self.node_type = NODE_TYPE
        self.parent_window = parent_window
        self.position = QPointF(0, 0)
        self._has_input = True
        self._has_output = True
        self.input_channels = ["input"]
        self.output_channels = ["output"]
        # Like the Particle Filter, this node walks every incoming link
        # itself (get_output_data / _combined_upstream_dict keeps 2+ sources
        # as distinct samples) rather than reading a single overwritable
        # input slot, so more than one upstream is safe. Opt in to the
        # scene's multi-input rule (EnhancedCanvasScene.add_link cardinality
        # check) so the 2nd+ input link isn't rejected.
        self.supports_multi_input = True
        self.input_data = None
        self.scene_ref = None

        self.definitions = []
        #: ``{group_name: color}`` -- deliberately GLOBAL, shared across
        #: every sample: a group name means "this substance," and every
        #: definition assigned to it (on any sample) renders the same
        #: color everywhere, including downstream in the graphs. This was
        #: briefly made per-sample-scoped, but reverted: (1) downstream viz
        #: color-seeding is fundamentally keyed by label TEXT alone with no
        #: sample dimension, so per-sample-divergent colors could never
        #: actually render distinctly in a chart anyway -- they'd just look
        #: like a bug (the "wrong" sample's color winning); (2) the user
        #: explicitly wants same-named groups to always match across
        #: samples for consistency, since divergent colors for the same
        #: substance name is not a use case anyone wants. If two samples'
        #: definitions need visually distinct colors, give them distinct
        #: group names.
        self.groups = {}
        self.overlap_mode = 'double_count'
        self.unmatched_mode = 'unclassified'
        self.unclassified_color = DEFAULT_UNCLASSIFIED_COLOR
        self.selected_sources = None
        #: {group_name: "keep" | "drop_mfc"} for every multi-definition
        #: group (design §5/§7 ambiguity — see
        #: tools/particle_classifier_relabel.py's module docstring),
        #: chosen via the dialog's group-pooling warning modal.
        self.group_pooling_policies = {}
        #: Set by the dialog on Accept: True when any definition currently
        #: has a stale isotope reference. Drives the node icon's warning
        #: badge (see build_particle_classifier_node_item).
        self._has_unresolved_issues = False
        #: Confound pairs the user has permanently dismissed via the
        #: aggregate confound-warning dialog's per-pair "don't warn me
        #: again" checkbox (design §5), so reopening this node's dialog
        #: doesn't re-warn about them. See
        #: ParticleClassifierDialog._confound_pair_key /
        #: get_confound_dismissals.
        self.confound_dismissals = []
        #: Sample names actually feeding this node right now, refreshed on
        #: every process_data() call. Mirrors
        #: tools.particle_filter.ParticleFilterNode._incoming_names: when a
        #: node is duplicated or its upstream link is swapped to a
        #: different source, self.definitions may still contain entries
        #: whose target_sample belonged to the OLD connection and no
        #: longer exists anywhere in the new one. Those entries are kept
        #: (never silently deleted — the user may reconnect the original
        #: source later) but must not count toward "is this node actually
        #: configured" displays (summary_text(), the node icon's badge)
        #: — see the same reasoning in ParticleFilterNode.is_active().
        self._incoming_names = []

    def set_position(self, pos):
        """Update the node position and notify the canvas item."""
        if self.position != pos:
            self.position = pos
            self.position_changed.emit(pos)

    def process_data(self, input_data):
        """Receive pushed single-link upstream data."""
        self.input_data = input_data
        self._recompute_incoming_names(input_data)
        self.configuration_changed.emit()

    def _recompute_incoming_names(self, input_data):
        """Refresh the effective sample names currently feeding this node.

        Every input sample stays DISTINCT — the classifier is not a sample
        manager and never pools its inputs. :func:`normalize_sources` gives
        one entry per incoming sample across all input links, disambiguating
        any repeated name with a ``" (N)"`` suffix. Drives
        _active_definitions / the node badge, so it must agree with what
        :meth:`get_output_data` actually emits.
        """
        from tools.particle_filter import normalize_sources
        try:
            upstreams = self._pull_upstream_all()
            self._incoming_names = [
                s['name'] for s in normalize_sources(upstreams)]
        except Exception:
            _itk_log.exception("Handled exception in _recompute_incoming_names")
            self._incoming_names = []

    def _pull_upstream_all(self):
        """Fetch the upstream dict from every input link.

        Falls back to the last pushed data when the node is not (yet) part
        of a scene. Mirrors
        :meth:`tools.particle_filter.ParticleFilterNode._pull_upstream_all`.

        Returns:
            list: Non-None upstream data dicts.
        """
        out = []
        scene = self.scene_ref
        if scene is not None:
            try:
                for lk in getattr(scene, 'workflow_links', []):
                    if lk.sink_node is self:
                        out.append(lk.get_data())
            except Exception:
                _itk_log.exception("Handled exception in _pull_upstream_all")
        if not out and self.input_data is not None:
            out = [self.input_data]
        return [u for u in out if u]

    def _combined_upstream_dict(self):
        """Return the effective input dict for this node, keeping every
        incoming sample DISTINCT.

        The classifier is not a sample manager: it never pools or merges its
        inputs. A SINGLE input link is returned unchanged, so a lone
        Multiple-Sample node keeps its own per-sample structure (its subplots
        stay separate downstream) with full metadata fidelity. Two-or-more
        input links are combined into one ``multiple_sample_data`` stream in
        which every input sample remains its own sample — repeated names are
        disambiguated with a ``" (N)"`` suffix (see
        :func:`tools.particle_filter.normalize_sources`) rather than collapsed
        into a single "Combined" bucket. Per-sample ``data`` and
        ``concentration_meta`` are preserved via
        :func:`tools.particle_filter.build_multi_sample_dict`.

        Returns:
            dict | None: One upstream-style data dict, or None if nothing
                is connected.
        """
        upstreams = self._pull_upstream_all()
        if not upstreams:
            return None
        if len(upstreams) == 1:
            return upstreams[0]
        from tools.particle_filter import (
            normalize_sources, build_multi_sample_dict)
        try:
            sources = normalize_sources(upstreams)
        except Exception:
            _itk_log.exception("Handled exception in _combined_upstream_dict")
            return upstreams[0]
        if not sources:
            # Non-particle upstreams (shouldn't happen given connectivity
            # rules) -- don't guess, just pass the first through.
            return upstreams[0]
        return build_multi_sample_dict(sources, self.parent_window)

    def get_output_data(self):
        """Relabel every connected sample's particles per this node's
        classifier definitions (design §7) and hand the result downstream,
        preserving per-sample structure — a relabel-in-place operation on
        the composition, never a per-sample regroup.

        Every input sample stays distinct: two-or-more input links are
        combined into one multi-sample stream in which each incoming sample
        keeps its own identity (repeated names disambiguated with " (N)" —
        see :meth:`_combined_upstream_dict`); a single input link keeps its
        own (possibly multi-) sample structure unchanged. This never touches
        ``concentration_meta``, diameter fields, or any other non-composition
        metadata (design §2, §7) — only ``particle_data`` changes.

        Returns:
            dict | None: The relabeled output dict, or None if unconnected
                or no sample survives the ``selected_sources``/unmatched-
                mode filtering.
        """
        from tools.particle_filter import normalize_sources
        from tools.particle_classifier_relabel import (
            relabel_particles, suggested_label_colors, build_bucket_registry)

        data = self._combined_upstream_dict()
        if data is None:
            return None
        if data.get('type') not in ('sample_data', 'multiple_sample_data'):
            # Non-particle upstream types (shouldn't occur given the
            # canvas-level connectivity restriction, but stay defensive):
            # pass through unmodified rather than guessing.
            return data

        sources = normalize_sources([data])
        if self.selected_sources is not None:
            sources = [s for s in sources if s['name'] in self.selected_sources]
        if not sources:
            return None

        relabeled_by_sample = {}
        for s in sources:
            defs = self.definitions_for_sample(s['name'])
            relabeled_by_sample[s['name']] = relabel_particles(
                s['particles'], defs, self.groups, self.overlap_mode,
                self.unmatched_mode, self.unclassified_color,
                self.group_pooling_policies)

        label_colors = suggested_label_colors(
            self.definitions, self.groups, self.unmatched_mode,
            self.unclassified_color)

        # Dual-carry, dict level. ``selected_isotopes`` gets rewritten below
        # to name the synthetic bucket labels (design §7), which is right for
        # every node that treats a bucket as just another isotope -- but it
        # destroys the only record of the real upstream isotope vocabulary,
        # and several nodes build their axis/element PICKERS from it with no
        # particle-data fallback. Without this, a node rendering real
        # isotopes would offer only bucket names to choose between. Per-
        # particle raw composition (see relabel's RAW_KEY) is not enough --
        # the vocabulary is a dict-level concern.
        raw_registry = build_bucket_registry(
            self.definitions, self.groups, self.unmatched_mode,
            self.unclassified_color)
        raw_selected = data.get('selected_isotopes')

        if data.get('type') == 'sample_data':
            out = dict(data)
            particles = relabeled_by_sample.get(sources[0]['name'], [])
            out['particle_data'] = particles
            out['filtered_particles'] = len(particles)
            out['label_colors'] = label_colors
            out['_raw_selected_isotopes'] = raw_selected
            out['_classifier_registry'] = raw_registry
            out['_classifier_overlap_mode'] = self.overlap_mode
            out['selected_isotopes'] = self._output_selected_isotopes(
                particles, raw_selected, label_colors)
            return out

        # multiple_sample_data: preserve per-sample structure, only the
        # combined particle_data list (and its filtered count) changes.
        out = dict(data)
        combined = []
        for s in sources:
            combined.extend(relabeled_by_sample.get(s['name'], []))
        out['particle_data'] = combined
        out['filtered_particles'] = len(combined)
        out['sample_names'] = [s['name'] for s in sources]
        out['label_colors'] = label_colors
        out['_raw_selected_isotopes'] = raw_selected
        out['_classifier_registry'] = raw_registry
        out['_classifier_overlap_mode'] = self.overlap_mode
        out['selected_isotopes'] = self._output_selected_isotopes(
            combined, raw_selected, label_colors)
        return out

    @staticmethod
    def _output_selected_isotopes(particles, upstream_selected, label_colors):
        """Rebuild ``selected_isotopes`` to name the SYNTHETIC labels the
        relabeled particles now actually carry (design §7: downstream nodes
        should see a classifier bucket "exactly like another isotope").

        Without this, the output would still advertise the upstream's raw
        isotope labels (e.g. ``56Fe``) in ``selected_isotopes`` even though
        every particle's composition dict has been relabeled to bucket
        names (e.g. ``IronOre``). Downstream nodes that key off
        ``selected_isotopes`` first rather than discovering labels from the
        particle data itself (e.g. Concentration Comparison / Correlation
        Matrix / Network Diagram via their ``_get_elements``) would then
        look up isotope names that no longer exist in the particles and
        find nothing.

        Labels are taken from the particles themselves (first-appearance
        order), so this stays correct for every unmatched-mode — including
        ``passthrough``, where unmatched particles keep their original raw
        isotope keys, which legitimately appear alongside the synthetic
        bucket labels. Each label reuses its matching upstream
        ``selected_isotopes`` entry when one exists (preserving any extra
        keys a passed-through raw isotope carried), otherwise a fresh
        ``{'label', 'color'}`` entry is synthesized.

        Args:
            particles (list): The relabeled output particle dicts.
            upstream_selected (list | None): The upstream's own
                ``selected_isotopes`` list, if any.
            label_colors (dict): ``{label: hex}`` for synthetic labels.

        Returns:
            list: ``[{'label': ..., ...}, ...]`` naming the labels the
                output particles actually carry.
        """
        upstream_by_label = {}
        for iso in (upstream_selected or []):
            lbl = iso.get('label') if isinstance(iso, dict) else str(iso)
            if lbl and lbl not in upstream_by_label:
                upstream_by_label[lbl] = iso

        out, seen = [], set()
        for p in particles:
            for label in (p.get('elements') or {}):
                if label in seen:
                    continue
                seen.add(label)
                if isinstance(upstream_by_label.get(label), dict):
                    out.append(dict(upstream_by_label[label]))
                else:
                    entry = {'label': label}
                    if label in label_colors:
                        entry['color'] = label_colors[label]
                    out.append(entry)
        return out

    def definitions_for_sample(self, sample_name):
        """List this node's definitions targeting one sample, in priority order.

        Args:
            sample_name (str): The sample name to filter by.

        Returns:
            list: Subset of :attr:`definitions` whose ``target_sample``
                matches, in the same relative (priority) order.
        """
        return [d for d in self.definitions
                if d.get('target_sample') == sample_name]

    def configure(self, parent_window):
        """Open the configuration dialog (double-click).

        Mirrors :meth:`tools.particle_filter.ParticleFilterNode.configure`'s
        pull-snapshot / open-dialog / read-back-on-accept shape.

        Returns:
            bool: True when the dialog was accepted.
        """
        from tools.particle_classifier_simple_dialog import SimpleClassifierDialog
        # Show the dialog the same effective samples get_output_data emits:
        # every input sample appears distinctly (repeated names disambiguated
        # with " (N)" — see _combined_upstream_dict), so the definitions the
        # user writes target the same sample names the relabel pass will use.
        combined = self._combined_upstream_dict()
        snapshots = [combined] if combined else []
        dlg = SimpleClassifierDialog(
            parent_window, snapshots, self.definitions, self.groups,
            self.overlap_mode, self.unmatched_mode, self.unclassified_color,
            self.selected_sources, self.group_pooling_policies,
            self.confound_dismissals)
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            self.definitions = dlg.get_definitions()
            self.groups = dlg.get_groups()
            self.overlap_mode = dlg.get_overlap_mode()
            self.unmatched_mode = dlg.get_unmatched_mode()
            self.unclassified_color = dlg.get_unclassified_color()
            self.selected_sources = dlg.get_selected_sources()
            self.group_pooling_policies = dlg.get_group_pooling_policies()
            self._has_unresolved_issues = dlg.get_has_unresolved_issues()
            self.confound_dismissals = dlg.get_confound_dismissals()
            self.configuration_changed.emit()
            ual = _ual()
            if ual:
                ual.log_action(
                    'DATA_OP',
                    f'Canvas node configured: {self.summary_text()}',
                    {'node': 'ParticleClassifier',
                     'num_definitions': len(self.definitions),
                     'num_groups': len(self.groups),
                     'overlap_mode': self.overlap_mode,
                     'unmatched_mode': self.unmatched_mode,
                     'selected_sources': self.selected_sources})
            return True
        return False

    def _active_definitions(self):
        """Definitions whose target_sample is actually connected right now.

        Excludes entries left over from a duplicate or a rewired upstream
        (their target_sample belongs to a connection that no longer
        exists) so they don't count toward "is this node configured"
        displays — mirrors
        :meth:`tools.particle_filter.ParticleFilterNode.is_active`. Never
        deletes anything from :attr:`definitions`; if the node is later
        reconnected back to a matching sample, those entries become active
        again automatically.

        Returns:
            list: Subset of :attr:`definitions`.
        """
        current = set(self._incoming_names)
        return [d for d in self.definitions if d.get('target_sample') in current]

    def summary_text(self):
        """Build the live summary shown under the node icon.

        Returns:
            str: e.g. "3 definitions", "No definitions" (including when
                every stored definition is left over from a duplicate/
                rewire and targets a sample that isn't connected anymore).
        """
        n = len(self._active_definitions())
        if n == 0:
            return "No definitions"
        return f"{n} definition" + ("s" if n != 1 else "")


def build_particle_classifier_node_item():
    """Create the ParticleClassifierNodeItem class bound to canvas widgets.

    Imported lazily so this module never imports ``widget.canvas_widgets``
    at module level, avoiding a circular import — same pattern as
    :func:`tools.particle_filter.build_particle_filter_node_item`.

    Returns:
        type: The ParticleClassifierNodeItem class.
    """
    from widget.canvas_widgets import NodeItem, DS
    from PySide6.QtWidgets import QGraphicsItem

    class ParticleClassifierNodeItem(NodeItem):
        """Tag icon node item for the Particle Classifier.

        Shows a live summary badge mirroring
        ``ParticleFilterNodeItem.paint``'s badge pattern
        (``tools/particle_filter.py``): a definition-count badge when
        healthy, a warning badge when any definition currently has a stale
        isotope reference or an unresolved contradiction.
        """

        def __init__(self, wf, pw=None):
            super().__init__(wf)
            self.parent_window = pw
            wf.configuration_changed.connect(self.update)
            # Coalescing timer for the downstream push. Every other
            # data-TRANSFORMING node item (the three sample selectors and
            # ParticleFilterNodeItem) connects configuration_changed to a
            # _trigger that forwards its recomputed output; only terminal
            # sinks (VizIconNodeItem, AIAssistantNodeItem) legitimately stop
            # at a repaint. This node used to stop at a repaint too, which
            # meant an upstream change reached the classifier and died there
            # -- a plot fed by it kept rendering the OLD sample set forever,
            # even after closing and reopening the figure, because the sink's
            # input_data was never replaced. See _schedule_downstream_push
            # for why this is debounced rather than a direct connection.
            self._push_timer = QTimer()
            self._push_timer.setSingleShot(True)
            self._push_timer.setInterval(0)
            self._push_timer.timeout.connect(self._push_downstream)
            wf.configuration_changed.connect(self._schedule_downstream_push)

        def _schedule_downstream_push(self):
            """Queue one downstream push for the end of this event-loop turn.

            Debounced and guarded rather than wired straight through, because
            a direct connection is what caused the project-load hang this
            class's ``configure_node`` docstring warns about:

            * ``scene._suppress_data_flow`` is set while a project's links are
              being restored and for the duration of ``flush_data_flow``. In
              both cases a single batched pass already recomputes every node
              exactly once, so pushing here would redo the whole chain per
              link -- the original hang.
            * A burst of ``configuration_changed`` emissions in one turn (a
              push plus a reconfigure, say) collapses into one recompute
              instead of one per emission, because the relabel is expensive.
            """
            s = self.scene()
            if s is None or getattr(s, '_suppress_data_flow', False):
                return
            self._push_timer.start()

        def _push_downstream(self):
            """Recompute this node's output and hand it to every sink.

            Cancels any queued push first, so a synchronous caller
            (``configure_node``) and the debounce timer cannot both run the
            relabel for the same change.
            """
            self._push_timer.stop()
            s = self.scene()
            if not s:
                return
            try:
                result = self.workflow_node.get_output_data()
            except Exception:
                _itk_log.exception(
                    "Handled exception in ParticleClassifierNodeItem._push_downstream")
                return
            for lk in s.workflow_links:
                if lk.source_node == self.workflow_node:
                    try:
                        if hasattr(lk.sink_node, "process_data"):
                            lk.sink_node.process_data(result)
                    except Exception:
                        _itk_log.exception(
                            "Handled exception in ParticleClassifierNodeItem._push_downstream")

        def itemChange(self, change, value):
            """Track scene membership so the node can pull data via its
            input links (needed for distinct multi-input — see
            ParticleClassifierNode._combined_upstream_dict). Mirrors
            ParticleFilterNodeItem.itemChange; without this the node's
            scene_ref stays None and only the last-pushed input survives.

            Returns:
                object: Result of the base implementation.
            """
            if change == QGraphicsItem.ItemSceneHasChanged:
                self.workflow_node.scene_ref = value
            return super().itemChange(change, value)

        def paint(self, painter, option, widget=None):
            wf = self.workflow_node
            n = len(wf._active_definitions())
            if getattr(wf, '_has_unresolved_issues', False):
                badge, bc = "⚠", DS.WARNING
            elif n:
                badge, bc = str(n), DS.SUCCESS
            else:
                badge, bc = "", None
            self.paint_icon_node(
                painter, (DS.INDIGO, "#4F46E5"),
                "fa6s.tags", "Classifier",
                badge, bc,
            )

        def configure_node(self):
            """Open the classifier configuration dialog (double-click).

            On Accept, pushes freshly relabeled output to every currently
            connected sink so an already-open downstream viz figure
            reflects the new configuration immediately, instead of only on
            its next unrelated redraw (design §7 "stale plot" fix).

            Pushes SYNCHRONOUSLY rather than leaving it to the debounced
            timer, so the new configuration is on screen the instant the
            dialog closes. ``_push_downstream`` cancels the queued push, so
            the relabel still runs only once even though ``configure()``
            also emits ``configuration_changed``.

            Historical note: this synchronous push used to be the ONLY way
            output ever reached a sink, because ``configuration_changed``
            was deliberately left unconnected after a direct connection
            caused a project-load hang. That left the classifier as the one
            transforming node in the app that never propagated an upstream
            change, so a downstream plot silently kept rendering a stale
            sample set (reported 2026-08-31: 4 samples -> 3 upstream, plot
            stuck on 4 even after being closed and reopened). The connection
            is back, with the load path guarded — see
            ``_schedule_downstream_push``.
            """
            if not self.parent_window:
                return
            if not self.workflow_node.configure(self.parent_window):
                return
            self._push_downstream()

    return ParticleClassifierNodeItem
