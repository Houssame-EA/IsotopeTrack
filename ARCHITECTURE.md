# IsotopeTrack architecture

> This file describes how the code is organised today, the structure we are
> moving towards, and the order of the move. Each step of the migration updates
> the status table in section 5. Section 6 lists features planned for later.

IsotopeTrack is a PySide6 desktop application for single-particle ICP-ToF-MS
data: it loads raw instrument data, detects particles, calibrates them into
mass, moles and diameter, and analyses them in a node-based results canvas.

## 1. The code today

| Folder | What is in it |
|---|---|
| `Run.py` | Start-up: shows the start screen, loads the libraries and the app behind it, then opens the main window. Nothing large may be imported at its top. |
| `core/`, `app/`, `ui/` | The structure of section 2, with the parts that have moved so far. `MainWindow` (`ui/main_window.py`, ≈600 lines) holds the open project and puts the parts together. |
| `loading/` | Readers for Nu Vitesse and TOFWERK data, CSV import (`loading/csv/`), blanking, tuning, raw spectrum, single-ion distribution (SIA). |
| `processing/` | Peak detection and the registry of detection methods. |
| `calibration_methods/` | Transport efficiency (number, mass, input) and sensitivity (ionic) calibration windows and maths. |
| `save_export/` | Project save/load (`.itproj`), autosave, CSV/Excel export, calibration storage. |
| `results/` | The figures of the results canvas (`figures/`, all on `figures/base/`), the canvas itself with its nodes, links and figure windows (`canvas/`), clustering (`cluster/`: the computing in `fitter.py` and its neighbours, without a window; what is said about each group in `groups.py`, its name in `names.py`; the window in `window/`, the sweep in `sweep/`), Insights (`insights/`: the order of a search is in its `__init__.py`; one file for each kind of search in `searches/`, their figures in `figures/`, a page about groups for a Figure Builder in `stories.py`, what is seen in `panel/`), Figure Builder (`figure_builder/`: the data and the parts of a chart in `core/`, the kinds of chart in `charts/`, the window in `ui/window/`), AI assistant (`ai/`). |
| `widget/` | Reusable widgets. |
| `tools/` | A mix: theme, logging, help and tutorial, particle classifier, mass-fraction calculator, update checker, dialogs. |
| `utils/` | Small helpers: units, dilution, interferences, isobaric correction, number formatting. |
| `tests/` | pytest suite (≈4,400 tests). |

**What makes it hard to work on today**

1. **One sample's data still goes by ~25 names on `MainWindow`**
   (`data_by_sample`, `time_array_by_sample`, `sample_detected_peaks`,
   `sample_particle_data`, `sample_run_info`, …). The data itself is in one
   `Sample` object per sample since step 1; the names are views on it.
2. **The same information exists in several forms**: peaks per isotope,
   particles built from them, filtered copies, mass fields stored inside each
   particle, copies made by the canvas.
3. **Interface, logic and data are mixed** in some files outside the main
   window, such as `tools/particle_filter.py`.

## 2. Where we are going

```
IsotopeTrack/
├─ core/                 no Qt: plain Python + numpy, fully testable
│   ├─ model/            Project, Sample, Isotope, ParticleTable  (the data, one home)
│   ├─ detection/        thresholds, peak finding, building particles
│   ├─ calibration/      transport efficiency, sensitivity, mass / moles / diameter
│   └─ io/               Nu, TOFWERK and CSV readers; project save and load
├─ app/                  coordinates the work: "load these folders",
│                        "detect sample X", "apply the saturation filter"
├─ ui/                   display and user input only
│   ├─ main_window.py    holds the open project and puts the parts together
│   ├─ menu_bar.py, sidebar.py, status_bar.py, results_canvas.py
│   ├─ session.py        how a window begins and ends
│   ├─ panels/           sample list, parameters, results tables, signal plot, spectrum
│   └─ dialogs/          calibration, dilution, units, saturation, help, …
├─ results/              canvas and figures, all on one shared base
└─ tests/                mirrors the folders above
```

### The rules

1. **Dependencies go one way: `ui` → `app` → `core`.** `core` never imports Qt
   or anything from `app`/`ui`. A widget may call `app`; `app` never imports a
   widget.
2. **Every piece of data has one owner.** A sample's signals, peaks, particles
   and info live in its `Sample` object. Removing a sample is dropping one
   object.
3. **One name per isotope everywhere** (`"56Fe"`), through `Isotope`. Masses and
   display labels are properties of the isotope, not separate keys.
4. **Derived values are computed, not copied.** Mass, moles and diameter come
   from the particle table and the calibration. They are recomputed when the
   calibration changes, never stored inside each particle.
5. **Sharing is read-only.** The canvas and figures read views (masks) of a
   sample's particle table. They never modify it.

### The data model

```
Project
 ├─ isotopes      {"56Fe": Isotope(mass, element, label)}
 ├─ calibration   transport rate, sensitivity, the fit chosen for each isotope
 └─ samples       {"2709a_1": Sample}

Sample
 ├─ info          run info, method, tuning, measured masses, blanking, analysis date, dwell time, dilution, source folder
 ├─ signals       time + {isotope → signal}, unselected isotopes kept in reserve
 ├─ detection     {isotope → parameters + peaks}
 └─ particles     ParticleTable: one row per particle, sparse per-isotope columns
```

## 3. Where does X go?

