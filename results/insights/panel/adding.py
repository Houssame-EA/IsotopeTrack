"""Adding the plot, the explained figure or the clustering of a finding to the canvas."""

from __future__ import annotations

import copy
import dataclasses
import logging

from PySide6.QtCore import QPointF

from core.model import isotopes_of
from results.figure_builder.core.limits import detection_limits
from results.figure_builder.core.massbias import node_reference
from results.insights import evidence as _evidence
from results.insights.canvas_nodes import (
    OneNode,
    checked_samples,
    find_batch_node,
    find_selector,
    node_labels,
    node_number,
    selector_nodes,
)
from results.insights.figures.build import about_all_samples, figure_for
from results.insights.figures.context import context_from
from results.insights.panel.describe import (
    OWN_SELECTOR_CATEGORIES,
    node_units,
    selection_units,
)
from results.insights.panel.placing import find_source_node, place_branch
from results.insights.replicates import user_group_map
from results.insights.scope import raw_pool
from results.insights.suggestion import Suggestion
from results.particle_reader import join_particles, keep_isotopes, particle_values

_itk_log = logging.getLogger("IsotopeTrack.results.insights")


def isotope_entries(parent_window, scene, labels) -> list[dict]:
    """Resolve element labels into the isotope records a selector expects.

    A selector node stores isotopes as dicts carrying ``symbol``, ``mass``
    and ``label``. Particle data only ever names the label, so the
    remaining fields are recovered from the isotopes the app has loaded. They
    matter because the configuration dialog matches on symbol and mass, and a
    record missing them would open blank.

    Args:
        parent_window: Main window exposing ``selected_isotopes``.
        scene: The canvas scene, checked for a batch node whose isotope list
            takes precedence.
        labels: Element labels to resolve, e.g. ``("56Fe", "55Mn")``.

    Returns:
        One record per resolved label, in the order given. Labels that cannot
        be matched are skipped, so an empty list means none resolved.
    """
    available = None
    for node in getattr(scene, "workflow_nodes", []):
        batch = getattr(node, "batch_available_isotopes", None)
        if batch:
            available = batch
            break
    if not available:
        available = getattr(parent_window, "selected_isotopes", None)
    if not isinstance(available, dict) or not available:
        return []

    by_label: dict[str, dict] = {}
    for isotope in isotopes_of(available):
        by_label.setdefault(isotope.name, {"symbol": isotope.element, "mass": isotope.mass,
                                           "label": isotope.name})
    return [by_label[l] for l in labels if l in by_label]


