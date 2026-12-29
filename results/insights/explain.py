"""Plain-language explanations of each kind of finding.

Every card in the Insights panel can open a details section with three short
paragraphs, shown as plain prose without headings: first exactly what was
measured and tested, with the thresholds the code applies, so the claim can
be checked; then what the pattern usually means physically; last, the common
ways the same pattern arises for other reasons and what to look at to tell
them apart.

The texts describe the method and its known pitfalls only. They never claim
more than the statistics support: a finding is a pattern in the data, and the
explanation says which causes are consistent with it, not which one is true.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Explanation:
    """The three paragraphs shown under a finding.

    Attributes:
        found: How the finding was detected.
        meaning: How to read it.
        check: What to verify before relying on it.
    """

    found: str
    meaning: str
    check: str


EXPLANATIONS: dict[str, Explanation] = {
    "alike": Explanation(
        found=(
            "For each run, the share of particles with each element was worked out (one isotope for each element, those "
            "in 1% of the particles of a sample or more). Runs with the same shares are joined first (Hellinger "
            "distance, average linkage). A part is called apart when it is 1.25 times farther from the others than "
            "they are from each other."
        ),
        meaning=(
            "Samples on the same branch have the same elements in about as many particles. When all runs of a sample "
            "are together, the difference between samples is larger than between repeats."
        ),
        check=(
            "The share of particles also depends on the detection limits: compare samples measured with the same "
            "method and dilution."
        ),
    ),
    "two_samples": Explanation(
        found=(
            "The two samples that are farthest from each other were compared in every element that is in 1% of their "
            "particles or more. The line is the 95% range from the runs, never smaller than that of counting. An "
            "element is clearly different when the whole line is more than 1.2 times away from the same."
        ),
        meaning=(
            "It shows all differences at once: how many times more, or fewer, particles have the element."
        ),
        check=(
            "These are shares of particles, not amounts: when one element is in more particles, the shares of the "
            "others become smaller. Without repeats the line is only that of counting, which is too short."
        ),
    ),
    "enough": Explanation(
        found=(
            "A kind of particle is the elements that it has. From the kinds that were seen only once, the share of the "
            "next particles that would be of a known kind was estimated (Good, 1953; Chao and Jost, 2012). From 90% "
            "on, the sample has enough particles; this limit can be changed in the Figure Builder."
        ),
        meaning=(
            "Measuring longer would mostly give more particles of the same kinds."
        ),
        check=(
            "It is about the kinds of particles. Rare particles and small differences can need more."
        ),
    ),
    "enough_not": Explanation(
        found=(
            "A kind of particle is the elements that it has. From the kinds that were seen only once, the share of the "
            "next particles that would be of a known kind was estimated (Good, 1953; Chao and Jost, 2012). It is "
            "below 90%."
        ),
        meaning=(
            "Many kinds were seen only once, so a kind that is missing here may still be in the sample."
        ),
        check=(
            "Measure longer or more runs, or choose fewer isotopes: noise in an isotope makes many rare kinds."
        ),
    ),
    "number_mass": Explanation(
        found=(
            "For each element, the share of the particles that have it was compared with its share of the measured "
            "mass, for the elements with a mass calibration. The difference is 15 points or more, and goes the same "
            "way in most samples."
        ),
        meaning=(
            "Many small particles count much in number and little in mass; a few large ones are the opposite."
        ),
        check=(
            "The mass is that of the measured elements only, and the largest particles decide it: look at the "
            "saturation and at the particles that hold most."
        ),
    ),
    "clusters": Explanation(
        found=(
            "Read from the Clustering node as it ran: its groups, and the map or the tree they were found on. "
            "Nothing is clustered again."
        ),
        meaning=(
            "Each row of the heatmap is a group: dark isotopes are found in nearly all of its particles."
        ),
        check=(
            "Look at 'How many groups?' and 'Are the groups stable?' in the clustering window before trusting "
            "the number of groups."
        ),
    ),
    "cluster_group": Explanation(
        found=(
            "The particles of one group were compared with all others: in how many particles of each run they "
            "are, which isotopes at least half of them have, and how much. A sample is called different when "
            "all of its runs are apart from all runs of the others."
        ),
        meaning=(
            "A group that is more frequent in one sample shows what makes this sample unlike the others."
        ),
        check=(
            "Look at 'Are the groups stable?' in the clustering window: a group that does not come back when "
            "the particles are drawn again may be chance."
        ),
    ),
    "interference": Explanation(
        found=(
            "For each measured mass m, the masses m+16 (oxide, MO⁺), m+17 (hydroxide, MOH⁺), "
            "m±1 (hydride MH⁺ or the tail of the m peak) and m/2 (doubly charged, M²⁺) were "
            "checked, including masses read from the run that were not selected. A mass is "
            "flagged when at least 10 of its detections arrive in particles that also carry the "
            "parent (70 % or more of them for the whole mass, 20 % or more for a partial flag), "
            "the suspect-to-parent "
            "ratio is below 20 % (2 % one mass away) with a robust spread under a factor of 2, "
            "and on log axes the two scale with a slope between 0.6 and 1.6 (up to 2 for a peak "
            "tail). The slope uses only particles where the suspect sits well above its "
            "detection threshold; when the parent saturates, it is checked on a less abundant "
            "isotope of the same element. A mass that is itself an interference is never taken "
            "as a parent, and the parent element must also show on its main isotope."
        ),
        meaning=(
            "Oxide, hydroxide, hydride and doubly charged ions form in the plasma from the "
            "parent element itself, and a very large peak spills a little signal onto the next "
            "mass, so the suspect signal is a small fraction of the parent's, particle by "
            "particle. It only passes the detection threshold in large parent particles, which "
            "makes false particles of the suspect element. A real element is told apart two "
            "ways: one element makes MO⁺ at one rate on all its isotopes, so a ratio well above "
            "that rate holds a real element as well; and a real element also shows on its "
            "isotopes the parent cannot reach. When every isotope of the suspect element can be "
            "reached, the card says it may also be real."
        ),
        check=(
            "The check is more reliable when the signal is higher: larger particles, and a "
            "higher dissolved (ionic) level of the parent, make more interference counts, so "
            "the ratio is measured better. With small particles or a low ionic level there are "
            "too few false detections to judge, and no card is shown. Compare the ratio with "
            "the oxide or doubly charged ratio measured during tuning; it depends on nebuliser "
            "gas flow, RF power and sample loading. Correct or exclude the mass before "
            "quantifying it."
        ),
    ),
    "isotope": Explanation(
        found=(
            "The ratio is that of the summed counts of the particles whose signal is high enough to show both "
            "isotopes (at least 95 % of them do) and not so high that the detector under-counts. No sample "
            "was clearly apart from the others."
        ),
        meaning=(
            "The samples have the same ratio within the intervals that are shown."
        ),
        check=(
            "The narrower the intervals, the smaller the difference that would have been seen. More particles "
            "make them narrower."
        ),
    ),
    "isotope_abundance": Explanation(
        found=(
            "The ratio is that of the summed counts of the particles whose signal is high enough to show both "
            "isotopes (at least 95 % of them do) and not so high that the detector under-counts. It was "
            "compared with the natural one, and is reported when it is 20 % or more away."
        ),
        meaning=(
            "Mass bias changes a ratio by a few percent only. A larger distance needs another reason: an "
            "overlap on one of the two masses, or an enriched isotope. When small and large particles agree, "
            "it is not a matter of the detection limit."
        ),
        check=(
            "Look for an interference on either mass, and measure a standard with natural isotopes: when it "
            "shows the same distance, the reason is the measurement."
        ),
    ),
    "isotope_two": Explanation(
        found=(
            "The distribution of the log ratio was smoothed and searched for two peaks at least "
            "2.3 % apart, separated by a dip of at least 40 % below the lower peak, with the "
            "smaller group holding at least 10 % of the particles."
        ),
        meaning=(
            "For lead, the particles have two different kinds of lead. The isotopes of most other elements are nearly the "
            "same everywhere, so there first think of an overlap on one mass, saturation or an enriched isotope."
        ),
        check=(
            "Counting noise widens the ratio of small particles. If one population is made of "
            "small particles and the other of large ones, the split can come from counting "
            "statistics rather than from two kinds of particles: the ratio against the signal shows this."
        ),
    ),
    "isotope_track": Explanation(
        found=(
            "For lead only, the ratio of the summed counts was compared between the particles with more of another "
            "element and all others, inside each sample. The difference has to be 4 times its standard error, at least "
            "1 %, the same way in at least three of four samples, and still there when only particles with about the "
            "same lead signal are compared."
        ),
        meaning=(
            "Lead is one of the few elements whose isotopes really differ from one material to another, so the lead in "
            "the two kinds of particles is not the same. For other elements the ratio is nearly the same everywhere; "
            "a change there comes from an overlap on one mass or from saturation, and is not shown as a finding."
        ),
        check=(
            "See if the change is in every sample, and if a second lead ratio changes too. Correct for mass bias "
            "before comparing with published values; the difference between the two groups does not need it."
        ),
    ),
    "isotope_saturation": Explanation(
        found=(
            "The ratio to a rarer isotope of the same element was followed from weak to strong signals, in "
            "all samples together. The limit is the signal from which the ratio leaves its value and does not "
            "come back (at least 5 %, and three times its error)."
        ),
        meaning=(
            "Above the limit the detector counts too little of the frequent isotope, so the ratio to the rare "
            "one rises. The amount of the isotope in these particles is too low."
        ),
        check=(
            "Measure these isotopes diluted or with a lower sensitivity, or use the rarer isotope for the "
            "large particles. The saturation filter of the main window can correct them."
        ),
    ),
    "isotope_groups": Explanation(
        found=(
            "The ratio is that of the summed counts of the particles whose signal is high enough to show both "
            "isotopes (at least 95 % of them do) and not so high that the detector under-counts. A sample is "
            "reported when the ratios of all of its runs are apart from those of the other samples, by at "
            "least 2 % and three times the counting error."
        ),
        meaning=(
            "For lead, the lead itself is different. The isotopes of most other elements are nearly the same "
            "everywhere, so there the reason is often the measurement."
        ),
        check=(
            "Measure a standard with a known ratio before and after. For elements other than lead, look for "
            "an overlap on one of the masses first."
        ),
    ),
    "comparison": Explanation(
        found=(
            "Groups of replicates were compared, never replicates of one material against each "
            "other. With every group replicated, the replicate medians were compared by one-way "
            "ANOVA; otherwise the particles of each group by Kruskal-Wallis. The difference had "
            "to reach a factor of 1.5 and exceed twice the spread between replicates, after "
            "false discovery correction across elements."
        ),
        meaning=(
            "Particles of one group carry more of the element than those of the other."
        ),
        check=(
            "Counts depend on sensitivity. If the groups were measured in different sessions or "
            "with different transport efficiency, compare masses rather than counts. This is a "
            "comparison per particle, not of particle number concentration."
        ),
    ),
    "signature": Explanation(
        found=(
            "The share of particles carrying the element (or the combination) was averaged over "
            "each group's replicates and compared between groups with Fisher's exact test, "
            "corrected for false discovery. The gap had to be at least 15 points and more than "
            "twice the spread between replicates."
        ),
        meaning=(
            "The element marks one group: it is found in that group's particles and rarely or "
            "never in the other's."
        ),
        check=(
            "An element can look absent when its particles are below the detection limit. "
            "Compare the detection thresholds of the two groups before reading absence as a "
            "real difference."
        ),
    ),
    "replicate_flag": Explanation(
        found=(
            "The particle rate, the median signal and the share of particles of the main isotopes were "
            "compared between the runs of a sample. A run is reported when it is 1.5 times or 15 points away "
            "from the others, and more than three times as far as they are from each other."
        ),
        meaning=(
            "Repeats of one sample should agree. When one does not, something changed between the "
            "measurements."
        ),
        check=(
            "Look at the uptake, the nebuliser and what was measured before. Leave the run out when there is "
            "a reason for it, not only because it is different."
        ),
    ),
    "run_order": Explanation(
        found=(
            "The share of particles with the isotope was followed from the first run of each sample to the "
            "last, for samples with five runs or more. All samples together must go the same way, four "
            "standard errors away from no order, and by 1.2 times or more."
        ),
        meaning=(
            "The runs are repeats of one sample, so the sample is not the reason. Something from before is "
            "washed out, or particles settle or dissolve while they wait."
        ),
        check=(
            "Measure a blank before the first run, shake the sample, or compare the last runs only."
        ),
    ),
    "replicate_agree": Explanation(
        found=(
            "No run was more than 1.5 times or 15 points away from the other runs of its sample, in the "
            "particle rate and in the main isotopes."
        ),
        meaning=(
            "The runs show how far two measurements of the same sample can be apart. A larger difference "
            "between samples can be trusted."
        ),
        check=(
            "Only the main isotopes were compared."
        ),
    ),
    "stoichiometry": Explanation(
        found=(
            "In particles carrying both elements, the robust spread of the log ratio was "
            "compared with the spread expected if the elements varied independently. A pair is "
            "reported when the ratio's spread is under a factor of about 1.6 and below 40 % of "
            "that independent spread."
        ),
        meaning=(
            "A ratio that holds while the amounts vary over orders of magnitude suggests one "
            "phase of fixed composition. With molar amounts, a ratio close to a small whole "
            "number ratio can be read as a formula."
        ),
        check=(
            "Moles depend on the calibration of both elements; an error in either shifts the "
            "ratio but not its tightness. Compare with a reference material of known "
            "composition if available."
        ),
    ),
    "two_kinds": Explanation(
        found=(
            "For every pair of frequent isotopes of different elements, the particles with the first one were divided "
            "into those with and without the second. Only particles with enough of the first to show the second were "
            "counted, because in a small particle it can be below the detection limit. Two kinds are reported when "
            "20 to 80 % of them have none of the second, and both rise together in the others (r of at least 0.5 on a "
            "log scale)."
        ),
        meaning=(
            "The particles are not all the same: in one kind both isotopes belong together, the other kind has only "
            "the first. A mean over all particles describes neither. In the plot, the line on the right axis is the "
            "share of the particles that have the second isotope."
        ),
        check=(
            "See if both kinds are in every run. Two particles that arrive together also look like one with both, so "
            "check that the suspension was dilute enough."
        ),
    ),
    "ratio_split": Explanation(
        found=(
            "For every pair of frequent elements, the ratio of their counts in particles also "
            "carrying a third element was compared with the ratio in particles without it "
            "(Mann–Whitney), and every test was corrected for false discovery. A split is "
            "reported when the two medians are at least 1.5× apart and the gap is wider than "
            "the spread inside each population; only the strongest third element is kept for "
            "each pair."
        ),
        meaning=(
            "Two ratios in one sample, sorted by a third element, point to two phases sharing "
            "the two elements, such as talc and an Al-bearing clay that both carry Si and Mg. "
            "A single mean over all particles then describes neither. In the plot, each "
            "population is drawn in its own colour with a line at its median ratio."
        ),
        check=(
            "The ratio is in counts, so compare it with a formula only after calibrating both "
            "elements to moles. If the particles carrying the third element are much smaller, "
            "it may go undetected in small particles of the same phase. Confirm the split in "
            "each replicate before reading it as two phases."
        ),
    ),
    "correlation": Explanation(
        found=(
            "Rank correlation (Spearman) between two different elements in particles carrying "
            "both, with Pearson on log values alongside. All pairs were tested and corrected for "
            "false discovery; |ρ| had to reach 0.5. Isotopes of one element and interference "
            "pairs are excluded."
        ),
        meaning=(
            "The two elements rise and fall together. The proportionality coefficient ρp says "
            "whether their ratio is fixed (near 1) or whether they only grow together with "
            "particle size (low)."
        ),
        check=(
            "Correlation only uses particles carrying both elements; it says nothing about "
            "particles carrying one of them."
        ),
    ),
    "cooccurrence_with": Explanation(
        found=(
            "Presence only, not amount. The rarer element must come with the other in at least "
            "80 % of its particles, at least 1.5 times more often than chance, confirmed by "
            "Fisher's exact test with false discovery correction."
        ),
        meaning="The two elements belong to the same particles: likely one kind of particle.",
        check=(
            "If the other element is detected in most particles anyway, co-occurrence is less "
            "informative; the lift value says how far above chance it is."
        ),
    ),
    "cooccurrence_avoid": Explanation(
        found=(
            "Presence only. Far fewer particles carry both elements than chance predicts (at "
            "most a quarter of the expected number), confirmed by Fisher's exact test with false "
            "discovery correction."
        ),
        meaning="The elements sit in different particle populations.",
        check=(
            "If one element is only detectable in large particles, it will seem to avoid "
            "elements found mostly in small ones; compare their size distributions."
        ),
    ),
    "rare": Explanation(
        found=(
            "Isotopes found in few particles (at most 0.5 % of them) were looked at when at least half of "
            "these particles have the same other isotope, twice as often as all particles."
        ),
        meaning=(
            "The same elements each time show that these few particles are one kind, and not chance."
        ),
        check=(
            "Look whether they arrive together in time, and whether their counts are well above the detection "
            "limit."
        ),
    ),
    "quality": Explanation(
        found=(
            "An isotope is reported when its amounts start at their most frequent value in most samples, and "
            "at least 60 % of them are less than twice the smallest one."
        ),
        meaning=(
            "There are more particles below what can be detected: only the upper part of them is measured, so "
            "medians are too high and numbers too low."
        ),
        check=(
            "A longer dwell time or a higher sensitivity shows smaller particles. Compare samples only above "
            "the highest detection limit."
        ),
    ),
    "series": Explanation(
        found=(
            "The names of the samples differ in one number, which is read as their order. An isotope is "
            "reported when its share of particles rises or falls steadily along it, or has one peak inside a "
            "series of six samples or more, and changes by at least 10 points. With repeats the difference is "
            "also tested."
        ),
        meaning=(
            "The particles are not the same all along the series."
        ),
        check=(
            "Make sure that the numbers are an order: in Site 1, Site 2 they may only be names. The order can "
            "be changed in the Figure Builder."
        ),
    ),
    "time_rate": Explanation(
        found=(
            "Particle arrivals were counted in 20 equal time bins and tested against a steady "
            "Poisson process (χ²). A trend in those counts (Spearman |ρ| ≥ 0.7, change of ×1.3 "
            "or more) is reported as drift; scatter without a trend as bursts."
        ),
        meaning=(
            "A drifting rate points to a change in sample transport during the run; bursts to "
            "agglomerates, droplets or contamination events."
        ),
        check=(
            "Particle number concentrations from this sample depend on the transport rate; "
            "check the uptake and the nebuliser, and re-run if the drift is large."
        ),
    ),
    "time_signal": Explanation(
        found=(
            "The median signal of the six most frequent isotopes was followed over ten parts of each run. A "
            "steady change of 1.25 times or more is reported when it is not chance, for all runs and isotopes "
            "together."
        ),
        meaning=(
            "When several elements change together, the sensitivity of the instrument drifts. When only one "
            "does, the particles themselves change."
        ),
        check=(
            "Compare with a standard measured before and after the run."
        ),
    ),
    "distribution_two": Explanation(
        found=(
            "Values were searched on a log scale for two peaks at least a factor of 2 apart, "
            "separated by a dip at least 40 % below the lower peak, with at least 10 % of "
            "particles in the smaller group."
        ),
        meaning="Two size or mass populations of the same element, often two particle types.",
        check=(
            "A lower population that sits right on the detection threshold may be noise or "
            "dissolved signal rather than particles."
        ),
    ),
    "outlier": Explanation(
        found=(
            "The particles with an isotope were sorted by how much they have. It is reported when the largest "
            "1 % hold half of the total or more, with at least 300 particles."
        ),
        meaning=(
            "The total, and the mean, depend on a few particles. Two measurements of the same sample can then "
            "be far apart."
        ),
        check=(
            "Use medians and numbers of particles, or measure longer. Check that these particles are not two "
            "at the same time, and not above the range of the detector."
        ),
    ),
    "composition": Explanation(
        found=(
            "All particles with the chosen element were counted, and those of them that also have another "
            "one."
        ),
        meaning=(
            "It shows whether the element is alone in its particles or mostly with others."
        ),
        check=(
            "A small particle can miss an element only because it is below the detection limit."
        ),
    ),
    "types_overview": Explanation(
        found=(
            "Only particles with two or more elements were used, each described by the shares "
            "of its elements (masses when calibrated) as centred log-ratios; elements not "
            "detected were set to 0.65 of that element's smallest detected amount. Insights "
            "went on only if the first two principal components carry at least half of the "
            "variation, k-means (2 to 6 groups) reached a silhouette of at least 0.25, every "
            "group kept a bootstrap Jaccard of at least 0.75 over 20 resamples and held at "
            "least 3 % of the particles, and, where replicates exist, appeared in at least two "
            "replicates of one sample group."
        ),
        meaning=(
            "The multi-element particles are not a continuum but a few distinct kinds, each "
            "with its own make-up."
        ),
        check=(
            "A type is defined by the elements that were detected, so small particles that lost "
            "their minor elements can fall into a simpler type. Names list the elements that most "
            "particles of the type have. Particles with one element are "
            "not part of any type."
        ),
    ),
}
"""Explanations keyed by a finding's ``explain_key`` (or its category)."""


def explanation_for(key: str, category: str = "") -> Explanation | None:
    """Return the explanation for a finding.

    Args:
        key: The finding's explain key.
        category: Its category, used when the key has no entry.

    Returns:
        The :class:`Explanation`, or ``None``.
    """
    return EXPLANATIONS.get(key) or EXPLANATIONS.get(category)
