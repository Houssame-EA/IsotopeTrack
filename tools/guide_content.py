"""Content definitions for the interactive user guide.

Each SECTION contains PAGES; each page shows one screenshot from the
images/ folder with clickable hotspots. Hotspot rectangles are
(x, y, w, h) normalised to the image size (0..1). The 'body' HTML is
shown in the detail panel when the region is clicked.

Rendering is done by tools/interactive_guide.py.
"""

SECTION_MAIN_WINDOW = dict(
    title="Main Window",
    pages=[dict(
        title="Main Window",
        image="mainwindow.png",
        intro="""
        <p>The main window is organised around the <b>sidebar</b>
        (calibration and sample management), the <b>data visualization</b>
        plot, the <b>particle summary statistics</b> panel, and the
        <b>particle peak detection parameters</b>.</p>
        """,
        hotspots=[
            dict(
                id="transport_rate",
                title="Transport Rate",
                rect=(0.003, 0.063, 0.127, 0.028),
                body="""
                <p>Opens the <b>Transport Rate calibration</b> window, which
                determines the efficiency with which the aerosol is
                transported into the plasma. Three methods are available:
                <b>Liquid weight</b>, <b>Mass based</b>, and
                <b>Number based</b> (see the Calibration section of this
                guide).</p>
                <p>The chosen transport rate is applied to all subsequent
                particle mass and number-concentration calculations.</p>
                <p><i>Reference:</i> Pace, H. E., et al. (2011).
                <i>Analytical Chemistry</i>, 83, 9361–9369.</p>
                """),
            dict(
                id="sensitivity",
                title="Sensitivity",
                rect=(0.003, 0.091, 0.127, 0.028),
                body="""
                <p>Opens the <b>Ionic Calibration Analysis</b> window, which
                establishes the relationship between elemental concentration
                and instrument response — converting raw counts into mass.</p>
                <p>Load calibration standards, enter concentrations, and the
                software fits calibration curves per isotope. Enter
                <code>-1</code> to exclude a sample from a calibration set.
                The model with the best R² is selected automatically, with
                manual override available.</p>
                """),
            dict(
                id="show_calibration_info",
                title="Show Calibration Info",
                rect=(0.003, 0.118, 0.127, 0.028),
                body="""
                <p>Opens the <b>Calibration Information</b> dialog summarising
                the current calibration state: which transport-rate methods
                are calibrated and in use, and the full ionic-calibration
                table per isotope (slope, R², LOD, size detection limits…).</p>
                <p>Use it to verify at a glance which calibration values will
                be applied before running detection or exporting.</p>
                """),
            dict(
                id="import_data",
                title="Import Data",
                rect=(0.000, 0.176, 0.133, 0.028),
                body="""
                <p>Loads raw data (also in the <i>File</i> menu, shortcut
                <b>⌘I</b>). Supported sources: <b>Nu Vitesse folders</b>
                (containing <code>run.info</code>), <b>TOFWERK</b>
                <code>.h5</code> files, and <b>delimited data files</b>
                (csv, txt, xls, xlsx, xlsm, xlsb).</p>
                <p>Load all samples for the session at once so they share
                consistent parameters; loaded samples appear in the
                <b>Sample List</b>.</p>
                """),
            dict(
                id="add_edit_elements",
                title="Add/Edit Elements",
                rect=(0.000, 0.203, 0.133, 0.028),
                body="""
                <p>Opens the <b>interactive periodic table</b>:
                <b>left-click</b> an element to select its most abundant
                low-interference isotope, <b>right-click</b> to choose
                specific isotopes, right-click again to deselect.
                Gray elements are not present in the loaded dataset.
                Click <b>Confirm</b> to apply.</p>
                <p>Selected isotopes populate the parameters table and are
                carried into the calibration panels automatically.</p>
                """),
            dict(
                id="results_button",
                title="Results",
                rect=(0.000, 0.231, 0.133, 0.029),
                body="""
                <p>Opens the <b>Workflow Builder</b> results canvas — a
                node-based environment where you connect samples to
                visualizations (histograms, correlations, clustering…).</p>
                <p>This button is <b>highlighted</b> when parameters or the
                signal changed since the last run, reminding you the stored
                results are out of date.</p>
                """),
            dict(
                id="export_button",
                title="Export",
                rect=(0.000, 0.260, 0.133, 0.028),
                body="""
                <p>Opens <b>Export Options</b> (also <b>⌘E</b>). Export
                <b>sample files</b> (particle-by-particle data per sample)
                and/or a <b>summary file</b> (statistics, concentrations and
                calibration info for all samples), for element or particle
                data types.</p>
                """),
            dict(
                id="sample_list",
                title="Sample List",
                rect=(0.000, 0.311, 0.133, 0.254),
                body="""
                <p>Every loaded sample appears here with its <b>name</b> and
                <b>status</b>. <b>Click</b> a sample to make it active — the
                plot, summary statistics and parameters follow.
                <b>Right-click</b> a sample for <b>Show Method
                Information</b> (run info, method, tuning, blanking or notch filter, and
                acquisition date), <b>Remove Sample</b> or <b>Remove All
                Samples</b>; navigate with the arrow keys.</p>
                """),
            dict(
                id="plot_toolbar",
                title="Plot Toolbar (Time / Count / Spectrum, theme)",
                rect=(0.769, 0.013, 0.216, 0.018),
                body="""
                <p>Controls at the top-right of the plot header:</p>
                <ul>
                  <li><b>◀ / ▶</b> — step through the selected isotopes.</li>
                  <li><b>Grid button</b> — element picker for the displayed
                      isotope.</li>
                  <li><b>Time</b> — raw time trace (default view).</li>
                  <li><b>Count</b> — mean counts of each selected isotope.</li>
                  <li><b>Spectrum</b> — resolved mass spectrum from the
                      instrument's raw snapshots, with the integration window
                      of the selected isotope.</li>
                  <li><b>☀ / 🌙</b> — toggle light / dark mode.</li>
                </ul>
                """),
            dict(
                id="plot_area",
                title="Data Visualization",
                rect=(0.160, 0.043, 0.823, 0.386),
                body="""
                <p>Shows the raw signal of the selected isotope — counts per
                dwell time vs. acquisition time. Scroll to zoom, drag to pan.
                After <b>Detect Peaks</b>, the background level, detection
                threshold, integrated points and peak maxima are drawn on the
                signal (see the Elements &amp; Signals section).</p>
                <p>Exclusion regions can be drawn directly on the plot to
                remove time windows from the analysis. Before any data is
                loaded, the <i>Get started</i> card lists importable
                formats.</p>
                """),
            dict(
                id="summary_stats",
                title="Particle Summary Statistics",
                rect=(0.153, 0.441, 0.837, 0.125),
                body="""
                <p>After detection, shows a per-element summary for the
                active sample: number of detected particles, background,
                threshold, and key statistics of the particle signals
                (with masses and concentrations when calibration is
                applied). Select an element to display its statistics.</p>
                """),
            dict(
                id="search_box",
                title="Search / Filter Elements",
                rect=(0.194, 0.609, 0.222, 0.018),
                body="""
                <p>Filters the rows of the parameters table. Typing
                <code>Ag</code> shows only silver isotopes — useful when many
                isotopes are selected.</p>
                """),
            dict(
                id="sigma_controls",
                title="Sigma (Global / Per-Isotope)",
                rect=(0.433, 0.607, 0.165, 0.021),
                body="""
                <p><b>Sigma</b> is the log-normal shape parameter of the
                single-ion signal distribution used by the Compound Poisson
                LogNormal method. <b>Global</b> applies one value (default
                0.55) to every isotope; <b>Per-Isotope</b> uses each
                isotope's sigma from the loaded Single-Ion Distribution,
                falling back to the global value when no SIA data matches.
                Sigma can also be edited per row in the table.</p>
                """),
            dict(
                id="sid_buttons",
                title="Single-Ion Distribution (SIA)",
                rect=(0.614, 0.607, 0.142, 0.021),
                body="""
                <p>Manages the single-ion area distribution used for
                per-isotope sigma: <b>📁 upload</b> from Nu Vitesse or
                TOFWERK data, <b>ⓘ</b> inspect the loaded distribution, and
                <b>🗑</b> clear it. See the Detection section of this guide
                for the full SIA workflow.</p>
                """),
            dict(
                id="parameters_table",
                title="Detection Parameters Table",
                rect=(0.164, 0.635, 0.814, 0.118),
                body="""
                <p>One row per selected isotope:</p>
                <ul>
                  <li><b>Element</b> — the isotope (e.g. ¹⁰⁷Ag).</li>
                  <li><b>Include</b> — enable/disable in the analysis.</li>
                  <li><b>Detection Method</b> — <i>Automatic</i> (the
                      default: <i>Gaussian</i> when the background is above
                      about 10 counts, <i>CPLN table</i> below),
                      <i>Gaussian</i>, <i>Manual</i>,
                      <i>Compound Poisson LogNormal</i>, or
                      <i>CPLN table</i>. With <i>Automatic</i>, the summary
                      under the plot shows the method that was applied.</li>
                  <li><b>Sigma</b> — per-isotope CPLN sigma.</li>
                  <li><b>Manual Threshold</b> — counts threshold for the
                      Manual method.</li>
                  <li><b>Min Points</b> — minimum consecutive points above
                      threshold to accept a particle.</li>
                  <li><b>Alpha (Error Rate)</b> — false-positive rate for the
                      threshold (e.g. 1×10⁻⁶).</li>
                  <li><b>Iterative</b> — iterative background calculation
                      (recommended).</li>
                  <li><b>Window Size</b> — rolling window for local
                      background.</li>
                  <li><b>Integration Method</b> — <i>Background</i>,
                      <i>Threshold</i>, or <i>Midpoint</i>.</li>
                  <li><b>Split Method</b> — <i>No Splitting</i>,
                      <i>1D Watershed</i> or <i>Auto Watershed (Dev new)</i>
                      for overlapping events. Auto Watershed splits when the
                      valley dip is larger than the counting noise, then
                      shares each dwell's counts between the particles with
                      fitted peak shapes.</li>
                  <li><b>Valley Ratio</b> — how deep the valley between two
                      maxima must be for a 1D Watershed split (not used by
                      Auto Watershed).</li>
                  <li><b>Split Correction</b> — when an event is split, each
                      particle also gets the counts hidden under its
                      neighbour, shared with fitted peak shapes (on by
                      default; the event total does not change).</li>
                </ul>
                <p><i>Tip:</i> Help → Detection Methods offers interactive
                visualizations of each algorithm.</p>
                """),
            dict(
                id="batch_edit",
                title="Batch Edit Parameters",
                rect=(0.164, 0.760, 0.199, 0.022),
                body="""
                <p>Applies identical parameters to multiple elements and
                samples at once — see the Detection section for the full
                dialog.</p>
                """),
            dict(
                id="multi_signal",
                title="Multi-Signal View",
                rect=(0.369, 0.760, 0.199, 0.022),
                body="""
                <p>Opens the <b>Multi-Signal Display</b> selector to plot
                several isotope traces together with detection overlaid —
                ideal for spotting multi-element particles.</p>
                """),
            dict(
                id="detect_peaks",
                title="Detect Peaks",
                rect=(0.574, 0.761, 0.199, 0.021),
                body="""
                <p>Runs particle detection with the current parameters: the
                background and threshold are computed per isotope, events
                above threshold with at least <i>Min Points</i> consecutive
                points are integrated, and optional watershed splitting
                separates overlapping events. Results feed the summary
                panel, the plot overlay, the Workflow Builder and exports.
                Re-run after any parameter or calibration change.</p>
                """),
            dict(
                id="nonlinearity_filter",
                title="Linear-range Filter",
                rect=(0.779, 0.760, 0.199, 0.022),
                body="""
                <p>Excludes particles above the detector's linear range:
                when one point of a particle is higher than its isotope's
                limit, the event is removed for all isotopes. The limit is
                measured in each sample. <b>Left-click</b>
                toggles the filter; <b>right-click</b> opens the menu with the
                limits per isotope. The button shows the state and how many
                events were removed, e.g. <i>ON (7,518 removed)</i>. See the
                Detection section for details.</p>
                """),
            dict(
                id="results_panel",
                title="Results",
                rect=(0.153, 0.800, 0.837, 0.172),
                body="""
                <p>The detected peaks of the selected element
                (<b>Single Element</b>) or the particles containing several
                elements (<b>Multi-Element Particles</b>) in the selected
                sample. Each tab shows its count; the right side names the
                element and sample shown.</p>
                """),
            dict(
                id="status_bar",
                title="Status Bar",
                rect=(0.000, 0.984, 1.000, 0.016),
                body="""
                <p>Shows the application state (<i>Ready</i>, loading,
                detecting…) and a progress bar during long operations.</p>
                """),
        ],
    )],
)

