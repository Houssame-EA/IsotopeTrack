"""Content definitions for the interactive user guide.

Each SECTION contains PAGES; each page shows one screenshot from the
images/ folder with clickable hotspots. Hotspot rectangles are
(x, y, w, h) normalised to the image size (0..1). The 'body' HTML is
shown in the detail panel when the region is clicked.

Rendering is done by tools/interactive_guide.py.
"""

SECTION_MAIN_WINDOW = dict(
    title="Main Window",
    pages=[
        dict(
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
                    id="menus",
                    title="Menus",
                    rect=(0.000, 0.000, 1.000, 0.019),
                    body="""
                    <p><b>File</b>, <b>Edit</b>, <b>Tools</b>, <b>View</b> and
                    <b>Help</b>. On macOS they are at the top of the screen. Each
                    menu has its own page in this guide.</p>
                    """),
                dict(
                    id="transport_rate",
                    title="Transport Rate",
                    rect=(0.001, 0.088, 0.134, 0.037),
                    body="""
                    <p>Opens the <b>Transport Rate calibration</b> window, which
                    determines the efficiency with which the aerosol is
                    transported into the plasma. Three methods are available:
                    <b>Liquid weight</b>, <b>Mass based</b>, and <b>Number
                    based</b> (see the Calibration section of this guide).</p>
                    <p>The chosen transport rate is applied to all subsequent
                    particle mass and number-concentration calculations.</p>
                    <p><i>Reference:</i> Pace, H. E., et al. (2011). <i>Analytical
                    Chemistry</i>, 83, 9361–9369.</p>
                    """),
                dict(
                    id="sensitivity",
                    title="Sensitivity",
                    rect=(0.001, 0.121, 0.134, 0.037),
                    body="""
                    <p>Opens the <b>Ionic Calibration</b> window, which converts
                    counts into mass: it finds how many counts per second each
                    isotope gives for a concentration.</p>
                    <p>Load the standards, enter their concentrations, and the app
                    fits a line for each isotope. Enter <code>-1</code> to leave a
                    standard out. The line through zero is used until you
                    choose another fit, or <b>Auto (Best R²)</b>.</p>
                    """),
                dict(
                    id="show_calibration_info",
                    title="Show Calibration Info",
                    rect=(0.001, 0.153, 0.134, 0.037),
                    body="""
                    <p>Opens <b>Calibration Info</b>: the transport rate with
                    the methods it uses, and for each isotope the slope, R²,
                    LOD and the detection limits.</p>
                    <p>Look here before the detection or an export to see
                    which values the app uses.</p>
                    """),
                dict(
                    id="import_data",
                    title="Import Data",
                    rect=(0.000, 0.221, 0.138, 0.037),
                    body="""
                    <p>Loads raw data (also in the <i>File</i> menu, shortcut
                    <b>⌘I</b>). Supported sources: <b>Nu Vitesse folders</b>
                    (containing <code>run.info</code>), <b>TOFWERK</b>
                    <code>.h5</code> files, and <b>delimited data files</b> (csv,
                    txt, xls, xlsx, xlsm, xlsb).</p>
                    <p>Load all samples for the session at once so they share
                    consistent parameters; loaded samples appear in the <b>Sample
                    List</b>.</p>
                    """),
                dict(
                    id="add_edit_elements",
                    title="Add/Edit Elements",
                    rect=(0.000, 0.253, 0.138, 0.037),
                    body="""
                    <p>Opens the <b>periodic table</b>: <b>left-click</b> an
                    element to select its most abundant isotope with little
                    interference, <b>right-click</b> to choose the isotopes
                    yourself. Gray elements were not measured in the open sample.
                    Click <b>Confirm</b> to apply.</p>
                    <p>The selected isotopes are in the parameters table and in
                    the calibration windows too.</p>
                    """),
                dict(
                    id="results_button",
                    title="Results",
                    rect=(0.000, 0.286, 0.138, 0.037),
                    body="""
                    <p>Opens the <b>Workflow Builder</b>, the results canvas,
                    where you connect samples to figures (histograms,
                    correlations, clustering…).</p>
                    <p>An open canvas follows by itself: after <b>Detect
                    Peaks</b> and after every other change, the figures show
                    the new particles. With many particles a bar shows how far
                    it is.</p>
                    """),
                dict(
                    id="export_button",
                    title="Export",
                    rect=(0.000, 0.319, 0.138, 0.037),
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
                    rect=(0.000, 0.351, 0.138, 0.236),
                    body="""
                    <p>Every loaded sample appears here with its <b>name</b> and
                    <b>status</b>. <b>Click</b> a sample to make it active — the
                    plot, summary statistics and parameters follow.
                    <b>Right-click</b> a sample for <b>Show Method Information</b>
                    (run info, method, tuning, blanking or notch filter, and
                    acquisition date), <b>Remove Sample</b> or <b>Remove All
                    Samples</b>; navigate with the arrow keys.</p>
                    """),
                dict(
                    id="warnings",
                    title="Warnings",
                    rect=(0.710, 0.029, 0.067, 0.026),
                    body="""
                    <p>A blue button appears when the app sees a problem in the
                    <b>open sample</b>: <b>Signal drift</b>, <b>Spiked
                    signal</b>, <b>Saturation</b> or <b>Autoblanker</b>. Click it to open the message, with a
                    suggestion. The number is how many particles it is about.</p>
                    <p>Nothing is changed by itself. See the next page of this
                    guide.</p>
                    """),
                dict(
                    id="plot_toolbar",
                    title="Plot Toolbar (Time / Count / Spectrum)",
                    rect=(0.778, 0.028, 0.202, 0.028),
                    body="""
                    <p>At the top right of the plot:</p>
                    <ul>
                    <li><b>‹ ›</b> — go to the isotope before or after.</li>
                    <li><b>Grid button</b> — choose the isotope that is
                    shown.</li>
                    <li><b>Time</b> — the signal over time.</li>
                    <li><b>Count</b> — the mean counts of each selected
                    isotope.</li>
                    <li><b>Spectrum</b> — the mass spectrum of the run, with the
                    integration window of the isotope.</li>
                    </ul>
                    """),
                dict(
                    id="plot_area",
                    title="Data Visualization",
                    rect=(0.164, 0.064, 0.813, 0.315),
                    body="""
                    <p>The signal of the selected isotope: counts per dwell time
                    over the time of the run. Scroll to zoom, drag to move. After
                    <b>Detect Peaks</b> it also shows the background, the
                    threshold, the integrated points and the peak maxima (see
                    Elements &amp; Signals).</p>
                    <p>Right-click → <b>Add exclusion region here</b> leaves a
                    time range out, for this element or for the whole sample. Move
                    its edges with the mouse; right-click it to edit or remove it.
                    Before any data is loaded, the <i>Get started</i> card lists
                    the formats that can be imported.</p>
                    <p>Drag the short line below the plot to make it higher or
                    lower. A double click on it goes back to the automatic
                    height. The app keeps the height for the next start.</p>
                    """),
                dict(
                    id="summary_stats",
                    title="Particle Summary Statistics",
                    rect=(0.156, 0.389, 0.829, 0.172),
                    body="""
                    <p>After detection, shows a per-element summary for the active
                    sample: number of detected particles, background, threshold,
                    and key statistics of the particle signals (with masses and
                    concentrations when calibration is applied). Select an element
                    to display its statistics.</p>
                    <p>A click on a title with an arrow (<b>Particle summary
                    statistics</b>, <b>Particle peak detection parameters</b>
                    or <b>Results</b>) hides that part, and the tables that stay
                    open get its room. The plot keeps its height. Click again
                    to show it. The app keeps it for the next start.</p>
                    """),
                dict(
                    id="search_box",
                    title="Search / Filter Elements",
                    rect=(0.169, 0.605, 0.130, 0.029),
                    body="""
                    <p>Filters the rows of the parameters table. Typing
                    <code>Ag</code> shows only silver isotopes — useful when many
                    isotopes are selected.</p>
                    """),
                dict(
                    id="sigma_controls",
                    title="Sigma (Global / Per-Isotope)",
                    rect=(0.307, 0.605, 0.175, 0.029),
                    body="""
                    <p><b>Sigma</b> is the log-normal shape parameter of the
                    single-ion signal distribution used by the Compound Poisson
                    LogNormal method. <b>Global</b> applies one value (default
                    0.55) to every isotope; <b>Per-Isotope</b> uses each isotope's
                    sigma from the loaded Single-Ion Distribution, falling back to
                    the global value when no SIA data matches. Sigma can also be
                    edited per row in the table.</p>
                    """),
                dict(
                    id="sid_buttons",
                    title="Single-Ion Distribution (SIA)",
                    rect=(0.491, 0.605, 0.151, 0.029),
                    body="""
                    <p>Manages the single-ion area distribution used for
                    per-isotope sigma: <b>📁 upload</b> from Nu Vitesse or TOFWERK
                    data, <b>ⓘ</b> inspect the loaded distribution, and <b>🗑</b>
                    clear it. See the Detection section of this guide for the full
                    SIA workflow.</p>
                    """),
                dict(
                    id="coincidence",
                    title="Coincidence",
                    rect=(0.650, 0.605, 0.227, 0.029),
                    body="""
                    <p>How peaks of different isotopes are put together in one
                    particle. A change is used at once, without a new
                    detection.</p>
                    <ul>
                    <li><b>Peak centre (Dev new)</b> — two peaks are one particle
                    when their centres are close enough. The allowed distance is
                    learned from your own samples and shown beside it, such as
                    <i>± 0.51 ms, learned</i>. New projects start with it.</li>
                    <li><b>Overlap</b> — two peaks are one particle when they
                    share at least this percentage of their time, usually 70 %.
                    Use it when there are fewer than about 15 particles with two
                    elements, too few to learn from. Older projects have it.</li>
                    </ul>
                    <p>The <b>blue i</b> opens an explanation with real events.
                    The project keeps the choice.</p>
                    """),
                dict(
                    id="parameters_table",
                    title="Detection Parameters Table",
                    rect=(0.169, 0.637, 0.804, 0.144),
                    body="""
                    <p>One row per selected isotope:</p>
                    <ul>
                    <li><b>Element</b> — the isotope (e.g. ¹⁰⁷Ag).</li>
                    <li><b>Include</b> — use it in the analysis or not.</li>
                    <li><b>Detection Method</b> — <i>Automatic</i> (the default:
                    <i>Gaussian</i> when the background is above about 10 counts,
                    <i>CPLN table</i> below), <i>Gaussian</i>, <i>Manual</i>,
                    <i>Compound Poisson LogNormal</i> or <i>CPLN table</i>. With
                    <i>Automatic</i>, the summary under the plot shows the method
                    that was used.</li>
                    <li><b>Sigma</b> — the CPLN sigma of the isotope.</li>
                    <li><b>Manual Threshold</b> — the threshold in counts for the
                    Manual method.</li>
                    <li><b>Min Points</b> — points in a row above the threshold
                    that a particle needs.</li>
                    <li><b>Alpha (Error Rate)</b> — how often a point of the
                    background may be above the threshold (e.g. 1×10⁻⁶).</li>
                    <li><b>Iterative</b> — work out the background again without
                    the particles (recommended).</li>
                    <li><b>Window Size</b> — a moving window, so that the
                    background follows a signal that drifts. <b>Apply window</b>
                    in the Signal drift message sets it for you. <i>spikes
                    50</i> means a short window of 50 points that is only used
                    in the spikes of this isotope.</li>
                    <li><b>Integration Method</b> — <i>Background</i>,
                    <i>Threshold</i> or <i>Midpoint</i>. When the
                    background goes up and down, a particle ends where the
                    signal is back in the standard deviation of the
                    background. <i>Midpoint</i> and
                    <i>Threshold</i> leave counts out, most of all for small
                    particles.</li>
                    <li><b>Split Method</b> — <i>No Splitting</i>, <i>1D
                    Watershed</i> or <i>Auto Watershed (Dev new)</i> for particles
                    that overlap. Auto Watershed splits when the valley is deeper
                    than the counting noise, then shares the counts of each dwell
                    between the particles with fitted peak shapes. New samples
                    start with it.</li>
                    <li><b>Valley Ratio</b> — how deep the valley between two
                    maxima must be for 1D Watershed.</li>
                    <li><b>Split Correction</b> — when an event is split, each
                    particle also gets the counts that are hidden under its
                    neighbour (on by default; the total does not change).</li>
                    </ul>
                    <p><i>Tip:</i> Help → Detection Methods shows each method with
                    an example that you can change.</p>
                    """),
                dict(
                    id="batch_edit",
                    title="Batch Edit Parameters",
                    rect=(0.169, 0.784, 0.200, 0.031),
                    body="""
                    <p>Changes the same settings for many isotopes and samples
                    at once. Only the settings you tick are changed (see the
                    Detection section).</p>
                    """),
                dict(
                    id="multi_signal",
                    title="Multi-Signal View",
                    rect=(0.370, 0.784, 0.200, 0.031),
                    body="""
                    <p>Opens the <b>Multi-Signal Display</b> selector to plot
                    several isotope traces together with detection overlaid —
                    ideal for spotting multi-element particles.</p>
                    """),
                dict(
                    id="detect_peaks",
                    title="Detect Peaks",
                    rect=(0.571, 0.785, 0.200, 0.029),
                    body="""
                    <p>Finds the particles with the settings of the table: the
                    background and the threshold of each isotope, then every event
                    above the threshold with at least <i>Min Points</i> points,
                    and the splitting of events that overlap. Peaks of different
                    isotopes are put together with the <b>Coincidence</b> setting.
                    The summary, the plot, the results and the exports use what is
                    found. Run it again after a change of the parameters.</p>
                    """),
                dict(
                    id="nonlinearity_filter",
                    title="Linear-range Filter",
                    rect=(0.772, 0.784, 0.200, 0.031),
                    body="""
                    <p>Marks the particles that are too high for the detector,
                    or leaves them out: one point of such a particle is above the
                    limit of its isotope. The limit is measured in each sample,
                    or follows from the mass. <b>Left-click</b> switches the
                    filter on or off, without a new detection; <b>right-click</b>
                    opens the menu with the limits. The button says whether it is
                    on, and how many events were left out. See the Detection
                    section.</p>
                    """),
                dict(
                    id="results_panel",
                    title="Results",
                    rect=(0.156, 0.832, 0.829, 0.145),
                    body="""
                    <p>The detected peaks of the selected element (<b>Single
                    Element</b>) or the particles containing several elements
                    (<b>Multi-Element Particles</b>) in the selected sample. Each
                    tab shows its count; the right side names the element and
                    sample shown.</p>
                    <p>A click on the title <b>Results</b> hides the
                    tables.</p>
                    """),
                dict(
                    id="status_bar",
                    title="Status Bar",
                    rect=(0.000, 0.979, 1.000, 0.021),
                    body="""
                    <p>Shows the application state (<i>Ready</i>, loading,
                    detecting…) and a progress bar during long operations.</p>
                    """),
            ],
        ),
        dict(
            title="Warnings",
            image="warning_card.png",
            intro="""
            <p>The app looks at every sample by itself. When something may be
            wrong with the <b>open sample</b>, a small blue button appears at
            the top right. No message opens by itself: click the button to
            read it. Tools → <b>Check the Signals</b> looks
            again. The same messages are in the Ionic Calibration and
            Transport Rate windows, where <b>Not linear</b> is one more.</p>
            """,
            hotspots=[
                dict(
                    id="buttons",
                    title="One button for each kind",
                    rect=(0.370, 0.034, 0.171, 0.105),
                    body="""
                    <ul>
                    <li><b>Autoblanker</b> — the instrument closed a mass for
                    a while, so no particles can be found there. Suggestion:
                    <b>Leave out</b> these times.</li>
                    <li><b>Signal drift</b> — the background goes slowly up
                    or down during the whole run. Suggestion: <b>Apply
                    window</b>, a moving window for the background.</li>
                    <li><b>Spiked signal</b> — the background goes up or down
                    for a moment, up to 7&nbsp;s, in one isotope or in
                    several. Suggestion: <b>Apply window</b>, a short window
                    that is only used in the spikes. In a standard: leave out
                    this time. Spikes that come after the same time again and
                    again may come from the instrument.</li>
                    <li><b>Saturation</b> — particles are too high for the
                    detector and look too small. Suggestion: <b>Apply
                    filter</b>. When no limit can be measured, you can type
                    one with <b>Set limit</b>.</li>
                    <li><b>Not linear</b> (calibration windows) — a standard
                    is not on the line of the others. Suggestion: leave it
                    out.</li>
                    </ul>
                    <p>Click a button to open or close its message. The button
                    stays as long as there is something to say.</p>
                    """),
                dict(
                    id="card",
                    title="The message",
                    rect=(0.532, 0.000, 0.462, 0.870),
                    body="""
                    <p>What was found, with a small picture and a suggestion.
                    <b>Show</b> zooms the plot to it. The other button does
                    what is suggested, and takes it back when you click it
                    again.</p>
                    <p><b>‹ ›</b> go through the messages of this sample,
                    <b>✕</b> or a click anywhere else in the app only hides
                    the card. Nothing changes until you click.</p>
                    <p>Help → Detection Methods has a page about <b>Drift
                    and Spikes</b> and one about <b>Saturation</b>.</p>
                    """),
            ],
        ),
    ],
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
                    rect=(0.045, 0.177, 0.296, 0.194),
                    body="""
                    <p>Starts a new analysis by importing raw data — a Nu
                    Vitesse folder, a TOFWERK <code>.h5</code> file, or
                    delimited data files. Equivalent to the sidebar <b>Import
                    Data</b> button.</p>
                    """),
                dict(
                    id="load_card",
                    title="Load Project",
                    rect=(0.352, 0.177, 0.296, 0.194),
                    body="""
                    <p>Opens a saved <code>.itproj</code> project file,
                    restoring samples, selected isotopes, parameters,
                    calibrations and results exactly as saved.</p>
                    """),
                dict(
                    id="new_window_card",
                    title="New Window",
                    rect=(0.659, 0.177, 0.296, 0.194),
                    body="""
                    <p>Starts a fresh, independent session in a new window —
                    useful for working on two datasets side by side.</p>
                    """),
                dict(
                    id="recent",
                    title="Recent Projects",
                    rect=(0.045, 0.394, 0.911, 0.438),
                    body="""
                    <p>Lists the projects you saved or opened recently; click
                    one to reopen it.</p>
                    """),
                dict(
                    id="links",
                    title="Documentation · Paper · GitHub",
                    rect=(0.045, 0.836, 0.627, 0.065),
                    body="""
                    <p>Quick links to the online documentation, the
                    IsotopeTrack publication (Ahabchane et&nbsp;al.,
                    <i>Environmental Chemistry</i> 2026, EN25111), and the
                    source repository.</p>
                    """),
                dict(
                    id="startup_checkbox",
                    title="Show this screen on startup",
                    rect=(0.045, 0.910, 0.345, 0.053),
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
                    rect=(0.016, 0.146, 0.968, 0.086),
                    body="""
                    <p>Raw data from a Nu Instruments Vitesse: select one or
                    more folders each containing a <code>run.info</code> file.
                    Multiple folders are loaded as separate samples for batch
                    processing.</p>
                    """),
                dict(
                    id="radio_files",
                    title="Data Files (csv, txt, xls, xlsx, xlsm, xlsb)",
                    rect=(0.016, 0.231, 0.968, 0.086),
                    body="""
                    <p>Delimited or spreadsheet time-series data. After
                    choosing files you configure column mappings and time
                    settings in the <b>File Import Configuration</b> dialog
                    (next page of this guide).</p>
                    """),
                dict(
                    id="radio_tofwerk",
                    title="TOFWERK Files (*.h5)",
                    rect=(0.016, 0.317, 0.968, 0.086),
                    body="""
                    <p>TofDAQ acquisitions in HDF5 format. Multiple files are
                    supported for batch processing.</p>
                    """),
                dict(
                    id="notes",
                    title="Format notes",
                    rect=(0.016, 0.403, 0.968, 0.291),
                    body="""
                    <p>Reminders for each source type — folders must contain
                    <code>run.info</code>; data files let you configure column
                    mappings and time settings; TOFWERK files come from TofDAQ
                    acquisitions.</p>
                    """),
                dict(
                    id="continue_cancel",
                    title="Continue / Cancel",
                    rect=(0.508, 0.866, 0.476, 0.111),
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
                    rect=(0.011, 0.064, 0.169, 0.039),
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
                    rect=(0.179, 0.064, 0.093, 0.039),
                    body="""
                    <p>Recalls one of your last five imports: the header row,
                    the isotope mappings, the removed columns and the time
                    settings, applied to every file in the batch.</p>
                    <p>Columns are matched by <i>name</i>, never by position,
                    so a setup still lands correctly on an export whose
                    columns moved. Anything that no longer exists is reported
                    rather than guessed at.</p>
                    <p>A setup is remembered when you press <b>Import
                    data</b>, so an import you abandoned is not saved. Until
                    then the button reads <b>No previous setup</b>.</p>
                    """),
                dict(
                    id="detect_isotopes",
                    title="Detect isotopes",
                    rect=(0.273, 0.064, 0.083, 0.039),
                    body="""
                    <p>Reads the column names of the file on screen and
                    assigns the isotopes they look like — <code>Cd111 -&gt;
                    111</code> becomes <b>111Cd</b>, and <code>107Ag</code> or
                    <code>Ag107</code> both become <b>107Ag</b>.</p>
                    <p>It only ever runs because you pressed it, and it only
                    touches the open file. Use <b>Apply to files…</b> to carry
                    the result to the rest of the batch.</p>
                    """),
                dict(
                    id="load_all_rows",
                    title="Load all rows",
                    rect=(0.667, 0.064, 0.077, 0.039),
                    body="""
                    <p>The preview opens on a small window and pulls more from
                    disk as you scroll, so a multi-gigabyte time series opens
                    as quickly as a short one. This reads the rest of the file
                    straight away instead of waiting for scrolling, and
                    reveals every column at the same time.</p>
                    """),
                dict(
                    id="badge_bar",
                    title="Isotope badges",
                    rect=(0.011, 0.101, 0.734, 0.040),
                    body="""
                    <p>One badge sits above each column. A mapped column shows
                    its isotope (<b>111Cd</b>); the <b>✕</b> unmaps it. An
                    unmapped column shows <b>+ assign</b> — click it to pick
                    an isotope from the periodic table.</p>
                    <p>Mapping a column by hand is always available; you do
                    not have to use detection at all.</p>
                    """),
                dict(
                    id="header_row",
                    title="Header row",
                    rect=(0.038, 0.248, 0.699, 0.031),
                    body="""
                    <p>The row holding the column names, found automatically
                    and marked in bold with an accent wash. The row numbers on
                    the left show which section you are in: <b>·</b> for the
                    metadata above the header, <b>▸</b> for the header itself,
                    then <b>1, 2, 3…</b> counting data rows.</p>
                    <p>If the guess is wrong, right-click any row and choose
                    <b>Use this row as the column names</b>. The columns
                    relabel instantly — the whole file is already loaded, so
                    nothing is re-read. <b>Detect the header again</b> goes
                    back to the automatic choice.</p>
                    """),
                dict(
                    id="preview_table",
                    title="Preview",
                    rect=(0.011, 0.139, 0.734, 0.616),
                    body="""
                    <p>The file as it is on disk, metadata lines included. The
                    grid keeps a full shape even for a narrow file, so a
                    two-column export still looks like a table rather than a
                    pair of stripes.</p>
                    <p>Rows arrive as you scroll down and columns as you
                    scroll right, so a wide instrument export does not have to
                    render hundreds of channels before you can look at it.</p>
                    <p>Mapped columns are tinted green. Removed rows and
                    columns are struck through.</p>
                    """),
                dict(
                    id="status_line",
                    title="Status line",
                    rect=(0.011, 0.752, 0.734, 0.028),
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
                    rect=(0.011, 0.924, 0.734, 0.023),
                    body="""
                    <p>A running summary of what this file contributes once
                    removals are taken into account: how many rows, how many
                    signal columns, the dwell in use and where it came from,
                    and the resulting acquisition duration.</p>
                    <p>Worth a glance before importing — a duration that looks
                    wrong usually means the wrong time unit.</p>
                    """),
                dict(
                    id="time_format",
                    title="Time and data format",
                    rect=(0.005, 0.788, 0.746, 0.168),
                    body="""
                    <ul>
                    <li><b>Time column</b> — the column holding time, or
                    <i>None — generate from dwell</i> to build the time axis
                    from the dwell instead.</li>
                    <li><b>Time unit</b> — seconds, milliseconds, microseconds
                    or nanoseconds.</li>
                    <li><b>Dwell time</b> — <i>Calculate from time data</i>
                    reads the spacing between readings and shows it in the
                    Dwell box, which becomes read-only so it is clear the
                    number is derived. <i>Manual entry</i> lets you type
                    it.</li>
                    <li><b>Data type</b> — whether the signal is in
                    <i>Counts</i> or <i>Counts per second</i>.</li>
                    </ul>
                    <p>These settings belong to the file on screen. Moving to
                    another sample shows that sample's own values, so a survey
                    run and a long acquisition in the same batch can keep
                    different dwells.</p>
                    """),
                dict(
                    id="files_panel",
                    title="Files",
                    rect=(0.749, 0.006, 0.246, 0.476),
                    body="""
                    <p>The batch, one file at a time. Each card carries a
                    miniature of that file's own first rows, so a two-column
                    rinse and a six-column run are told apart without reading
                    anything.</p>
                    <p>Page through with the <b>‹ ›</b> arrows, the mouse
                    wheel, the arrow keys, or by clicking a neighbouring card.
                    The dots below show your position. Selecting a file loads
                    it into the preview.</p>
                    <p>The heading counts how many files are ready: <i>12 of
                    12 mapped</i>.</p>
                    """),
                dict(
                    id="mappings_panel",
                    title="Mappings",
                    rect=(0.749, 0.481, 0.246, 0.474),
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
                    rect=(0.005, 0.956, 0.081, 0.039),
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
                    rect=(0.841, 0.956, 0.155, 0.039),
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
                    title="Save Project (⌘S)",
                    rect=(0.000, 0.291, 1.000, 0.139),
                    body="""
                    <p>Saves the whole session — samples, isotopes,
                    parameters, calibrations and results — in an
                    <code>.itproj</code> file.</p>
                    """),
                dict(
                    id="save_as",
                    title="Save Project As… (⇧⌘S)",
                    rect=(0.000, 0.430, 1.000, 0.139),
                    body="""
                    <p>Saves the session in another file.</p>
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
                    <p>Opens the Export Options dialog (see the Export section
                    of this guide).</p>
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
                    <p>Takes back the last change of your settings: the chosen
                    isotopes, detection parameters, sigma, time that was left
                    out, calibrations, dilution, mass fractions, the
                    coincidence method and the linear-range filter. A short
                    message says what was undone.</p>
                    <p>The filter and the coincidence method change the
                    results at once. After the others, click <b>Detect
                    Peaks</b> again. It is gray when there is nothing to undo;
                    the history starts again when samples are added or
                    removed.</p>
                    """),
                dict(
                    id="redo",
                    title="Redo (⇧⌘Z)",
                    rect=(0.000, 0.500, 1.000, 0.500),
                    body="""
                    <p>Puts back a change you undid.</p>
                    """),
            ],
        ),
        dict(
            title="View Menu",
            image="view.png",
            intro="""
            <p>What the main window shows. Light and dark mode are in Tools →
            Settings… → Appearance.</p>
            """,
            hotspots=[
                dict(
                    id="toggle_sidebar",
                    title="Toggle Sidebar (⌘\\)",
                    rect=(0.000, 0.000, 1.000, 0.324),
                    body="""
                    <p>Collapses or expands the sidebar to give the plot more
                    room; the button in the sidebar header does the same.</p>
                    """),
                dict(
                    id="results",
                    title="Results (⌘R)",
                    rect=(0.000, 0.324, 1.000, 0.324),
                    body="""
                    <p>Opens the Workflow Builder results canvas, like the
                    sidebar Results button.</p>
                    """),
                dict(
                    id="show_log",
                    title="Show Application Log (⇧⌘L)",
                    rect=(0.000, 0.676, 1.000, 0.324),
                    body="""
                    <p>Opens the log window with every user action, debug
                    message and error of the session (see the Application Log
                    page).</p>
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
                    rect=(0.000, 0.000, 1.000, 0.124),
                    body="""
                    <p>Takes the signal of another element with the same mass
                    away from an isotope, with one equation for each isotope
                    (see the Calibration section).</p>
                    """),
                dict(
                    id="isotope_masses",
                    title="Isotope Masses",
                    rect=(0.000, 0.124, 1.000, 0.124),
                    body="""
                    <p>Shows the measured mass that each isotope uses, and
                    lets you choose another one (see the Elements &amp;
                    Signals section).</p>
                    """),
                dict(
                    id="add_edit_pt",
                    title="Add/Edit Element PT (⌘T)",
                    rect=(0.000, 0.247, 1.000, 0.124),
                    body="""
                    <p>Opens the periodic table to change the selected
                    isotopes — same as the sidebar button.</p>
                    """),
                dict(
                    id="mass_fraction",
                    title="Mass Fraction Calculator (⇧⌘M)",
                    rect=(0.000, 0.371, 1.000, 0.124),
                    body="""
                    <p>The compound of each element, such as TiO2 for Ti. It
                    gives the mass fraction and the density (see the
                    Calibration section).</p>
                    """),
                dict(
                    id="sensitivity_item",
                    title="Sensitivity (⇧⌘I)",
                    rect=(0.000, 0.495, 1.000, 0.124),
                    body="""
                    <p>Opens the Ionic Calibration window — same as the
                    sidebar Sensitivity button.</p>
                    """),
                dict(
                    id="dilution_item",
                    title="Dilution Factor (⇧⌘D)",
                    rect=(0.000, 0.618, 1.000, 0.124),
                    body="""
                    <p>Sets a dilution factor per sample so reported
                    particles/mL are corrected for sample dilution (see the
                    Calibration section).</p>
                    """),
                dict(
                    id="check_signals",
                    title="Check the Signals",
                    rect=(0.000, 0.742, 1.000, 0.124),
                    body="""
                    <p>Looks at all samples again for signal drift, spikes,
                    saturation and times that the autoblanker closed, and opens the
                    message about the open sample. It says so when the sample
                    is fine. The app also does this by itself.</p>
                    """),
                dict(
                    id="settings_item",
                    title="Settings… (⌘,)",
                    rect=(0.000, 0.876, 1.000, 0.124),
                    body="""
                    <p>Light or dark mode, the units, auto save, updates and
                    privacy (see the Settings pages).</p>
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
                    rect=(0.000, 0.000, 1.000, 0.136),
                    body="""
                    <p>Reopens the startup welcome screen.</p>
                    """),
                dict(
                    id="user_guide",
                    title="User Guide",
                    rect=(0.000, 0.148, 1.000, 0.136),
                    body="""
                    <p>Opens this guide, with its pictures that you can
                    click.</p>
                    """),
                dict(
                    id="detection_methods",
                    title="Detection Methods",
                    rect=(0.000, 0.284, 1.000, 0.136),
                    body="""
                    <p>Explains how the app finds particles, with examples
                    that you can change: Signal Simulator, Peak Integration,
                    Iterative Threshold, Watershed Splitting, Coincidence,
                    Drift and Spikes, Saturation and the CPLN Lookup Table.</p>
                    """),
                dict(
                    id="calibration_methods",
                    title="Equations",
                    rect=(0.000, 0.420, 1.000, 0.136),
                    body="""
                    <p>Opens the <b>Equations</b> window: every equation used
                    in the project rendered in LaTeX, grouped into
                    Sensitivity, Transport Rate, Detection &amp; SIA,
                    Quantification and Clustering. Each equation comes with a
                    description, a definition of every parameter, a worked
                    numerical example, and clickable citations that jump to
                    full references with links to the studies.</p>
                    """),
                dict(
                    id="updates",
                    title="Check for Updates…",
                    rect=(0.000, 0.568, 1.000, 0.136),
                    body="""
                    <p>Looks online for a newer version. Tools → Settings… →
                    Updates &amp; Privacy sets whether this is also done when
                    the app starts.</p>
                    """),
                dict(
                    id="bug_report",
                    title="Report a Bug…",
                    rect=(0.000, 0.716, 1.000, 0.136),
                    body="""
                    <p>Opens a short form to describe a problem and send it
                    without your name. Whether errors are sent by themselves
                    is set in Tools → Settings… → Updates &amp; Privacy.</p>
                    """),
                dict(
                    id="about",
                    title="About IsotopeTrack",
                    rect=(0.000, 0.864, 1.000, 0.136),
                    body="""
                    <p>Shows the version and links of IsotopeTrack.</p>
                    """),
            ],
        ),
        dict(
            title="Settings — Appearance",
            image="settings_appearance.png",
            intro="""
            <p>Tools → <b>Settings…</b> (⌘,).</p>
            """,
            hotspots=[
                dict(
                    id="nav",
                    title="Pages of the Settings",
                    rect=(0.010, 0.087, 0.227, 0.231),
                    body="""
                    <p>Appearance, Units &amp; Format, Auto Save, and Updates
                    &amp; Privacy. Every change is used and kept at once;
                    there is no OK button.</p>
                    """),
                dict(
                    id="card0",
                    title="Theme",
                    rect=(0.287, 0.200, 0.674, 0.245),
                    body="""
                    <p><b>Light</b>, <b>Dark</b>, or <b>Match system</b> to
                    follow the computer. All open windows change at once.</p>
                    """),
            ],
        ),
        dict(
            title="Settings — Units & Format",
            image="settings_units.png",
            intro="""
            <p>Tools → <b>Settings…</b> → <b>Units &amp; Format</b>: the
            units, the decimals and the notation of the whole app. This is the
            only place where they are changed.</p>
            """,
            hotspots=[
                dict(
                    id="nav",
                    title="Pages of the Settings",
                    rect=(0.010, 0.087, 0.227, 0.231),
                    body="""
                    <p>Appearance, Units &amp; Format, Auto Save, and Updates
                    &amp; Privacy. Every change is used and kept at once;
                    there is no OK button.</p>
                    """),
                dict(
                    id="card0",
                    title="Units",
                    rect=(0.287, 0.225, 0.663, 0.373),
                    body="""
                    <p><b>Mass</b> (ag to g), <b>Moles</b> (amol to mol),
                    <b>Diameter</b> (nm or µm) and <b>Mass concentration</b>
                    (ppt, ppb, ppm, ng/L, µg/L or mg/L), each with its number
                    of decimals. <b>Automatic</b> means as many digits as each
                    table and figure needs.</p>
                    <p>Results, figures, Insights, clusters, the AI assistant,
                    the calibration windows, the Particle Filter and exported
                    files all use them. The data itself stays in fg, fmol, nm
                    and ppb, so only what you see changes.</p>
                    """),
                dict(
                    id="card1",
                    title="Number format",
                    rect=(0.287, 0.667, 0.663, 0.216),
                    body="""
                    <p>Decimal or scientific <b>Notation</b>, and the
                    decimals of the <b>Counts</b>. They are used in the tables,
                    the axes and the texts of the figures, Insights, the
                    calibration windows and the exported files.</p>
                    <p>Numbers of particles, times, ratios and percentages stay
                    as they are.</p>
                    """),
                dict(
                    id="card2",
                    title="Preview",
                    rect=(0.287, 0.952, 0.663, 0.048),
                    body="""
                    <p>Example values in the units and the format that you
                    chose. <b>Reset to defaults</b> below goes back to fg,
                    fmol, nm and ppb.</p>
                    """),
            ],
        ),
        dict(
            title="Settings — Auto Save",
            image="settings_autosave.png",
            intro="""
            <p>Tools → <b>Settings…</b> → <b>Auto Save</b>: a recovery copy of
            every open project, made in the background.</p>
            """,
            hotspots=[
                dict(
                    id="nav",
                    title="Pages of the Settings",
                    rect=(0.010, 0.087, 0.227, 0.231),
                    body="""
                    <p>Appearance, Units &amp; Format, Auto Save, and Updates
                    &amp; Privacy. Every change is used and kept at once;
                    there is no OK button.</p>
                    """),
                dict(
                    id="card0",
                    title="Save automatically · Save every",
                    rect=(0.287, 0.178, 0.674, 0.192),
                    body="""
                    <p>Switch it on and choose the time between two copies, 30
                    seconds at least. Your own project file is not changed:
                    the copy is used when the app was closed by a crash, and
                    you are asked at the next start whether to open it.</p>
                    """),
            ],
        ),
        dict(
            title="Settings — Updates & Privacy",
            image="settings_updates.png",
            intro="""
            <p>Tools → <b>Settings…</b> → <b>Updates &amp; Privacy</b>.</p>
            """,
            hotspots=[
                dict(
                    id="nav",
                    title="Pages of the Settings",
                    rect=(0.010, 0.087, 0.227, 0.231),
                    body="""
                    <p>Appearance, Units &amp; Format, Auto Save, and Updates
                    &amp; Privacy. Every change is used and kept at once;
                    there is no OK button.</p>
                    """),
                dict(
                    id="card0",
                    title="Updates",
                    rect=(0.287, 0.200, 0.674, 0.192),
                    body="""
                    <p><b>Check for updates on startup</b> can be switched
                    off, to stay on a version that you validated a method
                    with. <b>Check now</b> looks right away.</p>
                    """),
                dict(
                    id="card1",
                    title="Privacy",
                    rect=(0.287, 0.461, 0.674, 0.125),
                    body="""
                    <p><b>Send anonymous crash reports</b> is off unless you
                    allow it. Only the error and the versions of the app and
                    the system are sent: no names, file paths, samples or
                    data.</p>
                    """),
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
                    id="counters",
                    title="Session",
                    rect=(0.011, 0.039, 0.119, 0.023),
                    body="""
                    <p>How long the app is open, and the number of
                    messages.</p>
                    """),
                dict(
                    id="filters",
                    title="Level · Actions · Modules",
                    rect=(0.011, 0.069, 0.536, 0.044),
                    body="""
                    <p>Show only one level (Debug, Info, Warnings, Errors or
                    User, with how many there are), one kind of action, or one
                    part of the app.</p>
                    """),
                dict(
                    id="search",
                    title="Search messages",
                    rect=(0.550, 0.071, 0.290, 0.040),
                    body="""
                    <p>Shows only the messages with this text.</p>
                    """),
                dict(
                    id="next_error",
                    title="Next error",
                    rect=(0.773, 0.019, 0.076, 0.038),
                    body="""
                    <p>Goes to the next error. The title of the window says
                    how many new ones there are.</p>
                    """),
                dict(
                    id="toolbar_right",
                    title="Copy · Clear · Save · Export",
                    rect=(0.851, 0.018, 0.138, 0.040),
                    body="""
                    <p><b>Copy</b> puts the selected text on the clipboard.
                    The icons clear the log, save it as <code>.txt</code>, and
                    export it as <code>.jsonl</code>.</p>
                    """),
                dict(
                    id="follow",
                    title="Auto-scroll · Wrap",
                    rect=(0.848, 0.069, 0.141, 0.044),
                    body="""
                    <p><b>Auto-scroll</b> stays at the newest message;
                    <b>Wrap</b> breaks long lines.</p>
                    """),
                dict(
                    id="log_list",
                    title="Log entries",
                    rect=(0.013, 0.147, 0.976, 0.636),
                    body="""
                    <p>Timestamped entries: user actions (clicks, menu
                    choices, sample selections), file operations, analysis
                    steps, debug details and errors (in red). <b>W1</b>
                    identifies the window that generated the entry.</p>
                    """),
                dict(
                    id="stack_trace",
                    title="Details",
                    rect=(0.009, 0.794, 0.983, 0.191),
                    body="""
                    <p>Everything about the message that you click. For an
                    error this is the traceback: add it to a bug report.</p>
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
                    rect=(0.002, 0.004, 0.996, 0.931),
                    body="""
                    <p><b>Left-click</b> an element to select its most
                    abundant isotope with little interference, among those
                    that were measured; click again to take it away.
                    <b>Right-click</b> shows its isotopes, to choose them one
                    by one. The colours belong to the groups of elements, and
                    the filled part of a button is the share of the element
                    that the selected isotopes have. Elements in white were
                    not measured in the open sample: they cannot be clicked.
                    Each button shows the atomic number and mass.</p>
                    <p>Radioactive elements, such as Tc and Pm, cannot be
                    selected.</p>
                    """),
                dict(
                    id="legend",
                    title="What the marks mean",
                    rect=(0.124, 0.004, 0.567, 0.213),
                    body="""
                    <ul>
                    <li><b>Blanked by the method</b> — red stripes: the mass
                    was closed during the whole run. You can still select
                    it.</li>
                    <li><b>Autoblanked for part of the run</b> — orange
                    corner: the mass was closed for some time (see the
                    Autoblanker warning).</li>
                    <li><b>Attenuated by the notch filter</b> — yellow
                    stripes, or an orange corner when only some isotopes are;
                    only for TOFWERK files.</li>
                    <li><b>Not measured in this sample</b> — white.</li>
                    <li><b>Selected for other samples</b> — blue frame: this
                    sample does not have the mass, the selection is kept for
                    the ones that have it.</li>
                    </ul>
                    """),
                dict(
                    id="preset",
                    title="Preset list",
                    rect=(0.012, 0.931, 0.183, 0.061),
                    body="""
                    <p>Selects the elements of a common standard solution at
                    once, such as <i>71A</i>, <i>EPA200.7</i> or
                    <i>QCS-27</i>.</p>
                    """),
                dict(
                    id="preset_buttons",
                    title="Clear All / Save / Load",
                    rect=(0.191, 0.927, 0.190, 0.069),
                    body="""
                    <p><b>Clear All</b> takes every selection away.
                    <b>Save</b> writes the selected isotopes in a text file;
                    <b>Load</b> selects them again in any project.</p>
                    """),
                dict(
                    id="masses",
                    title="Masses…",
                    rect=(0.377, 0.927, 0.085, 0.069),
                    body="""
                    <p>Opens <b>Isotope Masses</b>: which measured mass each
                    isotope uses. You only need it when an isotope takes the
                    wrong peak.</p>
                    """),
                dict(
                    id="confirm",
                    title="Confirm",
                    rect=(0.458, 0.927, 0.077, 0.069),
                    body="""
                    <p>Applies the selection: the parameters table, plot
                    element picker and calibration panels are updated.</p>
                    """),
                dict(
                    id="sample_label",
                    title="The open sample",
                    rect=(0.550, 0.927, 0.448, 0.069),
                    body="""
                    <p>Its name, the range of masses, the dwell time, the
                    accumulations, the cycles and the length of the run. Hold
                    the mouse on it for more.</p>
                    """),
            ],
        ),
        dict(
            title="Isotope Masses",
            image="isotope_masses.png",
            intro="""
            <p>Periodic table → <b>Masses…</b>, or Tools → Isotope Masses.
            Each isotope takes the measured mass that is closest to its mass
            in the periodic table. This is right for most runs, so you can
            leave this window alone.</p>
            """,
            hotspots=[
                dict(
                    id="largest",
                    title="Largest difference",
                    rect=(0.019, 0.101, 0.260, 0.050),
                    body="""
                    <p>How far the measured mass may be from the mass in the
                    periodic table. An isotope has no signal when the closest
                    measured mass is farther away. The default is 0.5 u.</p>
                    """),
                dict(
                    id="show",
                    title="Show / Search",
                    rect=(0.567, 0.101, 0.414, 0.050),
                    body="""
                    <p>The isotopes you chose, or all measured ones. Type
                    <i>Fe</i> or <i>56Fe</i> to find an isotope.</p>
                    """),
                dict(
                    id="suggested",
                    title="Suggested mass",
                    rect=(0.123, 0.165, 0.416, 0.669),
                    body="""
                    <p>The mass in the periodic table, the closest measured
                    mass and the difference between them in mu (0.001 u).</p>
                    """),
                dict(
                    id="used",
                    title="Used mass",
                    rect=(0.532, 0.165, 0.216, 0.669),
                    body="""
                    <p>The measured mass that gives the signal. Click it to
                    choose another one near it; the difference to the
                    suggested mass is shown beside it.</p>
                    """),
                dict(
                    id="remark",
                    title="Remark",
                    rect=(0.741, 0.165, 0.223, 0.669),
                    body="""
                    <p>Says when you changed a mass, when the measured mass is
                    far away and which ion it can be, when two isotopes use
                    the same signal, and when an isotope has none.</p>
                    """),
                dict(
                    id="note",
                    title="What Apply will do",
                    rect=(0.019, 0.850, 0.961, 0.079),
                    body="""
                    <p>With another mass, the isotope has another signal. All
                    samples then look as after a new import: the detected
                    particles are removed. Your parameters and calibrations
                    stay, but the sensitivity of the changed isotope must be
                    calculated again.</p>
                    """),
                dict(
                    id="reset",
                    title="Back to suggested",
                    rect=(0.019, 0.935, 0.159, 0.049),
                    body="""
                    <p>Every isotope takes its closest measured mass
                    again.</p>
                    """),
                dict(
                    id="apply",
                    title="Cancel / Apply",
                    rect=(0.766, 0.935, 0.215, 0.049),
                    body="""
                    <p>Nothing changes before you click <b>Apply</b>. The
                    project keeps your choice.</p>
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
                    rect=(0.066, 0.000, 0.934, 0.823),
                    body="""
                    <p>The blue line is the signal, in counts for each dwell
                    time; here ¹⁹⁷Au of Ag@Au particles. Every particle has a
                    <b>green point</b> at its maximum and <b>orange points</b>
                    where its counts are added up. Scroll to zoom in; the
                    background and the threshold are easier to see then.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.763, 0.068, 0.217, 0.537),
                    body="""
                    <ul>
                    <li><b>Mass trace</b> — the raw isotope signal.</li>
                    <li><b>Background Level</b> — estimated baseline.</li>
                    <li><b>Detection Threshold</b> — computed from the chosen
                    method and alpha.</li>
                    <li><b>Integrated points</b> — dwell points counted into
                    each particle.</li>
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
                    rect=(0.041, 0.000, 0.959, 0.860),
                    body="""
                    <p>Each bar is the mean counts per point of the isotope
                    over the analysed part of the trace (excluded regions left
                    out); the line above it is one standard deviation. A quick
                    way to compare backgrounds and spot isotopes with many
                    particles.</p>
                    """),
                dict(
                    id="count_labels",
                    title="Isotopes",
                    rect=(0.041, 0.840, 0.959, 0.160),
                    body="""
                    <p>Double-click a bar to change its colour, the axis
                    titles to rename them, or the background; right-click for
                    <b>Plot Settings…</b>.</p>
                    """),
                dict(
                    id="count_fit",
                    title="⤢ View all",
                    rect=(0.975, 0.007, 0.022, 0.075),
                    body="""
                    <p>Fits every bar back into view after zooming.</p>
                    """),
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
                    rect=(0.293, 0.000, 0.435, 0.823),
                    body="""
                    <p>Green: the mass range the instrument integrates for
                    this isotope. The peak should sit inside it.</p>
                    """),
                dict(
                    id="spec_baseline",
                    title="Baseline windows",
                    rect=(0.171, 0.000, 0.099, 0.823),
                    body="""
                    <p>Orange, on both sides: the ranges used for the
                    baseline.</p>
                    """),
                dict(
                    id="spec_expected",
                    title="Expected mass",
                    rect=(0.508, 0.000, 0.038, 0.240),
                    body="""
                    <p>Where the isotope's ion is expected. Other ions that
                    could overlap — isobars, oxides (MO⁺) and doubly charged
                    ions (M²⁺) of the elements found in the sample — are
                    marked the same way.</p>
                    """),
                dict(
                    id="spec_check",
                    title="Peak check",
                    rect=(0.805, 0.085, 0.190, 0.372),
                    body="""
                    <p>Whether the peak lies in the integration window, how
                    much of the peak belongs to the isotope, the best matching
                    ion with its mass difference, and a verdict: <b>Clean</b>
                    (green), or a minor or major interference (orange or
                    red).</p>
                    """),
                dict(
                    id="spec_full",
                    title="⤢ Full spectrum",
                    rect=(0.975, 0.007, 0.022, 0.075),
                    body="""
                    <p>Shows the whole spectrum; right-click → <b>Zoom to
                    selected isotope</b> goes back. A project that was saved
                    without the spectrum shows a button to read it again from
                    the run folder.</p>
                    """),
            ],
        ),
        dict(
            title="Plot Settings",
            image="signal_plot_settings.png",
            intro="""
            <p>Right-click a plot → <b>Plot Settings…</b>, or double-click a
            line of it. A change shows at once. It stays when you open another
            sample or isotope, and when you start the app again.</p>
            """,
            hotspots=[
                dict(
                    id="names",
                    title="Title and axes",
                    rect=(0.026, 0.108, 0.936, 0.226),
                    body="""
                    <p>The title and the names of the axes. When a text has the name of the sample or of the isotope, it
                    changes with the plot.</p>
                    """),
                dict(
                    id="text",
                    title="Text",
                    rect=(0.026, 0.338, 0.936, 0.151),
                    body="""
                    <p>The font, the sizes and the colour of all texts, and
                    the legend.</p>
                    """),
                dict(
                    id="back",
                    title="Background and grid",
                    rect=(0.026, 0.495, 0.936, 0.146),
                    body="""
                    <p>The colour of the background, and the lines of the
                    grid.</p>
                    """),
                dict(
                    id="parts",
                    title="Lines and points",
                    rect=(0.026, 0.646, 0.936, 0.290),
                    body="""
                    <p>Each part of the plot: show it or not, its colour, its
                    name in the legend, its width or size, and its style.</p>
                    """),
                dict(
                    id="reset",
                    title="Back to default",
                    rect=(0.026, 0.944, 0.182, 0.042),
                    body="""
                    <p>Takes back everything that you changed here.</p>
                    """),
                dict(
                    id="done",
                    title="Cancel / Done",
                    rect=(0.688, 0.944, 0.286, 0.042),
                    body="""
                    <p><b>Done</b> keeps the changes, <b>Cancel</b> takes back
                    the ones since you opened the window.</p>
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
                    rect=(0.347, 0.015, 0.272, 0.765),
                    body="""
                    <p>A gold particle that lasts about 2&nbsp;ms. The orange
                    points are added up to the counts of the particle. With
                    <b>Background</b> integration, the default, the particle
                    goes from where the signal leaves the background to where
                    it comes back, so the points below the threshold at its
                    sides count too. <b>Threshold</b> and <b>Midpoint</b> use
                    only the points above their level. The green point is the
                    maximum, the peak height in the results.</p>
                    """),
                dict(
                    id="threshold_lines",
                    title="Background and threshold lines",
                    rect=(0.056, 0.580, 0.944, 0.200),
                    body="""
                    <p>The gray dashed line is the estimated background; the
                    red dashed line is the detection threshold. With a
                    <b>Window Size</b> both follow the signal. Points must
                    exceed the threshold for at least <i>Min Points</i>
                    consecutive dwells to count as a particle.</p>
                    """),
            ],
        ),
        dict(
            title="Highlighted Peak",
            image="element_signal.png",
            intro="""
            <p>Click a row in the <b>Single Element</b> table: the plot zooms
            to this particle and marks it.</p>
            """,
            hotspots=[
                dict(
                    id="highlighted",
                    title="Highlighted particle",
                    rect=(0.260, 0.065, 0.538, 0.670),
                    body="""
                    <p>The red line is the particle that is selected in the
                    table. This way you can check each detection: its start,
                    its end, its points and its maximum.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.763, 0.068, 0.217, 0.640),
                    body="""
                    <p>Identical to the signal view, plus <b>Highlighted
                    Peak</b> — the particle selected in the results table.</p>
                    """),
            ],
        ),
        dict(
            title="Multi-Signal Display",
            image="multi_signal_display.png",
            intro="""
            <p>Opened from <b>Multi-Signal View</b> in the main window:
            choose samples and isotopes to look at together. It starts with
            what you chose the last time.</p>
            """,
            hotspots=[
                dict(
                    id="samples",
                    title="Samples",
                    rect=(0.015, 0.020, 0.481, 0.902),
                    body="""
                    <p>Click a sample to choose it. <b>All</b> and <b>None</b>
                    count for the rows that are shown. With several samples
                    each one has its own colour: the filled circles are the
                    colours of the plot, and a click on one changes it.</p>
                    """),
                dict(
                    id="elements",
                    title="Isotopes",
                    rect=(0.503, 0.020, 0.481, 0.902),
                    body="""
                    <p>Click the isotopes to show. With one sample each isotope
                    has its own colour. With several samples the isotopes of a
                    sample go from dark to light, so the circles here are
                    empty.</p>
                    """),
                dict(
                    id="search",
                    title="Search",
                    rect=(0.030, 0.084, 0.940, 0.053),
                    body="""
                    <p>Type a part of a name to find it in a long list. What
                    is chosen stays chosen.</p>
                    """),
                dict(
                    id="buttons",
                    title="Show signals",
                    rect=(0.015, 0.931, 0.970, 0.052),
                    body="""
                    <p>Draws the signals on top of each other, with the points
                    of their peaks. The legend has one line for each sample.
                    Open an isotope to go back to a single signal.</p>
                    """),
            ],
        ),
        dict(
            title="Multi-Element Particle",
            image="particle_signal.png",
            intro="""
            <p>Click a row in the <b>Multi-Element Particles</b> table: the
            plot shows every isotope of this particle around its time.</p>
            """,
            hotspots=[
                dict(
                    id="particle_window",
                    title="Coincident particle window",
                    rect=(0.520, 0.000, 0.028, 0.823),
                    body="""
                    <p>The shaded band is the time of the particle. All
                    isotopes with a peak in it belong to the same particle —
                    here ⁵²Cr, ⁵⁵Mn, ⁵⁶Fe and ⁶⁰Ni, a piece of steel. The
                    <b>Coincidence</b> setting decides which peaks belong
                    together. Each isotope has its own colour, a dot at its
                    maximum and a dotted line at its threshold; hold the mouse
                    on a dot for its height, signal-to-noise ratio, background
                    and threshold.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend with counts",
                    rect=(0.772, 0.068, 0.209, 0.427),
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
            title="Batch Parameters",
            image="Batch_parameters.png",
            intro="""
            <p>Main window → <b>Batch Edit Parameters</b>: change the same
            settings for many isotopes and samples at once.</p>
            """,
            hotspots=[
                dict(
                    id="samples",
                    title="Samples",
                    rect=(0.016, 0.108, 0.232, 0.750),
                    body="""
                    <p>Tick the samples to change. <b>All</b> and <b>None</b>
                    work on the ones that the search shows.</p>
                    """),
                dict(
                    id="elements",
                    title="Isotopes",
                    rect=(0.252, 0.108, 0.225, 0.750),
                    body="""
                    <p>Tick the isotopes to change. Search with <i>Fe</i> or
                    <i>56Fe</i>.</p>
                    """),
                dict(
                    id="param_settings",
                    title="Settings",
                    rect=(0.481, 0.108, 0.504, 0.750),
                    body="""
                    <p>All chosen isotopes get the settings with a tick. A
                    setting that has the same value in all of them is ticked
                    when the window opens. Where they have different values
                    the tick is off, with a small text such as <i>2 different
                    values now</i>, so that nothing is lost by accident. A
                    setting without a tick stays as it is.</p>
                    <p>Settings that do not work together are gray:
                    <b>Manual</b> has a threshold that you type, and all other
                    methods have an <b>alpha</b> and an <b>iterative</b>
                    threshold. The meaning of each setting is in the Detection
                    Parameters Table of the main window.</p>
                    """),
                dict(
                    id="note",
                    title="What Apply will do",
                    rect=(0.016, 0.864, 0.969, 0.061),
                    body="""
                    <p>What will really change, with the number of isotopes
                    and samples, before you click.</p>
                    """),
                dict(
                    id="ok",
                    title="Cancel / Apply",
                    rect=(0.809, 0.931, 0.175, 0.052),
                    body="""
                    <p><b>Apply</b> writes the settings. Then click <b>Detect
                    Peaks</b> again.</p>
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
                    rect=(0.068, 0.066, 0.913, 0.582),
                    body="""
                    <p>The single-ion distribution is measured from a
                    dedicated acquisition: a <b>Nu Vitesse folder</b>
                    (containing run.info) or a single <b>TOFWERK .h5</b>
                    file.</p>
                    """),
                dict(
                    id="buttons",
                    title="Nu Vitesse Folder / TOFWERK .h5 File / Cancel",
                    rect=(0.019, 0.648, 0.962, 0.287),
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
                    rect=(0.186, 0.035, 0.795, 0.750),
                    body="""
                    <p>The instrument, the sample, the <b>σ</b> of all masses
                    together and the mean signal of one ion. The last line
                    compares them with your earlier sessions. The ⓘ and 🗑
                    buttons are active now, and <b>Per-Isotope</b> sigma can
                    be chosen.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — Distribution",
            image="SIA_1.png",
            intro="""
            <p>The ⓘ button in the main window opens this window. Here it
            shows the distribution of all masses together.</p>
            """,
            hotspots=[
                dict(
                    id="info_table",
                    title="Summary",
                    rect=(0.016, 0.091, 0.969, 0.089),
                    body="""
                    <p>The σ in use, the σ of this SIA, the average area of a
                    single ion, how many masses have their own σ, and how many
                    are outliers.</p>
                    """),
                dict(
                    id="view_type",
                    title="What is shown",
                    rect=(0.030, 0.200, 0.328, 0.045),
                    body="""
                    <p><b>Distribution</b> of all masses together or of one
                    mass, a <b>Q-Q plot</b> (points on the line mean that the
                    distribution is log-normal), or the <b>σ of each
                    mass</b>.</p>
                    """),
                dict(
                    id="outliers",
                    title="Leave out outliers",
                    rect=(0.359, 0.205, 0.122, 0.033),
                    body="""
                    <p>Calculates the σ in use without the masses that are
                    outliers.</p>
                    """),
                dict(
                    id="compare",
                    title="Compare with another SIA",
                    rect=(0.807, 0.205, 0.163, 0.033),
                    body="""
                    <p>Draws a second SIA over this one, from another day for
                    example. A button beside it takes it away again.</p>
                    """),
                dict(
                    id="plot",
                    title="Distribution",
                    rect=(0.030, 0.247, 0.941, 0.672),
                    body="""
                    <p>How large the signal of one ion is. The red line is the
                    log-normal fit with its σ; 99.99 % of the ions are below
                    the dashed line.</p>
                    """),
                dict(
                    id="toolbar",
                    title="History / Export plot / Export σ",
                    rect=(0.016, 0.942, 0.267, 0.043),
                    body="""
                    <p><b>History</b> shows σ of your earlier sessions (two
                    pages further). The exports save the picture, or the σ of
                    each mass as a CSV file.</p>
                    """),
                dict(
                    id="assign",
                    title="Use σ of each mass",
                    rect=(0.742, 0.942, 0.135, 0.043),
                    body="""
                    <p>Writes the σ of each mass in the parameters table, for
                    the Compound Poisson LogNormal method.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — σ of each mass",
            image="SIA_2.png",
            intro="""
            <p>The same window with <b>σ of each mass</b> chosen.</p>
            """,
            hotspots=[
                dict(
                    id="plot",
                    title="σ of each mass",
                    rect=(0.030, 0.247, 0.941, 0.672),
                    body="""
                    <p>One point for each mass, with its uncertainty. The
                    solid line is the mean, the dashed lines are ±1 SD and ±2
                    SD. Masses outside ±2 SD are red. The trend says whether σ
                    changes with the mass; it does not when p is large. Hold
                    the mouse on a point to see its mass.</p>
                    """),
                dict(
                    id="outliers",
                    title="Leave out outliers",
                    rect=(0.176, 0.205, 0.122, 0.033),
                    body="""
                    <p>Calculates the σ in use without the red masses.</p>
                    """),
            ],
        ),
        dict(
            title="SIA — History",
            image="SIA_history.png",
            intro="""
            <p><b>History…</b> in the Single-Ion Distribution window: did the
            detector change between the days?</p>
            """,
            hotspots=[
                dict(
                    id="sigma",
                    title="σ of each session",
                    rect=(0.026, 0.100, 0.948, 0.294),
                    body="""
                    <p>The mean, ±2 SD (dashed) and ±3 SD (dotted) of all
                    sessions. A point beyond 2 SD is orange, beyond 3 SD red.
                    The ring is the SIA that is loaded now.</p>
                    """),
                dict(
                    id="area",
                    title="Single-ion area of each session",
                    rect=(0.026, 0.419, 0.948, 0.294),
                    body="""
                    <p>The mean signal of one ion. It changes when the
                    detector gets older or its voltage is changed.</p>
                    """),
                dict(
                    id="table",
                    title="Sessions",
                    rect=(0.024, 0.733, 0.952, 0.196),
                    body="""
                    <p>Every SIA that you load is added here, the newest
                    first.</p>
                    """),
                dict(
                    id="remove",
                    title="Export / Remove",
                    rect=(0.017, 0.944, 0.163, 0.042),
                    body="""
                    <p>Saves the sessions as a CSV file, or takes the chosen
                    ones out of the history.</p>
                    """),
            ],
        ),
        dict(
            title="Detector Saturation",
            image="filter_non_linear.png",
            intro="""
            <p>Right-click the Linear-range filter button →
            <b>Limits and settings…</b>. The detector (ADC) under-counts a
            particle when one of its points is higher than its isotope's
            limit. <i>Dev new, still in development.</i></p>
            """,
            hotspots=[
                dict(
                    id="tiles",
                    title="What was found",
                    rect=(0.014, 0.079, 0.971, 0.088),
                    body="""
                    <p>How many particles of the open sample are too high for
                    the detector; one that is too high in several isotopes
                    counts once. Then the elements whose limit comes from the
                    mass curve, and the height of this curve at mass 60.</p>
                    """),
                dict(
                    id="table",
                    title="Limits in this sample",
                    rect=(0.014, 0.170, 0.463, 0.656),
                    body="""
                    <p>One row per isotope, those with saturated particles
                    first.</p>
                    <ul>
                    <li><b>measured here</b> — the abundant isotope is compared
                    with the rarer ones of the same element in the same
                    particles. The limit is where 5&nbsp;% of the counts are
                    lost.</li>
                    <li><b>mass curve</b> — the element has one isotope, such
                    as Al, or too few large particles. Its limit follows from
                    its mass.</li>
                    <li><b>typed</b> — your own value. Double-click a limit to
                    type it, clear it to go back. It is for this sample, or
                    for all samples when you tick the box below, and is saved
                    with the project.</li>
                    <li><b>not found</b> — nothing is marked, unless you type a
                    limit.</li>
                    </ul>
                    """),
                dict(
                    id="curve",
                    title="Limit over the mass",
                    rect=(0.479, 0.170, 0.507, 0.714),
                    body="""
                    <p>The limit goes up with the mass, in the same way in
                    every session, so the shape of the curve is fixed
                    (<b>History…</b> can fit it again from your sessions). Only
                    its height is fitted here: each element that shows its
                    limit in this sample (full points) gives a height, and the
                    middle one is taken. The curve gives the limits of the
                    others (empty points), about ±&nbsp;10&nbsp;% at a dwell
                    time of 0.2&nbsp;ms and ±&nbsp;25&nbsp;% at
                    0.8&nbsp;ms.</p>
                    <p>It is used for Nu runs with a dwell time up to
                    1.7&nbsp;ms, not for TOFWERK runs, unless you fitted one
                    in the history. Help → Detection Methods → <b>Saturation</b> tells
                    more.</p>
                    """),
                dict(
                    id="on_curve",
                    title="Put all points on the curve",
                    rect=(0.798, 0.888, 0.173, 0.041),
                    body="""
                    <p>Also gives the elements that show their own limit the
                    one of the curve at their mass, in every sample. What was
                    measured stays in the plot as small grey points. Press it
                    again to go back to the measured limits; typed ones are
                    never changed.</p>
                    <p>Fe is always measured below the curve, 11&nbsp;% at a
                    dwell time of 0.2&nbsp;ms and 23&nbsp;% at 0.8&nbsp;ms, so
                    on the curve a few of its saturated particles are not
                    marked.</p>
                    """),
                dict(
                    id="choice",
                    title="Particles above the limit",
                    rect=(0.014, 0.828, 0.463, 0.116),
                    body="""
                    <p><b>Keep</b>: nothing is changed, the particles are only
                    marked. <b>Leave out</b>: the whole event is left out for
                    <b>all</b> isotopes, and its time is subtracted from the
                    analysis time used for particle number
                    concentrations.</p>
                    """),
                dict(
                    id="highlight",
                    title="Show them in the signal plot",
                    rect=(0.014, 0.951, 0.185, 0.031),
                    body="""
                    <p>Marks particles above their isotope's limit in red, and
                    particles left out because another isotope was above its
                    limit with a grey circle.</p>
                    """),
                dict(
                    id="everywhere",
                    title="Use the limits that I type for all samples",
                    rect=(0.199, 0.951, 0.245, 0.031),
                    body="""
                    <p>A typed limit is for the open sample only. Tick this to
                    use it in every sample.</p>
                    """),
                dict(
                    id="history",
                    title="History…",
                    rect=(0.635, 0.947, 0.082, 0.042),
                    body="""
                    <p>The limits of all earlier sessions, and a new fit of the
                    curve from them. See the next page of this guide.</p>
                    """),
                dict(
                    id="reset",
                    title="Reset limits",
                    rect=(0.717, 0.947, 0.096, 0.042),
                    body="""
                    <p>Takes every typed limit away.</p>
                    """),
                dict(
                    id="buttons",
                    title="Cancel / Apply",
                    rect=(0.812, 0.947, 0.173, 0.042),
                    body="""
                    <p><b>Apply</b> uses the limits and switches the filter
                    on; a new detection is not needed.</p>
                    """),
            ],
        ),
        dict(
            title="Saturation History",
            image="saturation_history.png",
            intro="""
            <p>Right-click the Linear-range filter button →
            <b>Saturation history…</b>, or <b>History…</b> in the window with
            the limits. Every sample that shows its own limits is added by
            itself, from all your projects.</p>
            """,
            hotspots=[
                dict(
                    id="tiles",
                    title="How good the curve is",
                    rect=(0.014, 0.077, 0.971, 0.086),
                    body="""
                    <p>One element of a sample is hidden and worked out from
                    the others: half of them are closer than the first number.
                    A new fit is tested on sessions that were left out of it.
                    The arrow goes from the curve that is used now to the new
                    fit.</p>
                    <p><b>Beside the curve</b> are elements that are always
                    above or below it in at least 3 sessions, and by how
                    much.</p>
                    """),
                dict(
                    id="mass",
                    title="Limits of the ticked sessions",
                    rect=(0.014, 0.166, 0.533, 0.423),
                    body="""
                    <p>One point for each element of a session, over the height
                    of its curve, so that all sessions can be compared. Hold
                    the mouse over a point to see which one it is.</p>
                    """),
                dict(
                    id="sessions",
                    title="From session to session",
                    rect=(0.549, 0.166, 0.437, 0.423),
                    body="""
                    <p>The height of the curve at mass 60. It changes with the
                    settings of the detector, so it is fitted in every sample
                    and never comes from the history.</p>
                    """),
                dict(
                    id="table",
                    title="Sessions",
                    rect=(0.014, 0.591, 0.971, 0.355),
                    body="""
                    <p>The samples of a project that were measured on the same
                    day, with their <b>instrument</b>. Take a <b>tick</b> away
                    to leave a session out of the fit. Each instrument has its
                    own curve, and they are never put together: the plots and
                    the fit are about the one that you choose above the table.
                    A click on a session shows its instrument.</p>
                    """),
                dict(
                    id="left",
                    title="Export / Remove",
                    rect=(0.014, 0.948, 0.154, 0.041),
                    body="""
                    <p>Saves every limit as a CSV file, or takes the chosen
                    sessions out of the history.</p>
                    """),
                dict(
                    id="right",
                    title="Fit / Use this fit",
                    rect=(0.635, 0.948, 0.288, 0.041),
                    body="""
                    <p><b>Fit from the ticked sessions</b> needs at least 3
                    sessions with 5 different elements. Nothing changes until
                    you click <b>Use this fit</b>: it is then used in this
                    project and in new ones. Other projects keep the curve
                    they were analysed with. <b>Back to the curve of the
                    app</b> undoes it.</p>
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
                    rect=(0.336, 0.013, 0.129, 0.765),
                    body="""
                    <p>The highest point of these particles is above the 56Fe
                    limit. They are marked red. With <b>Leave them out</b> they
                    are not in results, summaries and exports, for all isotopes,
                    and their duration is not in the analysis time.</p>
                    """),
                dict(
                    id="removed_other",
                    title="Removed with another isotope",
                    rect=(0.131, 0.623, 0.048, 0.155),
                    body="""
                    <p>The 56Fe signal of this particle is fine, but another
                    isotope of the same particle (e.g. 28Si) was above its
                    limit, so the whole event is removed. The tooltip names
                    that isotope, its counts and its limit.</p>
                    """),
                dict(
                    id="accepted",
                    title="Accepted particle",
                    rect=(0.595, 0.695, 0.045, 0.083),
                    body="""
                    <p>Particles in the linear range keep their green
                    peak-maximum markers and stay in the analysis.</p>
                    """),
                dict(
                    id="legend",
                    title="Legend",
                    rect=(0.662, 0.068, 0.318, 0.728),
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
                    <p>Opens the settings of the filter (two pages back).</p>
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
                    <p>Number of particle events removed and the analysis time
                    taken out, for the current sample.</p>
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
                    id="back",
                    title="Back to Main",
                    rect=(0.008, 0.012, 0.084, 0.034),
                    body="""
                    <p>Hides the window; the calibration is kept and is in
                    <b>Show Calibration Info</b>.</p>
                    """),
                dict(
                    id="toolbar",
                    title="Load Folders · Elements · Open · Save",
                    rect=(0.202, 0.011, 0.276, 0.037),
                    body="""
                    <p><b>Load Folders</b> reads the runs of the standards;
                    <b>Elements</b> opens the periodic table to add isotopes.
                    <b>Open</b> and <b>Save</b> read or write a whole
                    calibration as a file.</p>
                    """),
                dict(
                    id="checks",
                    title="Checks",
                    rect=(0.484, 0.011, 0.080, 0.037),
                    body="""
                    <p>Reviews every fit: the uncertainty of the slope,
                    whether the standards are on a line (the same as the
                    message <b>Not linear</b>), the abundance of the isotopes,
                    standards that were measured twice, the blank, and the
                    slope of the last day. The number is how many flags there
                    are.</p>
                    """),
                dict(
                    id="drift",
                    title="Drift correction",
                    rect=(0.561, 0.011, 0.095, 0.037),
                    body="""
                    <p>Corrects the standards for a sensitivity that changes,
                    with a standard that was measured more than once. The
                    signals of that standard are then shown next to each other,
                    with the drift and the signal after the correction. The
                    samples are not changed.</p>
                    """),
                dict(
                    id="warnings",
                    title="Warnings",
                    rect=(0.847, 0.011, 0.073, 0.036),
                    body="""
                    <p>The same blue buttons as in the main window: <b>Signal
                    drift</b>, <b>Spiked signal</b>, <b>Autoblanker</b> and
                    <b>Not linear</b>, for a
                    standard that is not on the line of the others. Here ¹⁹⁷Au
                    at 5 ppb is too low. The message suggests to leave it out,
                    for this isotope only, and says what changes.</p>
                    """),
                dict(
                    id="calculate",
                    title="Calculate (F5)",
                    rect=(0.917, 0.011, 0.075, 0.036),
                    body="""
                    <p>Fits every isotope, and shows the results in the third
                    tab.</p>
                    """),
                dict(
                    id="tabs",
                    title="Data Management / Manual Sensitivity / Calibration Results",
                    rect=(0.003, 0.053, 0.993, 0.035),
                    body="""
                    <p>Three steps: the data and the concentrations, slopes
                    that you type yourself if you want to, and the fits.</p>
                    """),
                dict(
                    id="samples_table",
                    title="Calibration Samples table",
                    rect=(0.022, 0.179, 0.956, 0.363),
                    body="""
                    <p>One row for each standard, one column for each isotope.
                    Type the concentrations. <code>-1</code> leaves a standard
                    out for that isotope. A dash means that the isotope was
                    not measured in this run; it is not used then. Right-click
                    for more.</p>
                    """),
                dict(
                    id="fill_buttons",
                    title="Fill Selected with -1 · Auto-Fill Concentrations",
                    rect=(0.022, 0.541, 0.212, 0.035),
                    body="""
                    <p>Leave out the selected cells, or read the
                    concentrations from the names of the samples.</p>
                    """),
                dict(
                    id="remove",
                    title="Remove Selected Samples",
                    rect=(0.841, 0.541, 0.137, 0.034),
                    body="""
                    <p>Removes every standard that has a selected cell: its
                    data, its concentrations and its points in the fits.</p>
                    """),
                dict(
                    id="plot",
                    title="Count vs Time plot",
                    rect=(0.011, 0.590, 0.979, 0.373),
                    body="""
                    <p>The signal of the standard and the isotope that you
                    click, to see whether it is stable. Right-click to leave
                    out a time range; the next calculation is without it.</p>
                    <p>The list above it switches what is shown: counts, counts
                    per second, or <b>Drift and correction</b>. That one shows
                    the runs of the standard that was measured several times
                    next to each other: the signal and its mean (blue), the
                    drift (orange) and the signal after the correction
                    (green).</p>
                    """),
            ],
        ),
        dict(
            title="Ionic Cal. — Manual",
            image="calibration_manual.png",
            intro="""
            <p>The <b>Manual Sensitivity</b> tab: use a slope that you know in
            place of the fit.</p>
            """,
            hotspots=[
                dict(
                    id="help",
                    title="What it does",
                    rect=(0.011, 0.093, 0.979, 0.041),
                    body="""
                    <p>A typed slope replaces the fit of that isotope. LOD and
                    LOQ follow it.</p>
                    """),
                dict(
                    id="glob",
                    title="Global Controls",
                    rect=(0.011, 0.138, 0.979, 0.093),
                    body="""
                    <p>Type one slope and give it to every isotope with
                    <b>Override All</b>, or only to the ones that are ticked
                    with <b>Apply to Overridden</b>.</p>
                    """),
                dict(
                    id="table",
                    title="Element Sensitivity Settings",
                    rect=(0.022, 0.276, 0.956, 0.636),
                    body="""
                    <p>Tick <b>Override</b> to use your own slope for an
                    isotope. It starts from the Simple linear fit and can be
                    changed in its row, and so can the density. Take the tick
                    away to go back to the best fit.</p>
                    """),
                dict(
                    id="export",
                    title="Export Sensitivity Settings",
                    rect=(0.839, 0.912, 0.139, 0.036),
                    body="""
                    <p>Saves the table in a file.</p>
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
                    id="isotope",
                    title="Isotope",
                    rect=(0.022, 0.133, 0.125, 0.037),
                    body="""
                    <p>Step through the isotopes with the arrows, or choose
                    one in the list.</p>
                    """),
                dict(
                    id="method",
                    title="Method",
                    rect=(0.187, 0.133, 0.133, 0.037),
                    body="""
                    <p>The fit of this isotope: <b>Force through zero</b>,
                    <b>Simple linear</b> (with an intercept), <b>Weighted</b>
                    or <b>Manual</b>. Manual shows a box for the slope, and
                    <b>Match fit</b>, which copies the slope of the simple
                    linear fit into it.</p>
                    """),
                dict(
                    id="controls",
                    title="Apply to all",
                    rect=(0.332, 0.133, 0.191, 0.037),
                    body="""
                    <p>Gives every isotope the same fit. <b>Auto (Best R²)</b>
                    takes the best one for each.</p>
                    """),
                dict(
                    id="points",
                    title="Include all",
                    rect=(0.534, 0.133, 0.187, 0.037),
                    body="""
                    <p>Uses every point again.</p>
                    """),
                dict(
                    id="plot",
                    title="Calibration plot",
                    rect=(0.022, 0.170, 0.956, 0.451),
                    body="""
                    <p>The signal over the concentration, with the line, its
                    equation and R². The bars show how much the signal
                    spreads. Click a point to leave it out or to take it back;
                    a point that is left out is a cross. An orange ring marks
                    a point that is not on the line of the others.</p>
                    """),
                dict(
                    id="filter",
                    title="Filter Results",
                    rect=(0.022, 0.676, 0.175, 0.036),
                    body="""
                    <p>Shows only some of the fits.</p>
                    """),
                dict(
                    id="export",
                    title="Export Results",
                    rect=(0.885, 0.676, 0.093, 0.036),
                    body="""
                    <p>Saves the table in a file.</p>
                    """),
                dict(
                    id="results_table",
                    title="Calibration Results table",
                    rect=(0.022, 0.712, 0.956, 0.236),
                    body="""
                    <p>For each isotope and fit: the slope, the intercept,
                    BEC, R², density, LOD and LOQ. The fit that is used is
                    highlighted.</p>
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
                    title="Method",
                    rect=(0.276, 0.016, 0.126, 0.055),
                    body="""
                    <p><b>Liquid weight</b>, <b>Mass based</b> or <b>Number
                    based</b>. Each has its own page in this guide. What you
                    did in one method stays when you look at another.</p>
                    """),
                dict(
                    id="flow_rate",
                    title="Sample flow rate",
                    rect=(0.489, 0.016, 0.137, 0.055),
                    body="""
                    <p>Type how much sample the pump takes up, if you know it.
                    The app then shows the transport efficiency: transport
                    rate ÷ sample flow rate.</p>
                    """),
                dict(
                    id="step1",
                    title="1 · Enter Measurements",
                    rect=(0.027, 0.237, 0.940, 0.392),
                    body="""
                    <p>Weigh the sample and the waste container before and
                    after a run. Choose the units, then type the mass of the
                    sample at the start and at the end, the mass that the
                    waste got, and the time.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Calculate Transport Rate",
                    rect=(0.027, 0.644, 0.940, 0.303),
                    body="""
                    <p>The rate is worked out while you type: (start − end −
                    waste) / time. <b>Calculate Transport Rate</b> keeps it as
                    the result of this method.</p>
                    """),
                dict(
                    id="known_rate",
                    title="Or enter known rate (Submit Direct)",
                    rect=(0.126, 0.869, 0.214, 0.055),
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
                    id="method_select",
                    title="Method",
                    rect=(0.257, 0.004, 0.117, 0.012),
                    body="""
                    <p>Change the method here. What you did in the others
                    stays.</p>
                    """),
                dict(
                    id="warnings",
                    title="Warnings",
                    rect=(0.919, 0.004, 0.073, 0.012),
                    body="""
                    <p>The same blue buttons as in the main window, for the
                    method that is shown: <b>Signal drift</b>, <b>Spiked
                    signal</b>, <b>Autoblanker</b> and <b>Not linear</b>.</p>
                    """),
                dict(
                    id="step1",
                    title="1 · Sample Data",
                    rect=(0.020, 0.025, 0.960, 0.015),
                    body="""
                    <p><b>Select Particle Folders</b> — load acquisitions of
                    the reference particle standard; each folder is one
                    measurement.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Element Selection",
                    rect=(0.020, 0.040, 0.960, 0.015),
                    body="""
                    <p>Open the periodic table and pick the element of the
                    reference particles (right-click for a specific
                    isotope).</p>
                    """),
                dict(
                    id="step3",
                    title="3 · Detection Parameters",
                    rect=(0.020, 0.055, 0.960, 0.135),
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
                    rect=(0.028, 0.171, 0.160, 0.015),
                    body="""
                    <p>Finds the particles in every sample. Their mean counts
                    are the points of the particle line.</p>
                    """),
                dict(
                    id="signal_viz",
                    title="Signal Visualization",
                    rect=(0.020, 0.190, 0.960, 0.200),
                    body="""
                    <p>The signal of the chosen sample with its background,
                    threshold and particles. Click a row of the table above to
                    change the sample. Right-click to leave out a time
                    range.</p>
                    """),
                dict(
                    id="results",
                    title="4 · Detection Results",
                    rect=(0.020, 0.391, 0.960, 0.125),
                    body="""
                    <p>Every particle that was found. Click a row to zoom in
                    on it. <b>Export Data to CSV</b> saves the table.</p>
                    """),
                dict(
                    id="files",
                    title="File Information",
                    rect=(0.599, 0.405, 0.373, 0.106),
                    body="""
                    <p>The diameter and the density of the particles in each
                    file; the diameter is read from the name when it is there.
                    Files with the same diameter make one point (mean ± SD).
                    Type <code>-1</code> as the diameter to leave a file
                    out.</p>
                    """),
                dict(
                    id="ionic",
                    title="5 · Ionic Calibration",
                    rect=(0.020, 0.516, 0.960, 0.221),
                    body="""
                    <p>Load the dissolved standards of the same element, type
                    their concentrations in the unit of the Settings or use
                    <b>Auto-Fill</b>, and click
                    <b>Calculate Calibration</b>. Click a point to leave it
                    out. An orange ring marks a point that is not on the line
                    of the others.</p>
                    """),
                dict(
                    id="analysis",
                    title="6 · Mass Analysis & Transport Rate",
                    rect=(0.020, 0.737, 0.960, 0.245),
                    body="""
                    <p><b>Calculate Mass and Regression</b> draws the counts
                    of the particles over their mass. <b>Calculate Transport
                    Rate</b> divides the slope of the standards by this one.
                    The histogram shows the sizes that follow from it: they
                    should agree with the certified ones.</p>
                    """),
                dict(
                    id="tiles",
                    title="Results",
                    rect=(0.028, 0.950, 0.944, 0.027),
                    body="""
                    <p>The transport rate, the efficiency when the sample flow
                    rate is known, both slopes, and the R² of the
                    standards.</p>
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
                    id="method_select",
                    title="Method",
                    rect=(0.257, 0.006, 0.117, 0.022),
                    body="""
                    <p>Change the method here. What you did in the others
                    stays.</p>
                    """),
                dict(
                    id="step1",
                    title="1 · Sample Data",
                    rect=(0.020, 0.047, 0.960, 0.027),
                    body="""
                    <p><b>Select Sample Folders</b> — each folder is one run
                    of the particles with a known number concentration. Click
                    the title of a step to open or close it.</p>
                    """),
                dict(
                    id="step2",
                    title="2 · Element Selection",
                    rect=(0.020, 0.074, 0.960, 0.027),
                    body="""
                    <p>Pick the element of the reference particles from the
                    periodic table.</p>
                    """),
                dict(
                    id="step3",
                    title="3 · Detection Parameters",
                    rect=(0.020, 0.101, 0.960, 0.190),
                    body="""
                    <p>Same per-sample detection setup as the mass-based page;
                    click a row to preview its signal.</p>
                    """),
                dict(
                    id="detect",
                    title="Detect Particles for All Samples",
                    rect=(0.028, 0.255, 0.160, 0.027),
                    body="""
                    <p>Counts the particles in every run. The transport rate
                    follows from this number, and from how many there should
                    be.</p>
                    """),
                dict(
                    id="signal_viz",
                    title="Signal Visualization",
                    rect=(0.020, 0.291, 0.960, 0.368),
                    body="""
                    <p>The signal of the chosen sample with its background,
                    threshold and particles.</p>
                    """),
                dict(
                    id="detection_results",
                    title="Detection Results",
                    rect=(0.028, 0.685, 0.427, 0.251),
                    body="""
                    <p>Every particle that was found. Click a row to zoom in
                    on it.</p>
                    """),
                dict(
                    id="calibration",
                    title="Transport Rate Calibration",
                    rect=(0.465, 0.685, 0.507, 0.113),
                    body="""
                    <p>For each run: the number of particles, their diameter,
                    the mass concentration of the sample, the time and the
                    density. Type the values of your standard, untick
                    <b>Use</b> to leave a run out, and click <b>Calculate
                    Transport Rates</b>. <b>Auto-fill from Detection</b> takes
                    the number of particles and the time from the detection
                    again.</p>
                    """),
                dict(
                    id="results",
                    title="Result of each run",
                    rect=(0.465, 0.825, 0.507, 0.083),
                    body="""
                    <p>The transport rate, the particles per mL that there
                    should be, and the mass and volume of one particle.</p>
                    """),
                dict(
                    id="tiles",
                    title="Average",
                    rect=(0.465, 0.908, 0.507, 0.050),
                    body="""
                    <p>The average is the result of this method. The spread
                    shows how well the runs agree.</p>
                    """),
            ],
        ),
        dict(
            title="Calibration Info",
            image="calibration_info.png",
            intro="""
            <p><b>Show Calibration Info</b> in the sidebar: the transport
            rate, the sensitivities and the detection limits on one page.</p>
            """,
            hotspots=[
                dict(
                    id="rates",
                    title="Transport rate",
                    rect=(0.023, 0.110, 0.257, 0.104),
                    body="""
                    <p>The three methods with their rate, and their efficiency
                    when the sample flow rate is known. <b>Tick the ones to
                    use</b>; you can use one or several.</p>
                    """),
                dict(
                    id="mean",
                    title="Mean transport rate",
                    rect=(0.763, 0.110, 0.214, 0.065),
                    body="""
                    <p>The mean of the ticked methods. Concentrations, masses
                    and diameters use it.</p>
                    """),
                dict(
                    id="search",
                    title="Show / Search",
                    rect=(0.728, 0.253, 0.248, 0.047),
                    body="""
                    <p>All isotopes, only the ones with a low R², or only the
                    ones without a calibration. Click the title of a column to
                    sort.</p>
                    """),
                dict(
                    id="fit",
                    title="Calibration of each isotope",
                    rect=(0.023, 0.303, 0.577, 0.613),
                    body="""
                    <p>The fit, its R², slope, BEC, LOD and LOQ, and the
                    density. The point is green for a good or acceptable fit
                    (R² from 0.95), orange for a fair one (from 0.8) and red
                    below.</p>
                    """),
                dict(
                    id="limits",
                    title="Detection limits",
                    rect=(0.596, 0.303, 0.381, 0.613),
                    body="""
                    <p>For the sample that is open in the main window: the
                    <b>threshold</b>, <b>LOD_MDL</b> (threshold minus
                    background), the smallest mass that is detected and
                    quantified (<b>MDL</b>, <b>MQL</b>), and the same as a
                    diameter (<b>SDL</b>, <b>SQL</b>).</p>
                    """),
                dict(
                    id="export",
                    title="Export",
                    rect=(0.012, 0.939, 0.060, 0.046),
                    body="""
                    <p>Saves both tables in one CSV file.</p>
                    """),
            ],
        ),
        dict(
            title="Mass Fractions",
            image="mass_fraction.png",
            intro="""
            <p>Tools → Mass Fraction Calculator: the compound of each element,
            so that the mass and the diameter of the particles are right.</p>
            """,
            hotspots=[
                dict(
                    id="sample_panel",
                    title="Samples",
                    rect=(0.013, 0.099, 0.194, 0.771),
                    body="""
                    <p>The samples that get these compounds. With all of them
                    ticked, samples that you add later get them too.</p>
                    """),
                dict(
                    id="formula",
                    title="Compound",
                    rect=(0.265, 0.106, 0.148, 0.754),
                    body="""
                    <p>Type the formula, such as <i>TiO2</i> for Ti, or choose
                    one from the list. Without a compound the element is
                    pure.</p>
                    """),
                dict(
                    id="values",
                    title="Mass fraction",
                    rect=(0.409, 0.106, 0.177, 0.754),
                    body="""
                    <p>The part of the compound that is the element: 0.5993
                    for Ti in TiO2. A total mass is the mass of the element
                    divided by it.</p>
                    """),
                dict(
                    id="density",
                    title="Density",
                    rect=(0.582, 0.106, 0.205, 0.754),
                    body="""
                    <p>From the database when the compound is there. Type your
                    own value to replace it; it is used for the diameters. The
                    density of the pure element is beside it.</p>
                    """),
                dict(
                    id="structure",
                    title="Structure",
                    rect=(0.782, 0.106, 0.062, 0.754),
                    body="""
                    <p><b>Open</b> shows the crystal of the compound in your
                    browser.</p>
                    """),
                dict(
                    id="note",
                    title="What Apply will do",
                    rect=(0.013, 0.876, 0.974, 0.056),
                    body="""
                    <p>Says which samples will change, or which formula to
                    correct first: it must be a formula and have the element
                    in it.</p>
                    """),
                dict(
                    id="reset",
                    title="All pure elements",
                    rect=(0.013, 0.937, 0.101, 0.047),
                    body="""
                    <p>Takes every compound away.</p>
                    """),
                dict(
                    id="load",
                    title="Database",
                    rect=(0.115, 0.937, 0.145, 0.047),
                    body="""
                    <p>How many compounds the app knows. When it cannot be
                    read, a button to choose the file is here.</p>
                    """),
                dict(
                    id="apply",
                    title="Cancel / Apply",
                    rect=(0.844, 0.937, 0.143, 0.047),
                    body="""
                    <p><b>Apply</b> uses the compounds for the ticked samples.
                    The project keeps them.</p>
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
                    rect=(0.036, 0.087, 0.808, 0.834),
                    body="""
                    <p>Each sample has a dilution (<i>100</i>, <i>100x</i> or
                    <i>1:100</i>); particles/mL = measured value ×
                    dilution.</p>
                    <p><b>Several at once:</b> click, Shift-click or
                    ⌘/Ctrl-click rows to highlight them. A bar appears under
                    the list: type a dilution and <b>Apply</b>, or <b>From
                    Names</b>. Right-click → <b>Fill Down</b> copies a
                    dilution to the rows below.</p>
                    """),
                dict(
                    id="autofill",
                    title="From the name",
                    rect=(0.842, 0.087, 0.119, 0.804),
                    body="""
                    <p>The dilution was read from the name of the sample, such
                    as <i>100000x</i>. Type another one to replace it.</p>
                    """),
                dict(
                    id="save",
                    title="Save / Cancel",
                    rect=(0.613, 0.923, 0.375, 0.062),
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
                    rect=(0.150, 0.050, 0.834, 0.503),
                    body="""
                    <p>If your samples were diluted, enter the dilution of
                    each one under Tools → Dilution Factor. The figures then
                    update by themselves.</p>
                    """),
                dict(
                    id="hide",
                    title="Don't show this message again",
                    rect=(0.150, 0.553, 0.410, 0.137),
                    body="""
                    <p>Tick it to never see this question again.</p>
                    """),
                dict(
                    id="buttons",
                    title="Later / Open Dilution Factor",
                    rect=(0.558, 0.733, 0.426, 0.217),
                    body="""
                    <p><b>Open Dilution Factor</b> opens the window;
                    <b>Later</b> shows where it is in the menu.</p>
                    """),
            ],
        ),
        dict(
            title="Isobaric Correction",
            image="isobaric_correction.png",
            intro="""
            <p>Tools → Isobaric Correction: takes away the signal of another
            element that has the same mass, before the detection.</p>
            """,
            hotspots=[
                dict(
                    id="ticks",
                    title="Isotopes to correct",
                    rect=(0.022, 0.106, 0.115, 0.814),
                    body="""
                    <p>Every chosen isotope that shares its mass with another
                    element. Take its tick away to leave it as it was
                    measured.</p>
                    """),
                dict(
                    id="analyte_table",
                    title="Equation and state",
                    rect=(0.131, 0.106, 0.317, 0.814),
                    body="""
                    <p><b>ready</b> — every mass of the equation is there.
                    <b>needs ⁴⁴Ca</b> — the equation uses a mass that is not
                    chosen or was not measured, so this isotope is not
                    corrected. When it was measured, a button under the
                    equation adds it.</p>
                    """),
                dict(
                    id="plot",
                    title="Measured and corrected",
                    rect=(0.472, 0.114, 0.498, 0.714),
                    body="""
                    <p>The signal of the isotope before and after the
                    correction, in the sample you choose here. Nothing is
                    changed yet.</p>
                    """),
                dict(
                    id="equation",
                    title="Equation",
                    rect=(0.472, 0.831, 0.498, 0.080),
                    body="""
                    <p><code>raw</code> is the measured signal, and
                    <code>Sn118</code> is the signal of ¹¹⁸Sn. So <code>raw -
                    0.014038*Sn118</code> takes the ¹¹⁵Sn away from ¹¹⁵In. You
                    can write your own equation with + − × ÷, parentheses,
                    log, sqrt, exp and abs; <b>Back to default</b> takes it
                    away. A corrected signal is never below zero.</p>
                    """),
                dict(
                    id="masses",
                    title="Isotope Masses",
                    rect=(0.016, 0.936, 0.125, 0.047),
                    body="""
                    <p>Shows which measured mass each isotope uses.</p>
                    """),
                dict(
                    id="apply",
                    title="Apply / Take back",
                    rect=(0.448, 0.936, 0.536, 0.049),
                    body="""
                    <p>For this sample or for all samples. <b>Apply</b> uses
                    the corrected signals; a second Apply starts from the
                    measured signals again, so nothing is corrected twice.
                    <b>Take back</b> uses the measured signals again. Then
                    detect the peaks of these samples again.</p>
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
                    rect=(0.000, 0.000, 0.127, 0.044),
                    body="""
                    <p>Filters the node palette by name.</p>
                    """),
                dict(
                    id="data_processing",
                    title="Data Processing nodes",
                    rect=(0.004, 0.042, 0.113, 0.229),
                    body="""
                    <p><b>Single Sample</b> and <b>Multiple Sample</b> feed
                    particle results into the workflow; <b>Batch Windows</b>
                    pulls results from other open windows; <b>Particle
                    Filter</b> filters particles by composition, element count
                    or signal threshold before visualization; <b>Particle
                    Classifier</b> sorts particles into named groups with
                    rules you write per sample (still in development: most
                    plots draw the particles as if no classifier were
                    attached).</p>
                    """),
                dict(
                    id="visualization",
                    title="Visualization nodes",
                    rect=(0.004, 0.269, 0.113, 0.668),
                    body="""
                    <p>Connect a sample node to any of these: Histogram,
                    Element Bar Chart, Box Plot, Correlation, Pie Chart,
                    Composition, Heatmap, Molar Ratio, Isotopic Ratio, Ternary
                    Plot, Single / Multiple, Clustering, Corr. Matrix,
                    Concentration, Network and Figure Builder. <b>AI &amp;
                    Analytics</b> below has the <b>AI Data Assistant</b>, a
                    chat that answers questions about the particles by writing
                    and running analysis code on them. Its conversations are
                    saved with the project, and <b>→ Figure Builder</b> above a
                    figure puts it on a page of the Figure Builder, where its
                    colours, names, lines, axes and texts can be
                    changed. It is drawn there from your samples, and follows
                    them when you change them. The figure "Made by
                    IsotopeTrack" becomes a usual panel when that shows the
                    same numbers. Any other figure keeps the Python code of
                    the AI, which you can read and change under
                    <b>Data → Python</b>.</p>
                    <p><b>Every figure of the AI is checked.</b> IsotopeTrack
                    reads what is drawn on it, works it out again from the
                    particles with its own script, and shows its own figure
                    beside it. <b>Checked: the same</b> means that the numbers
                    on the figure are right, not that what the AI writes about
                    them is. <b>Not the same</b> says what is different, such
                    as particles that the AI left out or names that are mixed
                    up; the AI is then asked once to correct it. When the AI
                    shows only a part of the particles, the line says which.
                    <b>Not checked</b> is for a figure that IsotopeTrack
                    cannot work out again.</p>
                    <p><b>Clustering</b> puts particles with about the same
                    elements together. Its table shows what each group is made
                    of, how common it is in every sample, and which sample is
                    different. A group is named after the elements that at
                    least half of its particles have; it can be renamed or
                    joined with another one. The node also has an output:
                    each cluster is
                    then a sample for every node connected to it, with the
                    real samples of its particles as replicates. <b>Isotopic
                    Ratio</b> holds the mass-bias correction for the isotope
                    ratios of the whole canvas.</p>
                    """),
                dict(
                    id="hide_list",
                    title="Show or hide the list",
                    rect=(0.137, 0.009, 0.021, 0.036),
                    body="""
                    <p>Gives the canvas more room. The edge of the list can be
                    moved with the mouse too.</p>
                    """),
                dict(
                    id="canvas",
                    title="Canvas",
                    rect=(0.127, 0.052, 0.873, 0.922),
                    body="""
                    <p>Drop nodes here, and drag from the dot of one node to
                    the dot of another to connect them. Double-click a node to
                    set it up or to open its figure. <b>Ctrl+C</b> duplicates
                    a node, <b>Del</b> deletes it, <b>Ctrl+Z</b> undoes,
                    <b>Ctrl+L</b> arranges (⌘ on macOS). Right-click for a
                    menu, also to add a note.</p>
                    """),
                dict(
                    id="zoom",
                    title="Zoom / Fit",
                    rect=(0.656, 0.000, 0.109, 0.058),
                    body="""
                    <p>Zoom out and in, or <b>Fit</b> to see every node. You
                    can also pinch, or scroll with ⌘/Ctrl.</p>
                    """),
                dict(
                    id="arrange",
                    title="Arrange",
                    rect=(0.764, 0.008, 0.062, 0.038),
                    body="""
                    <p>Puts the nodes in columns, from the samples to the
                    figures. <b>Ctrl+Z</b> puts them back.</p>
                    """),
                dict(
                    id="insights",
                    title="Insights",
                    rect=(0.831, 0.008, 0.059, 0.038),
                    body="""
                    <p>Opens a panel that searches your samples by itself and
                    lists what stands out: correlations, fixed ratios,
                    interferences, isotope ratios, rare particles, changes
                    over time and differences between groups. See the Insights
                    page.</p>
                    """),
                dict(
                    id="clear_close",
                    title="Clear All / Close",
                    rect=(0.889, 0.011, 0.102, 0.034),
                    body="""
                    <p><b>Clear All</b> empties the canvas; <b>Close</b>
                    returns to the main window (the workflow is kept with the
                    project).</p>
                    """),
            ],
        ),
        dict(
            title="Nodes & Connections",
            image="Canvas_results_2.png",
            intro="""
            <p>Two branches: one sample with its histogram, and several
            samples that go through a filter to two figures.</p>
            """,
            hotspots=[
                dict(
                    id="sample_node",
                    title="Sample node",
                    rect=(0.368, 0.369, 0.111, 0.160),
                    body="""
                    <p>Double-click it to choose the sample. The green
                    <b>✓</b> means that this is done, a red <b>!</b> that it
                    is not. The gray number is the one that Insights uses for
                    this node. Data comes in at the dot on the left, for
                    example from Batch Windows, and goes out at the dot on the
                    right.</p>
                    """),
                dict(
                    id="histogram_node",
                    title="Visualization node",
                    rect=(0.563, 0.369, 0.111, 0.160),
                    body="""
                    <p>Double-click it to open its figure; every double-click
                    opens one more, with its own settings. The number says how
                    many it has.</p>
                    """),
                dict(
                    id="status",
                    title="Selection status",
                    rect=(0.935, 0.968, 0.059, 0.032),
                    body="""
                    <p>Shows how many nodes are selected; selected nodes can
                    be deleted (Del) or duplicated (Ctrl+C).</p>
                    """),
                dict(
                    id="link",
                    title="Connection",
                    rect=(0.442, 0.425, 0.159, 0.026),
                    body="""
                    <p>Drag from the right dot of a node to the left dot of
                    the next one. The dots light up where a connection can be
                    made. The small moving points show the direction. Click a
                    line and press <b>Del</b> to remove it.</p>
                    """),
                dict(
                    id="filter_node",
                    title="Particle Filter",
                    rect=(0.518, 0.546, 0.111, 0.160),
                    body="""
                    <p>Between the samples and the figures: only the particles
                    that pass go on. One node can feed several figures, such
                    as this heatmap and bar chart.</p>
                    """),
            ],
        ),
        dict(
            title="Insights",
            image="insights.png",
            intro="""
            <p>The <b>✦ Insights</b> button opens a panel beside the canvas
            that searches your samples and elements by itself and lists what
            stands out. It searches again when the samples or their groups
            change.</p>
            """,
            hotspots=[
                dict(
                    id="ins_header",
                    title="Findings",
                    rect=(0.029, 0.012, 0.171, 0.054),
                    body="""
                    <p>How many findings are listed.</p>
                    """),
                dict(
                    id="ins_refresh",
                    title="Search again",
                    rect=(0.892, 0.012, 0.089, 0.046),
                    body="""
                    <p>Runs the whole search again from scratch.</p>
                    """),
                dict(
                    id="ins_scope",
                    title="What was searched",
                    rect=(0.029, 0.066, 0.953, 0.073),
                    body="""
                    <p>The samples, particles and elements searched, and the
                    replicate groups found — from your sample nodes' groups,
                    or from names such as <i>_1, _2, _3</i>; a date and time
                    behind the name do not matter. Replicates are
                    compared as groups, never against each other.</p>
                    <p>Samples with <i>blank</i>, <i>blk</i> or <i>MQ</i> in
                    their name are not searched, because everything differs
                    from a blank. They are named here.</p>
                    <p>Long sample names are written shorter in the cards and
                    figures. <b>Shorten long sample names</b> in the settings
                    of a Figure Builder page brings the whole names back.</p>
                    """),
                dict(
                    id="ins_node",
                    title="Node",
                    rect=(0.029, 0.139, 0.237, 0.045),
                    body="""
                    <p>Search everything, or only what is in one numbered
                    node. For a <b>Clustering</b> node its clusters are the
                    groups; a card then also shows how they were made.</p>
                    """),
                dict(
                    id="ins_types",
                    title="Showing: plot types",
                    rect=(0.266, 0.139, 0.429, 0.045),
                    body="""
                    <p>Choose which kinds of plot to search for. Findings are
                    listed under headings: Data quality, Clusters,
                    Whole samples, Interferences, Isotope ratios, Differences between groups,
                    Series of samples, Runs, Fixed ratios and
                    co-occurrence, Correlations, Composition, Particle types,
                    and Amounts and rare particles.</p>
                    """),
                dict(
                    id="ins_focus",
                    title="Element",
                    rect=(0.695, 0.139, 0.287, 0.045),
                    body="""
                    <p>Keep only the findings about one element.</p>
                    """),
                dict(
                    id="ins_heading",
                    title="Headings",
                    rect=(0.013, 0.195, 0.958, 0.100),
                    body="""
                    <p>Click a heading to fold its findings or to open them
                    again. The number says how many there are; it is orange
                    when they question the data.</p>
                    """),
                dict(
                    id="ins_card",
                    title="A finding",
                    rect=(0.013, 0.297, 0.958, 0.308),
                    body="""
                    <p>Each card says what was found, explains it with its
                    numbers, and lists the samples. The tiles are its isotopes,
                    in the colours of the periodic table. The dots give its
                    strength: <b>Strong</b>, <b>Moderate</b> or
                    <b>Weak</b>.</p>
                    """),
                dict(
                    id="ins_details",
                    title="Details",
                    rect=(0.047, 0.550, 0.155, 0.041),
                    body="""
                    <p>The method and all statistics of this finding.</p>
                    """),
                dict(
                    id="ins_add",
                    title="+ plot",
                    rect=(0.368, 0.550, 0.274, 0.041),
                    body="""
                    <p>Builds the plot on the canvas and connects it to your
                    sample node.</p>
                    """),
                dict(
                    id="ins_figure",
                    title="Explained figure",
                    rect=(0.639, 0.550, 0.297, 0.041),
                    body="""
                    <p>Builds a short figure in the Figure Builder that shows
                    the finding, with its conclusion written below. Behind a
                    <b>Clustering</b> node, <b>Layouts → Story of the
                    groups</b> in the Figure Builder makes such a page for all
                    groups or for one.</p>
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
                    rect=(0.012, 0.018, 0.977, 0.078),
                    body="""
                    <p>Check one sample for individual analysis, or several to
                    <b>sum/combine</b> them into one dataset.</p>
                    """),
                dict(
                    id="samples",
                    title="Samples panel",
                    rect=(0.012, 0.104, 0.635, 0.679),
                    body="""
                    <p>Search and tick the sample. Each one shows its number
                    of particles; the blue box below says what will be
                    used.</p>
                    """),
                dict(
                    id="steps",
                    title="◀ ▶",
                    rect=(0.550, 0.133, 0.096, 0.332),
                    body="""
                    <p>Go through the samples one by one, or through the
                    highlighted ones (click, Shift-click, ⌘/Ctrl-click). The
                    connected figures follow at once. <b>Cancel</b> goes back
                    to where you started.</p>
                    """),
                dict(
                    id="dilution",
                    title="Dilution",
                    rect=(0.482, 0.192, 0.079, 0.590),
                    body="""
                    <p>The dilution of the sample from Tools → Dilution Factor
                    or from its name. One that you type here is for this node
                    only.</p>
                    """),
                dict(
                    id="isotopes",
                    title="Isotopes panel",
                    rect=(0.649, 0.104, 0.339, 0.726),
                    body="""
                    <p>The isotopes that the figures get. Click them one by
                    one, or use <b>Select All</b> and <b>Clear</b>.</p>
                    """),
                dict(
                    id="ok",
                    title="OK / Cancel",
                    rect=(0.756, 0.928, 0.232, 0.054),
                    body="""
                    <p><b>OK</b> uses the choice, and the connected figures
                    follow.</p>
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
                    rect=(0.010, 0.017, 0.980, 0.074),
                    body="""
                    <p>Check the samples to include. Give the same
                    <b>Group</b> name to samples that should be combined;
                    leave the group blank for individual analysis.</p>
                    """),
                dict(
                    id="samples",
                    title="Samples panel",
                    rect=(0.010, 0.099, 0.701, 0.657),
                    body="""
                    <p>Search and tick the samples. The blue box below says
                    which groups and samples will be used.</p>
                    """),
                dict(
                    id="group_controls",
                    title="Group name / Group",
                    rect=(0.516, 0.126, 0.195, 0.054),
                    body="""
                    <p>Click rows to highlight them (Shift for a range, ⌘/Ctrl
                    to add one, ⌘/Ctrl+A for all) and press <b>Group</b> — or
                    use the bar under the list or a right-click to Include,
                    Exclude, Group or Ungroup them all at once. With the name
                    field empty, the name they share is used. Each group gets
                    a colour tag.</p>
                    """),
                dict(
                    id="group_fields",
                    title="Per-sample Group fields",
                    rect=(0.599, 0.199, 0.097, 0.539),
                    body="""
                    <p>Each sample's group can also be typed directly —
                    replicates given the same name are merged in the
                    visualizations. The dilution before it comes from Tools →
                    Dilution Factor; one typed here is used by this node only,
                    until the sample's dilution is changed there. Grouped
                    samples each count with their own dilution.</p>
                    """),
                dict(
                    id="group_buttons",
                    title="Clear Groups / Auto-Group",
                    rect=(0.152, 0.755, 0.175, 0.045),
                    body="""
                    <p><b>Auto-Group</b> derives groups from sample names
                    (e.g. replicates <i>_1, _2, _3</i>); <b>Clear Groups</b>
                    empties all assignments.</p>
                    """),
                dict(
                    id="isotopes",
                    title="Isotopes panel",
                    rect=(0.713, 0.099, 0.277, 0.701),
                    body="""
                    <p>Same as the single-sample node: restrict which isotopes
                    flow into the connected visualizations.</p>
                    """),
                dict(
                    id="ok",
                    title="OK / Cancel",
                    rect=(0.790, 0.932, 0.200, 0.051),
                    body="""
                    <p><b>OK</b> uses the choice, and the connected figures
                    follow.</p>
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
                    rect=(0.032, 0.112, 0.936, 0.047),
                    body="""
                    <p>Each open window appears with its project name and the
                    size of its results (samples and particles). Tick the
                    windows to include and connect the node to a Sample
                    node.</p>
                    """),
                dict(
                    id="buttons",
                    title="OK / Cancel",
                    rect=(0.692, 0.907, 0.289, 0.065),
                    body="""
                    <p><b>OK</b> makes the selected windows' results available
                    downstream.</p>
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
                    rect=(0.011, 0.014, 0.309, 0.848),
                    body="""
                    <p>Samples arriving from the upstream node, with their
                    particle counts. Tick = include in the output; click =
                    edit that sample's filter, shown on the right. Connect and
                    configure a sample node first. <b>Group for single samples
                    only</b> merges single samples that share a name.</p>
                    """),
                dict(
                    id="apply_all",
                    title="Deselect all samples · Apply to selected samples",
                    rect=(0.683, 0.014, 0.306, 0.035),
                    body="""
                    <p><b>Apply to selected samples</b> copies the filter on
                    screen to every ticked sample. The other button ticks or
                    unticks them all.</p>
                    """),
                dict(
                    id="composition",
                    title="Isotopic Composition",
                    rect=(0.324, 0.094, 0.650, 0.421),
                    body="""
                    <p>Keep particles by their make-up: pick isotope chips and
                    a <b>match mode</b> — <b>AND</b> (contains all selected),
                    <b>OR</b> (at least one), <b>EXACT</b> (only the selected,
                    no others), or their opposites <b>NOT(AND)</b>,
                    <b>NOT(OR)</b> and <b>NOT(EXACT)</b>.</p>
                    """),
                dict(
                    id="threshold",
                    title="Per-isotope signal threshold",
                    rect=(0.342, 0.301, 0.616, 0.193),
                    body="""
                    <p>Minimum value for an isotope to count as present, in
                    counts or in mass (fg), so near-zero detections are
                    ignored. Set per selected isotope; leave 0 for no
                    threshold.</p>
                    """),
                dict(
                    id="count",
                    title="Isotopic Count",
                    rect=(0.324, 0.517, 0.650, 0.096),
                    body="""
                    <p>Keep particles with <b>exactly</b>, <b>at least</b> or
                    <b>at most</b> N detected isotopes — e.g. only
                    multi-element particles with at least 2.</p>
                    """),
                dict(
                    id="particle_data",
                    title="Particle Data",
                    rect=(0.324, 0.615, 0.650, 0.247),
                    body="""
                    <p>Keep particles by their <b>Mass</b> (fg) or
                    <b>Counts</b>: at least, at most or between two
                    values.</p>
                    """),
                dict(
                    id="passed",
                    title="Particles that pass",
                    rect=(0.011, 0.866, 0.977, 0.076),
                    body="""
                    <p>How many particles are left, in all and for each
                    sample. It follows every change.</p>
                    """),
            ],
        ),
        dict(
            title="Histogram Window",
            image="histogram.png",
            intro="""
            <p>Double-click a Histogram node to open its figure — here the
            counts of Ag and Au in Ag@Au particles. It is ready to use: a
            logarithmic axis with 10 bins per decade, a range that fits the
            data, and the detection limit of each isotope. All figures have
            these four buttons.</p>
            """,
            hotspots=[
                dict(
                    id="info",
                    title="What is shown",
                    rect=(0.002, 0.004, 0.995, 0.028),
                    body="""
                    <p>How many isotopes and values the figure has.</p>
                    """),
                dict(
                    id="plot",
                    title="Histogram plot",
                    rect=(0.002, 0.032, 0.995, 0.921),
                    body="""
                    <p>One colour for each isotope. The dashed lines are the
                    detection limits, with their value. The legend can be
                    moved with the mouse; click an entry to hide or show that
                    isotope. Zoom and move with the mouse. Right-click for
                    quick switches (curve, statistics, mean and median
                    lines…), the way to write the isotopes, the zoom mode, the
                    export of one plot, and <b>Copy figure</b>.</p>
                    """),
                dict(
                    id="format_btn",
                    title="Plot format settings",
                    rect=(0.002, 0.955, 0.249, 0.041),
                    body="""
                    <p>How the figure looks: text, colours, frame, grid and
                    lines (next page).</p>
                    """),
                dict(
                    id="quantities_btn",
                    title="Configure plot quantities",
                    rect=(0.252, 0.955, 0.248, 0.041),
                    body="""
                    <p>What the figure shows: the data, groups of elements,
                    the bins, the curve, detection limits and axes (two pages
                    ahead).</p>
                    """),
                dict(
                    id="reset_btn",
                    title="Reset layout",
                    rect=(0.500, 0.955, 0.249, 0.041),
                    body="""
                    <p>Shows everything again after zooming or moving.</p>
                    """),
                dict(
                    id="export_btn",
                    title="Export figure",
                    rect=(0.749, 0.955, 0.248, 0.041),
                    body="""
                    <p>Saves the figure as a picture (PNG, SVG or PDF), or its
                    values as a table (see the Export Figure page).</p>
                    """),
            ],
        ),
        dict(
            title="Figure Settings",
            image="plot_settings.png",
            intro="""
            <p>How a figure looks. The other figures have the same boxes, with
            a few of their own.</p>
            """,
            hotspots=[
                dict(
                    id="g0",
                    title="Font Settings",
                    rect=(0.032, 0.019, 0.936, 0.174),
                    body="""
                    <p>Font, size, bold or italic, and colour of all
                    texts.</p>
                    """),
                dict(
                    id="g1",
                    title="Plot Options",
                    rect=(0.032, 0.193, 0.936, 0.220),
                    body="""
                    <p><b>Isotope Label</b> is how isotopes are written:
                    <i>Symbol</i> (Fe), <i>Mass + Symbol</i> (56Fe) or
                    <i>Atomic Notation</i> (⁵⁶Fe). Then the opacity of the
                    bars, the colour of the curve, values on the bars, the
                    frame, and whether the ticks are inside.</p>
                    """),
                dict(
                    id="g2",
                    title="Grid & Background",
                    rect=(0.032, 0.413, 0.936, 0.162),
                    body="""
                    <p>Colour of the background, and the lines of the
                    grid.</p>
                    """),
                dict(
                    id="g3",
                    title="Statistical Overlays",
                    rect=(0.032, 0.575, 0.936, 0.235),
                    body="""
                    <p>Lines at the <b>median</b>, the <b>mean</b> and the
                    <b>mode</b>, each with its colour, style and width, and a
                    <b>shaded region</b>: mean ± 1 or 2 SD, median ± IQR,
                    P5–P95 or P1–P99.</p>
                    """),
                dict(
                    id="g4",
                    title="Isotopes",
                    rect=(0.032, 0.810, 0.936, 0.133),
                    body="""
                    <p>Another name for the legend, e.g. <i>Fe (as Fe₂O₃)</i>,
                    and the colour of each isotope.</p>
                    """),
                dict(
                    id="buttons",
                    title="Apply / Done / Cancel",
                    rect=(0.623, 0.954, 0.362, 0.037),
                    body="""
                    <p><b>Apply</b> draws the figure and keeps the window
                    open; <b>Done</b> draws it and closes; <b>Cancel</b>
                    changes nothing.</p>
                    """),
            ],
        ),
        dict(
            title="Plot Quantities",
            image="configuration_settings.png",
            intro="""
            <p>What the histogram shows. The other figures have their own
            version of this window.</p>
            """,
            hotspots=[
                dict(
                    id="g0",
                    title="Classifier Groups",
                    rect=(0.030, 0.013, 0.940, 0.048),
                    body="""
                    <p>With a Particle Classifier before the figure, choose
                    how its groups are shown.</p>
                    """),
                dict(
                    id="g1",
                    title="Data Type",
                    rect=(0.030, 0.061, 0.940, 0.082),
                    body="""
                    <p><b>Data</b> — counts, or mass, moles or diameter of the
                    element or of the whole particle (these need a
                    calibration). <b>Count Unit</b> — number of particles, or
                    particles per mL (needs the transport rate).</p>
                    """),
                dict(
                    id="g2",
                    title="Element Groups (Sum per Particle)",
                    rect=(0.030, 0.143, 0.940, 0.186),
                    body="""
                    <p>Adds the values of several elements in each particle:
                    with Fe + Si + Ti in a group, their mass is one value. For
                    counts, mass and moles, not for the diameter.</p>
                    """),
                dict(
                    id="g3",
                    title="Histogram",
                    rect=(0.030, 0.330, 0.940, 0.142),
                    body="""
                    <p>The width of the bins and their kind: <b>Geometric</b>
                    (even on a logarithmic axis, the default) or
                    <b>Linear</b>. A <b>density curve</b> (kernel density,
                    log-normal or normal) and the statistics can be added.</p>
                    """),
                dict(
                    id="g4",
                    title="Detection Limits",
                    rect=(0.030, 0.471, 0.940, 0.253),
                    body="""
                    <p>Shows a line at the detection limit of each isotope, as
                    the app found it in the samples. Type your own value to
                    replace it; empty uses the data again.</p>
                    """),
                dict(
                    id="g5",
                    title="Axes",
                    rect=(0.030, 0.724, 0.940, 0.119),
                    body="""
                    <p>Logarithmic or linear axes. Untick <b>Auto</b> to type
                    the range of an axis.</p>
                    """),
                dict(
                    id="g6",
                    title="Broken Y-Axis (cut)",
                    rect=(0.030, 0.843, 0.940, 0.117),
                    body="""
                    <p>Takes a part out of the y axis, e.g. from 50 to 400, so
                    that one high bin does not hide the others. Several cuts
                    are possible.</p>
                    """),
                dict(
                    id="buttons",
                    title="Apply / Done / Cancel",
                    rect=(0.648, 0.968, 0.338, 0.026),
                    body="""
                    <p><b>Apply</b> draws the figure and keeps the window
                    open; <b>Done</b> draws it and closes.</p>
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
                    id="node",
                    title="The node",
                    rect=(0.398, 0.645, 0.171, 0.280),
                    body="""
                    <p>Hold the mouse on it to see its figures. The number
                    says how many there are.</p>
                    """),
                dict(
                    id="cards",
                    title="Preview cards",
                    rect=(0.211, 0.047, 0.547, 0.657),
                    body="""
                    <p>A small picture of each figure of this node. Click one
                    to open it, or its <b>✕</b> to remove the figure. With a
                    single figure there is one picture.</p>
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
                    rect=(0.021, 0.027, 0.958, 0.372),
                    body="""
                    <p>The name, and the format: PNG for slides, SVG or PDF
                    for a publication because they stay sharp at any size, and
                    CSV for the values where the figure offers it.</p>
                    """),
                dict(
                    id="size",
                    title="Size & Background",
                    rect=(0.021, 0.399, 0.958, 0.456),
                    body="""
                    <p><b>Scale factor</b> makes a picture larger than on the
                    screen (2× is the default), or type the exact size in
                    pixels. The background can be as in the figure, white,
                    transparent or black.</p>
                    """),
                dict(
                    id="buttons",
                    title="OK / Cancel",
                    rect=(0.653, 0.855, 0.326, 0.118),
                    body="""
                    <p><b>OK</b> asks where to save the file.</p>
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
                    rect=(0.082, 0.027, 0.124, 0.153),
                    body="""
                    <p>Every detected peak of the selected element: start and
                    end time (s), total counts, peak height and
                    height/threshold ratio. The tab shows how many there are.
                    Selecting a row zooms the signal plot onto that particle
                    and highlights it in red.</p>
                    """),
                dict(
                    id="multi_cb",
                    title="Multi-Element Particles",
                    rect=(0.205, 0.027, 0.162, 0.153),
                    body="""
                    <p>Particles containing several elements: particle number,
                    start and end time, and the counts of each included
                    element. Selecting a row plots every isotope of that
                    particle around its time window (see the Multi-Element
                    Particle page).</p>
                    """),
                dict(
                    id="tip",
                    title="Element and sample shown",
                    rect=(0.823, 0.027, 0.169, 0.153),
                    body="""
                    <p>Which element and sample the tables belong to.</p>
                    """),
                dict(
                    id="table",
                    title="Table",
                    rect=(0.009, 0.187, 0.982, 0.786),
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
                rect=(0.020, 0.020, 0.353, 0.055),
                body="""
                <p><b>Element</b> exports per-element results (one row per
                detected event per isotope); <b>Particle</b> exports
                multi-element particle results (one row per coincident
                particle).</p>
                """),
            dict(
                id="samples",
                title="Samples panel",
                rect=(0.020, 0.087, 0.961, 0.698),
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
                rect=(0.020, 0.798, 0.961, 0.114),
                body="""
                <p><b>Sample files</b> — one detailed file per sample with
                particle-by-particle data (peak characteristics, integration
                results). <b>Summary file</b> — one file covering all samples:
                statistics (mean, median, SD), particle concentrations,
                calibration information and method parameters. Both can be
                exported together.</p>
                """),
            dict(
                id="advanced",
                title="Units",
                rect=(0.020, 0.925, 0.221, 0.055),
                body="""
                <p>The units of the files. Change them, the decimals and the
                notation in Tools → <b>Settings…</b> → <b>Units &amp;
                Format</b>.</p>
                """),
            dict(
                id="export_btn",
                title="Export / Cancel",
                rect=(0.617, 0.925, 0.364, 0.055),
                body="""
                <p>Choose a folder; the files are written in the background,
                and the status bar shows how far it is.</p>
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
