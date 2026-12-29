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
    "clusters": Explanation(
        found=(
            "Read from the Clustering node as it ran: the algorithm whose clusters it sends "
            "on, the scaling, and the reduction the clustering ran in. Nothing is clustered or "
            "projected again."
        ),
        meaning=(
            "The map is the space the clusters were found in. Clusters that overlap on it can "
            "still be apart in the components it does not show."
        ),
        check=(
            "A PCA keeping every component gives the same clusters as no PCA; keep fewer "
            "components for the reduction to matter. Run the quality scores or the bootstrap "
            "in the Clustering node before trusting the number of clusters."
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
            "The ratio of the two isotopes' counts was computed in every particle carrying both. "
            "Only particles in the upper half of the more abundant isotope's signal were used: "
            "near the detection limit the minor isotope is only detected when it happens to read "
            "high, which would bias the ratio upward. When the biggest particles of all the "
            "samples analysed read a ratio at least 0.5 % and three standard errors off the rest, "
            "in up to the top three eighths of the signal, they were left out too, since the "
            "detector under-counts the more abundant isotope above its linear range."
        ),
        meaning=(
            "Both masses belong to the same element, so their ratio describes the element's "
            "isotope signature, independently of how much of it a particle holds. These are raw "
            "count ratios, not corrected for mass bias."
        ),
        check=(
            "Counting statistics dominate single-particle ratios: with N counts on the minor "
            "isotope the relative uncertainty is about 1/√N, so individual particles scatter "
            "widely and medians over many particles are what can be compared. Correct for mass "
            "bias with a standard before comparing with literature values."
        ),
    ),
    "isotope_abundance": Explanation(
        found=(
            "The median ratio, from particles in the upper half of the major isotope's signal, "
            "was compared with the natural abundance ratio held in the app's periodic table. "
            "A card appears when the two differ by 25 % or more."
        ),
        meaning=(
            "Mass bias shifts measured ratios by a few percent, so a gap this large needs "
            "another cause: an isobaric or polyatomic interference adding signal to one "
            "isotope, a detection threshold that cuts the minor isotope, or a real isotopic "
            "difference such as an enriched tracer."
        ),
        check=(
            "Look for an interference card on either mass, and at the known interferences for "
            "both masses. Measure a standard of natural composition under the same conditions: "
            "if it shows the same gap, the cause is instrumental."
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
            "statistics rather than from two sources: the ratio-against-signal panel shows this."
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
    "isotope_combo": Explanation(
        found=(
            "Particles used for the ratio were labelled by which of the most often detected "
            "other elements they carry (up to 8; isotopes of the same element never count), "
            "and the 6 most common combinations with at least 30 particles were compared. "
            "Each log ratio was first taken relative to the median of the particles in the "
            "same fifth of the major isotope's signal, so combinations of different particle "
            "size are compared at the same signal. Kruskal-Wallis on those adjusted ratios, "
            "corrected for false discovery; the highest and lowest combination had to differ "
            "by at least 1 %."
        ),
        meaning=(
            "Both masses are isotopes of one element, so particles of different make-up "
            "carrying different ratios points to that element coming from more than one "
            "source, each with its own isotope signature and its own companion elements."
        ),
        check=(
            "Look at the ratio against signal: the medians of the combinations should stay "
            "apart at the same counts, not only among small, noisy particles. An element in "
            "the combination can also interfere with one of the two masses, and a particle "
            "carrying a rarer element not used for the labels is counted in the combination "
            "it otherwise matches."
        ),
    ),
    "isotope_saturation": Explanation(
        found=(
            "Over all the samples analysed, the particles carrying both isotopes in the upper "
            "half of the more abundant isotope's signal were split into eight classes of equal "
            "size. Going down from the top, a class was flagged while its ratio of summed counts "
            "differed from that of the lower half by at least 0.5 % and three standard errors, "
            "always in the same direction; at most the top three classes."
        ),
        meaning=(
            "Above its linear range the detector under-counts the more abundant isotope: on a ToF "
            "whose analog-to-digital converter (ADC) integrates each ion's pulse, the pulses of "
            "many ions of one mass arriving together add up and clip at the converter's ceiling. "
            "The biggest particles then read a ratio that is off. Isotope cards leave "
            "them out; other results still include them."
        ),
        check=(
            "A real population of large particles with another isotope signature looks similar, "
            "but it moves two ratios of the element along a mixing line, while clipping lowers "
            "every ratio with the more abundant isotope on top. The clipped part of a pulse is "
            "lost, so it cannot be corrected afterwards; a standard run at rising concentration "
            "shows where the linear range ends."
        ),
    ),
    "isotope_groups": Explanation(
        found=(
            "Each replicate's ratio of summed counts, over the particles in the ratio's signal "
            "window, was taken as one observation (at least 10 particles). With every group "
            "replicated the groups were compared by one-way ANOVA on those values; otherwise by "
            "Kruskal-Wallis on particle ratios. The difference had to be at least 2 % and more "
            "than twice the standard deviation of one replicate, pooled over the groups, after "
            "false discovery correction."
        ),
        meaning=(
            "Both masses are isotopes of one element, so the groups differ in isotope "
            "signature rather than in amount, which points to different sources."
        ),
        check=(
            "Mass bias can drift between sessions. If the groups were measured on different "
            "days, bracket them with the same standard before trusting a difference of a few "
            "percent."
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
            "Each replicate was summarised by its particle arrival rate and by the median signal "
            "and detection rate of the group's main elements. With three or more replicates, one "
            "is flagged when it sits more than ×1.5 (or 15 points) away from the others while "
            "they agree among themselves. With two, only the disagreement can be reported."
        ),
        meaning=(
            "One replicate does not look like the others; pooling it would hide the difference."
        ),
        check=(
            "Typical causes are contamination, a partly blocked nebuliser or cones, a dilution "
            "error, or drift during the run. Its timeline usually shows which."
        ),
    ),
    "replicate_agree": Explanation(
        found=(
            "No replicate differed from the others by more than ×1.5 in median signal or 15 "
            "points in detection rate on the group's main elements, nor in particle arrival "
            "rate."
        ),
        meaning=(
            "The replicates are consistent, so differences between this group and others larger "
            "than the spread shown can be attributed to the samples rather than to the "
            "measurement."
        ),
        check="Agreement is judged on the main elements only; minor elements are not covered.",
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
    "network": Explanation(
        found=(
            "Every pair of frequently detected elements was correlated as for a correlation "
            "card, and significant pairs with |ρ| ≥ 0.5 were linked into a graph. The largest "
            "connected group of four or more elements is reported."
        ),
        meaning="Elements linked this way often come from one source or one particle type.",
        check="Links are pairwise; two elements in the group need not correlate directly.",
    ),
    "cooccurrence_with": Explanation(
        found=(
            "Presence only, not amount. The rarer element must come with the other in at least "
            "80 % of its particles, at least 1.5 times more often than chance, confirmed by "
            "Fisher's exact test with false discovery correction."
        ),
        meaning="The two elements belong to the same particles: likely one phase or one source.",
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
            "Elements detected in only a handful of particles, listed with the elements found in "
            "at least half of those particles and at least twice as often as in the whole sample."
        ),
        meaning="A few distinct particles can be a real minor phase or a contamination event.",
        check=(
            "With so few particles, check each one: whether they arrive together in time "
            "(a burst) and whether the counts are well above the detection threshold."
        ),
    ),
    "quality": Explanation(
        found=(
            "The distribution of the element's values (size, then mass, then counts) peaks in "
            "its lowest bins, with at least 15 % of particles in the bottom 5 % of the log range."
        ),
        meaning=(
            "The population continues below what can be detected, so only its upper part is "
            "measured: means and medians are biased upward and particle numbers underestimated."
        ),
        check=(
            "Compare the lowest values with the detection limits shown in the figure: the LOD "
            "in net counts and, from the calibration, the MDL in mass and SDL in size."
        ),
    ),
    "series": Explanation(
        found=(
            "The sample or replicate group names differ in one number, which is read as their "
            "order. The share of particles containing each isotope was followed along it; a "
            "change of at least 10 points, for an isotope reaching 5 % somewhere, is reported. "
            "With replicates the difference is also tested (Kruskal-Wallis, "
            "Benjamini-Hochberg corrected)."
        ),
        meaning=(
            "The particles are not the same all along the series: some isotopes sit mainly at "
            "one end or in one part of it."
        ),
        check=(
            "Make sure the numbers really are an order: names such as Site 1, Site 2 may only "
            "be labels, and another order can be typed in the Figure Builder panel. A share "
            "also depends on the detection limits and dilution of each sample."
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
            "The median signal of the main elements was followed over ten time bins; a steady "
            "trend (Spearman |ρ| ≥ 0.8, p < 0.01) of at least ×1.25 from start to end is "
            "reported."
        ),
        meaning=(
            "Several elements drifting together point to a change in instrument sensitivity; "
            "one element alone points to the particles themselves changing, for example "
            "dissolving or settling."
        ),
        check="Sensitivity drift can be checked with an internal standard or a repeated standard.",
    ),
    "size": Explanation(
        found=(
            "In multi-element particles, the element's mass fraction was ranked against total "
            "particle mass (Spearman), corrected for false discovery; |ρ| had to reach 0.3."
        ),
        meaning=(
            "A share that falls with size fits a coating, shell or surface-bound element, which "
            "thins out as particles grow; a share that rises fits a core."
        ),
        check=(
            "Small particles near the detection limit lose their minor elements first, which "
            "can create the same trend; check that it holds well above the detection limit."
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
    "distribution_spread": Explanation(
        found="Elements ranked by the coefficient of variation of their detected values.",
        meaning="Values differ widely from particle to particle; a mean alone hides this.",
        check="A long tail is normal for particle sizes; look at the shape, not only the spread.",
    ),
    "outlier": Explanation(
        found=(
            "On log values, particles more than 3 interquartile ranges above the upper quartile "
            "(single element), or more than 3.5 robust z-scores above the median in two elements "
            "at once (joint outliers)."
        ),
        meaning=(
            "Particles far larger than the rest; being extreme in two elements at once is much "
            "less likely to be chance than a single long tail."
        ),
        check="Check for coincident events (two particles arriving together) and for saturation.",
    ),
    "composition": Explanation(
        found=(
            "Counts of particles by the set of elements detected in them, and the share of "
            "multi-element particles per element."
        ),
        meaning="Which particle types dominate, and which elements occur alone or in mixtures.",
        check=(
            "Which elements are detected in a particle depends on each element's detection "
            "limit; small particles may lose their minor elements."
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
            "with its own make-up. Types usually match a mineral, an alloy or a single source; "
            "how much of each type a sample holds is often more telling than its bulk "
            "composition."
        ),
        check=(
            "A type is defined by the elements that were detected, so small particles that lost "
            "their minor elements can fall into a simpler type; the detectability panel on each "
            "type card shows how many. Names list the elements most particles of the type "
            "carry, by share, and are not mineral identifications. Single-element particles are "
            "not part of any type."
        ),
    ),
    "particle_type": Explanation(
        found=(
            "Particles were given to the nearest type in centred log-ratio space, if they lay "
            "within the distance that holds 95 % of the type's own particles. The share in each "
            "sample group counts that group's multi-element particles. Stability is the mean "
            "Jaccard similarity of the type with its best match when the data are resampled and "
            "clustered again (Hennig 2007): 1 means it came back identical every time."
        ),
        meaning=(
            "The particles of this type share a composition, so they likely share an origin or "
            "a phase. A type found in one sample group and not in others points to a source "
            "specific to it; correlations inside the type show which elements are bound "
            "together."
        ),
        check=(
            "Compare the make-up with a known phase before naming it, for example with the "
            "ternary and reference minerals. Check how many of its particles are too small to "
            "show the type's minor elements, and whether the type's share differs between "
            "replicates as much as between groups."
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
