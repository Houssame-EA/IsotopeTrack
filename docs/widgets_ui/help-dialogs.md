# `help_dialogs.py`

---

## Constants

| Name | Value |
|------|-------|
| `_REAL_DOUBLE_EVENTS` | `(dict(label='Sn-120 · small then sharp', sample='A6_25X_1…` |
| `_NOTE_TONES` | `{'#2980b9': 'info', '#4a90d9': 'info', '#3498db': 'info',…` |
| `DETECTION_PAGE_WIDTH` | `908` |

## Classes

### `SPICPToFMSSimulator`

Simulated spICP-ToF-MS signal, tuned to measured Nu Vitesse data.

Background — compound Poisson-lognormal
---------------------------------------
Ions arrive at random times at a mean rate of ``ion_rate`` per dwell.
Each ion adds a pulse X ~ Lognormal(ln(sir_median), sigma_sir).

Single-ion response (``ELEMENT_TYPES`` and ``RESPONSES``)
---------------------------------------------------------
Measured on single ions of the A6-10 project (204.4 µs dwell): the
pulse is log-normal with σ ≈ 0.63–0.72 and a median that depends on
the isotope (0.31 for Sn-120 up to 0.61 for Al-27), so one ion reads
0.4–0.8 on average instead of 1.  Dwells that read less than 0.22
are recorded as zero.  The "ideal" response (median such that the
mean is 1, no floor) is kept for comparison with the theory.

The background level ``lambda_bg`` is the mean signal per dwell, as
IsotopeTrack measures it; the ion rate is lambda_bg / mean pulse.

Particle peak shape
-------------------
The ion arrival rate of one particle in physical time (µs) from its
maximum, so the same shape holds at any dwell time:

    rise    f(t) = exp(-(|t| / tau_rise) ** beta_rise)                        t < 0
    decay   f(t) = a·exp(-(t / tau_1) ** beta_1) + (1-a)·exp(-t / tau_2)     t ≥ 0

Fitted to the mean profile of bright events at 204.4 µs dwell
(samples A6, A9 and A10):

  * ``light`` — Al-27 and Ti-48: the signal falls to 0.64, 0.28 and
    0.10 of the maximum in the next three dwells.
  * ``heavy`` — Sn-120 and Bi-209: a longer tail, 0.68, 0.42, 0.26.

Particle signal model
---------------------
For each nanoparticle:
  1. Expected ion yield drawn from Lognormal(ln(particle_mean_ions), sigma_size).
  2. Detected ions  N ~ Poisson(expected yield).
  3. Each ion gets an arrival time drawn from the peak shape and a pulse
     from the single-ion response.

| Method | Signature | Description |
|--------|-----------|-------------|
| `_shape` | `(cls, t_us, peak_shape)` | Ion arrival rate of one particle at time *t_us* (µs) from its maximum. |
| `_arrival_cdf` | `(cls, peak_shape)` | Fine time grid (µs) and cumulative distribution of particle ion arrival times. |
| `response` | `(cls, element_type, measured=True, sigma_sir=None)` | Single-ion pulse parameters: median, sigma, floor and mean pulse. |
| `expected_profile` | `(self, dwell_us, peak_shape='heavy', n_phases=32)` | Mean signal of one particle in the dwells around its maximum, maximum = 1. |
| `peak_width_bins` | `(self, dwell_us, peak_shape='heavy')` | Number of dwells at or above half of the event maximum, on average. |
| `generate` | `(self, acq_time_s=60.0, dwell_us=204.4, lambda_bg=0.1, n_particles=Non` | Generate one simulated trace. |

### `InteractiveEquationVisualizer` *(extends `QWidget`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the simulator visualiser with controls, trace plot, and histogram. |
| `_make_controls` | `(self)` | Create the number boxes, choices and check boxes of the simulation. |
| `_build_ui` | `(self)` | Settings on the left, the trace above the histogram on the right. |
| `_show_method_rows` | `(self)` | Show only the settings the chosen method uses. |
| `_alpha_moved` | `(self, v)` | Convert the log-scale slider position to an alpha value and sync the spinbox. |
| `_schedule` | `(self)` | Restart the debounce timer so the simulation runs after a short idle period. |
| `_run_simulation` | `(self)` | Generate a new simulated signal, compute the threshold, and refresh all plots. |
| `_update_plots` | `(self)` | Redraw both the signal trace and the intensity histogram. |
| `_draw_trace` | `(self)` | Render the signal trace the way the main window does, with detected particles. |
| `_draw_histogram` | `(self)` | Histogram of DETECTED events only (signal > threshold). |
| `_update_stats` | `(self)` | Compute and display detection statistics (TP, FP, FN, detection rate). |
| `_calc_threshold` | `(self, method, bg, alpha, manual, sigma)` | Compute the detection threshold for the selected method. |

### `PeakIntegrationVisualizer` *(extends `QWidget`)*

One simulated particle integrated with each of the three methods of the
parameters table, using IsotopeTrack's own detection code:

  - Background: the region and the area start at the background λ.
  - Threshold: they start at the detection threshold T.
  - Midpoint: they start at (λ + T) / 2.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the peak integration page with its controls, result card and plot. |
