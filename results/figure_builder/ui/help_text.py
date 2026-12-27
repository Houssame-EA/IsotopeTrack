"""The help of the Figure Builder."""

from __future__ import annotations

HELP_HTML = """
<h3>Drawing the layout</h3>
<p>Drag on the page to draw a panel. <b>Shift-drag</b> draws on top of another panel (insets).
Drag a panel to move it, its corner to resize it; arrow keys nudge the selected panel
(Shift + arrows resize). Right-click a panel to change its type, duplicate, restack or delete.
Click a panel in the preview to edit it.</p>
<h3>Writing expressions</h3>
<p>Every box marked X, Y, Value, Condition… takes a small formula evaluated for
<b>each particle</b>. Click the coloured chips to insert names.</p>
<table cellpadding="3">
<tr><td><code>Fe</code>, <code>56Fe</code></td><td>the isotope, in the quantity chosen at the top (counts, mass…). A bare symbol works when only one isotope has it.</td></tr>
<tr><td><code>Fe/Cu</code>, <code>Ag + Au</code></td><td>arithmetic: + − * / ** and brackets</td></tr>
<tr><td><code>mass:Fe</code></td><td>another quantity: <code>counts:</code> <code>mass:</code> <code>moles:</code> <code>pmass:</code> <code>pmoles:</code> <code>d:</code> (diameter) <code>pd:</code></td></tr>
<tr><td><code>total</code></td><td>sum over all isotopes of the particle, e.g. <code>100*Fe/total</code> for a percentage</td></tr>
<tr><td><code>n_elements</code></td><td>number of detected isotopes in the particle</td></tr>
<tr><td><code>sample</code>, <code>class</code>, <code>time</code></td><td>sample name, classifier class and particle time, e.g. <code>sample == "Blank"</code></td></tr>
<tr><td><code>per_ml</code></td><td>particles per mL that one particle stands for (dilution ÷ analysed volume of its sample)</td></tr>
<tr><td><code>max_counts</code></td><td>the particle's highest isotope signal, e.g. <code>max_counts &lt; 10000</code> to drop saturated particles</td></tr>
<tr><td><code>log(Fe)</code> <code>ln</code> <code>sqrt</code> <code>abs</code> <code>exp</code></td><td>functions (log is base 10)</td></tr>
<tr><td><code>median(Fe)</code> <code>mean</code> <code>std</code> <code>percentile(Fe, 90)</code></td><td>one number over all particles, handy for thresholds</td></tr>
<tr><td><code>Fe &lt; 10</code>, <code>Fe &gt; 0 and Cu &gt; 0</code></td><td>conditions for rules and filters (<code>and</code>, <code>or</code>, <code>not</code>)</td></tr>
<tr><td><code>sample in ["A", "B"]</code></td><td>membership</td></tr>
<tr><td><code>where(Fe &gt; 0, Fe, nan)</code></td><td>pick values by condition</td></tr>
<tr><td><code>`odd name`</code></td><td>backticks for any column with spaces or symbols</td></tr>
</table>
<h3>Your own variables</h3>
<p>In the <b>Variables</b> tab under the preview, define names such as
<code>ratio = Fe/Cu</code> or <code>pctFe = 100*Fe/total</code> once and use them in every panel,
rule and filter. Variables may use other variables.</p>
<h3>Colour by a condition</h3>
<p>In the <b>Groups</b> tab set <i>Group / colour by</i> to <b>By my rules</b>, then add rules such as
<code>Fe/Cu &lt; 0.5</code> → red. The first rule that matches wins; everything else is grey “Other”.
Samples, classes and rules can all be hidden, renamed, recoloured and reordered.</p>
<h3>Statistics</h3>
<p>Box, violin, bar and histogram panels compare their groups with a t-test, Mann-Whitney, KS,
ANOVA or Kruskal-Wallis (with Holm or Bonferroni correction). Results are listed in the
<b>Statistics</b> tab and drawn as brackets. Scatter panels can show a fit line with r and R².</p>
<h3>More ways to play</h3>
<p><b>Gallery</b> shows every chart type drawn with your own particles: double-click one to add it.
<b>Surprise me</b> tries a random look (Ctrl+Z goes back). Scatter panels can draw ellipses or
outlines around each group, a running median, histograms along the edges and a zoom inset
(right-click the plot ▸ Extras). New charts: ECDF, lollipop / dumbbell, treemap and a particle
timeline. <b>Figure</b> settings have a text-and-axes colour (for dark slides) and a
hand-drawn mode.</p>
<h3>Everything the result nodes do</h3>
<p><b>Add panel ▸ Like a node of the app</b> (also in the Gallery and on right-click) recreates the
Histogram, Bar Chart, Box Plot, Correlation, Pie, Composition, Heatmap, Molar Ratio, Isotope Ratio,
Ternary, Single/Multiple, Correlation Matrix, Concentration, Network and Clustering figures, ready to change.
Their options are all here: particles per mL, saturation filter, percentile trim, minimum particles,
bin width in decades, median / mean / mode lines, shaded SD / IQR / percentile bands, detection-limit
lines, raincloud violins, detection-frequency bars, “Others” slices, geometric-mean heatmaps with spread,
zero handling and Δr matrices, the Poisson counting band and natural abundance ratio for isotope ratios,
ternary filters and mean composition, and <b>Groups ▸ One small plot per group</b> for the nodes'
individual subplots.</p>
<h3>Designs</h3>
<p><b>Designs ▸ Save current design</b> stores the whole figure (layout, styles, variables) so you can
apply it to another sample in one click, or export it to a file to share.</p>
<h3>Anything else</h3>
<p>Choose <b>Python code</b> as the chart type to draw with matplotlib yourself:
<code>ax</code>, <code>df</code>, <code>groups</code> and <code>col("Fe/Cu")</code> are ready to use.</p>
"""
