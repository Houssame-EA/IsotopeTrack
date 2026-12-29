"""Which figure tells which finding."""

from __future__ import annotations

from results.insights.figures.correlation import (
    correlation_story,
    interference_story,
    network_story,
)
from results.insights.figures.difference import difference_figure
from results.insights.figures.isotopes import (
    isotope_combinations_story,
    isotope_groups_story,
    isotope_pair_story,
    isotope_saturation_story,
    isotope_track_story,
)
from results.insights.figures.pairs import (
    fixed_figure,
    split_figure,
    together_figure,
)
from results.insights.figures.particles import (
    composition_story,
    cooccurrence_story,
    distribution_story,
    outlier_story,
    rare_story,
    size_trend_story,
)
from results.insights.figures.populations import (
    correlation_figure,
    kinds_figure,
    sizes_figure,
)
from results.insights.figures.ratios import ratio_split_story, stoichiometry_story
from results.insights.figures.samples import (
    comparison_story,
    replicates_story,
    series_story,
    signature_story,
    time_story,
)
from results.insights.figures.third_element import third_figure
from results.insights.figures.types import (
    clusters_story,
    particle_type_story,
    types_overview_story,
)

DESIGNS = {
    "clusters": clusters_story,
    "interference": interference_story,
    "isotope": isotope_pair_story,
    "isotope_abundance": isotope_pair_story,
    "isotope_two": isotope_pair_story,
    "isotope_track": isotope_track_story,
    "isotope_groups": isotope_groups_story,
    "isotope_combo": isotope_combinations_story,
    "isotope_saturation": isotope_saturation_story,
    "comparison": comparison_story,
    "replicate_flag": replicates_story,
    "replicate_agree": replicates_story,
    "signature": signature_story,
    "stoichiometry": stoichiometry_story,
    "ratio_split": ratio_split_story,
    "correlation": correlation_story,
    "cooccurrence_with": cooccurrence_story,
    "two_kinds": cooccurrence_story,
    "cooccurrence_avoid": cooccurrence_story,
    "rare": rare_story,
    "quality": distribution_story,
    "distribution_two": distribution_story,
    "distribution_spread": distribution_story,
    "size": size_trend_story,
    "series": series_story,
    "time_rate": time_story,
    "time_signal": time_story,
    "composition": composition_story,
    "network": network_story,
    "outlier": outlier_story,
    "types_overview": types_overview_story,
    "particle_type": particle_type_story,
}
"""Figure stories keyed by a finding's explain key.

Each design returns ``(panel, caption)`` pairs in story order: the pattern,
the evidence, the meaning, then the limits. The captions become the
figure's legend.
"""

SHORT_FIGURES = {
    "comparison": difference_figure,
    "signature": difference_figure,
    "correlation": correlation_figure,
    "cooccurrence_with": together_figure,
    "cooccurrence_avoid": together_figure,
    "stoichiometry": fixed_figure,
    "ratio_split": split_figure,
    "two_kinds": kinds_figure,
    "isotope_track": third_figure,
    "distribution_two": sizes_figure,
}
"""Findings with a short figure over all samples (see :mod:`results.insights.figures.short`). It is used unless the
groups are clusters or it has nothing to compare; the design of :data:`DESIGNS` is used then."""

ISOTOPE_DESIGNS = {isotope_pair_story, isotope_track_story, isotope_groups_story, isotope_combinations_story,
                   isotope_saturation_story}

BETWEEN_DESIGNS = frozenset({comparison_story, replicates_story, signature_story, isotope_groups_story, time_story})
"""Stories whose finding is a difference between groups, laid out one row per view."""