| I want to… | Put it in |
|---|---|
| Read a new instrument format | a reader in `loading/`, its kind in `source_kind()`, what it tells about a run in `DETAIL_READERS` and its signals in `SampleReader` (`loading/sample_reader.py`), and its button in `SOURCES` (`ui/dialogs/open_data.py`) |
| Change what happens when samples are imported or isotopes are chosen | `ui/importing.py` has the steps in their order, `ui/dialogs/open_data.py` the questions and messages. What is kept of a sample goes through `app/samples.py`; `app/isotopes.py` finds the signals of an isotope in memory, in the project or in the runs |
| Read a data file (CSV, text, Excel) in another way | `loading/csv/reader.py`. A *setup* says how one file is read; the import window makes it and the sample keeps it |
| Open a sample, or list the samples again after a change | `window.sample_table.open(name)` and `window.sample_table.refresh()` (`ui/panels/samples.py`) |
| Add a detection method | `core/detection/`, registered in the detection registry |
| Add a detection setting | its default in `core/detection/settings.py` and its column in `tools/parameters_table.py`. The settings belong to the sample and the table only shows them: change one only through `change_settings()` in `app/detection.py` |
| Know or change what Detect Peaks goes through | `waiting()`, `mark()` and `detect()` in `app/detection.py`. An isotope waits when its settings or exclusion regions are not those of its last detection |
| Leave out a time range of a sample | `core/detection/exclusions.py`, used by the detection, the analysis time, the signal statistics and the Transport Rate windows |
| Change something in the Transport Rate windows of the number and the mass method | what both do in `ParticleMethod` (`calibration_methods/te_window.py`), the rest in `TE_number.py` or `TE_mass.py`. A sample or an ionic standard is a `Run` (`te_runs.py`): its signal, its times that are left out and its particles go with it. The ionic standards are in `te_standards.py`, the table with the detection settings in `te_parameters.py` |
| Change something in the Sensitivity window | The standards are `Standard` objects (`core/calibration/standards.py`): the signals of all masses of a run, and its times that are left out. The fits, the slopes typed by hand and the checks are in `SensitivityFits` (`core/calibration/sensitivity_fits.py`), without a window. The window is `calibration_methods/ionic_CAL.py`; its table of concentrations is in `ionic_table.py`, the reading in `ionic_runs.py`, its tabs in `ionic_manual.py` and `ionic_results.py`, the drift on the signals in `drift_plot.py` |
| Read a concentration or an element in the name of a standard, or change a unit | `core/calibration/concentrations.py` |
| Change how a line is fitted through standards, or its LOD and LOQ | `core/calibration/regression.py`, for the Sensitivity and the Transport Rate windows |
| Add a calibration method | `core/calibration/` (maths) + `ui/dialogs/` (window). Counts become amounts only through `window.calibration.counts_per_fg(isotope)`, so that tables, figures and exports agree |
| Work something out from the calibration | `update()` in `app/calibration.py`: it runs after every change of the calibration |
| Show another number about the detected particles | `summary_of()` in `app/results.py` works it out, `ui/panels/summary.py` shows it |
| Change what the Time, Count or Spectrum view shows | `ui/panels/signal_plot.py`, `count_plot.py` or `spectrum_plot.py`. Each has a `refresh()` that draws the open isotope of the open sample; `window.plot_panel.refresh()` is enough after any change |
| Change how a plot looks, or add a plot with Plot Settings | `widget/plot_look.py`. What the user changed is kept for a kind of plot (`look_kind`: `"time"` for signals, `"calibration"` for fits) and put on the plot again after each drawing with `wear_look()`; a plot never sets a font or a color of the user by itself. The window is `widget/plot_settings.py`. The plots are `StyledPlotWidget` and `EnhancedPlotWidget` (`custom_plot_widget.py`), `calibration_plot.py` and `spectrum_plot.py`, their buttons are in `plot_tools.py` |
| Add a view next to Time, Count and Spectrum | a plot with a `refresh()`, and its button in `VIEWS` (`ui/panels/plots.py`) |
| Draw the signal of an isotope with its peaks | `trace_of()` in `app/signals.py` gives the signal, its time, peaks and levels; `draw_detection()` in `ui/widgets/signal_curves.py` draws them, in the main window and in the Transport Rate windows |
| Use the resolved spectrum of a sample | `spectrum_of()` and `check_peak()` in `app/spectrum.py` |
| Use the sample that is open | `window.data`, `time_array`, `detected_peaks` and `multi_element_particles` are its signals, times, peaks and particles. They cannot be assigned: change what the sample holds, then call `window.show_open_sample()` |
| Name an isotope | `"56Fe"` everywhere. `isotopes_of(window.selected_isotopes)` gives `Isotope` objects with `.name`, `.mass` and `.element`; `Isotope.named("56Fe")` finds one from its name. Never build or cut such a text by hand |
| Use the signal of an isotope | `window.data_by_sample[sample]["56Fe"]`; an isotope that is not in it was not measured. `isotope_at(mass, signals)` (`core/model`) gives the isotope that is measured at a mass, such as one that interferes. An isobaric correction replaces the signal; `measured_signals()` in `app/isobaric.py` gives the one from before |
| Keep one more thing about each isotope in a project | a dictionary by name. A project file has the names of version 1.15, `"Fe-55.9349"`, and the mass for a signal: `core/io/isotopes.py` changes them when a project is saved or opened, and is the only place that knows them. Add an entry to its `BY_ISOTOPE` or `BY_SAMPLE` only when an older version must read it |
| Change which measured mass an isotope takes | `MassRules` (`core/model/masses.py`): the largest difference, and the masses that the user chose. Everything that looks for a mass asks `window.mass_rules`: the readers, the reserve of a project, the periodic table, Sensitivity and Transport Rate. `app/isotope_masses.py` lists the isotopes and changes the project; the signals from before stay with the sample (`other_masses`), so that nothing is lost when a run is gone, `ui/dialogs/isotope_masses.py` is the window |
| Read a mass, an abundance or a density | `element_data()` in `core/model/elements.py`, the periodic table of the app. `is_natural(symbol)` says whether an element has an isotope in nature; the others (Tc, Pm, Po, …) cannot be selected |
| Show an amount in the units of the Settings | `units` (`utils/unit.py`) converts and names the unit. In a table or a box where the user types: `show_amounts()`, `AmountDelegate` and `AmountBox` (`ui/widgets/amounts.py`). The texts and values behind them stay in fg, fmol, nm and ppb, also in a project. In the exported files, `save_export/concentrations.py`. The Settings are the only place where a unit is chosen |
| Write an amount with the decimals and the notation of the Settings | `units.text(value, kind, ".3g")` (`utils/unit.py`): the last one is the format while the user leaves it to the app. In a figure `chosen_number()` (`results/figures/base/names.py`), which writes powers of ten. The axes follow by themselves: those of pyqtgraph by their name (`utils/notation.py`), those of Matplotlib with `write_powers()` (`results/figures/base/power_ticks.py`). Numbers of particles, times, ratios and percentages do not follow |
| Give a button an icon that another window has too | `ui/icons.py` |
| Find out why the app crashed or froze | the files beside the logs: `isotope_track_crash_…` (`utils/crash_trace.py`) and `isotope_track_freeze_…` (`utils/freeze_trace.py`), which also writes in the log which window locks the others |
| Draw in a colour that can be seen on light and dark | `visible_on()` (`utils/contrast.py`) |
| Change what Undo takes back | `_NAMES` in `tools/undo_manager.py`: the settings of the user, by the name that the message shows. What the app works out (thresholds, limits, states) is not in it. A change is seen by itself, because it sets `window.unsaved_changes` |
| Add a figure to the canvas | a package in `results/figures/`, with one line in `FIGURES` (`results/figures/catalog.py`): the palette, the icon, the menu and the projects follow from it. In the package, `node.py` has the node (`FigureNode`), `data.py` its settings and its numbers, without Qt, `settings.py` the settings window (`SettingsWindow`) and `window.py` the drawing (`PlotWindow` for pyqtgraph, `MatplotlibWindow` for Matplotlib) |
| Change something in all figures | `results/figures/base/`. One file for each topic: `axes`, `bars`, `bins`, `histograms`, `scatters`, `legends`, `marks` (lines, bands, text boxes), `cuts` (a part left out of the y axis), `color_bars`, `tables` (numbers and names only where there is room for them), `pies`, `missing` (the message about particles without a mass, size or number of moles), `palette`, `names` (how an isotope is written), `fonts`, `typed_texts` (titles and axis names that the user typed), `boxes` and `settings` (settings windows), `export`, `grounds` (which ink can be read on a background, also in an export in black or white) |
| Add a kind of node to the canvas | the node, a `WorkflowNode` (`results/canvas/node.py`), what is drawn of it, a `NodeItem` (`node_item.py`), and a line for each in `NODE_KINDS` and `NODE_ITEMS` (`kinds.py`). What it takes in and gives out is in `IN_AND_OUT` (`rules.py`) |
| Change the canvas | `results/canvas/`: `scene.py` has the nodes, links and undo, `rules.py` which nodes can be linked, `flow.py` how the data goes over the links and who lets go of it, `link_drag.py` links drawn with the mouse, `view.py` zoom and scrolling, `palette.py` the list on the left, `window.py` the window, `style.py` its colours. Several links change inside `with scene.data_held():`, then `scene.flush_data_flow()` sends the data once |
| Change how figure windows open, close, show their small picture or are saved | `results/canvas/figure_windows.py`. A setting of a figure keeps its name, as projects are read by older versions too |
| Add a panel or dialog | `ui/panels/` or `ui/dialogs/`; it talks to `app/`, never to `core/` data directly. A panel that a click on its title hides is a `FoldableBox`, or has a `FoldTitle` (`ui/widgets/foldable.py`); `ui/page.py` gives the room of a hidden panel to those with `gets_room`, and the plot keeps its height. A dialog is a `PageWindow` (`widget/page_window.py`), which gives the title, the cards, the note, the buttons and the table their look in both themes |
| Add a command to a menu, or a button to the sidebar | `MENUS` (`ui/menu_bar.py`); `CALIBRATION` or `SAMPLES` (`ui/sidebar.py`). Each entry has a name, an icon and what is called with the window |
| Tell the user something | `window.set_status(text)` and `window.set_progress(percent)` for the status bar, `window.notify(text)` for a message that goes away by itself |
| Change what counts as signal drift | `core/checks/drift.py` finds the slow change over a whole run, `app/drift.py` goes through a project and lets the detection follow a drift (Window Size). The runs of a calibration are looked at by the same search |
| Change what counts as a spiked signal | `core/checks/spikes.py` finds the moments in which the background of an isotope goes up or down, puts those of several isotopes together (`moments_of()`), and gives only these points a background of their own (`follow_spikes()`). `app/spikes.py` goes through a project, `ui/warnings/spikes.py` is the warning. In the calibration windows it is `CalibrationSpikes` (`calibration_methods/run_warnings.py`): the time is left out of a standard, a particle sample follows it (`follow_spikes`). The detection setting is `spike_window`, in points; 0 or missing is off |
| Change what happens with the times that the autoblanker closed | `loading/nu_autoblank.py` finds them in the `.autob` files; the points of the signal are NaN then. `core/checks/closed.py` finds these points again, `ui/warnings/closed.py` offers to leave them out as ordinary time ranges (never by itself), and `ui/widgets/closed_bands.py` draws the grey bands |
| Change how the limit of the detector is found | `core/checks/linear_range.py`: an element is compared with its rarer isotopes in its own sample, there is no equation. `app/linear_limits.py` finds and keeps the limits of a project, `app/saturation.py` is the filter, with the limits that the user typed. An element that does not show its own limit gets it from its mass: `core/checks/mass_curve.py` has the curve (Nu, dwell time up to 1.7 ms), `app/mass_limits.py` puts it through the limits of a sample. `app/limit_history.py` keeps the limits of every sample in `saturation_history.json` of the user, `core/checks/curve_fit.py` fits the shape of the curve from them, and `ui/dialogs/saturation_history.py` shows both. A project keeps the shape it was analysed with (`saturation_shapes`). The button is in `ui/dialogs/saturation.py`, the window in `ui/dialogs/saturation_window.py`. How the curve bends depends on the dwell time (`sharpness_at()`) |
| Change what counts as "not linear" | `core/checks/linearity.py`, for the standards and for the particle sizes. The orange ring on the plot of a calibration is the same point |
| Change which peaks make one particle | `core/detection/particles.py` puts peaks together that overlap, `core/detection/coincidence.py` those with close centres: it learns the usual distance of each isotope and the allowed one from the peaks of the project. `app/coincidence.py` holds the choice of the user and what was learned, `ui/panels/coincidence.py` is the setting above the parameters table |
| Change a help page | `tools/guide_content.py` has the texts and the click areas of the User Guide (0 to 1 of the picture, in `images/`); `tools/interactive_guide.py` shows them. Pages of Detection Methods: `tools/help_dialogs.py`, `tools/help_coincidence.py` with real events in `help_coincidence_data.py`, `tools/help_waves.py` with the background that has waves, and `tools/help_warnings.py`, which runs the checks of `core/checks/` on a simulated run. Equations: the texts are in `tools/equations_reference.py`; the pictures are in `tools/equations_figures.py` (drawn from the worked example for the Sensitivity, files in `images/` for the Transport Rate) |
| Add a warning about the data | the check in `core/checks/`, without a window; then a `Kind` (`ui/warnings/board.py`) that gives a `Message` (`ui/warnings/card.py`) for each problem: what it is, a small drawing, what helps, and a button that does it. A long search is a generator that runs in `InSteps` (`ui/warnings/steps.py`). The kinds of the main window are in `ui/warnings/main_window.py`, those of the calibrations in `calibration_methods/ionic_warnings.py` and `te_warnings.py`, with their shared part in `run_warnings.py`. No card opens by itself. Nothing is changed before the user clicks, and everything can be taken back |
| Add a search to Insights | a file in `results/insights/searches/` with a function that gets the context (`context.py`) and returns findings (`suggestion.py`); a line in the list of `search.py`; its text in `explain.py`; its figure in `figures/`, with a line in `figures/designs.py`. The heading of the panel is in `panel/describe.py`. Write the whole names of samples: the search and the figures make them shorter (`core/sample_names.py`, also for blanks and for the date behind a name). A search has no window and is tested without one |
| Draw a signal over time | `add_line()` in `ui/widgets/signal_curves.py`. The line is a `LongLine` (`ui/widgets/long_line.py`): it holds all points, and draws at most four for each column of pixels, the first, the lowest, the highest and the last one. That gives the same picture, and 800,000 points can be zoomed without waiting. Points of peaks take longer to prepare than to draw, so give them their colour when they are made (`add_points()`) and do not change it again |
| Change how signals are kept in memory | `core/model/signals.py`. A long signal is kept without its zeros, as `Signals` in `sample.signals`, and is worked out again each time someone asks for it (`signals["56Fe"]`, about 1 ms for 800,000 points). So do not go through all signals of a project to see whether one changed: compare `kept(signals, name)`, or look at the first points with `start_of()`. Give a signal to another sample or under another name with `kept()`, `part_of()` or `renamed()`, which copy nothing. Changing the values of an array does not change the sample; put the new array back. The results of the other windows in a Batch Windows node are written to a project in parts (`core/io/particles.py`): as dictionaries, 700,000 particles need 3.5 GB |
| Work with many samples | The A-B project has 700,000 particles, 80 isotopes and 20 samples: a full table of them needs 3.6 GB. Insights reads one isotope at a time from `results/insights/columns.py`, the assistant gets a small table from `results/ai/large_table.py`, and all pairs of isotopes are correlated at once in `results/figures/pairs.py`. Which isotopes a particle holds is always read from its counts (`detected_amounts()` in `results/detected.py`), so counts, mass, moles and diameter show the same particles; what is not known is NaN and shown as "–" |
| Add a figure to Insights | One row of 1 to 3 panels over all samples, one question each, with the conclusion below (`short_page()` in `results/insights/figures/short.py`, blue is different and grey is the rest; `story_page()` for more rows). One file for each topic: `difference.py` compares samples, `pairs.py` two isotopes, `populations.py` two kinds of particles, `isotope_ratios.py` and `third_element.py` isotope ratios, `interference.py`, `amounts.py` the detection limit and large particles, `runs.py` what changes during a run or between runs, `along_series.py`, `kinds.py` types and rare particles, `groups.py` the groups of a Clustering node. A line in `designs.py`. Read the particles through `View` (`view.py`), which the search and the figure share: one function says what was found, for the card and for the figure, and returns None when there is no conclusion; then there is no card. A sample is different when all its runs are apart from all runs of the others (`find_difference()`). Behind a Clustering node the same figures are about its groups; `short.py` changes the words and the rules. A line over a histogram uses its right Y axis (`y2`, `y2_mode`, see `figure_builder/charts/right_axis.py`). Say what was measured, never where particles come from. Only lead has isotope ratios that differ between materials (`VARIES`); for other elements a change is a measurement problem. A ratio is measured between the signals of `signal_range()` (`searches/isotope_values.py`): strong enough to show both isotopes, not saturated |
| Say what is in a node while the mouse is on it | `card_text()` of the node's item, with `HoverCardMixin` and `CardText` (`results/canvas/node_card.py`). The card is the same for all nodes and follows light and dark |
| Change what a project keeps of the AI assistant | `results/ai/saved_chats.py` has the form of the conversations, without a window: plain values and packed figures only, so that every version of the app can open the project. `reopen_chats.py` shows them again, a little at a time; whatever is written in a conversation has to be recorded there (`_record()`, `_remark()`) or it is lost. `to_builder.py` puts a figure of the assistant on a page of the Figure Builder |
| Change how a figure of the AI goes to the Figure Builder | `from_samples()` in `results/ai/to_builder.py`. A plot that the check knows becomes a usual panel (`results/ai/live_panels.py`), but only when the Figure Builder then shows the same numbers. Any other plot keeps its drawing and the code of the AI (`results/ai/live_code.py`), which runs again, in the closed space of `sandbox.py`, when the samples or the code change (`FigureBuilderNode.redraw_code()`) |
| Change the check of the AI figures | Every new figure of the AI is checked in `CodeWorker`, right after its code ran, by `results/ai/check.py`. `check_marks.py` reads what is drawn, `check_plot.py` finds out what each series is (`check_named.py` for numbers with names, such as bars and heat maps, and `check_curves.py` for curves), and `check_draw.py` draws the figure of the app that `check_view.py` shows beside it. The values come from the particles and not from `df` (`check_values.py`), or from a function of the app whose result was kept while the code ran (`check_records.py`). Groups of samples that the code made are only names (`check_groups.py`), and what the model tells with `shows()` is only where to look (`check_shows.py`): both are compared with the figure like everything else. The rule: what cannot be worked out again is "Not checked", never right. A new kind of figure needs a right and a wrong example in `tests/test_ai_check.py`. The model is asked once about a figure that is not right, see `request()` |
| Add a kind of chart to the Figure Builder | a function in `results/figure_builder/charts/`, a line in `core/spec.py` and in `core/engine.py`, its settings in `ui/fields.py` and its icon in `ui/icons.py`. What it works out goes in `core/` when a card of the Insights says the same, such as `core/whole_samples.py` for `charts/whole_samples.py`. Groups, axes, legends, marks and color scales are shared: `core/groups.py`, `axes.py`, `legends.py`, `marks.py`, `colorbars.py` |
| Change what can be edited in a figure of the AI assistant | `results/figure_builder/core/from_matplotlib.py` reads a Matplotlib figure and returns a panel of the kind `drawn` for each of its plots, or None for what it cannot read: the page then gets a picture. `core/drawn.py` has the form of the parts and what the user changed on them, `charts/drawn.py` draws them |
| Change where a particle ends | the background and the threshold are one number each for the whole run, or both follow the signal with a window (`processing/peak_detection.py`). `ends_of()` in `core/detection/background.py` gives the level at which a particle ends when the background goes up and down; without that it ends at the background. Compare on real runs with waves (56Fe of the Ti project) and with wide peaks (Nu) before you change a number there |
| Make a chart of the Figure Builder fast | After a change only the panels that changed are drawn again (`core/drawing.py`), so a chart may only depend on its panel, the settings of the figure, the variables and the table. What takes long and does not depend on the panel goes through `table.remembered()`. Many values: `density_on()` (`core/density.py`), `combinations_of()` (`charts/matrices.py`), `table.having("sample", name)` instead of comparing texts |
| Change the single-ion distribution (SIA) | `loading/sia_reader.py` reads it and works out σ, without a window. `SIAManager` (`loading/SIA_manager.py`) keeps the one that is loaded and gives σ to the detection. The windows are in `ui/dialogs/sia/`: `window.py`, `plots.py` and `history.py` |
| Change an equation of the isobaric correction | the table is `utils/isobaric_correction.py`; `Equations` (`app/isobaric_equations.py`) has what the user wrote or switched off and says what an isotope still needs; `app/isobaric.py` corrects the signals |
| Change the compound of an element | `window.mass_fraction_service` keeps the formula, mass fraction and densities, for all samples or for one |
| Change the view of several signals | `ui/dialogs/multi_signal.py` asks which ones, `ui/widgets/overlay.py` gives them names and colors and draws them. The list with search, ticks and colors is `ChoiceList` (`ui/widgets/choice_list.py`), for every window in which several things are chosen |
| Show the result of a transport rate | `ResultTiles` (`calibration_methods/result_tiles.py`), with `number_text()` for numbers that can be read |
| Change particles or their amounts | call `window.results_canvas.mark(samples)` after it: an open canvas reads these samples again as soon as the app is free. In a long step call `update(progress)` too, so that it is part of the card |
| Change what happens when a window opens or closes, or after a crash | `ui/session.py`; what is kept for a crash in `save_export/autosave.py` |
| Change what is saved in a project | `core/io/project.py`, and keep old projects loading |
| Keep one more thing about a sample | a field of `SampleInfo`; how to read it in `DETAIL_READERS` (`loading/sample_reader.py`), and its name in `SAVED_FIELDS` (`core/io/sample_info.py`). It is then read at import, saved, and read again for older projects |
| Run something that takes time | wrap it in `busy(window, "…")` from `ui/busy_lock.py`: clicks are ignored meanwhile and the "please wait" card shows |
| Read many files or samples | a generator without Qt, run by `each_in_background` from `ui/progress.py`; add `beside=WHILE_LOADING` to the `busy` job so that Sensitivity and Transport Rate can be used meanwhile |

