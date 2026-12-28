# Insights

The discovery engine behind the Insights panel: replicate grouping and the detectors that search particle data for findings.

---

### [`canvas_nodes.py`](canvas-nodes.md)
What the numbered nodes of the results canvas hold for the Insights: checked samples and clusters.

**1** classes &nbsp;·&nbsp; **15** functions &nbsp;·&nbsp; **1** methods

### [`context.py`](context.md)
The particles of a search as columns, shared by all searches.

**1** classes &nbsp;·&nbsp; **7** functions &nbsp;·&nbsp; **13** methods

### [`evidence.py`](evidence.md)
Numbers behind a finding's figure, measured on the particles the figure draws.

**1** classes &nbsp;·&nbsp; **27** functions &nbsp;·&nbsp; **4** methods

### [`explain.py`](explain.md)
Plain-language explanations of each kind of finding.

**1** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **0** methods

### [`isotope_names.py`](isotope-names.md)
What the name of an isotope says: its mass, its element, and which isotopes belong together.

**0** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **0** methods

### [`quantities.py`](quantities.md)
How the measured quantities are named in the text of a finding, and their units.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`replicates.py`](replicates.md)
Work out which samples are replicates of one another.

**1** classes &nbsp;·&nbsp; **5** functions &nbsp;·&nbsp; **1** methods

### [`robustness.py`](robustness.md)
How well each Insights finding holds up: effect, evidence, replicates, coincidence.

**2** classes &nbsp;·&nbsp; **24** functions &nbsp;·&nbsp; **4** methods

### [`scope.py`](scope.md)
Which samples are searched, and which of them are replicates.

**1** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **5** methods

### [`search.py`](search.md)
All searches: which there are, in which order they run, and which findings are shown.

**1** classes &nbsp;·&nbsp; **12** functions &nbsp;·&nbsp; **0** methods

### [`series.py`](series.md)
Find samples that form a numbered series and how the particles change along it.

**0** classes &nbsp;·&nbsp; **6** functions &nbsp;·&nbsp; **0** methods

### [`statistics.py`](statistics.md)
The tests behind the findings: correlation, false discoveries, and values with two peaks.

**0** classes &nbsp;·&nbsp; **6** functions &nbsp;·&nbsp; **0** methods

### [`suggestion.py`](suggestion.md)
A finding of the Insights, and the kinds of findings and plots there are.

**1** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`worker.py`](worker.md)
The search in the background.

**2** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **7** methods

### [`figures/between.py`](figures-between.md)
What is said about the difference between groups or clusters, measured on the particles.

**0** classes &nbsp;·&nbsp; **10** functions &nbsp;·&nbsp; **0** methods

### [`figures/build.py`](figures-build.md)
The figure of a finding: its panels, their places and the text below them.

**0** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **0** methods

### [`figures/context.py`](figures-context.md)
What the data offers a figure: its quantities, units and detection limits.

**1** classes &nbsp;·&nbsp; **12** functions &nbsp;·&nbsp; **0** methods

### [`figures/correlation.py`](figures-correlation.md)
The figures about elements that go together: a pair, an interference, all pairs, the network.

**0** classes &nbsp;·&nbsp; **9** functions &nbsp;·&nbsp; **0** methods

### [`figures/designs.py`](figures-designs.md)
Which figure tells which finding.

**0** classes &nbsp;·&nbsp; **0** functions &nbsp;·&nbsp; **0** methods

### [`figures/group_rows.py`](figures-group-rows.md)
The same panel for each group of samples, one group per row or all in one.

**0** classes &nbsp;·&nbsp; **6** functions &nbsp;·&nbsp; **0** methods

### [`figures/isotope_panels.py`](figures-isotope-panels.md)
The panels and sentences about an isotope ratio.

**0** classes &nbsp;·&nbsp; **20** functions &nbsp;·&nbsp; **0** methods

### [`figures/isotopes.py`](figures-isotopes.md)
The figures about isotope ratios.

**0** classes &nbsp;·&nbsp; **5** functions &nbsp;·&nbsp; **0** methods

### [`figures/layout.py`](figures-layout.md)
Where the panels of a figure are on the page, and the text below them.

**0** classes &nbsp;·&nbsp; **12** functions &nbsp;·&nbsp; **0** methods

### [`figures/panels.py`](figures-panels.md)
The panels that many figures share, with their captions.

**0** classes &nbsp;·&nbsp; **17** functions &nbsp;·&nbsp; **0** methods

### [`figures/particles.py`](figures-particles.md)
The figures about the particles: what they are made of, their sizes, rare and large ones.

**0** classes &nbsp;·&nbsp; **7** functions &nbsp;·&nbsp; **0** methods

### [`figures/ratios.py`](figures-ratios.md)
The figures about two elements with a fixed ratio, or with two ratios.

**0** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **0** methods

### [`figures/samples.py`](figures-samples.md)
The figures that compare samples: amounts, replicates, a signature, a series, changes in time.

**0** classes &nbsp;·&nbsp; **7** functions &nbsp;·&nbsp; **0** methods

### [`figures/types.py`](figures-types.md)
The figures about types of particles and about clusters.

**0** classes &nbsp;·&nbsp; **7** functions &nbsp;·&nbsp; **0** methods

### [`panel/adding.py`](panel-adding.md)
Adding the plot, the explained figure or the clustering of a finding to the canvas.