class AddingPart:
    """What happens when a finding is added: its selector, its plot or its explained figure on the canvas."""

    def _direct_node(self, s: Suggestion):
        """The selector node a card's plot connects straight to, or ``None``.

        When one numbered node is searched, its plots hang off that node and
        get exactly what it sends on. When everything is searched, they hang
        off the sample node that sends on what the finding needs, if there is
        one and only one (see :meth:`_sends_what_it_needs`). Findings about
        single replicates still get their own selector (see
        :data:`~results.insights.panel.describe.OWN_SELECTOR_CATEGORIES`).
        """
        scope = self._scope
        if scope is None or s.category in OWN_SELECTOR_CATEGORIES:
            return None
        if scope.origin == "node":
            return None if scope.blanks else find_selector(self._scene, scope.node_number)
        nodes = [node for node in selector_nodes(self._scene) if self._sends_what_it_needs(node, s)]
        return nodes[0] if len(nodes) == 1 else None

    def _sends_what_it_needs(self, node, s: Suggestion) -> bool:
        """Whether a sample node sends on the samples and isotopes of a finding.

        Args:
            node: A Single or Multi-Sample node.
            s: The finding.
        """
        checked = set(checked_samples(node))
        if not checked or checked & set(self._scope.blanks):
            return False
        if not checked >= {member for _label, members in selection_units(s, self._scope) for member in members}:
            return False
        labels = node_labels(node)
        return not labels or set(labels) >= set(s.elements)

    def _units_of(self, node):
        """The samples as a node sends them on: ``(label, members)`` pairs, one for each group that it puts together.

        A figure behind the node only knows these names. Replicates that Insights recognised by their names, but
        that the node keeps apart, are therefore samples of their own.
        """
        if self._scope.clusters:
            return node_units(self._scope)
        loaded = raw_pool(self._scene, self._pw, self._scope)
        names = [name for name in checked_samples(node) if len(loaded.get(name) or ())]
        together = user_group_map(OneNode(node), names)
        units: dict[str, list[str]] = {}
        for name in names:
            units.setdefault(together.get(name, name), []).append(name)
        return [(label, tuple(members)) for label, members in units.items()]

    def _add_figure(self, s: Suggestion):
        """Add the figure that walks through a finding, panels a to f with a legend.

        The figure is a Figure Builder node behind a selector holding the
        finding's samples with every element kept, because several panels
        compare particles with and without an element.

        Args:
            s: The finding.
        """
        direct = self._direct_node(s)
        if direct is None and about_all_samples(s) and not self._scope.clusters:
            s = dataclasses.replace(s, samples=(), sample_groups={})
        units = self._units_of(direct) if direct is not None else selection_units(s, self._scope)
        samples = [m for _label, members in units for m in members]
        pool = raw_pool(self._scene, self._pw, self._scope)
        sent = self._scope.labels or (node_labels(direct) if direct is not None else ())
        if direct is not None and sent:
            pool = {name: keep_isotopes(pool.get(name) or [], sent) for name in samples}
        particles = join_particles([pool.get(name) or [] for name in samples])
        labels = list(s.elements)
        for panel in (s.config or {}).get("panels") or []:
            for label in (panel.get("types") or {}).get("elements") or ():
                if label not in labels:
                    labels.append(label)
        try:
            table = _evidence.table_from(units, pool)
        except Exception:
            _itk_log.exception("[Insights] could not build the figure's particle table")
            table = None
        ctx = context_from(
            particles, labels,
            detection_limits(self._pw, samples, labels),
            multi_sample=len(units) > 1, groups=len(units), table=table,
            mass_bias=node_reference(self._scene))
        ctx.names = self._scope.short if self._scope is not None else {}
        if self._scope is not None and self._scope.clusters:
            ctx.clusters = True
            ctx.by_sample = len(set(map(str, particle_values(particles, "cluster_sample", "")))) > 1
            group_of = {m: g.name for g in self._scope.groups for m in g.members}
            ctx.focus = list(dict.fromkeys(group_of.get(m, m) for m in s.samples))
        spec = figure_for(s, ctx)
        if spec is None:
            self._flash_status("No figure is available for this finding")
            return
        self._add_suggestion(s, node_type="figure_builder", config=spec, narrow_elements=False)

    def _add_clustering(self, s: Suggestion):
        """Add a Clustering node over a particle-type finding's samples and elements.

        The node starts with its own default settings; Insights' types are
        shown in the card's figures, while the Clustering node is for
        exploring them with other methods and parameters.

        Args:
            s: A particle-type finding.
        """
        self._add_suggestion(s, node_type="clustering_plot", config={})

    def _add_suggestion(self, s: Suggestion, node_type: str | None = None,
                        config: dict | None = None, narrow_elements: bool = True):
        """Build the branch a suggestion describes and wire it into the canvas.

        A fresh sample selector is created holding only the samples where the
        finding held, and, when the finding names elements, only those
        elements. One sample gets a single selector; one replicate group gets a
        single selector summing its replicates; anything wider gets a
        multi-sample selector with replicates pooled into their groups. The
        plot node hangs off that selector, so the new branch shows exactly what
        the card describes.

        Args:
            s: The suggestion whose Add button was pressed.
            node_type: Node to add instead of the suggestion's own.
            config: Settings for that node instead of the suggestion's.
            narrow_elements: Keep only the finding's elements in the selector.
        """
        node_type = node_type or s.node_type
        config = s.config if config is None else config
        try:
            from results.canvas.kinds import NODE_KINDS
        except ImportError:
            _itk_log.exception("[Insights] Could not import NODE_KINDS")
            self._flash_status("Could not reach the node factory")
            return

        factory = NODE_KINDS.get(node_type)
        if factory is None:
            _itk_log.error(f"[Insights] Unknown node_type: {node_type}")
            self._flash_status(f"No node type '{node_type}'")
            return

        scene = self._scene
        plot_node = factory(self._pw)
        if config and isinstance(getattr(plot_node, "config", None), dict):
            plot_node.config.update(copy.deepcopy(config))

        direct = self._direct_node(s)
        if direct is not None:
            parked = QPointF(-1900, -1900)
            scene.add_node(plot_node, parked)
            scene.add_link(direct, "output", plot_node, "input")
            place_branch(scene, [plot_node], direct)
            self._flash_status(f"Added plot, connected to node {node_number(direct)}")
            return

        selector = self._build_scoped_selector(s, NODE_KINDS, narrow_elements)
        source = selector or find_source_node(scene)
        parked = QPointF(-1900, -1900)
        branch = [plot_node]
        anchor_node = source
        if selector is not None:
            scene.add_node(selector, parked)
            upstream = find_batch_node(scene)
            if upstream is not None:
                scene.add_link(upstream, "output", selector, "input")
            branch = [selector, plot_node]
            anchor_node = upstream

        scene.add_node(plot_node, parked)
        if source is not None and getattr(source, "_has_output", False):
            scene.add_link(source, "output", plot_node, "input")
        place_branch(scene, branch, anchor_node)

        if selector is not None:
            units = selection_units(s, self._scope)
            self._flash_status(
                f"Added selector ({len(units)} sample group{'s' if len(units) != 1 else ''}"
                + (f", {len(s.elements)} element{'s' if len(s.elements) != 1 else ''}"
                   if s.elements else "") + ") + plot"
            )

    def _build_scoped_selector(self, s: Suggestion, factories: dict,
                               narrow_elements: bool = True):
        """Create a sample selector holding only what the finding is about.

        Args:
            s: The suggestion being added.
            factories: The canvas node factory mapping.
            narrow_elements: Keep only the finding's elements; when false the
                selector keeps every element of the finding's samples.

        Returns:
            The configured selector node, or ``None`` when there is no scope or
            the selector type is unavailable.
        """
        units = selection_units(s, self._scope)
        if not units:
            return None

        entries = []
        if s.elements and narrow_elements:
            entries = isotope_entries(self._pw, self._scene, s.elements)
            if not entries:
                _itk_log.warning(
                    f"[Insights] could not resolve isotopes for {list(s.elements)}; "
                    "the selector keeps every element"
                )
                self._flash_status("Could not narrow the elements, so the selector keeps all of them")

        single = len(units) == 1
        node_type = "sample_selector" if single else "multiple_sample_selector"
        factory = factories.get(node_type)
        if factory is None:
            return None

        selector = factory(self._pw)
        selector.selected_isotopes = entries

        if single:
            label, members = units[0]
            selector.selected_sample = members[0]
            if len(members) > 1:
                selector.sum_replicates = True
                selector.replicate_samples = list(members)
        else:
            samples = [m for _label, members in units for m in members]
            selector.selected_samples = samples
            selector.sample_config = {
                m: {"included": True,
                    "sum_group": label if len(members) > 1 else "",
                    "custom_name": m}
                for label, members in units for m in members
            }

        title = getattr(selector, "title", None)
        if isinstance(title, str):
            where = units[0][0] if single else f"{len(units)} groups"
            what = (", ".join(s.elements[:3]) if s.elements and narrow_elements
                    else "all elements")
            selector.title = f"{where}: {what}"
        return selector