## 4. Conventions

- **Branches**: work on a feature branch (`improvementV<N>`), never directly on
  `dev` or `main`. Release flow: feature branch → `dev` → `main`.
- **Docstrings** on every public class and function (Google style: `Args:`,
  `Returns:`).
- **Tests**: every change keeps the suite green
  (`python -m pytest -q -p no:cacheprovider`). New logic in `core/` comes with
  tests; `core/` needs no display to test.
- **Style**: `ruff check .` (settings to be added to the repository).
- **Files** stay under ~1,000 lines; a file that grows past that is split.
- **New scripts** are organized from the first day:
  - one topic per file, in the package of its topic (section 3 says where);
  - the computing in a file without a window, the window in another one. Good
    examples: `results/cluster/fitter.py` and `results/cluster/window/`;
  - what exists already is used, not copied: `results/figures/base/` for a
    figure, `results/canvas/` for a node, `ParticleMethod` for a Transport Rate
    window;
  - nothing new goes into a file of the list "Files still to split"
    (section 5): the new part gets a file of its own, and the old file calls it.
- **Qt traps**: take widgets out of a layout with `remove_widgets()`
  (`utils/qt_layouts.py`), never with `itemAt()` and a delete, which can crash.
  Also never take out a widget with `takeAt()` and put it back: Qt keeps its
  first height for good, and a card is cut when it grows. Remember the widgets
  yourself and use `removeWidget()` (`results/insights/panel/cards.py`).
  Never connect a signal to a method of a plain `QWidget`, such as
  `box.setFixedWidth`: after that no plain widget in the app gets its background
  from a style sheet any more. Connect it to a method of your own class.
  A second `QPropertyAnimation` for the same property of a widget stops the
  first one, with its whole group and without `finished`: do not move a widget
  whose closing waits for that signal. An effect such as a shadow is worked out
  again each time something behind the widget changes: keep its picture
  (`ui/widgets/glass_card.py`).
  Never call something of a window like a function of Qt, such as
  `self.window = QCheckBox()`: filters for the whole app call `widget.window()`
  for every event (`tests/test_names_of_qt.py` looks for it). The name of a
  sample can be long and has no spaces: show it in a `BreakingLabel`
  (`ui/widgets/breaking_label.py`), or a narrow panel cuts it.
  Every widget of a window needs a parent, also one that is not shown: give it
  the window, or do not make it. Python frees a widget without a parent at a
  random moment, and `QApplication.topLevelWidgets()` can crash then.