**1** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **5** methods

### [`panel/card.py`](panel-card.md)
The card of one finding.

**1** classes &nbsp;·&nbsp; **0** functions &nbsp;·&nbsp; **13** methods

### [`panel/cards.py`](panel-cards.md)
The list of cards.

**1** classes &nbsp;·&nbsp; **0** functions &nbsp;·&nbsp; **16** methods

### [`panel/describe.py`](panel-describe.md)
The words of the panel: headings, isotopes with a raised mass, and which samples a finding is about.

**0** classes &nbsp;·&nbsp; **9** functions &nbsp;·&nbsp; **0** methods

### [`panel/evidence_strip.py`](panel-evidence-strip.md)
The line of a card with the effect, the evidence, the replicates and the coincidence.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`panel/main.py`](panel-main.md)
The Insights panel beside the results canvas.

**1** classes &nbsp;·&nbsp; **0** functions &nbsp;·&nbsp; **22** methods

### [`panel/menus.py`](panel-menus.md)
The menus of the panel: the node, the kind of plot and the element.

**1** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **17** methods

### [`panel/placing.py`](panel-placing.md)
Where a new branch of nodes goes on the canvas.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`panel/style.py`](panel-style.md)
The style of the Insights panel, in the colours of the theme.

**0** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **0** methods

### [`panel/toggle.py`](panel-toggle.md)
The panel in the window of the canvas, and the button that opens it.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`panel/widgets.py`](panel-widgets.md)
The small parts of the panel that are drawn: isotope tiles, the round arrow, the dots of the strength.

**6** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **15** methods

### [`searches/clusters.py`](searches-clusters.md)
How a Clustering node made its clusters.

**0** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **0** methods

### [`searches/common.py`](searches-common.md)
Small helpers that several searches use.

**0** classes &nbsp;·&nbsp; **6** functions &nbsp;·&nbsp; **0** methods

### [`searches/company.py`](searches-company.md)
Elements that come together or avoid each other, rare combinations, and the network of all elements.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`searches/comparison.py`](searches-comparison.md)
How much of an element there is, compared between samples or groups of replicates.

**0** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **0** methods

### [`searches/composition.py`](searches-composition.md)
What the particles are made of: the usual combinations, three elements together, one or several elements.

**0** classes &nbsp;·&nbsp; **4** functions &nbsp;·&nbsp; **0** methods

### [`searches/correlation.py`](searches-correlation.md)
Elements whose amounts go up and down together.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`searches/distribution.py`](searches-distribution.md)
Elements with two groups of particle sizes, and the quantities worth a histogram.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`searches/interference.py`](searches-interference.md)
Signals that are not the element but an oxide, a hydroxide, a doubly charged ion or a neighbour of another one.

**0** classes &nbsp;·&nbsp; **11** functions &nbsp;·&nbsp; **0** methods

### [`searches/interference_cards.py`](searches-interference-cards.md)
The findings about interferences, written from the flags of the search.

**0** classes &nbsp;·&nbsp; **5** functions &nbsp;·&nbsp; **0** methods

### [`searches/isotope_combinations.py`](searches-isotope-combinations.md)
Isotope ratios of particles with and without other elements.

**0** classes &nbsp;·&nbsp; **5** functions &nbsp;·&nbsp; **0** methods

### [`searches/isotope_ratios.py`](searches-isotope-ratios.md)
Isotope ratios that differ from nature, inside a material or between groups.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`searches/isotope_saturation.py`](searches-isotope-saturation.md)
Isotope ratios that change at high signals, because the detector stops counting all ions.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`searches/isotope_values.py`](searches-isotope-values.md)
The ratio of two isotopes in each particle, and the range of signals in which it can be trusted.

**0** classes &nbsp;·&nbsp; **9** functions &nbsp;·&nbsp; **0** methods

### [`searches/merge.py`](searches-merge.md)
One finding instead of several, when groups of replicates show the same.

**0** classes &nbsp;·&nbsp; **1** functions &nbsp;·&nbsp; **0** methods

### [`searches/outliers.py`](searches-outliers.md)
Particles that are much larger, or made differently, than the others.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`searches/particle_types.py`](searches-particle-types.md)
Types of particles, found by clustering and kept only when they are stable.

**0** classes &nbsp;·&nbsp; **7** functions &nbsp;·&nbsp; **0** methods

### [`searches/ratio_split.py`](searches-ratio-split.md)
Two elements with another ratio in the particles that also carry a third one.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods

### [`searches/replicate_checks.py`](searches-replicate-checks.md)
Whether the replicates of a group agree.

**0** classes &nbsp;·&nbsp; **6** functions &nbsp;·&nbsp; **0** methods

### [`searches/signature.py`](searches-signature.md)
Elements and combinations that tell one sample from the others.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`searches/sizes.py`](searches-sizes.md)
Particles near the detection limit, and elements that depend on the size of the particle.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`searches/stoichiometry.py`](searches-stoichiometry.md)
Two elements with a fixed ratio.

**0** classes &nbsp;·&nbsp; **2** functions &nbsp;·&nbsp; **0** methods

### [`searches/time.py`](searches-time.md)
Particles or signals that change during the run.

**0** classes &nbsp;·&nbsp; **3** functions &nbsp;·&nbsp; **0** methods
