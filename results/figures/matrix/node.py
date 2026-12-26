"""The Correlation Matrix node of the canvas."""

from results import classifier_view
from results.figures.base.node import FigureNode
from results.figures.base.particles import by_sample, is_multi, isotopes
from results.figures.base.quantities import field_of
from results.figures.matrix import data
from results.figures.pairs import correlate_columns, isotope_columns
from results.particle_reader import as_dicts
from results.utils_sort import sort_elements_by_mass


class CorrelationMatrixNode(FigureNode):
    """Correlates the isotopes of the particles with each other."""

    node_type = "correlation_matrix"
    title = "Corr. Matrix"
    DEFAULT_CONFIG = data.DEFAULT_CONFIG
    ARITY = classifier_view.ARITY_MATRIX

    # ── The classifier before the node ─────────────────────────────────

    def classifier_scope(self):
        """Which isotopes a group counts, a ``classifier_view.SCOPE_…``.

        It is all isotopes of the particle unless the user chose otherwise:
        the isotopes of a definition are often just one, which gives nothing
        to correlate.
        """
        if not classifier_view.is_classifier_stream(self.input_data):
            return classifier_view.SCOPE_DEFINITION
        chosen = (self.config or {}).get(classifier_view.SCOPE_CONFIG_KEY)
        if chosen in (classifier_view.SCOPE_DEFINITION, classifier_view.SCOPE_TOTAL_PARTICLE):
            return chosen
        return classifier_view.SCOPE_TOTAL_PARTICLE

    def panel_groups(self):
        """The groups that can have a matrix of their own."""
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
        """The matrix of the sample, or of each sample.

        Returns:
            dict | None: What :meth:`_matrix_of` gives, for several samples by
            their name. None without particles, and when every group has a
            matrix of its own, see :meth:`extract_panel_data`.
        """
        particles = (self.input_data or {}).get("particle_data")
        if not particles or self.classifier_role() == classifier_view.ROLE_FACET:
            return None
        if not is_multi(self.input_data):
            return self._matrix_of(particles)
        found = {}
        for name, mine in by_sample(self.input_data).items():
            if len(mine) >= data.effective_min_particles(self.config):
                matrix = self._matrix_of(mine)
                if matrix is not None:
                    found[name] = matrix
        return found or None

    def extract_panel_data(self):
        """A matrix for every group of the classifier, from the particles of the group.

        Returns:
            dict | None: Group → what :meth:`_correlated` gives, for several
            samples by their name. A group without anything to correlate is
            left out.
        """
        particles = (self.input_data or {}).get("particle_data")
        if not particles or not classifier_view.is_classifier_stream(self.input_data):
            return None
        if not is_multi(self.input_data):
            return self._panels_of(particles) or None
        found = {}
        for name, mine in by_sample(self.input_data).items():
            for group, matrix in self._panels_of(mine).items():
                found.setdefault(group, {})[name] = matrix
        return found or None

    def _matrix_of(self, particles):
        """The matrix of the particles of a sample.

        Args:
            particles (ParticleTable): The particles.

        Returns:
            dict | None: What :meth:`_correlated` gives. With the groups of a
            classifier on the axes, also the cells that say nothing or too much
            (``exact_trivial``, ``partial_trivial``), the ``groups``, and
            whether they had to be left out (``groups_dropped``).
        """
        field = field_of(self.config)
        grouped = classifier_view.is_classifier_stream(self.input_data)
        if grouped and self.classifier_role() == classifier_view.ROLE_SERIES:
            return self._mixed_matrix(particles, field)
        elements = isotopes(self.input_data, raw=grouped)
        one_each = classifier_view.dedupe_particles(particles) if grouped else particles
        columns = isotope_columns(one_each, elements, field, raw=True) if len(elements) > 1 else {}
        return self._correlated(columns, elements, len(particles))

    def _mixed_matrix(self, particles, field):
        """The matrix with the isotopes first and then the groups of the classifier."""
        alone = isotopes(self.input_data, raw=True)
        known = list(classifier_view.bucket_registry(self.input_data).keys())
        groups = [] if field in data.UNSUMMABLE_FIELDS else known
        if len(alone) + len(groups) < 2:
            return None
        scope, zero_mode = self.classifier_scope(), data.effective_zero_mode(self.config)
        columns, contributing = data.build_mixed_columns(particles, alone, groups, field, scope)
        groups = list(data.group_axis_names(groups, alone).values())
        labels = [*alone, *groups]
        found = self._correlated(columns, labels, len(particles))
        if found is not None:
            exact, partial = data.triviality_masks(labels, alone, groups, contributing, scope, zero_mode)
            found.update(exact_trivial=exact, partial_trivial=partial, groups=groups, isotopes=alone,
                         zero_mode=zero_mode, groups_dropped=bool(known and not groups))
        return found

    def _panels_of(self, particles):
        """The matrix of every group, from the isotopes that its particles hold.

        Which isotopes count depends on :meth:`classifier_scope`. A particle
        that is in a group twice counts once.
        """
        field, scope, found = field_of(self.config), self.classifier_scope(), {}
        groups = classifier_view.particles_by_bucket(particles, include_unclassified=True)
        for group, members in groups.items():
            if group is None or not members:
                continue
            members = classifier_view.dedupe_particles(members)
            held = set()
            for particle in as_dicts(members, *classifier_view.CLASSIFIER_KEYS):
                held |= (classifier_view.scope_isotopes(particle, scope)
                         & set(classifier_view.composition(particle, "elements", collapsed=False)))
            labels = sort_elements_by_mass(list(held))
            if len(labels) < 2:
                continue
            columns = isotope_columns(members, labels, field, raw=True)
            matrix = self._correlated(columns, labels, len(members))
            if matrix is not None:
                found[group] = matrix
        return found

    def _correlated(self, columns, labels, particles):
        """Correlate the columns with the settings of the figure.

        Args:
            columns (dict): A value per particle for each label.
            labels (list): The labels in the order of the axes.
            particles (int): Number of particles.

        Returns:
            dict | None: The ``elements`` on the axes, the ``matrix`` with r,
            the ``p_matrix``, the particles of each pair in ``pair_counts``,
            ``min_particles`` and ``n_particles``; None without a pair.
        """
        if len(labels) < 2:
            return None
        needed = data.effective_min_particles(self.config)
        matrix, p_matrix, counts = correlate_columns(
            columns, labels, needed, data.effective_zero_mode(self.config))
        return {"elements": labels, "matrix": matrix, "p_matrix": p_matrix, "pair_counts": counts,
                "min_particles": needed, "n_particles": particles}