- **pyqtgraph traps**: a `TextItem` made with `html=` ignores its `color`, and
  a Mac in dark mode then writes in white: call `setColor()`.
  Nothing that is kept on a plot may hold the plot (a closure, an
  attribute): Python then frees it at a random moment, which can crash. Use `weakref`, and close a figure window with `close_for_good()`.
  Never change a layout from inside `geometryChanged` or `resizeEvent`; do it
  with a single-shot `QTimer`. A plain `QGraphicsPathItem` counts the width of
  its pen as data: give it `dataBounds()`. pyqtgraph reads `"#aarrggbb"` as
  `"#rrggbbaa"`: pass `QColor.getRgb()`.
- **Errors**: always log them (`_itk_log.exception(...)`), never hide them.
  New code catches the specific exception when you know it; the existing
  `except Exception` blocks are narrowed gradually, as their files are touched.

## 5. Migration plan and status

Each step keeps the app working, is tested, and is committed on its own.

| # | Step | Status |
|---|---|---|
| 0 | Safety net: test baseline, ruff baseline, memory and save-time logs | ✅ Done |
| 1 | `Sample` object grouping today's per-sample dictionaries (first pointing at the existing data, nothing moves) | ✅ Done: `core/model/sample.py`; the old attributes of `MainWindow` are views on it |
| 2 | Split `MainWindow`, simplest parts first: saturation filter, isobaric correction, project save/load, calibration; then loading; then detection and results | ✅ Done: `mainwindow.py` is gone. The window is `ui/main_window.py`, with the menus, the sidebar, the status bar, the results canvas and the session in files of their own next to it; the panels are in `ui/panels/`, the steps behind the buttons in `app/`, the reading of samples in `loading/sample_reader.py` and of projects in `save_export/project_reader.py` |
| 3 | `ParticleTable` (sparse columns) with a compatibility layer; mass / moles / diameter computed; canvas uses read-only views | ✅ Done: detection, projects, exports and the canvas all use `ParticleTable`; a list of dictionaries is turned into a table once, on entry |
| 4 | One isotope key everywhere | ✅ Done: signals, parameters, detected peaks, thresholds, limits, detection states, exclusion regions, linear range limits, calibration, particles and exports use `"56Fe"` |
| 5 | Shared base for figures; merge duplicated code (e.g. `TE_mass` / `TE_number`) | Figures done: the 14 figures of the canvas are packages in `results/figures/` on one base, `results/shared_plot_utils.py` is split by topic. Merged so far: the Transport Rate windows of the number and the mass method have one base, `ParticleMethod` (`calibration_methods/te_window.py`), and read their runs with the readers of the main window. The Sensitivity window reads, fills in, draws and fits with the same code; it was one file of 4,500 lines. The canvas (one file of 7,000 lines) is split by topic in `results/canvas/`. The clustering (two files of 12,000 lines together) is split by topic in `results/cluster/`: `Fitter` prepares, clusters, scores and describes without a window, and the helper process uses the same class. `results/cluster/dialog.py` stays as a few lines, because saved projects find the trained map under that name. The files that are still large are listed below |
| 6 | Remove the old dictionaries and the compatibility layer | — |

