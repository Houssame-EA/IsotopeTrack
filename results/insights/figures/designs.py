"""Which figure tells which finding."""

from __future__ import annotations

from results.insights.figures.along_series import series_figure
from results.insights.figures.amounts import few_figure, limit_figure
from results.insights.figures.difference import difference_figure
from results.insights.figures.groups import group_figure, groups_figure
from results.insights.figures.interference import interference_figure
from results.insights.figures.isotope_ratios import (
    nature_figure,
    samples_figure,
    saturation_figure,
    values_figure,
)
from results.insights.figures.kinds import company_figure, rare_figure, types_figure
from results.insights.figures.pairs import (
    fixed_figure,
    split_figure,
    together_figure,
)
from results.insights.figures.populations import (
    correlation_figure,
    kinds_figure,
    sizes_figure,
)
from results.insights.figures.runs import (
    agree_figure,
    odd_figure,
    order_figure,
    rate_figure,
    signal_figure,
)
from results.insights.figures.third_element import third_figure
from results.insights.figures.whole_samples import (
    alike_figure,
    enough_figure,
    number_mass_figure,
    two_figure,
)

DESIGNS = {
    "clusters": groups_figure,
    "cluster_group": group_figure,
    "comparison": difference_figure,
    "signature": difference_figure,
    "correlation": correlation_figure,
    "cooccurrence_with": together_figure,
    "cooccurrence_avoid": together_figure,
    "stoichiometry": fixed_figure,
    "ratio_split": split_figure,
    "two_kinds": kinds_figure,
    "distribution_two": sizes_figure,
    "isotope": samples_figure,
    "isotope_groups": samples_figure,
    "isotope_two": values_figure,
    "isotope_abundance": nature_figure,
    "isotope_saturation": saturation_figure,
    "isotope_track": third_figure,
    "interference": interference_figure,
    "replicate_flag": odd_figure,
    "replicate_agree": agree_figure,
    "run_order": order_figure,
    "time_rate": rate_figure,
    "time_signal": signal_figure,
    "series": series_figure,
    "quality": limit_figure,
    "outlier": few_figure,
    "rare": rare_figure,
    "composition": company_figure,
    "types_overview": types_figure,
    "alike": alike_figure,
    "enough": enough_figure,
    "enough_not": enough_figure,
    "number_mass": number_mass_figure,
    "two_samples": two_figure,
}
"""The figure of each kind of finding, by the key of its explanation.

Each gets the finding and what the data offers, and returns a Figure Builder page with a few panels that answer one
question each and the conclusion below them, or None when the particles do not show the finding. See
:mod:`results.insights.figures.short`.
"""