SECTION_GETTING_STARTED = dict(
    title="Getting Started",
    pages=[
        dict(
            title="Welcome Screen",
            image="welcome.png",
            intro="""
            <p>Shown on startup (Help → Welcome Screen brings it back).
            It is the fastest way to begin a session.</p>
            """,
            hotspots=[
                dict(
                    id="import_card",
                    title="Import Data",
                    rect=(0.050, 0.185, 0.286, 0.185),
                    body="""
                    <p>Starts a new analysis by importing raw data — a
                    Nu Vitesse folder, a TOFWERK <code>.h5</code> file, or
                    delimited data files. Equivalent to the sidebar
                    <b>Import Data</b> button.</p>
                    """),
                dict(
                    id="load_card",
                    title="Load Project",
                    rect=(0.357, 0.185, 0.286, 0.185),
                    body="""
                    <p>Opens a saved <code>.itproj</code> project file,
                    restoring samples, selected isotopes, parameters,
                    calibrations and results exactly as saved.</p>
                    """),
                dict(
                    id="new_window_card",
                    title="New Window",
                    rect=(0.664, 0.185, 0.286, 0.185),
                    body="""
                    <p>Starts a fresh, independent session in a new window —
                    useful for working on two datasets side by side.</p>
                    """),
                dict(
                    id="recent",
                    title="Recent Projects",
                    rect=(0.050, 0.404, 0.900, 0.421),
                    body="""
                    <p>Lists the projects you saved or opened recently; click
                    one to reopen it.</p>
                    """),
                dict(
                    id="links",
                    title="Documentation · Paper · GitHub",
                    rect=(0.050, 0.840, 0.616, 0.054),
                    body="""
                    <p>Quick links to the online documentation, the
                    IsotopeTrack publication (Ahabchane et&nbsp;al.,
                    <i>Environmental Chemistry</i> 2026, EN25111), and the
                    source repository.</p>
                    """),
                dict(
                    id="startup_checkbox",
                    title="Show this screen on startup",
                    rect=(0.050, 0.915, 0.334, 0.042),
                    body="""
                    <p>Untick to skip the welcome screen next time; it stays
                    available under Help → Welcome Screen.</p>
                    """),
            ],
        ),
        dict(
            title="Select Data Source",
            image="data_source.png",
            intro="""
            <p>Appears after clicking <b>Import Data</b>: choose the type of
            raw data to load.</p>
            """,
            hotspots=[
                dict(
                    id="radio_nu",
                    title="NU Folders (with run.info files)",
                    rect=(0.022, 0.154, 0.956, 0.069),
                    body="""
                    <p>Raw data from a Nu Instruments Vitesse: select one or
                    more folders each containing a <code>run.info</code>
                    file. Multiple folders are loaded as separate samples
                    for batch processing.</p>
                    """),
                dict(
                    id="radio_files",
                    title="Data Files (csv, txt, xls, xlsx, xlsm, xlsb)",
                    rect=(0.022, 0.240, 0.956, 0.069),
                    body="""
                    <p>Delimited or spreadsheet time-series data. After
                    choosing files you configure column mappings and time
                    settings in the <b>File Import Configuration</b> dialog
                    (next page of this guide).</p>
                    """),
                dict(
                    id="radio_tofwerk",
                    title="TOFWERK Files (*.h5)",
                    rect=(0.022, 0.326, 0.956, 0.069),
                    body="""
                    <p>TofDAQ acquisitions in HDF5 format. Multiple files are
                    supported for batch processing.</p>
                    """),
                dict(
                    id="notes",
                    title="Format notes",
                    rect=(0.022, 0.411, 0.956, 0.274),
                    body="""
                    <p>Reminders for each source type — folders must contain
                    <code>run.info</code>; data files let you configure
                    column mappings and time settings; TOFWERK files come
                    from TofDAQ acquisitions.</p>
                    """),
                dict(
                    id="continue_cancel",
                    title="Continue / Cancel",
                    rect=(0.514, 0.874, 0.464, 0.094),
                    body="""
                    <p><b>Continue</b> opens the file/folder picker for the
                    chosen source type; <b>Cancel</b> closes without
                    importing.</p>
                    """),
            ],
        ),
        dict(
            title="File Import Configuration",
            image="csv.png",
            intro="""
            <p>Shown when importing delimited data files (CSV, TXT) or
            spreadsheets. The file is displayed exactly as it sits on disk,
            including any metadata lines the instrument wrote above the
            table, so you can see what you are importing before you import
            it.</p>
            <p>Nothing is assigned automatically. The separator, the encoding
            and the row holding the column names are detected for you, but
            the isotopes are yours to map, with <b>Detect isotopes</b> as a
            shortcut rather than a decision taken on your behalf.</p>
            """,
            hotspots=[
                dict(
                    id="remove_restore",
                    title="Remove selected · Restore all",
                    rect=(0.013, 0.068, 0.165, 0.032),
                    body="""
                    <p>Select cells in the preview, or click a column or row
                    header to take a whole one, then press <b>Remove
                    selected</b>. Columns and rows can be selected together
                    and are removed in one step.</p>
                    <p>Nothing disappears: removed cells stay visible, struck
                    through and greyed, so a removal is always something you
                    can see. <b>Restore all</b> puts everything back across
                    every file. <kbd>Ctrl</kbd>+<kbd>Z</kbd> undoes a single
                    removal.</p>
                    """),
                dict(
                    id="previous_setup",
                    title="Previous setup…",
                    rect=(0.181, 0.068, 0.089, 0.032),
                    body="""
                    <p>Recalls one of your last five imports: the header row,
                    the isotope mappings, the removed columns and the time
                    settings, applied to every file in the batch.</p>
                    <p>Columns are matched by <i>name</i>, never by position,
                    so a setup still lands correctly on an export whose
                    columns moved. Anything that no longer exists is reported
                    rather than guessed at.</p>
                    <p>A setup is remembered when you press <b>Import
                    data</b>, so an import you abandoned is not saved.
                    Until then the button reads <b>No previous
                    setup</b>.</p>
                    """),
                dict(
                    id="detect_isotopes",
                    title="Detect isotopes",
                    rect=(0.275, 0.068, 0.079, 0.032),
                    body="""
                    <p>Reads the column names of the file on screen and
                    assigns the isotopes they look like — <code>Cd111 -&gt;
                    111</code> becomes <b>111Cd</b>, and <code>107Ag</code>
                    or <code>Ag107</code> both become <b>107Ag</b>.</p>
                    <p>It only ever runs because you pressed it, and it only
                    touches the open file. Use <b>Apply to files…</b> to
                    carry the result to the rest of the batch.</p>
                    """),
                dict(
                    id="load_all_rows",
                    title="Load all rows",
                    rect=(0.669, 0.068, 0.073, 0.032),
                    body="""
                    <p>The preview opens on a small window and pulls more
                    from disk as you scroll, so a multi-gigabyte time series
                    opens as quickly as a short one. This reads the rest of
                    the file straight away instead of waiting for
                    scrolling, and reveals every column at the same time.</p>
                    """),
                dict(
                    id="badge_bar",
                    title="Isotope badges",
                    rect=(0.013, 0.104, 0.730, 0.033),
                    body="""
                    <p>One badge sits above each column. A mapped column
                    shows its isotope (<b>111Cd</b>); the <b>✕</b> unmaps it.
                    An unmapped column shows <b>+ assign</b> — click it to
                    pick an isotope from the periodic table.</p>
                    <p>Mapping a column by hand is always available; you do
                    not have to use detection at all.</p>
                    """),
                dict(
                    id="header_row",
                    title="Header row",
                    rect=(0.013, 0.251, 0.722, 0.024),
                    body="""
                    <p>The row holding the column names, found automatically
                    and marked in bold with an accent wash. The row numbers
                    on the left show which section you are in: <b>·</b> for
                    the metadata above the header, <b>▸</b> for the header
                    itself, then <b>1, 2, 3…</b> counting data rows.</p>
                    <p>If the guess is wrong, right-click any row and choose
                    <b>Use this row as the column names</b>. The columns
                    relabel instantly — the whole file is already loaded, so
                    nothing is re-read. <b>Detect the header again</b> goes
                    back to the automatic choice.</p>
                    """),
                dict(
                    id="preview_table",
                    title="Preview",
                    rect=(0.013, 0.142, 0.730, 0.609),
                    body="""
                    <p>The file as it is on disk, metadata lines included.
                    The grid keeps a full shape even for a narrow file, so a
                    two-column export still looks like a table rather than a
                    pair of stripes.</p>
                    <p>Rows arrive as you scroll down and columns as you
                    scroll right, so a wide instrument export does not have
                    to render hundreds of channels before you can look at
                    it.</p>
                    <p>Mapped columns are tinted green. Removed rows and
                    columns are struck through.</p>
                    """),
                dict(
                    id="status_line",
                    title="Status line",
                    rect=(0.013, 0.756, 0.730, 0.021),
                    body="""
                    <p>Reports what has just happened, and how the file was
                    read: how many rows are loaded, which line the column
                    names came from, and the separator and encoding that were
                    detected — for example <i>read as comma-separated,
                    utf-8</i>.</p>
                    <p>It also warns when a file ends in a footer, naming the
                    row where the data stops.</p>
                    """),
                dict(
                    id="effective_line",
                    title="What will be imported",
                    rect=(0.013, 0.928, 0.730, 0.017),
                    body="""
                    <p>A running summary of what this file contributes once
                    removals are taken into account: how many rows, how many
                    signal columns, the dwell in use and where it came from,
                    and the resulting acquisition duration.</p>
                    <p>Worth a glance before importing — a duration that
                    looks wrong usually means the wrong time unit.</p>
                    """),
                dict(
                    id="time_format",
                    title="Time and data format",
                    rect=(0.007, 0.791, 0.742, 0.161),
                    body="""
                    <ul>
                      <li><b>Time column</b> — the column holding time, or
                          <i>None — generate from dwell</i> to build the time
                          axis from the dwell instead.</li>
                      <li><b>Time unit</b> — seconds, milliseconds,
                          microseconds or nanoseconds.</li>
                      <li><b>Dwell time</b> — <i>Calculate from time data</i>
                          reads the spacing between readings and shows it in
                          the Dwell box, which becomes read-only so it is
                          clear the number is derived. <i>Manual entry</i>
                          lets you type it.</li>
                      <li><b>Data type</b> — whether the signal is in
                          <i>Counts</i> or <i>Counts per second</i>.</li>
                    </ul>
                    <p>These settings belong to the file on screen. Moving to
                    another sample shows that sample's own values, so a
                    survey run and a long acquisition in the same batch can
                    keep different dwells.</p>
                    """),
                dict(
                    id="files_panel",
                    title="Files",
                    rect=(0.751, 0.009, 0.242, 0.469),
                    body="""
                    <p>The batch, one file at a time. Each card carries a
                    miniature of that file's own first rows, so a
                    two-column rinse and a six-column run are told apart
                    without reading anything.</p>
                    <p>Page through with the <b>‹ ›</b> arrows, the mouse
                    wheel, the arrow keys, or by clicking a neighbouring
                    card. The dots below show your position. Selecting a
                    file loads it into the preview.</p>
                    <p>The heading counts how many files are ready:
                    <i>12 of 12 mapped</i>.</p>
                    """),
                dict(
                    id="mappings_panel",
                    title="Mappings",
                    rect=(0.751, 0.484, 0.242, 0.468),
                    body="""
                    <p>The column → isotope assignments for the file on
                    screen. A mapping whose column has been removed is shown
                    greyed and marked <i>column removed</i>; it is paused
                    rather than deleted, so restoring the column brings the
                    isotope back with it.</p>
                    """),
                dict(
                    id="apply_to_files",
                    title="Apply to files…",
                    rect=(0.007, 0.959, 0.077, 0.032),
                    body="""
                    <p>Gives other files this file's whole setup: the header
                    row, the removed columns and rows, and the isotope
                    mappings. A checklist appears so you can choose which
                    files — everything is ticked to begin with, and unticking
                    lets a batch that needs two different setups have
                    both.</p>
                    <p>Each mapping is verified against the target file's own
                    column names. An identical name is applied; a different
                    name that resolves to the same isotope is applied and
                    reported; anything else is left unmapped and reported.
                    Nothing is guessed.</p>
                    <p>Each chosen file is then checked for isotopes of its
                    own, so a run carrying an extra channel picks it up
                    without being opened.</p>
                    """),
                dict(
                    id="import_cancel",
                    title="Cancel · Import data",
                    rect=(0.843, 0.959, 0.151, 0.032),
                    body="""
                    <p><b>Import data</b> loads the files as samples and
                    remembers this setup for <b>Previous setup…</b>. If any
                    file has no mapped columns it says so first, since such a
                    file would import with no data.</p>
                    <p><b>Cancel</b> closes without importing and without
                    remembering anything.</p>
                    """),
            ],
        ),
        dict(
            title="File Menu",
            image="file.png",
            intro="<p>Project and data operations. On macOS the shortcuts use ⌘ instead of Ctrl.</p>",
            hotspots=[
                dict(
                    id="new_window",
                    title="New Window (⌘N)",
                    rect=(0.000, 0.000, 1.000, 0.139),
                    body="""
                    <p>Opens an independent IsotopeTrack window with its own
                    samples, parameters and results.</p>
                    """),
                dict(
                    id="import",
                    title="Import Data (⌘I)",
                    rect=(0.000, 0.152, 1.000, 0.139),
                    body="""
                    <p>Opens the Select Data Source dialog to load Nu Vitesse
                    folders, TOFWERK .h5 files or delimited data files.</p>
                    """),
                dict(
                    id="save",
                    title="Save Project (⌘S) / Save Project As (⇧⌘S)",
                    rect=(0.000, 0.291, 1.000, 0.278),
                    body="""
                    <p>Saves the whole session — samples, isotope selection,
                    parameters, calibrations and results — to an
                    <code>.itproj</code> file. <b>Save As…</b> picks a new
                    location.</p>
                    """),
                dict(
                    id="load",
                    title="Load Project (⌘O)",
                    rect=(0.000, 0.570, 1.000, 0.139),
                    body="""
                    <p>Restores a saved <code>.itproj</code> session exactly
                    as it was saved.</p>
                    """),
                dict(
                    id="export",
                    title="Export (⌘E)",
                    rect=(0.000, 0.709, 1.000, 0.139),
                    body="""
                    <p>Opens the Export Options dialog (see the Export
                    section of this guide).</p>
                    """),
                dict(
                    id="exit",
                    title="Exit (⌘Q)",
                    rect=(0.000, 0.861, 1.000, 0.139),
                    body="""
                    <p>Closes every IsotopeTrack window. Windows with unsaved
                    changes ask first.</p>
                    """),
            ],
        ),
    ],
)