### Files still to split

The files with more than 1,000 lines, without the tests: 23 on 28 December 2026,
48 before V16. They are split one at a time, with the same results before
and after. When one is done, take it off this list.

**First**

| File | Lines | How to split it |
|---|---|---|
| `tools/help_dialogs.py` | 3,689 | one file for each help window and each animation |

**Then**

| File | Lines | How to split it |
|---|---|---|
| `loading/csv/dialog.py` | 2,869 | one class of 2,063 lines: the settings of the files, the preview table, the selection of columns and rows |
| `tools/particle_filter.py` | 2,860 | the node, the window, the filter rules without a window |
| `results/ai/dialog.py` | 2,130 | one class: the chat, running the code, the exploration, the toolbar. The model side is in `model_side.py` already, the next ones are the exploration and the toolbar |
| `widget/periodic_table_widget.py`, `results/results_periodic.py` | 2,006 and 1,309 | two periodic tables: see together what they can share |
| `results/cluster/live.py` | 1,847 | the data of the view, the workers, the controller |
| `tools/theme.py` | 1,864 | the colors, and one file for each style sheet |
| `tools/particle_classifier_simple_dialog.py` | 1,650 | one class of 1,477 lines: a file for each part of the window |
| `tools/logging_utils.py` | 1,574 | the logging, the log window |
| `save_export/export_utils.py` | 1,281 | three long functions: the data, the sample file, the summary file |
| `save_export/project_manager.py` | 1,174 | saving, loading |

