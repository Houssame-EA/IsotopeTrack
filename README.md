# IsotopeTrack

<div align="center">

**A fast, free, and open-source desktop application for single-particle ICP-ToF-MS data analysis**

[![Docs](https://img.shields.io/badge/docs-readthedocs-blue.svg)](https://isotopetrack.readthedocs.io/en/latest/)
[![Version](https://img.shields.io/badge/version-1.16.0-blue.svg)](https://github.com/Houssame-EA/IsotopeTrack/releases)
[![License: GPL v3](https://img.shields.io/badge/License-GPLv3-blue.svg)](https://www.gnu.org/licenses/gpl-3.0)
[![Python](https://img.shields.io/badge/python-3.10%2B-blue.svg)](https://python.org)
[![Platform](https://img.shields.io/badge/platform-macOS%20%7C%20Windows-lightgrey.svg)](https://github.com/Houssame-EA/IsotopeTrack/releases)
[![DOI](https://img.shields.io/badge/DOI-10.1071%2FEN25111-green.svg)](https://doi.org/10.1071/EN25111)

<img src="images/mainwindow.png" width="850" alt="IsotopeTrack main window">

</div>

---

## Downloads

| Platform | Requirements | Download |
|----------|-------------|----------|
| **macOS — Apple Silicon** | macOS 14.0 (Sonoma) or later · 4 GB RAM (8 GB recommended) | [IsotopeTrack_M.dmg](https://github.com/Houssame-EA/IsotopeTrack/releases/latest) |
| **Windows** | Windows 10 (64-bit) or later · 4 GB RAM (8 GB recommended) | [IsotopeTrack_Setup_W.exe](https://github.com/Houssame-EA/IsotopeTrack/releases/latest) |

---

## Key Features

- **Multi-isotope** single-particle detection across all measured elements simultaneously
- **Five detection methods** — Automatic, Gaussian, Compound Poisson Log-Normal, CPLN lookup table, and Manual threshold
- **Single-ion distribution (SIA)** support — per-isotope σ fitted from real single-ion data
- **Detector linear-range filter** — particles above each isotope's linear limit marked or left out; the limit is measured in each sample from the isotopes of the element, or follows from the mass (*Dev new*)
- **Coincidence** — peaks of different isotopes become one particle by their overlap (percentage of your choice), or by the distance of their centres, learned from your samples (Dev new)
- **Warnings about the data** — signal drift, short spikes, saturation and masses closed by the autoblanker in the main window, signal drift, spikes, closed masses and points off the line in Sensitivity and Transport Rate, each with a suggestion that can be applied and taken back
- **Transport rate calibration** — liquid weight, particle number, and particle mass methods
- **Ionic calibration** — force through zero, linear and weighted linear fits, with the best R² for every isotope in one click
- **16 result plot types** on a drag-and-drop canvas — histograms, heatmaps, correlation, clustering, isotope ratios, ternary plots, network graphs, and more
- Supports **Nu Vitesse folders** (`run.info`), **TOFWERK** (`.h5`), and **CSV** formats
- Built-in **materials database** with mass fraction and density lookup
- **Batch processing** and CSV export
- **Interactive in-app documentation** — Help → User Guide (clickable screenshots of every window), Help → Detection Methods (each method with an example that you can change) and Help → Equations (every equation in LaTeX with worked examples and linked references)

---

## Recommended Workflow

### 1 · Load Sample Data
Click **Import Data** in the *File* menu or sidebar. Load all samples you plan to analyze in a single session to ensure consistent processing parameters.

### 2 · Choose Isotopes
Use the periodic table interface to select the isotopes of interest. Selected isotopes are carried automatically into all calibration panels.

### 3 · Look at the Warnings
A blue button at the top right says when a signal drifts or has short spikes, when particles are too high for the detector, or when the autoblanker closed a mass. Each message has a suggestion that you can apply and take back. Nothing is changed by itself.

### 4 · Ionic Calibration (Sensitivity)
Configure ionic calibration to convert raw counts to mass. Use `-1` to exclude samples from specific calibration sets. When a standard was measured several times, **Drift and correction** shows its signals next to each other, with the drift and the signal after the correction. IsotopeTrack fits three calibration models. Force through zero is used until you choose another one, or **Auto (Best R²)** for the best one of every isotope. A slope can also be typed by hand.

### 5 · Transport Rate Calibration
Calibrate aerosol transport efficiency using one of three methods: liquid weight, particle number, or particle mass. Average multiple measurements or select the most reliable single value.

### 6 · Mass Fraction & Density
For each sample, specify the mass fraction of the target element and the particle density from the built-in materials database.

### 7 · Detect the Particles
Start with the **Automatic** method. Change the alpha error rate, minimum points, watershed splitting and more for each element or via **Batch Edit Parameters**, choose how coincident peaks are put together, then click **Detect Peaks**.

### 8 · Review Results in Canvas
Use the drag-and-drop results canvas to visualize and validate the analysis. Add plot nodes, adjust parameters, and explore multi-element relationships interactively.

### 9 · Export Data
Export a **summary file** (all samples and elements, statistics, concentrations, calibration info) and/or **sample files** (individual particle data per sample).

---

## User Guide

The full **interactive user guide** ships inside the application (**Help → User Guide**): every screenshot below is clickable there, with a detailed explanation of each region, guide-wide search, and region-by-region navigation. The sections below mirror it — click any section to expand it.

<details>
<summary><b> The Main Window</b></summary>

<br>

<img src="images/mainwindow.png" width="850">

The main window is organised around five areas:

- **Sidebar** — calibration tools (Transport Rate, Sensitivity, Calibration Info) and sample management (Import Data, Add/Edit Elements, Results, Export, Sample List).
- **Data Visualization** — the raw signal of the selected isotope with zoom/pan, Time, Count and Spectrum views, and the detection overlay after running Detect Peaks.
- **Particle summary statistics** — per-element particle counts, background, threshold, masses and concentrations.
- **Particle peak detection parameters** — one row per isotope: detection method, sigma, manual threshold, min points, alpha, iterative background, window size, integration method, watershed splitting and valley ratio. Above it: the search, sigma, the single-ion distribution and the **coincidence** method. Below it: Batch Edit Parameters, Multi-Signal View, Detect Peaks, and the Linear-range filter.
- **Results** — the detected peaks of the selected element (Single Element) or the multi-element particles of the selected sample.

A click on the title of the last three hides them, and the plot gets the room.

The units, the decimals and the notation (decimal or scientific) of the whole app are chosen in one place: **Tools → Settings… → Units & Format**. The tables, the figures, Insights, the calibration windows and the exported files follow.

When something may be wrong with the open sample, a **blue button** and a message appear at the top right — signal drift, a spiked signal, saturation, or times that the autoblanker closed — with a suggestion that you can apply and take back. A click anywhere else hides the message, the button stays:

<img src="images/warning_card.png" width="600">

</details>

<details>
<summary><b> Getting Started — welcome screen and data import</b></summary>

<br>

The welcome screen is the fastest way to begin: import data, load a saved `.itproj` project, or open a new window.

<img src="images/welcome.png" width="550">

**Import Data** asks for the data source type — Nu folders (with `run.info`), delimited data files, or TOFWERK `.h5`:

<img src="images/data_source.png" width="500">

For delimited files, the **File Import Configuration** dialog shows each file as it sits on disk — metadata lines included — and finds the separator, the encoding and the row holding the column names for you. You map the isotopes yourself, with **Detect isotopes** as a shortcut, then set the time column and dwell. **Apply to files…** carries a setup across the batch, and **Previous setup…** recalls one of your last five imports:

<img src="images/csv.png" width="750">

Every user action, warning and error of the session is recorded in the **Application Log** (View → Show Application Log) — invaluable when reporting an issue:

<img src="images/log.png" width="750">

</details>

<details>
<summary><b> Elements & Signals — periodic table, signal views, multi-element particles</b></summary>

<br>

**Left-click** an element to select its most abundant low-interference isotope; **right-click** to choose specific isotopes. Elements in white were not measured in the open sample. Radioactive elements, such as Tc and Pm, cannot be selected. Common standard solutions are in the preset list, and a selection can be saved in a file.

<img src="images/periodic_table.png" width="750">

Each isotope takes the closest measured mass. **Masses…** shows them, and another mass can be chosen when an isotope takes the wrong peak:

<img src="images/isotope_masses.png" width="650">

After **Detect Peaks**, the signal view overlays the background level, detection threshold, integrated points (orange) and peak maxima (green):

<img src="images/signal.png" width="850">

Zooming shows exactly how each transient was integrated:

<img src="images/signal_zoom.png" width="850">

Selecting a row in the results table highlights that particle in red:

<img src="images/element_signal.png" width="850">

**Multi-Signal View** plots several isotopes together — coincident peaks reveal multi-element particles. Selecting one in the results shows every isotope of it:

<img src="images/multi_signal_display.png" width="450">
<img src="images/particle_signal.png" width="850">

**Plot Settings** (right-click a plot) changes fonts, colours, lines and the grid. The app keeps them for every sample and the next start:

<img src="images/signal_plot_settings.png" width="450">

</details>

<details>
<summary><b> Detection & SIA — batch parameters, single-ion distribution, linear-range filter</b></summary>

<br>

**Batch Edit Parameters** gives the ticked settings to any set of isotopes and samples at once. A setting that has different values now starts without a tick, so nothing is lost by accident:

<img src="images/Batch_parameters.png" width="600">

Upload a **single-ion distribution** (Nu Vitesse or TOFWERK) to fit the log-normal σ of the detector response — per mass or globally, with outlier flagging:

<img src="images/SIA_1.png" width="650">
<img src="images/SIA_2.png" width="650">

The **detector linear-range filter** flags particles whose highest point is above their isotope's limit, measured in each sample: the abundant isotope is compared with the rarer isotopes of the same element in the same particles, and the limit is where 5 % of its counts are lost. An element with one isotope, or with too few large particles, gets its limit from the mass (*Dev new*): the limit goes up with the mass in the same way in every session, and the elements that show theirs in the sample tell how high it is. This was tested on a Nu Vitesse with dwell times of 0.1 to 0.8 ms; for other runs, such as TOFWERK, a limit can be typed. The limits of every session are kept in the **Saturation history**, and the curve can be fitted again from them. Flagged events are only marked, or left out for all isotopes with their time. Red marks a particle above its own limit, grey one removed because another isotope of the same particle was above its limit:

<img src="images/non-linear.png" width="850">
<img src="images/filter_non_linear.png" width="600">
<img src="images/saturation_history.png" width="600">

</details>

<details>
<summary><b> Calibration — sensitivity, transport rate, mass fraction, dilution, isobaric correction</b></summary>

<br>

**Ionic Calibration** (sidebar → Sensitivity): load standards, enter concentrations (`-1` excludes a sample), and review the fits — slope, intercept, BEC, R², LOD and LOQ per isotope. Click a point to exclude it from the fit; an orange ring marks one that is not on the line of the others.

<img src="images/calibration_1.png" width="850">
<img src="images/calibration_2.png" width="850">

**Transport Rate Calibration** offers three methods — liquid weight, mass based, and number based:

<img src="images/TE.png" width="850">
<img src="images/TE_mass_based.png" width="850">
<img src="images/TE_number_based.png" width="850">

**Calibration Info** shows everything on one page: which transport methods are in use, and the full per-isotope table with MDL/MQL (fg) and SDL/SQL (nm):

<img src="images/calibration_info.png" width="850">

The **Mass Fraction Calculator** converts compound formulas (e.g. TiO2, Fe3O4) into mass fractions, molecular weights and densities from the built-in materials database:

<img src="images/mass_fraction.png" width="850">

**Dilution factors** (auto-detected from sample names) correct reported particles/mL, and **Isobaric Correction** subtracts isobaric interferences with editable per-analyte equations and a live before/after preview:

<img src="images/dilution.png" width="500">
<img src="images/isobaric_correction.png" width="750">

</details>

<details>
<summary><b> Results Canvas — node-based workflow builder</b></summary>

<br>

The results canvas is a **Workflow Builder**: drag data blocks (Single Sample, Multiple Sample, Batch Windows, Particle Filter) and visualization blocks (histogram, correlation, clustering, ternary, network, Figure Builder…) onto the canvas and connect them.

<img src="images/Canvas_results_1.png" width="850">
<img src="images/Canvas_results_2.png" width="850">

**Insights** searches the samples by itself and lists what stands out, with the plot that shows it:

<img src="images/insights.png" width="350">

Sample nodes select and group samples (replicates can be combined automatically); the **Particle Filter** node keeps particles by elemental composition, element count, or per-element signal thresholds:

<img src="images/single_sample_results.png" width="550">
<img src="images/multi_sample_results.png" width="550">
<img src="images/Particle_filter.png" width="600">

Every plot window has format settings, quantity configuration (counts, mass, moles, diameter, element groups summed per particle) and publication-quality figure export:

<img src="images/histogram.png" width="650">
<img src="images/plot_settings.png" width="350"> <img src="images/configuration_settings.png" width="360">
<img src="images/export_figure.png" width="300">

</details>

<details>
<summary><b> Export — sample files and summary file</b></summary>

<br>

Choose the data type (Element or Particle), the samples, and the outputs: **sample files** (particle-by-particle data) and/or a **summary file** (statistics, concentrations, calibration info for all samples). Dilution factors can be set right from the export dialog.

<img src="images/export_csv.png" width="450">

</details>

---

## Data Loading

### Supported Formats
- **Folder with `run.info`** — Raw data from Nu Vitesse instruments
- **TOFWERK `.h5`** — HDF5 acquisition files
- **Data files** — Delimited/spreadsheet time-series data (`csv`, `txt`, `xls`, `xlsx`, `xlsm`, `xlsb`)

### CSV Format Requirements
- One row per dwell, one column per isotope. The import window finds the row with the column names; lines above it are fine
- **Detect isotopes** reads names such as `107Ag`, `Ag107` or `Fe56 -> 56`; any other column can be mapped by hand
- A time column (`s`, `ms`, `µs` or `ns`), or a dwell time that you type
- Data in counts or counts per second

### Example Data
Example datasets for trying out IsotopeTrack (ionic calibration sets, transport efficiency standards, and multi-element nanoparticle samples) are available as zip files in the [example-data release](https://github.com/Houssame-EA/IsotopeTrack/releases/tag/example-data). Download, unzip, and import via **File → Import Data**.

---

## Detection Methods

| Method | Description |
|--------|-------------|
| **Automatic** (default) | Gaussian when the background is above about 10 counts, CPLN table below |
| **Gaussian** | Background mean plus z standard deviations, z from the Alpha error rate; for high backgrounds |
| **Compound Poisson Log-Normal** | Threshold from the compound Poisson–log-normal distribution of ToF single-ion signals |
| **CPLN table** | Same quantile drawn from a precomputed λ×σ lookup table for speed and accuracy |
| **Manual** | User-defined threshold value |

The table is about the threshold. **Help → Detection Methods** also explains, with examples that you can change, how peaks are integrated and split, how they are put together (**Coincidence**), and what the app does about **signal drift**, short spikes, **saturation** and the **autoblanker**.

Every equation behind these methods — with parameter definitions, worked numerical examples, and clickable literature references — is documented in the app under **Help → Equations**.

---

## Export Options

### Summary File
Statistical summaries (mean, median, standard deviation), particle concentrations, size distributions, calibration information and method parameters for all samples and elements.

### Sample Files
Individual particle data for each sample with complete particle-by-particle information, peak characteristics, and integration results.

---

## Acknowledgements

IsotopeTrack builds upon the work of the spICP-MS community. We are deeply grateful to all scientists whose published methodologies, open-source tools, and foundational research form the scientific backbone of this software.

### SPCal

We particularly acknowledge **SPCal**, developed by T. E. Lockwood, R. Gonzalez de Vega, L. Schlatt, and D. Clases. Certain algorithmic approaches and detection methods implemented in IsotopeTrack were informed by their work. The lookup table `processing/cpln_quantiles.npz` is taken unchanged from [SPCal](https://github.com/djdt/spcal) (GPL-3.0-or-later).

> Lockwood, T. E., Gonzalez de Vega, R., & Clases, D. (2021). *An interactive Python-based data processing platform for single particle and single cell ICP-MS.* Journal of Analytical Atomic Spectrometry, **36**(11), 2536–2544.
> [https://doi.org/10.1039/D1JA00297J](https://doi.org/10.1039/D1JA00297J)


If you use IsotopeTrack in your research, please cite if not enjoy using it:

> Ahabchane H, Goodman A, Hadioui M, Wilkinson K. *IsotopeTrack: A fast and flexible application for the analysis of SP-ICP-TOF-MS datasets.* Environmental Chemistry 2026; EN25111.
> [https://doi.org/10.1071/EN25111](https://doi.org/10.1071/EN25111)

---


The methodologies implemented in IsotopeTrack are based on the following studies.

**Transport efficiency & quantification**

> Pace, H. E., Rogers, N. J., Jarolimek, C., Coleman, V. A., Higgins, C. P. & Ranville, J. F. (2011). *Determining transport efficiency for the purpose of counting and sizing nanoparticles via single particle ICP-MS.* Analytical Chemistry, **83**(24), 9361–9369.
> [https://doi.org/10.1021/ac201952t](https://doi.org/10.1021/ac201952t)

> Laborda, F., Bolea, E. & Jiménez-Lamana, J. (2014). *Single particle inductively coupled plasma mass spectrometry: a powerful tool for nanoanalysis.* Analytical Chemistry, **86**(5), 2270–2278.
> [https://doi.org/10.1021/ac402980q](https://doi.org/10.1021/ac402980q)

> Hadioui, M., Knapp, G., Azimzada, A., Jreije, I., Frechette-Viens, L. & Wilkinson, K. J. (2019). *Lowering the size detection limits of Ag and TiO2 nanoparticles by single particle ICP-MS.* Analytical Chemistry, **91**(20), 13275–13284.
> [https://doi.org/10.1021/acs.analchem.9b04007](https://doi.org/10.1021/acs.analchem.9b04007)

**Particle detection & thresholding**

> Gundlach-Graham, A., Hendriks, L., Mehrabi, K. & Günther, D. (2018). *Monte Carlo simulation of low-count signals in time-of-flight mass spectrometry and its application to single-particle detection.* Analytical Chemistry, **90**(20), 11847–11855.
> [https://doi.org/10.1021/acs.analchem.8b01551](https://doi.org/10.1021/acs.analchem.8b01551)

> Hendriks, L., Gundlach-Graham, A. & Günther, D. (2019). *Performance of sp-ICP-TOFMS with signal distributions fitted to a compound Poisson model.* Journal of Analytical Atomic Spectrometry, **34**(9), 1900–1909.
> [https://doi.org/10.1039/C9JA00186G](https://doi.org/10.1039/C9JA00186G)

> Gundlach-Graham, A. & Lancaster, R. (2023). *Mass-dependent critical value expressions for particle finding in single-particle ICP-TOFMS.* Analytical Chemistry, **95**(13), 5618–5626.
> [https://doi.org/10.1021/acs.analchem.2c05243](https://doi.org/10.1021/acs.analchem.2c05243)

> Lockwood, T. E., Schlatt, L. & Clases, D. (2025). *SPCal — an open source, easy-to-use processing platform for ICP-TOFMS-based single event data.* Journal of Analytical Atomic Spectrometry, **40**(1), 130–136.
> [https://doi.org/10.1039/D4JA00241E](https://doi.org/10.1039/D4JA00241E)

> Lockwood, T. E., Gonzalez de Vega, R., Schlatt, L. & Clases, D. (2025). *Accurate thresholding using a compound-Poisson-lognormal lookup table and parameters recovered from standard single particle ICP-TOFMS data.* Journal of Analytical Atomic Spectrometry, **40**(10), 2633.
> [https://doi.org/10.1039/D5JA00230C](https://doi.org/10.1039/D5JA00230C)

**Clustering of multi-element particle data**

> Tharaud, M., Schlatt, L., Shaw, P. & Benedetti, M. F. (2022). *Nanoparticle identification using single particle ICP-ToF-MS acquisition coupled to cluster analysis. From engineered to natural nanoparticles.* Journal of Analytical Atomic Spectrometry, **37**, 2042–2052.
> [https://doi.org/10.1039/D2JA00116K](https://doi.org/10.1039/D2JA00116K)

> Erfani, M., Baalousha, M. & Goharian, E. (2023). *Unveiling elemental fingerprints: a comparative study of clustering methods for multi-element nanoparticle data.* Science of The Total Environment.
> [https://www.sciencedirect.com/science/article/abs/pii/S0048969723058035](https://www.sciencedirect.com/science/article/abs/pii/S0048969723058035)

> Cuss, C. W., Benedetti, M. F., Costamanga, C., Mesnard, L. & Tharaud, M. (2025). *Self-organizing maps for the detection and classification of natural nanoparticles, nanoparticle systems and engineered nanoparticles characterized using single particle ICP-time-of-flight-MS.* Journal of Analytical Atomic Spectrometry, **40**, 2471.
> [https://doi.org/10.1039/D5JA00179J](https://doi.org/10.1039/D5JA00179J)

The complete reference list — including the foundational statistics and every clustering algorithm and validity index — is available inside the application under **Help → Equations**, with clickable citations throughout.


## Contributors

Thanks to everyone who has contributed to building IsotopeTrack:

| Contributor | Name |
|---|---|
| <a href="https://github.com/1nvertedProtagonist"><img src="https://github.com/1nvertedProtagonist.png?size=80" width="40" height="40" alt="1nvertedProtagonist"></a> | [1nvertedProtagonist](https://github.com/1nvertedProtagonist) — Bogdan-Vladimir Damian |
| <a href="https://github.com/TNTY100"><img src="https://github.com/TNTY100.png?size=80" width="40" height="40" alt="TNTY100"></a> | [TNTY100](https://github.com/TNTY100) — Yohan Thibault |
| <a href="https://github.com/apps/github-actions"><img src="https://avatars.githubusercontent.com/in/15368?s=80&v=4" width="40" height="40" alt="github-actions[bot]"></a> | [github-actions[bot]](https://github.com/apps/github-actions) — automation/CI bot |
| <a href="https://github.com/Houssame-EA"><img src="https://github.com/Houssame-EA.png?size=80" width="40" height="40" alt="Houssame-EA"></a> | [Houssame-EA](https://github.com/Houssame-EA) — Houssame-Eddine Ahabchane |

---

## Use of AI Tools

Parts of IsotopeTrack's code, tests and documentation were written with the help of AI coding assistants. Every AI-assisted change is reviewed, tested and approved by the maintainers before it is merged, and the scientific methods follow the published work cited above.

---

## License

IsotopeTrack is free and open-source software released under the [GNU General Public License v3.0](LICENSE).
