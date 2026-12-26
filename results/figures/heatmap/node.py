"""The Heatmap node of the canvas."""

from results import classifier_view
from results.figures.base.node import FigureNode
from results.figures.base.particles import by_sample, is_multi
from results.figures.base.per_ml import per_ml_factor
from results.figures.base.quantities import field_of
from results.figures.heatmap import data


class HeatmapPlotNode(FigureNode):
    """Shows what the particles of each combination of isotopes hold."""

    node_type = "heatmap_plot"
    title = "Element Heatmap"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG
    ARITY = classifier_view.ARITY_HEATMAP

    # ── The classifier before the node ─────────────────────────────────

    def classifier_denominator(self):
        """Which particles of a group count in a cell, a ``classifier_view.DENOMINATOR_…``."""
        return classifier_view.effective_denominator(self.config, self.input_data)

    def panel_groups(self):
        """The groups that can have a heatmap of their own, in the order of the classifier."""
        return list(classifier_view.bucket_registry(self.input_data).keys())

    def panel_group(self):
        """The group that is shown for every sample, or None without groups.

        A group that does not exist any more is replaced by the first one.
        """
        groups = self.panel_groups()
        chosen = self.config.get(data.PANEL_GROUP_CONFIG_KEY)
        return chosen if chosen in groups else next(iter(groups), None)

    # ── What the figure shows ──────────────────────────────────────────

    def extract_plot_data(self):
        """The rows of the sample, or of each sample.

        Returns:
            dict | None: The rows, for several samples by their name; see
            :mod:`~results.figures.heatmap.data`. None without particles, and
            when every group has a heatmap of its own, see
            :meth:`extract_panel_data`.
        """
        role = self.classifier_role()
        if role == classifier_view.ROLE_FACET:
            return None
        make = self._group_rows if role == classifier_view.ROLE_SERIES else data.combination_rows
        found = {name: make(particles, field_of(self.config), per_ml_factor(self.input_data, name))
                 for name, particles in by_sample(self.input_data).items()}
        found = {name: rows for name, rows in found.items() if rows}
        return (found if is_multi(self.input_data) else next(iter(found.values()), None)) or None

    def extract_panel_data(self):
        """The rows of every group of the classifier, from the particles of the group.

        Returns:
            dict | None: Group → its rows, for several samples by their name. A
            sample without particles in a group is left out.
        """
        if not classifier_view.is_classifier_stream(self.input_data):
            return None
        found, several = {}, is_multi(self.input_data)
        for name, particles in by_sample(self.input_data).items():
            groups = classifier_view.particles_by_bucket(particles, include_unclassified=True)
            for group, members in groups.items():
                if group is None or not members:
                    continue
                rows = data.combination_rows(members, field_of(self.config), per_ml_factor(self.input_data, name))
                if rows and several:
                    found.setdefault(group, {})[name] = rows
                elif rows:
                    found[group] = rows
        return found or None

    def _group_rows(self, particles, field, factor):
        """A row for each group of the classifier.

        Its name is that of the group, with the expression of the group when
        the user wants to see it.
        """
        rows = classifier_view.group_composition_rows(
            particles, field, self.classifier_scope(), self.classifier_denominator())
        return {self.panel_title(group): {**row, "pml": factor * row["particle_count"]} for group, row in rows.items()}

    def panel_title(self, group):
        """What a group is called in the figure."""
        if self.config.get("show_group_expression", False):
            return classifier_view.bucket_caption(self.input_data, group)
        return group