| `_show_waves` | `(self, method)` | Show the example with waves, and what each method makes of it. |
| `_make_event` | `(self, lam, ions, shape)` | Simulate one particle on a background, with fixed random streams. |
| `update_visualization` | `(self)` | Integrate the event with each method and redraw the result card and the plot. |
| `_draw` | `(self, x, sig, lam, thr, parts, part, method, L, plot=None)` | Draw a signal with its particles, and the counts of one of them as an area. |

### `IterativeThresholdVisualizer` *(extends `QWidget`)*

Interactive view of the iterative threshold.

The algorithm is a fixed-point iteration:
    T_{n+1} = f(mean(signal[signal < T_n]))

Aitken acceleration uses three consecutive iterates to extrapolate
directly to the fixed point:
    T_accel = T0 - (T1 - T0)^2 / (T2 - 2*T1 + T0)

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the iterative threshold visualiser with parameter controls and convergence plots. |
| `_regenerate` | `(self)` | Generate new signal data and re-run iteration. |
| `_iterate` | `(self)` | Run IsotopeTrack's own iterative threshold on the current signal. |
| `_run_iteration` | `(self)` | Run the iteration and redraw the result, plots and table. |

### `WatershedSplittingVisualizer` *(extends `QWidget`)*

Interactive visualizer for the 1D watershed peak splitting algorithm.

The algorithm detects merged (overlapping) particle events and splits them:
  1. Find local maxima above the threshold in a contiguous region.
  2. For each pair of adjacent maxima, find the valley minimum.
  3. Check two criteria:
       a) Valley depth ratio:  valley / min(peak_left, peak_right)  < valley_ratio
       b) Prominence: both sub-peaks have prominence > threshold × min_prominence_factor
  4. If both criteria are met, split at the valley minimum.

References
----------
Beucher, S. & Lantuéjoul, C. "Use of Watersheds in Contour Detection."
    Int. Workshop on Image Processing, CCETT/IRISA, Rennes (1979).
Adapted to 1D peak splitting for spICP-ToF-MS by IsotopeTrack.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the watershed splitting visualiser with peak and criteria controls. |
| `_update` | `(self)` | Run the chosen split method on the real event and redraw the result and the plots. |
| `_show_result` | `(self, result, threshold)` | Fill the result card with the split decision and the criteria checks. |

### `HelpManager`

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the HelpManager and store dialog references. |
| `show_user_guide` | `(self)` | Show the user guide dialog. |
| `show_detection_methods` | `(self, page=None)` | Show the Detection Methods dialog, creating it on first call. |
| `show_calibration_methods` | `(self)` | Show the Calibration Methods dialog, creating it on first call. |
| `show_about` | `(self)` | Show the version of the app and its links. |

### `_LUTHeatmapWidget` *(extends `QWidget`)*

Colour-coded threshold grid loaded directly from cpln_quantiles.npz.

Improvements over the original:
- Fully theme-aware (dark-mode safe) — no hardcoded light colours.
- Heatmap grid is horizontally centred inside a scroll area.
- Row *and* column of the selected cell are highlighted with a subtle
  accent ring so the user can trace λ and σ at a glance.
- The info bar at the top of the heatmap sub-tab is now inside this
  widget so it re-reads the theme when the dialog is re-shown.
- A compact "selected cell" details strip lives below the grid.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the interactive heatmap grid with alpha dropdown, centred grid, and details strip. |
| `_theme_colours` | `(self)` | Return current palette convenience shorthand. |
| `_draw` | `(self)` | Rebuild the full heatmap grid for the currently selected alpha level. |
| `follow_theme` | `(self)` | Draw the grid again when the theme changed since it was drawn. |
| `_make_click_handler` | `(self, cell)` | Return a mousePressEvent function bound to *cell*. |
| `_select_cell` | `(self, cell)` | Handle a cell click: highlight its row/column and update the details strip. |
| `_reset_cell_style` | `(self, cell)` | Restore a cell to its default (unselected) stylesheet. |

### `_LUTProfileWidget` *(extends `QWidget`)*

Threshold vs λ loaded directly from cpln_quantiles.npz.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Build the λ-profile plot from cpln_quantiles.npz at a fixed sigma of 0.47. |