SECTION_MENUS = dict(
    title="Menus & Settings",
    pages=[
        dict(
            title="Edit Menu",
            image="edit.png",
            intro="<p>Undo and redo your changes.</p>",
            hotspots=[
                dict(
                    id="undo",
                    title="Undo (⌘Z)",
                    rect=(0.000, 0.000, 1.000, 0.500),
                    body="""
                    <p>Takes back the last change to your settings: isotope
                    selection, detection parameters, calibrations, dilution,
                    mass fractions and the linear-range filter with its
                    limits. Particle results are not stored: run Detect Peaks
                    again after an undo. Greyed out when there is nothing to
                    undo; the history restarts when samples are added or
                    removed.</p>
                    """),
                dict(
                    id="redo",
                    title="Redo (⇧⌘Z)",
                    rect=(0.000, 0.500, 1.000, 0.500),
                    body="<p>Puts back a change you undid.</p>"),
            ],
        ),
        dict(
            title="View Menu",
            image="view.png",
            intro="<p>Window layout and appearance.</p>",
            hotspots=[
                dict(
                    id="toggle_sidebar",
                    title="Toggle Sidebar (⌘\\)",
                    rect=(0.000, 0.000, 1.000, 0.193),
                    body="""
                    <p>Collapses or expands the sidebar to give the plot more
                    room; the button in the sidebar header does the
                    same.</p>
                    """),
                dict(
                    id="results",
                    title="Results (⌘R)",
                    rect=(0.000, 0.193, 1.000, 0.193),
                    body="""
                    <p>Opens the Workflow Builder results canvas, like the
                    sidebar Results button.</p>
                    """),
                dict(
                    id="show_log",
                    title="Show Application Log (⇧⌘L)",
                    rect=(0.000, 0.403, 1.000, 0.193),
                    body="""
                    <p>Opens the log window with every user action, debug
                    message and error of the session (see the Application
                    Log page).</p>
                    """),
                dict(
                    id="theme_items",
                    title="Switch to Dark Mode / System Theme",
                    rect=(0.000, 0.613, 1.000, 0.387),
                    body="""
                    <p>Switches between light and dark palettes, or follows
                    the operating-system theme automatically. The sun/moon
                    switch in the plot toolbar is a shortcut. On macOS the
                    system adds <b>Enter Full Screen</b> below.</p>
                    """),
            ],
        ),
        dict(
            title="Tools Menu",
            image="tools.png",
            intro="<p>Analysis tools and settings.</p>",
            hotspots=[
                dict(
                    id="isobaric",
                    title="Isobaric Correction (⇧⌘B)",
                    rect=(0.000, 0.000, 1.000, 0.141),
                    body="""
                    <p>Opens the Isobaric Correction dialog to subtract
                    isobaric interferences from analyte signals with
                    per-analyte correction equations (see the Calibration
                    section).</p>
                    """),
                dict(
                    id="add_edit_pt",
                    title="Add/Edit Element PT (⌘T)",
                    rect=(0.000, 0.141, 1.000, 0.141),
                    body="""
                    <p>Opens the periodic table to change the selected
                    isotopes — same as the sidebar button.</p>
                    """),
                dict(
                    id="mass_fraction",
                    title="Mass Fraction Calculator (⇧⌘M)",
                    rect=(0.000, 0.282, 1.000, 0.141),
                    body="""
                    <p>Computes the mass fraction of each element from a
                    compound formula, with molecular weight and density from
                    the built-in materials database (see the Calibration
                    section).</p>
                    """),
                dict(
                    id="sensitivity_item",
                    title="Sensitivity (⇧⌘I)",
                    rect=(0.000, 0.423, 1.000, 0.141),
                    body="""
                    <p>Opens the Ionic Calibration Analysis window — same as
                    the sidebar Sensitivity button.</p>
                    """),
                dict(
                    id="dilution_item",
                    title="Dilution Factor (⇧⌘D)",
                    rect=(0.000, 0.564, 1.000, 0.141),
                    body="""
                    <p>Sets a dilution factor per sample so reported
                    particles/mL are corrected for sample dilution (see the
                    Calibration section).</p>
                    """),
                dict(
                    id="units_item",
                    title="Units… (⌘,)",
                    rect=(0.000, 0.718, 1.000, 0.141),
                    body="""
                    <p>Chooses the units shown everywhere in the app (see the
                    Units page).</p>
                    """),
                dict(
                    id="autosave_item",
                    title="Auto Save Settings (⇧⌘S)",
                    rect=(0.000, 0.859, 1.000, 0.141),
                    body="""
                    <p>Configures automatic project saving (see the Auto Save
                    Settings page).</p>
                    """),
            ],
        ),
        dict(
            title="Help Menu",
            image="help.png",
            intro="<p>Documentation, updates and bug reports.</p>",
            hotspots=[
                dict(
                    id="welcome_screen",
                    title="Welcome Screen",
                    rect=(0.000, 0.000, 1.000, 0.107),
                    body="<p>Reopens the startup welcome screen.</p>"),
                dict(
                    id="user_guide",
                    title="User Guide",
                    rect=(0.000, 0.116, 1.000, 0.107),
                    body="""
                    <p>Opens this guide — including the interactive
                    screenshots you are reading now.</p>
                    """),
                dict(
                    id="detection_methods",
                    title="Detection Methods",
                    rect=(0.000, 0.223, 1.000, 0.107),
                    body="""
                    <p>Interactive explanations of the detection algorithms:
                    a signal simulator, peak integration, iterative
                    threshold, watershed splitting and the CPLN lookup
                    table.</p>
                    """),
                dict(
                    id="calibration_methods",
                    title="Equations",
                    rect=(0.000, 0.330, 1.000, 0.107),
                    body="""
                    <p>Opens the <b>Equations</b> window: every equation used
                    in the project rendered in LaTeX, grouped into
                    Sensitivity, Transport Rate, Detection &amp; SIA,
                    Quantification and Clustering. Each equation comes with
                    a description, a definition of every parameter, a worked
                    numerical example, and clickable citations that jump to
                    full references with links to the studies.</p>
                    """),
                dict(
                    id="updates",
                    title="Check for Updates… / on Startup",
                    rect=(0.000, 0.447, 1.000, 0.213),
                    body="""
                    <p><b>Check for Updates…</b> checks online whether a newer
                    IsotopeTrack version is available. <b>Check for Updates
                    on Startup</b> (ticked by default) does the same each time
                    the app opens; untick it to keep a validated version
                    without prompts. The manual check always works.</p>
                    """),
                dict(
                    id="bug_report",
                    title="Report a Bug… / Send Anonymous Crash Reports",
                    rect=(0.000, 0.670, 1.000, 0.214),
                    body="""
                    <p><b>Report a Bug…</b> opens a short form to describe a
                    problem and send it anonymously. <b>Send Anonymous Crash
                    Reports</b> (off unless you allow it) sends unexpected
                    errors automatically. Only the error type, a cleaned
                    message and the code path are sent, with the app version
                    and operating system — never your name, computer, file
                    or sample names, paths or data.</p>
                    """),
                dict(
                    id="about",
                    title="About IsotopeTrack",
                    rect=(0.000, 0.893, 1.000, 0.107),
                    body="<p>Shows the version and links of IsotopeTrack.</p>"),
            ],
        ),
        dict(
            title="Units",
            image="units.png",
            intro="""
            <p>Tools → <b>Units…</b> (⌘,): one choice of units for the whole
            app. It applies to every open window and is kept for the next
            sessions.</p>
            """,
            hotspots=[
                dict(
                    id="units_intro",
                    title="What changes",
                    rect=(0.036, 0.024, 0.927, 0.090),
                    body="""
                    <p>Results, figures, Insights, the cluster window, the AI
                    assistant and exported files all use these units. Data is
                    still computed and saved in fg, fmol, nm and ppb, so only
                    what you see changes.</p>
                    """),
                dict(
                    id="units_group",
                    title="Units",
                    rect=(0.036, 0.136, 0.927, 0.282),
                    body="""
                    <p><b>Mass</b> (ag to g), <b>Moles</b> (amol to mol),
                    <b>Diameter</b> (nm or µm) and <b>Mass concentration</b>
                    (ppt, ppb, ppm, ng/L, µg/L or mg/L).</p>
                    """),
                dict(
                    id="number_format",
                    title="Number Format",
                    rect=(0.036, 0.439, 0.927, 0.311),
                    body="""
                    <p>Decimal or scientific notation, and the number of
                    decimals for each quantity.</p>
                    """),
                dict(
                    id="units_preview",
                    title="Preview",
                    rect=(0.036, 0.771, 0.927, 0.140),
                    body="<p>Shows example values in the chosen units and format as you change them.</p>"),
                dict(
                    id="units_reset",
                    title="Reset to defaults",
                    rect=(0.036, 0.932, 0.300, 0.044),
                    body="<p>Goes back to fg, fmol, nm and ppb in decimal format.</p>"),
                dict(
                    id="units_buttons",
                    title="OK / Cancel",
                    rect=(0.432, 0.932, 0.532, 0.044),
                    body="<p><b>OK</b> applies the choice everywhere; <b>Cancel</b> keeps the current units.</p>"),
            ],
        ),
        dict(
            title="Auto Save Settings",
            image="auto-save.png",
            intro="""
            <p>Automatic background saving of the current project
            (Tools → Auto Save Settings).</p>
            """,
            hotspots=[
                dict(
                    id="enable",
                    title="Enable automatic saving",
                    rect=(0.053, 0.096, 0.894, 0.080),
                    body="""
                    <p>Turns auto-save on. The project must have been saved
                    once so IsotopeTrack knows the target file.</p>
                    """),
                dict(
                    id="interval",
                    title="Save every (h / min)",
                    rect=(0.053, 0.342, 0.894, 0.353),
                    body="""
                    <p>The saving interval in hours and minutes. The minimum
                    interval is 30 seconds; zero hours and zero minutes
                    defaults to 30 s.</p>
                    """),
                dict(
                    id="ok_cancel",
                    title="OK / Cancel",
                    rect=(0.576, 0.770, 0.371, 0.155),
                    body="<p>Applies or discards the auto-save settings.</p>"),
            ],
        ),
        dict(
            title="Application Log",
            image="log.png",
            intro="""
            <p>Every user action, debug message and error of the session
            (View → Show Application Log). Invaluable when reporting an
            issue.</p>
            """,
            hotspots=[
                dict(
                    id="filters",
                    title="Level / Action / Module filters",
                    rect=(0.117, 0.008, 0.349, 0.026),
                    body="""
                    <p>Restrict the list by severity (USER, DEBUG, ERROR…),
                    action type, or the module that emitted the message.</p>
                    """),
                dict(
                    id="search",
                    title="Search messages",
                    rect=(0.471, 0.008, 0.133, 0.026),
                    body="<p>Free-text filter over the log messages.</p>"),
                dict(
                    id="next_error",
                    title="Next Error",
                    rect=(0.659, 0.008, 0.070, 0.027),
                    body="""
                    <p>Jumps to the next ERROR entry; the window title shows
                    how many new errors were recorded.</p>
                    """),
                dict(
                    id="toolbar_right",
                    title="Copy · Auto-scroll · Wrap · clear/save/export",
                    rect=(0.735, 0.006, 0.259, 0.031),
                    body="""
                    <p><b>Copy</b> puts the visible log on the clipboard;
                    <b>Auto-scroll</b> follows new entries; <b>Wrap</b>
                    wraps long lines. The icon buttons clear the log, save
                    it as <code>.txt</code>, export it as
                    <code>.jsonl</code>, and toggle the theme.</p>
                    """),
                dict(
                    id="log_list",
                    title="Log entries",
                    rect=(0.000, 0.042, 1.000, 0.732),
                    body="""
                    <p>Timestamped entries: user actions (clicks, menu
                    choices, sample selections), file operations, analysis
                    steps, debug details and errors (in red). <b>W1</b>
                    identifies the window that generated the entry.</p>
                    """),
                dict(
                    id="stack_trace",
                    title="Context / Stack Trace",
                    rect=(0.000, 0.779, 1.000, 0.190),
                    body="""
                    <p>Selecting an error shows its full context and Python
                    stack trace here — copy it into bug reports.</p>
                    """),
                dict(
                    id="counters",
                    title="Session counters",
                    rect=(0.000, 0.969, 1.000, 0.031),
                    body="""
                    <p>Totals per category (debug, info, warnings, errors,
                    critical errors, user actions) plus the session
                    duration.</p>
                    """),
            ],
        ),
    ],
)