**After the release, with care**

| File | Lines | How to split it |
|---|---|---|
| `processing/peak_detection.py` | 2,360 | thresholds, peak finding, compound Poisson, into `core/detection/`. All results depend on it: compare on real runs |

**Can stay**: a little over the limit and about one topic, or mostly text.
`tools/guide_content.py` (3,963, text), `tools/equations_reference.py` (1,457,
text), `results/ai/benchmark.py` (1,849), `results/ai/widgets.py` (1,617),
`results/ai/analysis.py` (1,139), `results/cluster/live_qt/panel.py` (1,464) and
`scatter.py` (1,319), `loading/csv/preview_model.py` (1,415),
`results/classifier_view.py` (1,089), `core/model/particles.py` (1,012). Split
one when you work in it anyway.

### Code that nothing uses

Found on 25 December 2026, about 1,600 lines of 185,000. Nothing is removed
yet. It goes in one step of its own, with all tests before and after; take it off
this list then. Look at each name once more first: a search cannot see a name
that is put together while the app runs.

**Whole files**: `widget/drag_table.py`, `widget/numeric_table.py` (both are also
named in the two packaging specs), `widget/theme_switch.py`; the pictures
`calibration_overview.png`, `csv_file.png` and `isotrack_project.png` in
`images/`. About 20 imports are not used either:
`ruff check --select F401 .` lists them.

