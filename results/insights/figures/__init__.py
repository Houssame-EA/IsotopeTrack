"""Figures that tell the story behind a finding.

Besides the single plot a card proposes, every finding can be opened as a
Figure Builder figure with panels a to f and a legend underneath. The panels
tell the finding's story in order: the pattern itself, the evidence behind
it, what it means, and the limits to keep in mind. Amounts are shown in one
unit only: element mass (fg), or counts when the samples carry no mass
calibration. Findings about the ion signal itself, isotope ratios,
interferences and signal drift, stay in counts, where they arise. Each axis
marks the element's own detection limit from the calibration (MDL in fg,
LOD in net counts), so it is plain how much of a pattern sits near the
detection limit, and the legend quotes the values. Panels comparing samples
carry a significance test, run on replicate medians when the samples are
replicated.

When the figure's particles are known (:attr:`~results.insights.figures.context.FigureContext.table`), the
legend reports what the panels show, measured on those same particles with
:mod:`results.insights.evidence`. The legend opens with the conclusion and
a list of the checks the figure ran, each passed, failed or undecided, before
it describes the panels. Legends sit below their plot and reference lines are named
there, so no writing covers the data.

:func:`~results.insights.figures.build.figure_for` builds the design; the panel adds it to the canvas as a
Figure Builder node fed by a selector holding the finding's samples.
"""