SECTION_ELEMENTS_SIGNALS = dict(
    title="Elements & Signals",
    pages=[
        dict(
            title="Periodic Table",
            image="periodic_table.png",
            intro="""
            <p>Choose the isotopes to analyze
            (sidebar → Add/Edit Elements, or Tools → Add/Edit Element PT).</p>
            """,
            hotspots=[
                dict(
                    id="table",
                    title="Element grid",
                    rect=(0.006, 0.012, 0.988, 0.902),
                    body="""
                    <p><b>Left-click</b> an element to select its most
                    abundant isotope with minimal interferences.
                    <b>Right-click</b> to list all isotopes present in the
                    dataset and pick specific ones; right-click again to
                    deselect. <b>Gray</b> elements are not present in the
                    loaded data. Colors mark selected elements, and each
                    tile shows the atomic number and mass.</p>
                    """),
                dict(
                    id="preset",
                    title="Preset list",
                    rect=(0.006, 0.918, 0.225, 0.070),
                    body="""
                    <p>Name the current selection to save it as a preset,
                    then reload it in any session with <b>Load</b>.</p>
                    """),
                dict(
                    id="preset_buttons",
                    title="Clear All / Save / Load",
                    rect=(0.234, 0.918, 0.226, 0.070),
                    body="""
                    <p><b>Clear All</b> deselects everything; <b>Save</b> /
                    <b>Load</b> store and restore named isotope presets.</p>
                    """),
                dict(
                    id="confirm",
                    title="Confirm",
                    rect=(0.462, 0.918, 0.087, 0.070),
                    body="""
                    <p>Applies the selection: the parameters table, plot
                    element picker and calibration panels are updated.</p>
                    """),
            ],
        ),
        dict(
            title="Signal View",
            image="signal.png",
            intro="""
            <p>The main plot after running <b>Detect Peaks</b> — the full
            time trace of one isotope with the detection overlay.</p>
            """,
            hotspots=[
                dict(
                    id="trace",
                    title="Signal trace with detected particles",
                    rect=(0.071, 0.002, 0.929, 0.852),
                    body="""
                    <p>The blue line is the raw counts-per-dwell signal.
                    Detected particle events are marked by <b>green peak
                    maxima</b> and <b>orange integrated points</b> (the dwell
                    points summed into the particle signal). Scroll to zoom
                    in on any region; the threshold and background lines
                    become visible at closer zoom.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.770, 0.059, 0.210, 0.436),
                    body="""
                    <ul>
                      <li><b>Mass trace</b> — the raw isotope signal.</li>
                      <li><b>Background Level</b> — estimated baseline.</li>
                      <li><b>Detection Threshold</b> — computed from the
                          chosen method and alpha.</li>
                      <li><b>Integrated points</b> — dwell points counted
                          into each particle.</li>
                      <li><b>Peak Maximum</b> — the apex of each detected
                          particle.</li>
                    </ul>
                    """),
            ],
        ),
        dict(
            title="Count View",
            image="count_view.png",
            intro="""
            <p>Plot toolbar → <b>Count</b>: one bar per selected isotope of
            the current sample, in order of mass.</p>
            """,
            hotspots=[
                dict(
                    id="count_bars",
                    title="Mean signal",
                    rect=(0.055, 0.000, 0.940, 0.860),
                    body="""
                    <p>Each bar is the mean counts per point of the isotope
                    over the analysed part of the trace (excluded regions
                    left out); the line above it is one standard deviation.
                    A quick way to compare backgrounds and spot isotopes
                    with many particles.</p>
                    """),
                dict(
                    id="count_labels",
                    title="Isotopes",
                    rect=(0.040, 0.880, 0.950, 0.115),
                    body="""
                    <p>Double-click a bar to change its colour, the axis
                    titles to rename them, or the background; right-click
                    for <b>Plot Settings…</b>.</p>
                    """),
                dict(
                    id="count_fit",
                    title="⤢ View all",
                    rect=(0.975, 0.008, 0.022, 0.055),
                    body="<p>Fits every bar back into view after zooming.</p>"),
            ],
        ),
        dict(
            title="Spectrum View",
            image="spectrum_view.png",
            intro="""
            <p>Plot toolbar → <b>Spectrum</b>: the resolved mass spectrum
            of the current sample, read from the instrument's raw snapshot
            files (Nu instruments only), zoomed onto the selected isotope.
            Choosing another element or sample updates it.</p>
            """,
            hotspots=[
                dict(
                    id="spec_window",
                    title="Integration window",
                    rect=(0.292, 0.000, 0.431, 0.854),
                    body="""
                    <p>Green: the mass range the instrument integrates for
                    this isotope. The peak should sit inside it.</p>
                    """),
                dict(
                    id="spec_baseline",
                    title="Baseline windows",
                    rect=(0.169, 0.000, 0.094, 0.854),
                    body="""
                    <p>Orange, on both sides: the ranges used for the
                    baseline.</p>
                    """),
                dict(
                    id="spec_expected",
                    title="Expected mass",
                    rect=(0.505, 0.000, 0.030, 0.230),
                    body="""
                    <p>Where the isotope's ion is expected. Other ions that
                    could overlap — isobars, oxides (MO⁺) and doubly charged
                    ions (M²⁺) of the elements found in the sample — are
                    marked the same way.</p>
                    """),
                dict(
                    id="spec_check",
                    title="Peak check",
                    rect=(0.822, 0.068, 0.173, 0.290),
                    body="""
                    <p>Whether the peak lies in the integration window, how
                    much of the peak belongs to the isotope, the best
                    matching ion with its mass difference, and a verdict:
                    <b>Clean</b> (green), or a minor or major interference
                    (orange or red).</p>
                    """),
                dict(
                    id="spec_full",
                    title="⤢ Full spectrum",
                    rect=(0.975, 0.008, 0.022, 0.055),
                    body="""
                    <p>Shows the whole spectrum; right-click → <b>Zoom to
                    isotope</b> goes back. Projects saved without the
                    spectrum show a button to read it again from the run
                    folder.</p>
                    """),
            ],
        ),
        dict(
            title="Zoomed Peak",
            image="signal_zoom.png",
            intro="""
            <p>Zooming into a single particle event shows exactly how it was
            detected and integrated.</p>
            """,
            hotspots=[
                dict(
                    id="peak",
                    title="A single particle event",
                    rect=(0.297, 0.078, 0.477, 0.746),
                    body="""
                    <p>Here a large Fe particle lasts about 3&nbsp;ms. The
                    orange points are the dwells summed into the particle's
                    total counts: with the default <b>Background</b>
                    integration the particle runs from where the signal
                    leaves the background to where it returns, so points
                    below the threshold on its edges are counted too
                    (<b>Threshold</b> and <b>Midpoint</b> integration keep
                    only points above their level). The green dot is the
                    peak maximum used for peak-height statistics.</p>
                    """),
                dict(
                    id="threshold_lines",
                    title="Background and threshold lines",
                    rect=(0.073, 0.742, 0.925, 0.076),
                    body="""
                    <p>The gray dashed line is the estimated background; the
                    red dashed line is the detection threshold. Points must
                    exceed the threshold for at least <i>Min Points</i>
                    consecutive dwells to count as a particle.</p>
                    """),
            ],
        ),
        dict(
            title="Highlighted Peak",
            image="element_signal.png",
            intro="""
            <p>Selecting a row in the <b>Single Element Results</b> table
            highlights the corresponding particle in the plot.</p>
            """,
            hotspots=[
                dict(
                    id="highlighted",
                    title="Highlighted particle",
                    rect=(0.310, 0.088, 0.451, 0.781),
                    body="""
                    <p>The red segment marks the particle currently selected
                    in the results table, so you can visually validate every
                    detection: its start/end, integrated points and
                    maximum.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.770, 0.059, 0.210, 0.502),
                    body="""
                    <p>Identical to the signal view, plus
                    <b>Highlighted Peak</b> — the particle selected in the
                    results table.</p>
                    """),
            ],
        ),
        dict(
            title="Multi-Signal Display",
            image="multi_signal_display.png",
            intro="""
            <p>Opened from <b>Multi-Signal View</b> in the main window:
            choose samples and isotopes to plot together.</p>
            """,
            hotspots=[
                dict(
                    id="samples",
                    title="Samples panel",
                    rect=(0.016, 0.021, 0.479, 0.895),
                    body="""
                    <p>Tick the samples to display (the counter shows how
                    many are selected). <b>Select all</b> / <b>Clear</b>
                    apply to the whole list.</p>
                    """),
                dict(
                    id="elements",
                    title="Elements panel",
                    rect=(0.505, 0.021, 0.479, 0.895),
                    body="""
                    <p>Tick the isotopes to plot; each has its own trace
                    colour, shown in its swatch — click the swatch to change
                    it. The filter box narrows long lists. With several
                    samples ticked, traces take the sample colours
                    instead.</p>
                    """),
                dict(
                    id="buttons",
                    title="Plot Signals",
                    rect=(0.752, 0.934, 0.232, 0.050),
                    body="""
                    <p>Opens the combined plot with particle detection
                    overlaid on every selected trace — ideal for comparing
                    isotopes and spotting coincident particles.</p>
                    """),
            ],
        ),
        dict(
            title="Multi-Element Particle",
            image="particle_signal.png",
            intro="""
            <p>Select a row in the <b>Multi-Element Particles</b> results
            table: the plot shows every isotope of that particle around its
            time window. Here a tin particle carrying indium and antimony
            (Test Accu_8). Zoom further with the mouse wheel.</p>
            """,
            hotspots=[
                dict(
                    id="particle_window",
                    title="Coincident particle window",
                    rect=(0.378, 0.002, 0.129, 0.852),
                    body="""
                    <p>The shaded band and dashed lines mark the particle's
                    time window. Every isotope peaking inside it belongs to
                    the same physical particle — here five Sn isotopes with
                    In and Sb. Each trace has its own colour, its peak
                    maximum as a dot and its detection threshold as a dotted
                    line; hover a dot for its peak height, signal-to-noise
                    ratio, background and threshold.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend with counts",
                    rect=(0.810, 0.059, 0.169, 0.500),
                    body="""
                    <p>Each isotope's trace color with its integrated counts
                    for the selected particle.</p>
                    """),
            ],
        ),
    ],
)

SECTION_DETECTION = dict(
    title="Detection",
    pages=[
        dict(
            title="Batch Edit Parameters",
            image="Batch_parameters.png",
            intro="""
            <p>Apply identical detection parameters to many elements and
            samples at once.</p>
            """,
            hotspots=[
                dict(
                    id="samples",
                    title="Samples list",
                    rect=(0.017, 0.012, 0.475, 0.504),
                    body="""
                    <p>Tick the samples to modify; <b>Select all</b> targets
                    the whole session.</p>
                    """),
                dict(
                    id="elements",
                    title="Elements list",
                    rect=(0.508, 0.012, 0.475, 0.504),
                    body="""
                    <p>Tick the isotopes whose parameters should change; the
                    filter box narrows the list.</p>
                    """),
                dict(
                    id="param_settings",
                    title="Parameter Settings",
                    rect=(0.017, 0.528, 0.966, 0.147),
                    body="""
                    <p>The shared values: include/exclude the elements in
                    the analysis, the <b>Detection Method</b> (Automatic, Manual,
                    Compound Poisson LogNormal, CPLN table, Gaussian) and <b>iterative thresholding</b>
                    (recommended).</p>
                    """),
                dict(
                    id="advanced",
                    title="Advanced",
                    rect=(0.017, 0.686, 0.966, 0.259),
                    body="""
                    <p>The remaining per-element settings: <b>Minimum
                    Points</b>, <b>Alpha</b>, optional <b>Custom Window
                    Size</b>, <b>Integration Method</b> (Background /
                    Threshold / Midpoint), <b>Split Method</b> (No Splitting
                    / 1D Watershed / Auto Watershed (Dev new)) and
                    <b>Valley Ratio</b> (1D Watershed only) and <b>Correct split
                    counts</b>.</p>
                    """),
                dict(
                    id="ok",
                    title="OK / Cancel",
                    rect=(0.017, 0.956, 0.966, 0.032),
                    body="""
                    <p><b>OK</b> writes the settings to every selected
                    element in every selected sample simultaneously.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — Loading",
            image="SIA_message.png",
            intro="""
            <p>Clicking the SIA upload button (📁) in the main window asks
            which data to load for the single-ion area calculation.</p>
            """,
            hotspots=[
                dict(
                    id="text",
                    title="Data type question",
                    rect=(0.085, 0.090, 0.886, 0.533),
                    body="""
                    <p>The single-ion distribution is measured from a
                    dedicated acquisition: a <b>Nu Vitesse folder</b>
                    (containing run.info) or a single <b>TOFWERK .h5</b>
                    file.</p>
                    """),
                dict(
                    id="buttons",
                    title="Nu Vitesse Folder / TOFWERK .h5 File / Cancel",
                    rect=(0.029, 0.672, 0.941, 0.238),
                    body="""
                    <p>Choose the instrument type; a picker opens and
                    processing runs in the background with progress in the
                    status bar.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — Loaded",
            image="SIA_results.png",
            intro="<p>Confirmation shown when SIA processing finishes.</p>",
            hotspots=[
                dict(
                    id="info",
                    title="Result summary",
                    rect=(0.291, 0.211, 0.583, 0.434),
                    body="""
                    <p>Instrument, source sample, number of distribution
                    points, the calculated global <b>σ</b> and the mean
                    signal. The real single-ion distribution is now applied
                    to the analysis: the ⓘ and 🗑 SIA buttons become
                    active, and <b>Per-Isotope</b> sigma can be enabled.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — Distribution",
            image="SIA_1.png",
            intro="""
            <p>The ⓘ button opens Single-Ion Distribution Information —
            here the <b>Individual Distribution</b> view.</p>
            """,
            hotspots=[
                dict(
                    id="info_table",
                    title="Summary table",
                    rect=(0.068, 0.119, 0.225, 0.138),
                    body="""
                    <p>Sample name, calculated global σ, number of
                    distribution points, and mean signal of the single-ion
                    data.</p>
                    """),
                dict(
                    id="toolbar",
                    title="Export CSV · Export Plot · Q-Q Plot · Overlays · History",
                    rect=(0.068, 0.271, 0.635, 0.037),
                    body="""
                    <p>Export the distribution data or figure, open a Q-Q
                    plot to judge log-normality, and load/clear an overlay
                    distribution for comparison. <b>History</b> plots σ and
                    the mean single-ion area of earlier sessions against
                    their acquisition date, with the mean and ±2&nbsp;SD /
                    ±3&nbsp;SD limits: points beyond 2&nbsp;SD are orange,
                    beyond 3&nbsp;SD red, and the SIA loaded now is ringed.
                    Sessions can be removed or exported to CSV — a quick
                    check of detector drift between days.</p>
                    """),
                dict(
                    id="assign",
                    title="Assign Per-Mass σ",
                    rect=(0.773, 0.271, 0.160, 0.037),
                    body="""
                    <p>Writes each isotope's fitted σ into the parameters
                    table — the table rows are highlighted to show they now
                    carry SIA-derived sigma values.</p>
                    """),
                dict(
                    id="mass_select",
                    title="View individual mass",
                    rect=(0.068, 0.319, 0.446, 0.037),
                    body="""
                    <p>Pick a specific m/z to inspect its own single-ion
                    distribution instead of the global one.</p>
                    """),
                dict(
                    id="view_type",
                    title="View Type / Exclude outliers",
                    rect=(0.068, 0.367, 0.468, 0.034),
                    body="""
                    <p>Switch between <b>Individual Distribution</b> and
                    <b>Sigma Comparison</b>; optionally exclude flagged
                    outlier masses from the global σ.</p>
                    """),
                dict(
                    id="plot",
                    title="Distribution histogram",
                    rect=(0.068, 0.410, 0.863, 0.447),
                    body="""
                    <p>The single-ion area histogram with its log-normal fit
                    (red) and fitted σ. The dashed line marks the
                    0.9999<sup>th</sup> quantile of the distribution.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — Sigma Comparison",
            image="SIA_2.png",
            intro="""
            <p>The <b>Sigma Comparison</b> view plots the fitted σ of every
            measured mass.</p>
            """,
            hotspots=[
                dict(
                    id="plot",
                    title="σ vs m/z scatter",
                    rect=(0.068, 0.410, 0.863, 0.447),
                    body="""
                    <p>Each point is one mass's fitted σ. The solid line is
                    the mean σ, dashed lines mark ±1 SD and dotted lines
                    ±2 SD (with a Shapiro normality p-value). Masses outside
                    ±2 SD are flagged red as outliers and can be excluded
                    from the global σ with the checkbox above.</p>
                    """),
                dict(
                    id="view_type",
                    title="View Type radios",
                    rect=(0.068, 0.367, 0.468, 0.034),
                    body="""
                    <p>Return to <b>Individual Distribution</b> or stay in
                    <b>Sigma Comparison</b>; <b>Exclude outliers from global
                    σ</b> recomputes the global value without flagged
                    masses.</p>
                    """),
            ],
        ),
        dict(
            title="Linear-range Filter Settings",
            image="filter_non_linear.png",
            intro="""
            <p>Right-click the Linear-range filter button →
            <b>Limits and settings…</b>. The detector (ADC) under-counts a
            particle when one of its points is higher than its isotope's
            limit.</p>
            """,
            hotspots=[
                dict(
                    id="description",
                    title="How the limit is set",
                    rect=(0.012, 0.015, 0.976, 0.104),
                    body="""
                    <p>Each element finds its limit in its own sample. The
                    abundant isotope is compared with the rarer isotopes of
                    the same element in the same particles: while the
                    detector is linear their ratio stays the same, and it
                    changes when the abundant one is counted too little. The
                    limit is where 5 % of the counts are lost.</p>
                    <p>An element with one isotope, or with too few large
                    particles, has no limit. Nothing is removed for it,
                    unless you type a limit.</p>
                    """),
                dict(
                    id="table",
                    title="Limits of the current sample",
                    rect=(0.012, 0.128, 0.976, 0.657),
                    body="""
                    <p>One row per isotope: the limit, where it comes from
                    (<i>measured</i>, <i>typed</i> or <i>not found</i>) and
                    how many particles are above it. Double-click a limit to
                    type your own value for that isotope; clear it to go
                    back to the measured one. A typed limit is for this
                    sample, or for all samples when you tick the box, and is
                    saved with the project.</p>
                    """),
                dict(
                    id="choice",
                    title="Particles above the limit",
                    rect=(0.012, 0.793, 0.976, 0.114),
                    body="""
                    <p><b>Remove</b> (default): the whole event is removed for
                    <b>all</b> isotopes, and its time is subtracted from the
                    analysis time used for particle number concentrations.
                    <b>Keep</b>: nothing is removed; the particles are only
                    highlighted in the signal plot.</p>
                    """),
                dict(
                    id="highlight",
                    title="Highlight them in the signal plot",
                    rect=(0.012, 0.915, 0.976, 0.021),
                    body="""
                    <p>Marks particles above their isotope's limit in red,
                    and particles removed because another isotope was above
                    its limit with a grey circle.</p>
                    """),
                dict(
                    id="reset",
                    title="Reset all to automatic",
                    rect=(0.012, 0.944, 0.168, 0.040),
                    body="""
                    <p>Clears every typed limit.</p>
                    """),
            ],
        ),
        dict(
            title="Filtered Peak Example",
            image="non-linear.png",
            intro="""
            <p>A 56Fe trace with the linear-range filter on. Hover a marker
            to see which isotope was above its limit.</p>
            """,
            hotspots=[
                dict(
                    id="above_limit",
                    title="Above the linear range",
                    rect=(0.414, 0.013, 0.175, 0.840),
                    body="""
                    <p>The highest point of these particles is above the
                    56Fe limit. They are marked red and removed from
                    results, summaries and exports for all isotopes, and
                    their duration is removed from the analysis time.</p>
                    """),
                dict(
                    id="removed_other",
                    title="Removed with another isotope",
                    rect=(0.123, 0.677, 0.050, 0.176),
                    body="""
                    <p>The 56Fe signal of this particle is fine, but another
                    isotope of the same particle (e.g. 28Si) was above its
                    limit, so the whole event is removed. The tooltip names
                    that isotope, its counts and its limit.</p>
                    """),
                dict(
                    id="accepted",
                    title="Accepted particle",
                    rect=(0.789, 0.759, 0.050, 0.094),
                    body="""
                    <p>Particles in the linear range keep their green
                    peak-maximum markers and stay in the analysis.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.684, 0.051, 0.296, 0.520),
                    body="""
                    <p>Adds <b>Above linear range</b> (red) and <b>Removed
                    with another isotope</b> (grey circle).</p>
                    """),
            ],
        ),
        dict(
            title="Filter Menu",
            image="non_linear_dialogue.png",
            intro="""
            <p>Right-clicking the Linear-range filter button shows this
            menu.</p>
            """,
            hotspots=[
                dict(
                    id="configure",
                    title="Limits and settings…",
                    rect=(0.000, 0.000, 1.000, 0.324),
                    body="""
                    <p>Opens the Detector linear range dialog (two pages
                    back).</p>
                    """),
                dict(
                    id="highlight",
                    title="Highlight particles above the limit in the plot",
                    rect=(0.000, 0.324, 1.000, 0.324),
                    body="""
                    <p>Toggles the red and grey markers in the signal
                    plot.</p>
                    """),
                dict(
                    id="excluded",
                    title="Removed in this sample",
                    rect=(0.000, 0.676, 1.000, 0.324),
                    body="""
                    <p>Number of particle events removed and the analysis
                    time taken out, for the current sample.</p>
                    """),
            ],
        ),
    ],
)

SECTION_CALIBRATION = dict(
    title="Calibration",
    pages=[
        dict(
            title="Ionic Cal. — Data",
            image="calibration_1.png",
            intro="""
            <p>The <b>Ionic Calibration</b> window (sidebar →
            Sensitivity), <b>Data Management</b> tab: load calibration
            standards and set their concentrations.</p>
            """,
            hotspots=[
                dict(
                    id="toolbar",
                    title="Toolbar",
                    rect=(0.007, 0.009, 0.986, 0.036),
                    body="""
                    <p><b>Back to Main</b> hides the window. <b>Load
                    Folders</b> imports the standard acquisitions;
                    <b>Elements</b> opens the periodic table to add isotope
                    columns. <b>Open</b> / <b>Save</b> reload or store the
                    whole calibration session. <b>Checks</b> reviews the
                    fits (uncertainty, linearity, abundance, drift, blank,
                    history) and shows the number of warnings. <b>Drift
                    correction</b> corrects the standards with a standard
                    measured more than once. <b>Unit</b> sets the
                    concentration unit, and <b>Calculate</b> (F5) fits every
                    isotope.</p>
                    """),
                dict(
                    id="tabs",
                    title="Data Management / Manual Sensitivity / Calibration Results",
                    rect=(0.005, 0.053, 0.990, 0.027),
                    body="""
                    <p>The three stages: enter data and concentrations,
                    optionally type sensitivities manually, and review the
                    fitted calibration curves. In <b>Manual Sensitivity</b>,
                    tick <b>Override</b> for an isotope and type its slope,
                    or enter a <b>Global Manual Slope</b> and use <b>Override
                    All</b> or <b>Apply to Overridden</b>; <b>Export
                    Sensitivity Settings</b> saves them.</p>
                    """),
                dict(
                    id="samples_table",
                    title="Calibration Samples table",
                    rect=(0.023, 0.172, 0.954, 0.366),
                    body="""
                    <p>One row per loaded standard, one column per isotope.
                    Enter each standard's concentration for every isotope.
                    Enter <code>-1</code> to exclude a sample from that
                    isotope's calibration. A dash means that the sample was
                    not measured with that isotope. Right-click for
                    additional options.</p>
                    """),
                dict(
                    id="fill_buttons",
                    title="Fill with -1 · Auto-Fill · Remove Selected Samples",
                    rect=(0.022, 0.545, 0.955, 0.027),
                    body="""
                    <p>Shortcuts for large tables: exclude the selected
                    cells, or auto-fill concentrations detected from sample
                    names. <b>Remove Selected Samples</b> deletes every
                    sample with a selected cell: its data, its
                    concentrations and its points in the fits.</p>
                    """),
                dict(
                    id="plot",
                    title="Count vs Time plot",
                    rect=(0.012, 0.591, 0.976, 0.372),
                    body="""
                    <p>Displays the raw counts of the selected standard over
                    time so you can verify signal stability before
                    calibrating (dropdown switches the displayed
                    quantity). Right-click to leave out a time range; the
                    next calculation is without it.</p>
                    """),
                dict(
                    id="back",
                    title="Back to Main",
                    rect=(0.009, 0.014, 0.075, 0.026),
                    body="""
                    <p>Hides this window and returns to the main window; the
                    calibration is kept and visible via <b>Show Calibration
                    Info</b>.</p>
                    """),
            ],
        ),
        dict(
            title="Ionic Cal. — Results",
            image="calibration_2.png",
            intro="""
            <p>The <b>Calibration Results</b> tab after clicking
            <b>Calculate</b>: inspect and refine each isotope's fit.</p>
            """,
            hotspots=[
                dict(
                    id="controls",
                    title="Isotope · Method · Apply to All · Include all",
                    rect=(0.051, 0.125, 0.491, 0.035),
                    body="""
                    <p>Step through isotopes and choose the fit per isotope:
                    <b>Force through zero</b>, <b>Simple linear</b> (with
                    intercept), <b>Weighted</b> or <b>Manual</b>. Manual shows
                    a slope box (cps/ppb, applied live) and <b>Match fit</b>,
                    which copies the Simple linear slope into it. <b>Apply to
                    all</b> sets one method for every isotope, including
                    <b>Auto (Best R²)</b>. <b>Include all</b> restores
                    excluded points; clicking a point in the plot excludes
                    it from the fit.</p>
                    """),
                dict(
                    id="plot",
                    title="Calibration plot",
                    rect=(0.022, 0.163, 0.955, 0.455),
                    body="""
                    <p>Signal (cps) vs concentration with the fitted line,
                    its equation and R². Error bars show the signal spread;
                    blue points are included, crossed points excluded.
                    Click a point to toggle its inclusion.</p>
                    """),
                dict(
                    id="results_table",
                    title="Calibration Results table",
                    rect=(0.022, 0.709, 0.955, 0.239),
                    body="""
                    <p>Per isotope: method, slope (cps/conc), intercept,
                    BEC, R², density, LOD and LOQ. <b>Filter Results</b>
                    narrows the list; <b>Export Results</b> saves it.</p>
                    """),
            ],
        ),
        dict(
            title="Transport — Liquid Weight",
            image="TE.png",
            intro="""
            <p>The <b>Transport Rate Calibration</b> window
            (sidebar → Transport Rate) with the <b>Liquid weight</b>
            method.</p>
            """,
            hotspots=[
                dict(
                    id="method_select",
                    title="Select Method",
                    rect=(0.332, 0.014, 0.092, 0.031),
                    body="""
                    <p>Switch between <b>Liquid weight</b>, <b>Mass based</b>
                    and <b>Number based</b> transport-rate methods — each has
                    its own workflow page in this guide.</p>
                    """),
                dict(
                    id="step1",
                    title="1 · Weight Method Calibration",
                    rect=(0.032, 0.097, 0.937, 0.274),
                    body="""
                    <p>The weight method measures the sample uptake directly:
                    weigh the sample vial (and optionally the waste
                    container) before and after a timed aspiration. It gives
                    the liquid flow to the nebulizer.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Enter Measurements",
                    rect=(0.032, 0.388, 0.937, 0.276),
                    body="""
                    <p>Choose the mass and time units, then enter the
                    initial and final sample mass, the waste-container mass,
                    and the analysis time.</p>
                    """),
                dict(
                    id="step3",
                    title="3 · Calculate Transport Rate",
                    rect=(0.032, 0.680, 0.937, 0.274),
                    body="""
                    <p>The preview shows the computed rate from your
                    measurements; <b>Calculate Transport Rate</b> stores it
                    as the Weight Method result.</p>
                    """),
                dict(
                    id="known_rate",
                    title="Or enter known rate (Submit Direct)",
                    rect=(0.044, 0.908, 0.320, 0.031),
                    body="""
                    <p>If the transport rate is already known (µL/s), type it
                    and <b>Submit Direct</b> — no measurements needed.</p>
                    """),
            ],
        ),
        dict(
            title="Transport — Mass Based",
            image="TE_mass_based.png",
            intro="""
            <p>The <b>Mass based</b> method uses a reference particle
            standard of known mass (Pace et&nbsp;al., 2011).</p>
            """,
            hotspots=[
                dict(
                    id="step1",
                    title="1 · Sample Data",
                    rect=(0.021, 0.075, 0.954, 0.314),
                    body="""
                    <p><b>Select Particle Folders</b> — load acquisitions of
                    the reference particle standard; each folder is one
                    measurement.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Element Selection",
                    rect=(0.021, 0.395, 0.954, 0.083),
                    body="""
                    <p>Open the periodic table and pick the element of the
                    reference particles (right-click for a specific
                    isotope).</p>
                    """),
                dict(
                    id="step3",
                    title="3 · Detection Parameters",
                    rect=(0.021, 0.484, 0.954, 0.352),
                    body="""
                    <p>Configure detection per sample — the same parameter
                    columns as the main window (method, min points, alpha,
                    sigma…). A <b>Global Method</b> can be applied to all
                    samples at once. Click a row to preview its signal
                    below.</p>
                    """),
                dict(
                    id="detect",
                    title="Detect Particles for All Samples",
                    rect=(0.028, 0.782, 0.939, 0.040),
                    body="""
                    <p>Runs detection on every loaded standard; the transport
                    efficiency is then computed from the known particle mass
                    and the measured particle signals.</p>
                    """),
                dict(
                    id="signal_viz",
                    title="Signal Visualization",
                    rect=(0.021, 0.842, 0.954, 0.158),
                    body="""
                    <p>Preview of the selected sample's signal with the
                    current detection parameters — verify the threshold
                    before calculating.</p>
                    """),
            ],
        ),
        dict(
            title="Transport — Number Based",
            image="TE_number_based.png",
            intro="""
            <p>The <b>Number based</b> method uses a reference particle
            standard of known number concentration (Pace et&nbsp;al.,
            2011).</p>
            """,
            hotspots=[
                dict(
                    id="step1",
                    title="1 · Sample Data",
                    rect=(0.021, 0.060, 0.954, 0.242),
                    body="""
                    <p><b>Select Sample Folders</b> — each folder is one
                    measurement of the number-concentration standard; the
                    table shows name, path and status.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Element Selection",
                    rect=(0.021, 0.307, 0.954, 0.066),
                    body="""
                    <p>Pick the element of the reference particles from the
                    periodic table.</p>
                    """),
                dict(
                    id="step3",
                    title="3 · Detection Parameters",
                    rect=(0.021, 0.378, 0.954, 0.282),
                    body="""
                    <p>Same per-sample detection setup as the mass-based
                    page; click a row to preview its signal.</p>
                    """),
                dict(
                    id="detect",
                    title="Detect Particles for All Samples",
                    rect=(0.028, 0.617, 0.939, 0.032),
                    body="""
                    <p>Counts the detected particles; the transport
                    efficiency follows from the expected vs. measured
                    particle number.</p>
                    """),
            ],
        ),
        dict(
            title="Calibration Info — Transport",
            image="calibration_info_TE.png",
            intro="""
            <p><b>Show Calibration Info</b> (sidebar) → Transport Rate tab:
            review and choose which transport-rate results are used.</p>
            """,
            hotspots=[
                dict(
                    id="summary",
                    title="Header summary",
                    rect=(0.007, 0.013, 0.986, 0.017),
                    body="""
                    <p>One-line status: how many methods are calibrated, how
                    many isotopes have ionic calibration (and with
                    R² &gt; 0.99), and the average transport rate in use.</p>
                    """),
                dict(
                    id="table",
                    title="Methods table",
                    rect=(0.015, 0.122, 0.971, 0.767),
                    body="""
                    <p>The three methods (Weight, Particle, Mass) with their
                    calibrated rate and status. Tick <b>Use in
                    Calculation</b> for each method to include; the
                    <b>average of the selected methods</b> is used for all
                    conversions.</p>
                    """),
                dict(
                    id="avg",
                    title="Average transport rate",
                    rect=(0.015, 0.900, 0.971, 0.029),
                    body="""
                    <p>The rate applied to concentration and size
                    calculations, with the number of methods averaged.</p>
                    """),
                dict(
                    id="buttons",
                    title="Export Data / Refresh",
                    rect=(0.007, 0.954, 0.105, 0.034),
                    body="""
                    <p><b>Export Data</b> saves the calibration summary;
                    <b>Refresh</b> re-reads the latest calibration
                    results.</p>
                    """),
            ],
        ),
        dict(
            title="Calibration Info — Ionic",
            image="calibration_info_ionic.png",
            intro="""
            <p>The Ionic Calibration tab of Calibration Information: the
            full per-isotope calibration and detection-limit table.</p>
            """,
            hotspots=[
                dict(
                    id="search",
                    title="Search / R² filter",
                    rect=(0.047, 0.092, 0.938, 0.036),
                    body="""
                    <p>Filter by isotope or element; <b>Show only
                    (R² &gt; 0.9)</b> hides poorly calibrated isotopes.</p>
                    """),
                dict(
                    id="table",
                    title="Per-isotope table",
                    rect=(0.015, 0.138, 0.971, 0.792),
                    body="""
                    <p>For every calibrated isotope: fit method and slope,
                    BEC, LOD, LOQ, R² and a quality grade, the density used,
                    the detection threshold and <b>LOD_MDL</b> (threshold
                    minus background) in counts for the sample selected in
                    the main window, and the derived limits — <b>MDL/MQL</b> (mass detection/quantification
                    limit, fg) and <b>SDL/SQL</b> (size detection/
                    quantification limit, nm) — plus a completion status.</p>
                    """),
                dict(
                    id="buttons",
                    title="Export Data / Refresh / Close",
                    rect=(0.007, 0.954, 0.986, 0.034),
                    body="""
                    <p><b>Export Data</b> writes this table to a file for
                    reporting method performance.</p>
                    """),
            ],
        ),
        dict(
            title="Mass Fraction Calculator",
            image="mass_fraction.png",
            intro="""
            <p>Tools → Mass Fraction Calculator: define what compound each
            element belongs to, so particle masses convert correctly to
            particle sizes.</p>
            """,
            hotspots=[
                dict(
                    id="sample_panel",
                    title="Sample Selection",
                    rect=(0.008, 0.013, 0.200, 0.973),
                    body="""
                    <p>Choose which samples the mass fractions apply to, and
                    whether to apply to the selected samples only or to all
                    samples (global).</p>
                    """),
                dict(
                    id="table",
                    title="Compound table",
                    rect=(0.214, 0.080, 0.772, 0.828),
                    body="""
                    <p>Per element: type a <b>Compound Formula</b> (e.g.
                    TiO2 for Ti) and the <b>Mass Fraction</b>, molecular
                    weight and compound density are computed from the
                    materials database (the counter shows its size).
                    <b>Open</b> shows the compound structure options. Pure
                    elements default to mass fraction 1.0 and elemental
                    density.</p>
                    """),
                dict(
                    id="reset_calc",
                    title="Reset to Pure Elements / Calculate All",
                    rect=(0.214, 0.916, 0.564, 0.060),
                    body="""
                    <p><b>Reset to Pure Elements</b> clears all formulas;
                    <b>Calculate All Mass Fractions</b> recomputes every row
                    from its formula.</p>
                    """),
                dict(
                    id="apply",
                    title="Apply Changes",
                    rect=(0.781, 0.916, 0.204, 0.060),
                    body="""
                    <p>Writes the mass fractions and densities to the chosen
                    samples — they are used in particle mass and size
                    calculations.</p>
                    """),
            ],
        ),
        dict(
            title="Dilution Factor",
            image="dilution.png",
            intro="""
            <p>Tools → Dilution Factor: correct reported particle
            concentrations for sample dilution.</p>
            """,
            hotspots=[
                dict(
                    id="rows",
                    title="Per-sample dilution factors",
                    rect=(0.016, 0.057, 0.969, 0.861),
                    body="""
                    <p>Each sample has a dilution field (<i>100</i>,
                    <i>100x</i> or <i>1:100</i>); corrected particles/mL =
                    measured value × dilution. It is filled in from the sample
                    name when it says one (e.g. <i>100000x</i>).</p>
                    """),
                dict(
                    id="autofill",
                    title="Several samples at once",
                    rect=(0.016, 0.929, 0.107, 0.052),
                    body="""
                    <p>Click, Shift-click or ⌘/Ctrl-click rows to highlight
                    them. <b>Apply</b> gives them all the typed dilution, and
                    <b>From Names</b> reads it from each name.</p>
                    <p>Right-click → <b>Fill Down</b> copies a dilution to
                    all rows below it, or from the top highlighted row to
                    the other highlighted ones.</p>
                    """),
                dict(
                    id="save",
                    title="Save / Cancel",
                    rect=(0.801, 0.929, 0.183, 0.052),
                    body="""
                    <p><b>Save</b> stores the dilutions and updates the open
                    figures. The export window shows the same dilutions and
                    can change them too.</p>
                    """),
            ],
        ),
        dict(
            title="Dilution Reminder",
            image="dilution_message.png",
            intro="""
            <p>Shown when a transport rate is available and particle
            concentrations can be reported.</p>
            """,
            hotspots=[
                dict(
                    id="text",
                    title="Reminder text",
                    rect=(0.273, 0.034, 0.689, 0.738),
                    body="""
                    <p>If your samples were diluted, enter the dilution of
                    each one under Tools → Dilution Factor. The figures then
                    update by themselves.</p>
                    """),
                dict(
                    id="buttons",
                    title="Later / Open Dilution Factor",
                    rect=(0.238, 0.791, 0.724, 0.175),
                    body="""
                    <p><b>Open Dilution Factor</b> jumps straight to the
                    dialog; <b>Don't show this message again</b> silences
                    the reminder.</p>
                    """),
            ],
        ),
        dict(
            title="Isobaric Correction",
            image="isobaric_correction.png",
            intro="""
            <p>Tools → Isobaric Correction: subtract isobaric interferences
            from analyte signals before detection.</p>
            """,
            hotspots=[
                dict(
                    id="intro_text",
                    title="How corrections work",
                    rect=(0.008, 0.013, 0.983, 0.035),
                    body="""
                    <p>Each analyte has one correction <b>equation</b>. The
                    default comes from the reference table; you can replace
                    it with any calculator-style expression using
                    <code>raw</code>, channel tokens like
                    <code>Hg202</code>, numbers, + − × ÷, parentheses and
                    log / sqrt / exp / abs. Results are clamped at zero and
                    custom equations are saved automatically. Nothing
                    changes until you click <b>Apply</b>.</p>
                    """),
                dict(
                    id="preview_sample",
                    title="Preview sample",
                    rect=(0.008, 0.055, 0.170, 0.031),
                    body="""
                    <p>The sample used for the before/after preview plot on
                    the right.</p>
                    """),
                dict(
                    id="analyte_table",
                    title="Analyte table",
                    rect=(0.008, 0.093, 0.338, 0.853),
                    body="""
                    <p>Analytes with a known interference: the equation, its
                    source (Table or Custom) and a status —
                    <b>✓ Ready</b> when all required channels were measured,
                    or a warning when a channel (e.g. m/z 44 for Ti 48) is
                    missing from the dataset.</p>
                    """),
                dict(
                    id="plot",
                    title="Before/after preview",
                    rect=(0.357, 0.103, 0.628, 0.698),
                    body="""
                    <p>The raw signal (red) and the corrected signal overlaid
                    for the selected analyte — inspect the effect before
                    applying.</p>
                    """),
                dict(
                    id="equation",
                    title="Equation editor",
                    rect=(0.357, 0.808, 0.628, 0.128),
                    body="""
                    <p>Edit the correction expression, e.g.
                    <code>corrected(Ti 48) = max(raw − 0.089645×Ca44, 0)</code>.
                    <b>Reset to default</b> restores the reference-table
                    equation.</p>
                    """),
                dict(
                    id="apply",
                    title="Apply / Revert / Close",
                    rect=(0.840, 0.953, 0.152, 0.034),
                    body="""
                    <p><b>Apply to</b> chooses the samples both buttons act
                    on: <b>This sample</b> (the preview sample) or <b>All
                    samples</b>. <b>Apply</b> overwrites their working signal
                    with the corrected one; applying again first reverts
                    those samples, so corrections never stack. Only their
                    particle detection is invalidated and must be re-run.
                    <b>Revert</b> restores their raw signal.</p>
                    """),
            ],
        ),
    ],
)

SECTION_RESULTS = dict(
    title="Results Canvas",
    pages=[
        dict(
            title="Workflow Builder",
            image="Canvas_results_1.png",
            intro="""
            <p>The results canvas (sidebar → Results) is a node-based
            <b>Workflow Builder</b>: drag blocks from the left panel onto
            the canvas and connect them.</p>
            """,
            hotspots=[
                dict(
                    id="search_nodes",
                    title="Search nodes",
                    rect=(0.000, 0.000, 0.125, 0.041),
                    body="<p>Filters the node palette by name.</p>"),
                dict(
                    id="data_processing",
                    title="Data Processing nodes",
                    rect=(0.006, 0.045, 0.109, 0.223),
                    body="""
                    <p><b>Single Sample</b> and <b>Multiple Sample</b> feed
                    particle results into the workflow; <b>Batch Windows</b>
                    pulls results from other open windows; <b>Particle
                    Filter</b> filters particles by composition, element
                    count or signal threshold before visualization;
                    <b>Particle Classifier</b> sorts particles into named
                    groups with rules you write per sample (still in
                    development: most plots draw the particles as if no
                    classifier were attached).</p>
                    """),
                dict(
                    id="visualization",
                    title="Visualization nodes",
                    rect=(0.006, 0.273, 0.109, 0.727),
                    body="""
                    <p>Connect a sample node to any of these: Histogram,
                    Element Bar Chart, Box Plot, Correlation, Pie Chart,
                    Composition, Heatmap, Molar Ratio, Isotopic Ratio,
                    Ternary Plot, Single/Multiple, Clustering, Correlation
                    Matrix, Concentration, Network and Figure Builder. The
                    <b>AI &amp; Analytics</b> category below holds the <b>AI
                    Data Assistant</b>, a chat that answers questions about
                    the particles by writing and running analysis code on
                    them.</p>
                    <p><b>Clustering</b> also has an output: each cluster
                    then acts as a sample for every node connected to it,
                    with the particles' real samples as its replicates.
                    <b>Isotopic Ratio</b> holds the mass-bias correction
                    used for isotope ratios across the canvas.</p>
                    """),
                dict(
                    id="canvas",
                    title="Canvas",
                    rect=(0.129, 0.055, 0.871, 0.916),
                    body="""
                    <p>Drop nodes here and drag between ports to connect a
                    sample to a visualization. Shortcuts: <b>Del</b> deletes
                    a node, <b>Ctrl+C</b> duplicates, <b>Ctrl+Z</b> undoes,
                    <b>Ctrl+L</b> arranges. Double-click a node to configure
                    or open it. Branches added from Insights stack under each
                    other beside their source.</p>
                    """),
                dict(
                    id="zoom",
                    title="Zoom / Fit",
                    rect=(0.657, 0.000, 0.167, 0.055),
                    body="""
                    <p>Zoom the canvas in/out, back to 100&nbsp;%, or
                    <b>Fit</b> everything into view. <b>Arrange</b>, next to
                    Fit, tidies every node into columns by data flow, each
                    source centred on its branches; <b>Ctrl+Z</b> puts them
                    back.</p>
                    """),
                dict(
                    id="insights",
                    title="Insights",
                    rect=(0.833, 0.012, 0.055, 0.032),
                    body="""
                    <p>Searches every loaded sample and element on its own
                    and lists what stands out: correlations, fixed ratios,
                    oxide and doubly charged interferences, isotope ratios
                    off natural abundance, rare particles, drift over time,
                    detection-limit cut-offs and differences between sample
                    groups. Tick the plot types to search for. Replicates
                    are recognised from your selector groups, or from names
                    such as <i>_1, _2, _3</i>, and are compared as groups,
                    never against each other. <b>+ Add</b> builds the plot
                    with a selector holding only the finding's samples and
                    elements.</p>
                    <p><b>Node:</b> searches one numbered node instead of
                    everything, including a <b>Clustering</b> node: its
                    clusters are then the groups. On clusters, Insights
                    skips the data-quality checks (search a sample node or
                    All for those), never clusters the clusters again, and
                    does not test composition differences between clusters,
                    since the clustering was built from them. A <b>How the
                    clusters were made</b> card shows the node's own map,
                    dendrogram, cluster make-up and size. <b>Add explained
                    figure</b> draws every cluster in the same panels, one
                    colour each, and ends with one box per cluster.</p>
                    """),
                dict(
                    id="clear_close",
                    title="Clear All / Close",
                    rect=(0.891, 0.014, 0.099, 0.027),
                    body="""
                    <p><b>Clear All</b> empties the canvas; <b>Close</b>
                    returns to the main window (the workflow is kept with
                    the project).</p>
                    """),
            ],
        ),
        dict(
            title="Nodes & Connections",
            image="Canvas_results_2.png",
            intro="""
            <p>A Sample node and a Histogram node on the canvas, not yet
            connected.</p>
            """,
            hotspots=[
                dict(
                    id="sample_node",
                    title="Sample node",
                    rect=(0.410, 0.402, 0.116, 0.169),
                    body="""
                    <p>Double-click to choose the sample(s) it represents.
                    The red <b>!</b> badge means it still needs
                    configuration; the grey number is the node's number,
                    which Insights uses to refer to it.
                    The hollow dot on the left is the <b>input</b> (e.g. from
                    Batch Windows); the filled dot on the right is the
                    <b>output</b> — drag from it to a visualization's input.
                    Ports light up in the accent colour when a connection
                    can be dropped on them.</p>
                    """),
                dict(
                    id="histogram_node",
                    title="Visualization node",
                    rect=(0.620, 0.402, 0.116, 0.169),
                    body="""
                    <p>A Histogram block waiting for data: drag a connection
                    from a sample node's output into its input dot on the
                    left, then double-click to open the histogram
                    window.</p>
                    """),
                dict(
                    id="status",
                    title="Selection status",
                    rect=(0.937, 0.972, 0.056, 0.028),
                    body="""
                    <p>Shows how many nodes are selected; selected nodes can
                    be deleted (Del) or duplicated (Ctrl+C).</p>
                    """),
            ],
        ),
        dict(
            title="Insights",
            image="insights.png",
            intro="""
            <p>The <b>✦ Insights</b> button opens a panel beside the canvas
            that searches every loaded sample and element on its own and
            lists what stands out — here 30 findings in the accumulation
            test project. It searches again when the samples or their
            groups change.</p>
            """,
            hotspots=[
                dict(
                    id="ins_header",
                    title="Findings",
                    rect=(0.048, 0.013, 0.155, 0.036),
                    body="<p>How many findings are listed.</p>"),
                dict(
                    id="ins_refresh",
                    title="Search again",
                    rect=(0.903, 0.013, 0.071, 0.030),
                    body="<p>Runs the whole search again from scratch.</p>"),
                dict(
                    id="ins_scope",
                    title="What was searched",
                    rect=(0.048, 0.055, 0.925, 0.036),
                    body="""
                    <p>The samples, particles and elements searched, and the
                    replicate groups found — from your sample nodes' groups,
                    or from names such as <i>_1, _2, _3</i>. Replicates are
                    compared as groups, never against each other.</p>
                    """),
                dict(
                    id="ins_types",
                    title="Showing: plot types",
                    rect=(0.048, 0.097, 0.416, 0.028),
                    body="""
                    <p>Choose which kinds of plot to search for. Findings
                    are listed under headings: Data quality, Clusters,
                    Interferences, Isotope ratios, Differences between
                    groups, Series of samples, Replicates, Fixed ratios and
                    co-occurrence, Correlations, Composition, Particle types,
                    and Distributions and rare particles.</p>
                    """),
                dict(
                    id="ins_focus",
                    title="Element",
                    rect=(0.478, 0.097, 0.270, 0.028),
                    body="""
                    <p>Keep only the findings about one element. When the
                    canvas has numbered sample or Clustering nodes, a
                    <b>Node</b> menu appears too, to search one node instead
                    of everything.</p>
                    """),
                dict(
                    id="ins_card",
                    title="A finding",
                    rect=(0.035, 0.409, 0.921, 0.287),
                    body="""
                    <p>Each card names what was found, explains it in plain
                    words with the numbers behind it, and lists the samples
                    it is about. The dots give its strength: <b>Strong</b>,
                    <b>Moderate</b> or <b>Weak</b>. <b>Show details</b>
                    opens the method and the full statistics.</p>
                    """),
                dict(
                    id="ins_add",
                    title="Add plot",
                    rect=(0.593, 0.633, 0.332, 0.023),
                    body="""
                    <p>Builds the plot on the canvas with a sample node
                    holding only the finding's samples and elements.</p>
                    """),
                dict(
                    id="ins_figure",
                    title="Add explained figure",
                    rect=(0.579, 0.661, 0.345, 0.023),
                    body="""
                    <p>Builds a complete multi-panel figure in the Figure
                    Builder that shows the evidence for the finding, with a
                    legend that explains it.</p>
                    """),
            ],
        ),
        dict(
            title="Single Sample Node",
            image="single_sample_results.png",
            intro="""
            <p>Configuration dialog of a <b>Single Sample</b> node.</p>
            """,
            hotspots=[
                dict(
                    id="banner",
                    title="Instruction banner",
                    rect=(0.016, 0.023, 0.968, 0.071),
                    body="""
                    <p>Check one sample for individual analysis, or several
                    to <b>sum/combine</b> them into one dataset.</p>
                    """),
                dict(
                    id="samples",
                    title="Samples panel",
                    rect=(0.016, 0.111, 0.427, 0.731),
                    body="""
                    <p>Search and tick the sample(s) to analyze; the banner
                    below confirms the selection. Each sample shows its
                    particle count, and the ◀ ▶ buttons step through the
                    samples one at a time — or through the highlighted ones
                    (click, Shift-click, ⌘/Ctrl-click) — updating the
                    connected plots as you go (Cancel goes back to where
                    you started).</p>
                    """),
                dict(
                    id="isotopes",
                    title="Isotopes panel",
                    rect=(0.444, 0.111, 0.540, 0.731),
                    body="""
                    <p>The isotopes available in the selection, shown as
                    colored chips. Restrict the node to a subset with
                    <b>Select All</b> / <b>Clear</b> and individual
                    clicks.</p>
                    """),
                dict(
                    id="ok",
                    title="OK / Cancel",
                    rect=(0.016, 0.930, 0.968, 0.047),
                    body="""
                    <p><b>OK</b> stores the configuration; the node's red
                    badge disappears and connected visualizations update.</p>
                    """),
            ],
        ),
        dict(
            title="Multiple Sample Node",
            image="multi_sample_results.png",
            intro="""
            <p>Configuration dialog of a <b>Multiple Sample</b> node —
            compare samples or groups of samples.</p>
            """,
            hotspots=[
                dict(
                    id="banner",
                    title="Instruction banner",
                    rect=(0.015, 0.022, 0.971, 0.069),
                    body="""
                    <p>Check the samples to include. Give the same
                    <b>Group</b> name to samples that should be combined;
                    leave the group blank for individual analysis.</p>
                    """),
                dict(
                    id="group_controls",
                    title="Group name / Group",
                    rect=(0.335, 0.138, 0.225, 0.049),
                    body="""
                    <p>Click rows to highlight them (Shift for a range,
                    ⌘/Ctrl to add one, ⌘/Ctrl+A for all) and press
                    <b>Group</b> — or use the bar under the list or a
                    right-click to Include, Exclude, Group or Ungroup them
                    all at once. With the name field empty, the name they
                    share is used. Each group gets a colour tag.</p>
                    """),
                dict(
                    id="group_fields",
                    title="Per-sample Group fields",
                    rect=(0.443, 0.210, 0.109, 0.244),
                    body="""
                    <p>Each sample's group can also be typed directly —
                    replicates given the same name are merged in the
                    visualizations. The dilution before it comes from
                    Tools → Dilution Factor; one typed here is used by this
                    node only, until the sample's dilution is changed there.
                    Grouped samples each count with their own dilution.</p>
                    """),
                dict(
                    id="group_buttons",
                    title="Clear Groups / Auto-Group",
                    rect=(0.182, 0.808, 0.201, 0.039),
                    body="""
                    <p><b>Auto-Group</b> derives groups from sample names
                    (e.g. replicates <i>_1, _2, _3</i>); <b>Clear Groups</b>
                    empties all assignments.</p>
                    """),
                dict(
                    id="isotopes",
                    title="Isotopes panel",
                    rect=(0.561, 0.108, 0.425, 0.739),
                    body="""
                    <p>Same as the single-sample node: restrict which
                    isotopes flow into the connected visualizations.</p>
                    """),
            ],
        ),
        dict(
            title="Batch Windows",
            image="batch_window_results.png",
            intro="""
            <p>Configuration of a <b>Batch Windows</b> node: pull particle
            results from other open IsotopeTrack windows.</p>
            <p>When the project is saved, the node keeps the particle
            results and the mean signal of every selected isotope of each
            sample, not a second copy of the raw signals. The isotope
            correction uses these mean signals, so it still works when the
            other windows are closed or the project is reopened on its
            own.</p>
            """,
            hotspots=[
                dict(
                    id="window_row",
                    title="Window entry",
                    rect=(0.046, 0.156, 0.909, 0.049),
                    body="""
                    <p>Each open window appears with its project name and
                    the size of its results (samples and particles). Tick
                    the windows to include and connect the node to a Sample
                    node.</p>
                    """),
                dict(
                    id="buttons",
                    title="OK / Cancel",
                    rect=(0.029, 0.882, 0.943, 0.073),
                    body="""
                    <p><b>OK</b> makes the selected windows' results
                    available downstream.</p>
                    """),
            ],
        ),
        dict(
            title="Particle Filter",
            image="Particle_filter.png",
            intro="""
            <p>Configuration of a <b>Particle Filter</b> node — placed
            between a sample node and a visualization to keep only certain
            particles. Each sample keeps its own filter, and the bar at the
            bottom previews live how many particles pass.</p>
            """,
            hotspots=[
                dict(
                    id="samples",
                    title="Samples",
                    rect=(0.014, 0.021, 0.303, 0.824),
                    body="""
                    <p>Samples arriving from the upstream node, with their
                    particle counts. Tick = include in the output; click =
                    edit that sample's filter, shown on the right. Connect
                    and configure a sample node first. <b>Group for single
                    samples only</b> merges single samples that share a
                    name.</p>
                    """),
                dict(
                    id="composition",
                    title="Isotopic Composition",
                    rect=(0.327, 0.119, 0.645, 0.444),
                    body="""
                    <p>Keep particles by their make-up: pick isotope chips
                    and a <b>match mode</b> — <b>AND</b> (contains all
                    selected), <b>OR</b> (at least one), <b>EXACT</b> (only
                    the selected, no others), or their opposites
                    <b>NOT(AND)</b>, <b>NOT(OR)</b> and
                    <b>NOT(EXACT)</b>.</p>
                    """),
                dict(
                    id="threshold",
                    title="Per-isotope signal threshold",
                    rect=(0.344, 0.374, 0.610, 0.163),
                    body="""
                    <p>Minimum value for an isotope to count as present, in
                    counts or in mass (fg), so near-zero detections are
                    ignored. Set per selected isotope; leave 0 for no
                    threshold.</p>
                    """),
                dict(
                    id="count",
                    title="Isotopic Count",
                    rect=(0.327, 0.573, 0.645, 0.110),
                    body="""
                    <p>Keep particles with <b>exactly</b>, <b>at least</b> or
                    <b>at most</b> N detected isotopes — e.g. only
                    multi-element particles with at least 2.</p>
                    """),
                dict(
                    id="particle_data",
                    title="Particle Data",
                    rect=(0.327, 0.694, 0.645, 0.306),
                    body="""
                    <p>Keep particles by their <b>Mass</b> (fg) or
                    <b>Counts</b>: at least, at most or between two
                    values.</p>
                    """),
                dict(
                    id="apply_all",
                    title="Apply to selected samples",
                    rect=(0.823, 0.021, 0.163, 0.036),
                    body="""
                    <p>Copies the filter on screen to every ticked sample.
                    <b>Select all samples</b> ticks them all first.</p>
                    """),
            ],
        ),
        dict(
            title="Histogram Window",
            image="histogram.png",
            intro="""
            <p>Double-clicking a configured Histogram node opens the
            analysis window — here the counts of Si, Ti and Fe particles in
            Test Accu_8. It opens ready to use: log axis with 10 bins per
            decade, a range fitted to the data, and each isotope's
            detection limit.</p>
            """,
            hotspots=[
                dict(
                    id="plot",
                    title="Histogram plot",
                    rect=(0.003, 0.005, 0.994, 0.925),
                    body="""
                    <p>Distribution of the selected quantity (counts, mass,
                    moles or diameter) per element, overlaid. The dashed
                    lines are the detection limits, in the isotope's colour
                    and labelled with their value. The legend sits top
                    right and can be dragged. Zoom and pan with the mouse;
                    click a legend entry to hide or show that element;
                    right-click for more options.</p>
                    """),
                dict(
                    id="format_btn",
                    title="Plot format settings",
                    rect=(0.003, 0.961, 0.246, 0.034),
                    body="""
                    <p>Fonts, toggles, grid, element colours and display
                    names (next page of this guide).</p>
                    """),
                dict(
                    id="quantities_btn",
                    title="Configure plot quantities",
                    rect=(0.252, 0.961, 0.246, 0.034),
                    body="""
                    <p>What is plotted and how: data type, element groups,
                    curves, statistical overlays, bins, axis limits and
                    axis cuts (two pages ahead).</p>
                    """),
                dict(
                    id="reset_btn",
                    title="Reset layout",
                    rect=(0.502, 0.961, 0.246, 0.034),
                    body="<p>Resets the plot ranges to the automatic view.</p>"),
                dict(
                    id="export_btn",
                    title="Export figure",
                    rect=(0.751, 0.961, 0.246, 0.034),
                    body="""
                    <p>Saves the figure to PNG, SVG or PDF with configurable
                    resolution (see the Export Figure page).</p>
                    """),
            ],
        ),
        dict(
            title="Plot Format Settings",
            image="plot_settings.png",
            intro="<p>Formatting options shared by the visualization windows.</p>",
            hotspots=[
                dict(
                    id="font",
                    title="Font & Text",
                    rect=(0.035, 0.022, 0.930, 0.219),
                    body="""
                    <p>Font family, size, bold/italic and colour for the
                    figure text; <b>Isotope Label</b> chooses how elements
                    are written: <i>Symbol</i> (Fe), <i>Mass + Symbol</i>
                    (56Fe) or <i>Atomic Notation</i> (⁵⁶Fe).</p>
                    """),
                dict(
                    id="toggles",
                    title="Visual Toggles",
                    rect=(0.035, 0.249, 0.930, 0.191),
                    body="""
                    <p>Show or hide the density curve, the statistics box,
                    the figure frame, the median and mean lines, the mode
                    marker and the detection-limit line.</p>
                    """),
                dict(
                    id="grid",
                    title="Grid",
                    rect=(0.035, 0.448, 0.930, 0.159),
                    body="<p>X and Y grid lines and their transparency.</p>"),
                dict(
                    id="colors",
                    title="Element Colors",
                    rect=(0.035, 0.616, 0.930, 0.159),
                    body="<p>Click a swatch to change an element's colour.</p>"),
                dict(
                    id="names",
                    title="Element Display Names",
                    rect=(0.035, 0.783, 0.930, 0.159),
                    body="""
                    <p>Rename elements in the legend and statistics, e.g.
                    <i>Fe (as Fe₂O₃)</i>.</p>
                    """),
                dict(
                    id="buttons",
                    title="Apply / Done / Cancel",
                    rect=(0.653, 0.959, 0.328, 0.030),
                    body="""
                    <p><b>Apply</b> updates the plot immediately so you can
                    iterate; <b>Done</b> applies and closes.</p>
                    """),
            ],
        ),
        dict(
            title="Plot Quantities",
            image="configuration_settings.png",
            intro="<p>What the histogram plots, and how.</p>",
            hotspots=[
                dict(
                    id="classifier",
                    title="Classifier Groups",
                    rect=(0.033, 0.011, 0.934, 0.031),
                    body="""
                    <p>With a Particle Classifier upstream, chooses how its
                    groups are shown; otherwise it reads N/A.</p>
                    """),
                dict(
                    id="data_type",
                    title="Data Type",
                    rect=(0.033, 0.047, 0.934, 0.079),
                    body="""
                    <p><b>Data</b> — the quantity on the x-axis: Counts,
                    Element or Particle Mass (fg), Element or Particle Moles
                    (fmol), or Element or Particle Diameter (nm).
                    <b>Y Axis</b> — number of particles, or particles per mL
                    (needs a transport rate calibration).</p>
                    """),
                dict(
                    id="groups",
                    title="Element Groups (Sum per Particle)",
                    rect=(0.033, 0.130, 0.934, 0.179),
                    body="""
                    <p>Group elements to sum their values within each
                    particle — e.g. Fe + Si + Ti so each particle's combined
                    mass is plotted as one value. Applies to Counts, Mass
                    and Moles (not Diameter). <b>+ Add Group</b> creates a
                    group; <b>− Remove</b> deletes it.</p>
                    """),
                dict(
                    id="names",
                    title="Element Display Names",
                    rect=(0.033, 0.313, 0.934, 0.084),
                    body="<p>Rename elements in the legend and statistics.</p>"),
                dict(
                    id="curve",
                    title="Curve & Median",
                    rect=(0.033, 0.400, 0.934, 0.076),
                    body="""
                    <p>A fitted density curve — <b>Log-Normal Fit</b> or
                    <b>Normal Fit</b> — with its colour.</p>
                    """),
                dict(
                    id="overlays",
                    title="Statistical Overlays",
                    rect=(0.033, 0.481, 0.934, 0.199),
                    body="""
                    <p>Median and mean lines and the mode marker (each with
                    its colour), a <b>Shaded Region</b> (mean ± 1 or 2 SD,
                    median ± IQR, P5–P95 or P1–P99), <b>Detection Limit
                    per Isotope</b> (on by default: one dashed line per
                    isotope at the limit the app stores for that sample —
                    LOD_MDL in counts, MDL in mass and moles, SDL in size;
                    with several samples in one panel the highest is used),
                    and a <b>Detection Limit Line</b> at a value you
                    set.</p>
                    """),
                dict(
                    id="options",
                    title="Plot Options",
                    rect=(0.033, 0.684, 0.934, 0.118),
                    body="""
                    <p>Bin width and <b>Bin Mode</b> (Linear, or Geometric
                    with 10 bins per decade — the default, suited to
                    log-normal data), bar transparency,
                    log X / log Y axes, the statistics box and the isotope
                    label style.</p>
                    """),
                dict(
                    id="limits",
                    title="Axis Limits",
                    rect=(0.033, 0.807, 0.934, 0.080),
                    body="""
                    <p>With <b>Auto X</b> the x range covers the 0.5th to
                    99.5th percentile of the particles and always includes
                    the detection limits; the number of particles outside it
                    is shown in the corner (they stay in the statistics).
                    Untick <b>Auto X</b> or <b>Auto Y</b> to set fixed
                    ranges.</p>
                    """),
                dict(
                    id="broken",
                    title="Broken Y-Axis (cut)",
                    rect=(0.033, 0.892, 0.934, 0.079),
                    body="""
                    <p>Removes value bands from the y-axis — e.g. cut 50 to
                    400 so a tall first bin does not flatten the rest.
                    Several cuts are allowed.</p>
                    """),
            ],
        ),
        dict(
            title="Figure Previews",
            image="preview.png",
            intro="""
            <p>Hover a visualization node on the canvas: a small
            thumbnail of its figure appears. When the node has several
            figures open, they fan out as cards next to the node.</p>
            """,
            hotspots=[
                dict(
                    id="cards",
                    title="Preview cards",
                    rect=(0.145, 0.154, 0.763, 0.731),
                    body="""
                    <p>Each card is a thumbnail of one open figure of that
                    node — click it to bring that window forward, or its
                    <b>✕</b> to close the figure.</p>
                    """),
            ],
        ),
        dict(
            title="Export Figure",
            image="export_figure.png",
            intro="""
            <p>Saving a visualization to an image file.</p>
            """,
            hotspots=[
                dict(
                    id="file",
                    title="File",
                    rect=(0.029, 0.027, 0.942, 0.253),
                    body="""
                    <p>Filename (without extension) and format — PNG for
                    presentations, SVG/PDF for publication-quality vector
                    output.</p>
                    """),
                dict(
                    id="resolution",
                    title="Resolution / Size",
                    rect=(0.029, 0.294, 0.942, 0.406),
                    body="""
                    <p>Either a <b>scale factor</b> of the on-screen size
                    (2× default) or exact custom pixel dimensions (width ×
                    height).</p>
                    """),
                dict(
                    id="appearance",
                    title="Appearance",
                    rect=(0.029, 0.715, 0.942, 0.173),
                    body="""
                    <p>Background color of the exported figure — white for
                    documents, or transparent/dark options.</p>
                    """),
            ],
        ),
        dict(
            title="Results Tables",
            image="single_element&multi-element.png",
            intro="""
            <p>The <b>Results</b> panel at the bottom of the main window,
            for the selected sample.</p>
            """,
            hotspots=[
                dict(
                    id="single_cb",
                    title="Single Element",
                    rect=(0.066, 0.029, 0.111, 0.100),
                    body="""
                    <p>Every detected peak of the selected element: start
                    and end time (s), total counts, peak height and
                    height/threshold ratio. The tab shows how many there
                    are. Selecting a row zooms the signal plot onto that
                    particle and highlights it in red.</p>
                    """),
                dict(
                    id="multi_cb",
                    title="Multi-Element Particles",
                    rect=(0.179, 0.029, 0.147, 0.100),
                    body="""
                    <p>Particles containing several elements: particle
                    number, start and end time, and the counts of each
                    included element. Selecting a row plots every isotope
                    of that particle around its time window (see the
                    Multi-Element Particle page).</p>
                    """),
                dict(
                    id="tip",
                    title="Element and sample shown",
                    rect=(0.885, 0.029, 0.105, 0.100),
                    body="<p>Which element and sample the tables belong to.</p>"),
                dict(
                    id="table",
                    title="Table",
                    rect=(0.010, 0.153, 0.980, 0.818),
                    body="""
                    <p>Click a column header to sort by it. The tables follow
                    the linear-range filter: removed particles are not
                    listed.</p>
                    """),
            ],
        ),
    ],
)

SECTION_EXPORT = dict(
    title="Export",
    pages=[dict(
        title="Export Options",
        image="export_csv.png",
        intro="""
        <p>Sidebar → Export (or File → Export, ⌘E): write the analysis to
        files.</p>
        """,
        hotspots=[
            dict(
                id="data_type",
                title="Data Type: Element / Particle",
                rect=(0.107, 0.113, 0.374, 0.038),
                body="""
                <p><b>Element</b> exports per-element results (one row per
                detected event per isotope); <b>Particle</b> exports
                multi-element particle results (one row per coincident
                particle).</p>
                """),
            dict(
                id="samples",
                title="Samples panel",
                rect=(0.111, 0.179, 0.774, 0.485),
                body="""
                <p>Choose which samples to export — <b>Select all</b> /
                <b>Clear</b>, with the counter showing the selection. The
                dilution beside each sample is the one of Tools → Dilution
                Factor; changing it here changes it there. Highlight several
                rows to give them the same dilution.</p>
                """),
            dict(
                id="export_section",
                title="Sample files / Summary file",
                rect=(0.111, 0.733, 0.774, 0.090),
                body="""
                <p><b>Sample files</b> — one detailed file per sample with
                particle-by-particle data (peak characteristics, integration
                results). <b>Summary file</b> — one file covering all
                samples: statistics (mean, median, SD), particle
                concentrations, calibration information and method
                parameters. Both can be exported together.</p>
                """),
            dict(
                id="advanced",
                title="Advanced…",
                rect=(0.111, 0.841, 0.171, 0.038),
                body="""
                <p>Extra export options such as file format and included
                columns.</p>
                """),
            dict(
                id="export_btn",
                title="Export",
                rect=(0.518, 0.841, 0.368, 0.038),
                body="""
                <p>Choose a destination folder and write the files; progress
                is shown in the status bar.</p>
                """),
        ],
    )],
)

SECTIONS = [
    SECTION_MAIN_WINDOW,
    SECTION_GETTING_STARTED,
    SECTION_MENUS,
    SECTION_ELEMENTS_SIGNALS,
    SECTION_DETECTION,
    SECTION_CALIBRATION,
    SECTION_RESULTS,
    SECTION_EXPORT,
]