**Functions, classes and methods**

| File | Names |
|---|---|
| `loading/SIA_manager.py` | `get_calculated_sigma`, `get_sia_info` |
| `loading/csv/exclusions.py` | `redo_label` |
| `loading/tofwerk_loading.py` | `calibrate_index_to_mass` |
| `loading/vitesse_loading.py` | `get_dwelltime_from_info`, `is_nu_run_info_file` |
| `processing/detection_registry.py` | `all_methods` |
| `processing/peak_detection.py` | `_poisson_pdf_numba`, `_split_no_split`, `_standard_quantile_scalar` |
| `results/ai/dialog.py` | `_cw`, `_update_sug_style` |
| `results/ai/node.py` | `create_ai_assistant_node` |
| `results/ai/servers.py` | `models_in_use` |
| `results/canvas/node_item.py` | `_status_color`, `_status_text` |
| `results/canvas/scene.py` | `node_boxes` |
| `results/canvas/window.py` | `show_canvas_results` |
| `results/classifier_view.py` | `bucket_labels`, `sort_label_dict_by_mass` |
| `results/results_periodic.py` | `clear_all_highlights`, `load_selected_isotopes`, `select_all_available_isotopes` |
| `save_export/autosave.py` | `AutoSaveSettingsDialog` |
| `save_export/fast_project_io.py` | `estimate_project_size` |
| `save_export/isotope_reserve.py` | `read_payload` |
| `save_export/project_manager.py` | `get_project_info` |
| `tools/help_dialogs.py` | `_equation_label`, `_lut_eq`, `_lut_hline`, `_lut_scroll`, `_lut_section` |
| `tools/info_file.py` | `create_menu`, `Divider` |
| `tools/logging_utils.py` | `_full_render`, `add_log_message`, `log_data_operation`, `log_menu_action`, `log_performance` |
| `tools/mass_fraction_utils/compound_database.py` | `_row_to_compound`, `get_first_compound_by_formula` |
| `tools/mass_fraction_utils/formula_editor.py` | `reset_formula` |
| `tools/render_settings.py` | `cluster_gpu_enabled`, `set_cluster_gpu_enabled` |
| `tools/theme.py` | `perf_tip_qss`, `sidebar_logo_qss`, `theme_toggle_button_qss` |
| `tools/tutorial.py` | `_hr` |
| `ui/attention.py` | `is_on` |
| `utils/interference_detection.py` | `nominal_spectrum` |
| `utils/isobaric_correction.py` | `_abundance_at`, `_isotope_dict_at`, `equation_text_for`, `is_customized`, `monitor_candidates`, `override_key`, `term_to_dict` |
| `widget/calibration_plot.py` | `clear_plot` |
| `widget/interference_database.py` | `build_smart_preferred_isotopes`, `get_best_isotope`, `get_isotope_interference_summary`, `get_particle_relevant_interferences`, `has_any_interference`, `score_isotope` |
| `widget/periodic_table_widget.py` | `add_save_load_buttons`, `clear_all_highlights`, `clear_selections_in_range_only`, `load_selected_isotopes`, `update_element_states` |