### `DetectionMethodsDialog` *(extends `QDialog`)*

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the Detection Methods dialog; each page is built when it is first shown. |
| `apply_theme` | `(self)` | Reapply the palette-aware QSS whenever the theme changes. |
| `showEvent` | `(self, event)` | Reapply the theme each time the dialog becomes visible. |
| `_tab_simulator` | `(self)` | Build the Signal Simulator sub-tab containing the interactive visualiser. |
| `_tab_integration` | `(self)` | Build the Peak Integration sub-tab. |
| `_tab_iterative` | `(self)` | Build the Iterative Threshold sub-tab containing the convergence visualiser. |
| `_tab_watershed` | `(self)` | Build the Watershed Splitting sub-tab containing the splitting visualiser. |
| `open_page` | `(self, title)` | Go to a page. |
| `_tab_coincidence` | `(self)` | Build the Coincidence page, with real events for both methods. |
| `_tab_drift` | `(self)` | Build the Signal Drift page, with a simulated run. |
| `_tab_saturation` | `(self)` | Build the Saturation page, with simulated particles. |
| `_page_to_redraw` | `(self, page)` | Keep a page, so that it is drawn again in the colours of another theme. |
| `_tab_lut` | `(self)` | CPLN lookup table — Heatmap and λ Profile sub-tabs. |
| `_lut_sub_heatmap` | `(self)` | Build the Heatmap sub-tab with the interactive threshold grid and references. |
| `_lut_sub_profile` | `(self)` | Build the λ Profile sub-tab with the threshold-vs-lambda line chart. |

### `CalibrationMethodsDialog` *(extends `QDialog`)*

Dialog displaying calibration method descriptions and equations.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the Calibration Methods dialog with Overview, Ionic, and Transport tabs. |
| `apply_theme` | `(self)` | Reapply the palette-aware QSS whenever the theme changes. |
| `showEvent` | `(self, event)` | Reapply the theme each time the dialog becomes visible. |
| `_scroll` | `(self, *widgets)` | Wrap an arbitrary number of widgets inside a scrollable area. |
| `_topic_tab` | `(self, topic_key)` | Build a scrollable tab from one equations-reference topic, with |
| `_equations_widget` | `(self, topic_key)` | Safely build the equations widget for one topic. |

### `AboutDialog` *(extends `QDialog`)*

About IsotopeTrack: logo, version, short description and useful links.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, parent=None)` | Initialise the About dialog with version info and app icon. |
| `_check_updates` | `(self)` | Run a visible update check from the window that opened About. |
| `apply_theme` | `(self)` | Reapply the palette-aware QSS whenever the theme changes. |
| `showEvent` | `(self, event)` | Reapply the theme each time the dialog becomes visible. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `get_resource_path` | `(relative_path)` | Resolve a resource path relative to the app bundle or source root. |
| `_slider` | `(lo, hi, val)` | Create a horizontal QSlider with the given range and initial value. |
| `_section_label` | `(text)` | Small grey heading placed above a card. |
| `_steps_card` | `(steps, equations, reference)` | Card listing numbered steps, highlighted equations and a small reference. |
| `_linked_slider` | `(spin, scale, top=None)` | Slider that moves together with *spin*; slider value = spin value × scale. |
| `_params_card` | `(rows)` | Card of settings, one line each: name, optional slider, number box. |
| `_area_above` | `(x, signal, first, last, level)` | Outline of a trace above a level, for the coloured area of an event. |
| `_peak_key` | `(color, index, counts)` | Counts of one peak in the colour of its area, as rich text. |
| `_hide_empty_legend` | `(plot)` | Hide the legend box a plot creates by default when nothing is listed in it. |
| `_detect_like_app` | `(signal, dwell_s, lam, thr, integration_method='Background', split_met` | Detect particles with IsotopeTrack's own detection code. |
| `_plot_like_main` | `(plot, x, signal, lam, thr, particles=(), integration_method='Backgrou` | Draw a trace with the same colours and markers as the main window's signal plot. |
| `_left_column` | `(widgets)` | Fixed-width scrollable column for the explanation and parameter cards. |
| `_help_colors` | `()` | Surface colours of the help windows for the current palette. |
| `_note_tone` | `(border)` | Map an old hard-coded accent colour to a theme-aware note tone. |
| `_set_style` | `(dialog, qss)` | Give *dialog* a style sheet, unless it has the same one already. |
| `_help_dialog_qss` | `() → str` | Shared QSS for the help windows (Detection Methods, Equations, About). |
| `_lut_load` | `()` | Load cpln_quantiles.npz from the app resource folder. |
| `_lut_color_for` | `(v, mn, mx)` | Map a value to a blue-white-red colour string + luminance. |
| `_lut_info` | `(html, bg='#eaf4fb', border='#2980b9')` | Create a note QLabel with a coloured left bar that follows the theme. |
| `_lut_eq` | `(html)` | Create a monospaced equation QLabel styled by the help window style sheet. |
| `_lut_ref` | `(text)` | Create a small muted reference citation QLabel. |
| `_lut_section` | `(title)` | Create a section heading QLabel styled by the help window style sheet. |
| `_lut_hline` | `()` | Create a thin horizontal divider styled by the help window style sheet. |
| `_lut_scroll` | `(widgets)` | Wrap a list of widgets in a vertical scroll area suitable for LUT sub-tabs. |
| `_trace_key` | `(signal_name)` | Colours of a trace drawn by :func:`_plot_like_main`, as rich text. |
| `_plot_card` | `(plot, key=None)` | Put a plot in a rounded card that matches the help window style. |
| `_build_sidebar_window` | `(dialog, title, pages)` | Lay out a help window as a sidebar of pages and the selected page. |
| `_tint_nav` | `(dialog)` | Recolour the sidebar icons of *dialog* for the current theme. |