**Used only by the tests**: keep what helps a test, remove the others with
their test.

| File | Names |
|---|---|
| `core/model/particles.py` | `rows_with` |
| `loading/SIA_manager.py` | `get_per_mass_sigma`, `is_overlay_loaded` |
| `loading/csv/exclusions.py` | `copy_to_all`, `is_row_excluded`, `undo_label` |
| `loading/csv/preview_model.py` | `to_data_row` |
| `processing/peak_detection.py` | `_assignments_to_regions`, `poisson_pdf`, `standard_quantile` |
| `results/ai/acquisition.py` | `StaticAcquisition` |
| `results/ai/analysis.py` | `_values` |
| `results/ai/exploration.py` | `premature_finding_lines` |
| `results/figure_builder/core/references.py` | `set_user` |
| `results/figure_builder/ui/window/output.py` | `export_bytes` |
| `results/insights/context.py` | `build_context`, `context_for_stream`, `particle_mask_for` |
| `results/insights/search.py` | `analyse` |
| `results/insights/panel/menus.py` | `current_filter`, `current_focus`, `current_node` |
| `results/insights/replicates.py` | `describe_grouping` |
| `tools/particle_classifier_relabel.py` | `count_matches_per_definition` |
| `ui/lazy_page.py` | `is_built` |
| `ui/main_window.py` | `detect_particles` |
| `utils/interference_detection.py` | `residual` |
| `utils/isobaric_correction.py` | `apply_to_signal`, `correction_factor` |
| `utils/native_menu.py` | `uninstall_native_menus` |

**Forgotten, not dead**: written, but never called.

- `ThemeManager.sync_with_system()` (`tools/theme.py`): with the theme "System"
  the app does not follow the computer when it changes between light and dark; it
  does after a restart. To connect at the start, in `Run.py`.
- `ProjectManager._check_version_compatibility()`
  (`save_export/project_manager.py`): there is no warning for a project of a
  newer version. To decide: connect it or remove it.

### Where today's files are expected to go

| Today | Target |
|---|---|
| `loading/*_loading.py`, `loading/nu_*.py`, `loading/csv/reader.py` | `core/io/` |
| `loading/csv/dialog.py`, `loading/SIA_manager.py` (window part) | `ui/dialogs/` |
| `processing/` | `core/detection/` |
| `calibration_methods/` (maths) / (windows) | `core/calibration/` / `ui/dialogs/` |
| `save_export/fast_project_io.py`, `isotope_reserve.py`, `zip_copy.py`, stores | `core/io/` |
| `save_export/project_manager.py`, `autosave.py`, `export_utils.py` | `app/project.py`, `app/export.py` |
| `utils/dilution.py`, `unit.py`, `interference_detection.py`, `isobaric_correction.py` | `core/` (by topic) |
| `widget/` | `ui/widgets/` |
| `tools/theme.py`, `logging_utils.py`, `window_glass.py`, … | `ui/` (shell and look) or `app/` (logging) |
| `tools/particle_classifier_*` | `results/classifier/` |
| `tools/help_dialogs.py`, `tutorial.py`, `guide_content.py`, `welcome.py` | `ui/help/` |
| `results/` | stays |

## 6. Planned features

Agreed, to be built after the steps of section 5.

| Feature | What it does | What it needs |
|---|---|---|
| Settings check | Compares the instrument settings of the samples with those of the calibration runs, and of the samples with each other, and warns when they differ: attenuation, detector voltage, cell gases, nebulizer gas, torch position, spray chamber temperature. A calibration measured at another attenuation gives wrong masses and sizes. | The settings of the samples are already read (`loading/instrument_tuning.py`, and `run_attenuation` in `loading/vitesse_loading.py`); the calibration windows have to read them for their runs too. The comparison goes to `core/calibration/`, the warning to the calibration windows. |
| Run length check | Warns when a run has clearly fewer points than its method asked for, because it was stopped early. | `run.info`: `AcquisitionCount` ÷ accumulations is what was planned, `TotalAcquisitions` what was recorded. A few points less is normal. |
| Names of the isotopes | The user controls the name of the isotopes that are analysed, by one rule for the whole app: settings, plots, results, canvas, figures and exports show the same name. Still open, to be chosen when it is built: (1) one way of writing for all isotopes, such as ⁵⁶Fe, 56Fe, Fe-56 or Fe; (2) an own name for one isotope, such as "TiO₂" for 48Ti; (3) an own signal from an equation, such as "Ag total" = 107Ag + 109Ag. | `"56Fe"` stays the only name in the data and in projects, the name of the user is only shown. One function next to `Isotope.superscript` (`core/model/isotope.py`) gives it, and everything that shows an isotope asks it. Today `superscript`, `format_element_label()` (`results/figures/base/names.py`) and `pretty()` (Figure Builder) each write it in their own way. The chosen names are saved in the project. For (3) the equation makes a new signal in the sample, which is detected and calibrated as an isotope of its own. |
| Drift from one run to the next | The message "Signal drift" looks inside each run. Repeats of a sample can also differ from each other while no single run drifts. Still open: which signal shows it, such as the background, the particles or an internal standard. | The repeats of a standard are compared already (`StandardDrift` in `calibration_methods/ionic_warnings.py`). Two functions do it and are to be one in `core/checks/`: `repeat_standard_drift()` in the calibration and `analyse_time()` in `results/insights/searches/time.py`. |

Still unread in a Nu run folder: the two trigger times of each autoblanking event
(`.autob`).
