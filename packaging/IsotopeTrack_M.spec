# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
from PyInstaller.utils.hooks import collect_submodules, copy_metadata

def _runtime_submodules(package):
    """Collect a package's submodules, minus the parts that only exist for CI.

    ``collect_submodules`` returns every module in the package, which for
    scipy, scikit-learn and numba means their full test suites come along:
    roughly 23 MB, 11 MB and a further large tree respectively, none of which
    can ever execute in a packaged application. Dropping any module whose
    dotted path contains a test component removes that weight without touching
    anything the app can reach at runtime.

    Args:
        package (str): Top-level package name to collect.

    Returns:
        list[str]: Module names suitable for ``hiddenimports``.
    """
    drop = {'tests', 'test', 'testing', 'conftest', '_pytesttester'}
    return [m for m in collect_submodules(package)
            if not (drop & set(m.split('.')))]


sklearn_hidden = _runtime_submodules('sklearn')
scipy_hidden   = _runtime_submodules('scipy')
numba_hidden   = _runtime_submodules('numba')

pandas_meta = []
for _pkg in ('pytz', 'tzdata', 'pandas', 'numpy', 'python-dateutil', 'six',
             'umap-learn', 'pynndescent'):
    try:
        pandas_meta += copy_metadata(_pkg)
    except Exception:
        print(f"WARNING: could not copy metadata for {_pkg} (is it installed?)")

SPECDIR = os.path.dirname(os.path.abspath(SPEC))
ROOT = os.path.dirname(SPECDIR)  # repo root (specs live in packaging/)
os.chdir(ROOT)
_rth = os.path.join(SPECDIR, '_rth_no_pyarrow.py')
with open(_rth, 'w') as _f:
    _f.write(
        "import sys, types\n"
        "if 'pyarrow' not in sys.modules:\n"
        "    m = types.ModuleType('pyarrow')\n"
        "    m.__version__ = '0.0.0'\n"
        "    class _Array:\n"
        "        pass\n"
        "    class _ChunkedArray:\n"
        "        pass\n"
        "    class _Table:\n"
        "        pass\n"
        "    class _RecordBatch:\n"
        "        pass\n"
        "    m.Array = _Array\n"
        "    m.ChunkedArray = _ChunkedArray\n"
        "    m.Table = _Table\n"
        "    m.RecordBatch = _RecordBatch\n"
        "    sys.modules['pyarrow'] = m\n"
    )

data_files = []

if os.path.exists('images'):
    for image_file in os.listdir('images'):
        if image_file.endswith(('.png', '.jpg', '.jpeg', '.gif', '.ico', '.svg')):
            image_path = os.path.join('images', image_file)
            if os.path.isfile(image_path):
                data_files.append((os.path.abspath(image_path), 'images'))
                print(f"Including image: {image_file}")

if os.path.exists('data'):
    for data_file in os.listdir('data'):
        if data_file.endswith(('.csv', '.txt', '.csv.gz', '.json', '.xml')):
            data_path = os.path.join('data', data_file)
            if os.path.isfile(data_path):
                data_files.append((os.path.abspath(data_path), 'data'))
                print(f"Including data file: {data_file}")

if os.path.exists('data/interference_corrections.json'):
    data_files.append((os.path.abspath('data/interference_corrections.json'), '.'))

if os.path.exists('images/isotrack_icon.ico'):
    data_files.append((os.path.abspath('images/isotrack_icon.ico'), '.'))

# Document icon for .itproj files (referenced by CFBundleTypeIconFile below).
if os.path.exists('images/isotrack_project.icns'):
    data_files.append((os.path.abspath('images/isotrack_project.icns'), '.'))

if os.path.exists('data/materials_trimmed.csv.gz'):
    data_files.append((os.path.abspath('data/materials_trimmed.csv.gz'), '.'))

if os.path.exists('processing/cpln_quantiles.npz'):
    data_files.append((os.path.abspath('processing/cpln_quantiles.npz'), 'processing'))
    print("Including cpln_quantiles.npz")
else:
    print("WARNING: processing/cpln_quantiles.npz not found — peak detection LUT will be missing!")

print(f"Total data files to include: {len(data_files)}")

a = Analysis(
    [os.path.join(ROOT, 'Run.py')],
    pathex=[ROOT],
    binaries=[],
    datas=data_files + pandas_meta,
    hiddenimports=[
        'pytz',
        'tzdata',
        'PySide6',
        'shiboken6',
        'PySide6.QtCore',
        'PySide6.QtGui',
        'PySide6.QtWidgets',
        'PySide6.QtOpenGL',
        'PySide6.QtOpenGLWidgets',
        'PySide6.QtPrintSupport',
        'PySide6.QtTest',

        'objc',
        'AppKit',
        'Foundation',

        'pyqtgraph',
        'pyqtgraph.Qt',
        'pyqtgraph.graphicsItems',
        'pyqtgraph.graphicsItems.ViewBox',
        'pyqtgraph.graphicsItems.PlotItem',
        'pyqtgraph.graphicsItems.LegendItem',
        'pyqtgraph.graphicsItems.TextItem',
        'pyqtgraph.graphicsItems.ScatterPlotItem',
        'pyqtgraph.graphicsItems.InfiniteLine',
        'pyqtgraph.graphicsItems.LinearRegionItem',
        'pyqtgraph.exporters',
        'pyqtgraph.exporters.ImageExporter',
        'pyqtgraph.exporters.SVGExporter',

        'qtawesome',
        'qtawesome.iconic_font',
        'qtawesome.animation',

        'numpy',
        'numpy.lib',
        'numpy.lib.recfunctions',
        'numpy.random',
        'numpy.core',
        'numpy.linalg',
        'numpy.fft',
        

        'numpy._core',
        'numpy._core.multiarray',
        'numpy._core.numeric',
        'numpy._core.umath',
        'numpy._core.fromnumeric',
        'numpy._core.arrayprint',
        'numpy._core.defchararray',
        'numpy._core.records',
        'numpy._core.memmap',
        'numpy._core.function_base',
        'numpy._core.machar',
        'numpy._core.getlimits',
        'numpy._core.shape_base',
        'numpy._core.einsumfunc',
        'numpy._core._multiarray_umath',
        'numpy._core._multiarray_tests',
        'numpy._core._dtype',
        'numpy._core._dtype_ctypes',
        'numpy._core._exceptions',
        'numpy._core._internal',
        'numpy._core._methods',
        'numpy._core._string_helpers',
        'numpy._core._type_aliases',
        'numpy._core._ufunc_config',

        'lz4',
        'lz4.frame',
        'lz4.block',

        'openpyxl',
        'openpyxl.chart',
        'openpyxl.chart.data_source',
        'openpyxl.chart.series_factory',
        'openpyxl.styles',
        'openpyxl.utils',
        'pypdf',

        *scipy_hidden,

        *numba_hidden,
        'llvmlite',
        'llvmlite.binding',

        'pandas',
        'pandas.io.formats.excel',
        'pandas.io.common',
        'pandas.io.parsers.readers',

        'matplotlib',
        'matplotlib.pyplot',
        'matplotlib.colors',
        'matplotlib.backends.backend_qt5agg',
        'matplotlib.backends.backend_agg',
        'matplotlib.figure',
        'matplotlib.patches',
        'matplotlib.lines',
        'matplotlib.text',
        'matplotlib.font_manager',
        'matplotlib.mathtext',
        'matplotlib._mathtext',
        'matplotlib._mathtext_data',

        'mpltern',
        'mpltern.ternary',
        'mpltern.ternary.axes',

        *sklearn_hidden,

        'h5py',
        'h5py._conv',
        'h5py._proxy',
        'h5py._npystrings',
        'h5py._errors',
        'h5py._objects',
        'h5py.defs',
        'h5py.h5',
        'h5py.h5a',
        'h5py.h5d',
        'h5py.h5ds',
        'h5py.h5f',
        'h5py.h5fd',
        'h5py.h5g',
        'h5py.h5i',
        'h5py.h5l',
        'h5py.h5o',
        'h5py.h5p',
        'h5py.h5r',
        'h5py.h5s',
        'h5py.h5t',
        'h5py.h5z',
        'h5py.ipy_completer',
        'h5py.version',

        'requests',
        'requests.adapters',
        'requests.auth',
        'requests.cookies',
        'requests.exceptions',
        'requests.models',
        'requests.sessions',
        'requests.structures',
        'urllib3',
        'certifi',
        'charset_normalizer',
        'idna',

        'concurrent.futures',
        'multiprocessing',
        'threading',

        'json',
        'pathlib',
        'collections',
        'io',
        'base64',
        'datetime',
        'time',
        'math',
        'hashlib',
        'pickle',
        'gzip',
        'warnings',
        'gc',
        're',
        'dataclasses',

        'ui.main_window',

        'calibration_methods',
        'calibration_methods.ionic_CAL',
        'calibration_methods.TE_input',
        'calibration_methods.TE_mass',
        'calibration_methods.TE_number',
        'calibration_methods.TE',
        'calibration_methods.te_common',
        'calibration_methods.calibration_registry',

        'loading',
        'loading.sample_reader',
        'loading.csv',
        'loading.csv.preview_model',
        'loading.csv.exclusions',
        'loading.csv.file_list',
        'loading.csv.dialog',
        'loading.csv.profiles',
        'loading.SIA_manager',
        'loading.sia_reader',
        'loading.tofwerk_loading',
        'loading.vitesse_loading',

        'processing',
        'processing.peak_detection',
        'processing.detection_registry',

        'results',
        'results.ai',
        'results.ai.analysis',
        'results.ai.attachments',
        'results.ai.benchmark',
        'results.ai.data',
        'results.ai.dialog',
        'results.ai.exploration',
        'results.ai.figures',
        'results.ai.large_table',
        'results.ai.node',
        'results.ai.prompts',
        'results.ai.report',
        'results.ai.sandbox',
        'results.ai.servers',
        'results.ai.settings',
        'results.ai.streaming',
        'results.ai.synthetic',
        'results.ai.theme',
        'results.ai.widgets',
        'results.cluster.dialog',
        'results.cluster.groups',
        'results.cluster.node',
        'results.cluster.window.group_charts',
        'results.cluster.window.group_table',
        'results.cluster.window.groups',
        'results.cluster.window.main',
        'results.cluster.sweep.window',
        'results.cluster.live',
        'results.cluster.live_engine',
        'results.cluster.export_workbook',
        'results.cluster.palette',
        'results.results_periodic',
        'results.canvas',
        'results.canvas.actions',
        'results.canvas.batch',
        'results.canvas.batch_dialog',
        'results.canvas.classifier_item',
        'results.canvas.connections',
        'results.canvas.figure_items',
        'results.canvas.figure_windows',
        'results.canvas.filter_item',
        'results.canvas.flow',
        'results.canvas.kinds',
        'results.canvas.layout',
        'results.canvas.link_drag',
        'results.canvas.links',
        'results.canvas.node',
        'results.canvas.node_card',
        'results.canvas.node_item',
        'results.canvas.notes',
        'results.canvas.palette',
        'results.canvas.previews',
        'results.canvas.rules',
        'results.canvas.sample_dialog',
        'results.canvas.samples',
        'results.canvas.samples_dialog',
        'results.canvas.scene',
        'results.canvas.selector_items',
        'results.canvas.selectors',
        'results.canvas.style',
        'results.canvas.view',
        'results.canvas.window',
        'results.figures',
        'results.figures.bar_chart',
        'results.figures.bar_chart.data',
        'results.figures.bar_chart.node',
        'results.figures.bar_chart.settings',
        'results.figures.bar_chart.window',
        'results.figures.base',
        'results.figures.base.axes',
        'results.figures.base.bars',
        'results.figures.base.bins',
        'results.figures.base.boxes',
        'results.figures.base.color_bars',
        'results.figures.base.cut_box',
        'results.figures.base.cuts',
        'results.figures.base.defaults',
        'results.figures.base.editors',
        'results.figures.base.export',
        'results.figures.base.fonts',
        'results.figures.base.grounds',
        'results.figures.base.histograms',
        'results.figures.base.layouts',
        'results.figures.base.legends',
        'results.figures.base.marks',
        'results.figures.base.matplotlib_canvas',
        'results.figures.base.matplotlib_window',
        'results.figures.base.matplotlib_zoom',
        'results.figures.base.missing',
        'results.figures.base.names',
        'results.figures.base.node',
        'results.figures.base.order',
        'results.figures.base.palette',
        'results.figures.base.particles',
        'results.figures.base.per_ml',
        'results.figures.base.pie_settings',
        'results.figures.base.pies',
        'results.figures.base.power_ticks',
        'results.figures.base.plot_canvas',
        'results.figures.base.plot_editing',
        'results.figures.base.plot_window',
        'results.figures.base.quantities',
        'results.figures.base.scatters',
        'results.figures.base.settings',
        'results.figures.base.shares',
        'results.figures.base.tables',
        'results.figures.base.typed_texts',
        'results.figures.base.values',
        'results.figures.base.window',
        'results.figures.box_plot',
        'results.figures.box_plot.data',
        'results.figures.box_plot.node',
        'results.figures.box_plot.settings',
        'results.figures.box_plot.shapes',
        'results.figures.box_plot.window',
        'results.figures.catalog',
        'results.figures.composition',
        'results.figures.composition.data',
        'results.figures.composition.node',
        'results.figures.composition.settings',
        'results.figures.composition.window',
        'results.figures.concentration',
        'results.figures.concentration.data',
        'results.figures.concentration.node',
        'results.figures.concentration.settings',
        'results.figures.concentration.window',
        'results.figures.correlation',
        'results.figures.correlation.data',
        'results.figures.correlation.dialogs',
        'results.figures.correlation.equations',
        'results.figures.correlation.loops',
        'results.figures.correlation.node',
        'results.figures.correlation.settings',
        'results.figures.correlation.trends',
        'results.figures.correlation.window',
        'results.figures.heatmap',
        'results.figures.heatmap.data',
        'results.figures.heatmap.drawing',
        'results.figures.heatmap.node',
        'results.figures.heatmap.settings',
        'results.figures.heatmap.window',
        'results.figures.histogram',
        'results.figures.histogram.boxes',
        'results.figures.histogram.data',
        'results.figures.histogram.limits',
        'results.figures.histogram.node',
        'results.figures.histogram.settings',
        'results.figures.histogram.window',
        'results.figures.isotope_ratio',
        'results.figures.isotope_ratio.correction',
        'results.figures.isotope_ratio.data',
        'results.figures.isotope_ratio.node',
        'results.figures.isotope_ratio.settings',
        'results.figures.isotope_ratio.window',
        'results.figures.matrix',
        'results.figures.matrix.data',
        'results.figures.matrix.node',
        'results.figures.matrix.settings',
        'results.figures.matrix.window',
        'results.figures.molar_ratio',
        'results.figures.molar_ratio.data',
        'results.figures.molar_ratio.node',
        'results.figures.molar_ratio.settings',
        'results.figures.molar_ratio.window',
        'results.figures.network',
        'results.figures.network.data',
        'results.figures.network.node',
        'results.figures.network.settings',
        'results.figures.network.window',
        'results.figures.pairs',
        'results.figures.pie_chart',
        'results.figures.pie_chart.data',
        'results.figures.pie_chart.node',
        'results.figures.pie_chart.settings',
        'results.figures.pie_chart.window',
        'results.figures.single_multiple',
        'results.figures.single_multiple.data',
        'results.figures.single_multiple.node',
        'results.figures.single_multiple.settings',
        'results.figures.single_multiple.window',
        'results.figures.ternary',
        'results.figures.ternary.data',
        'results.figures.ternary.drawing',
        'results.figures.ternary.layout',
        'results.figures.ternary.node',
        'results.figures.ternary.notes',
        'results.figures.ternary.settings',
        'results.figures.ternary.table',
        'results.figures.ternary.window',
        'results.figures.ternary.zoom',
        'widget.color_picker',
        'widget.plot_text',
        'widget.windows',
        'results.utils_sort',
        'results.figure_builder',
        'results.figure_builder.charts',
        'results.figure_builder.charts.categorical',
        'results.figure_builder.charts.clusters',
        'results.figure_builder.charts.detectability',
        'results.figure_builder.charts.distributions',
        'results.figure_builder.charts.estimate',
        'results.figure_builder.charts.extra',
        'results.figure_builder.charts.matrices',
        'results.figure_builder.charts.more',
        'results.figure_builder.charts.network',
        'results.figure_builder.charts.ordered',
        'results.figure_builder.charts.overlays',
        'results.figure_builder.charts.right_axis',
        'results.figure_builder.charts.special',
        'results.figure_builder.charts.xy',
        'results.figure_builder.core',
        'results.figure_builder.core.axes',
        'results.figure_builder.core.colorbars',
        'results.figure_builder.core.colors',
        'results.figure_builder.core.density',
        'results.figure_builder.core.drawing',
        'results.figure_builder.core.engine',
        'results.figure_builder.core.estimates',
        'results.figure_builder.core.expressions',
        'results.figure_builder.core.fit',
        'results.figure_builder.core.groups',
        'results.figure_builder.core.isotopes',
        'results.figure_builder.core.legends',
        'results.figure_builder.core.limits',
        'results.figure_builder.core.marks',
        'results.figure_builder.core.massbias',
        'results.figure_builder.core.ordering',
        'results.figure_builder.core.recipes',
        'results.figure_builder.core.references',
        'results.figure_builder.core.report',
        'results.figure_builder.core.richtext',
        'results.figure_builder.core.spec',
        'results.figure_builder.core.stats',
        'results.figure_builder.core.styles',
        'results.figure_builder.core.textstyle',
        'results.figure_builder.core.types',
        'results.figure_builder.core.values',
        'results.figure_builder.node',
        'results.figure_builder.ui',
        'results.figure_builder.ui.dataview',
        'results.figure_builder.ui.direct',
        'results.figure_builder.ui.editor',
        'results.figure_builder.ui.fields',
        'results.figure_builder.ui.figure_settings',
        'results.figure_builder.ui.gallery',
        'results.figure_builder.ui.help_text',
        'results.figure_builder.ui.icons',
        'results.figure_builder.ui.interact',
        'results.figure_builder.ui.look',
        'results.figure_builder.ui.preview',
        'results.figure_builder.ui.references_dialog',
        'results.figure_builder.ui.sketch',
        'results.figure_builder.ui.widgets',
        'results.figure_builder.ui.window',
        'results.figure_builder.ui.window.chrome',
        'results.figure_builder.ui.window.data',
        'results.figure_builder.ui.window.designs',
        'results.figure_builder.ui.window.main',
        'results.figure_builder.ui.window.mouse',
        'results.figure_builder.ui.window.output',
        'results.figure_builder.ui.window.page',
        'results.insights',
        'results.insights.canvas_nodes',
        'results.insights.columns',
        'results.insights.context',
        'results.insights.evidence',
        'results.insights.explain',
        'results.insights.figures',
        'results.insights.figures.between',
        'results.insights.figures.build',
        'results.insights.figures.context',
        'results.insights.figures.correlation',
        'results.insights.figures.designs',
        'results.insights.figures.difference',
        'results.insights.figures.group_rows',
        'results.insights.figures.isotope_panels',
        'results.insights.figures.isotopes',
        'results.insights.figures.layout',
        'results.insights.figures.pairs',
        'results.insights.figures.panels',
        'results.insights.figures.particles',
        'results.insights.figures.populations',
        'results.insights.figures.ratios',
        'results.insights.figures.samples',
        'results.insights.figures.short',
        'results.insights.figures.third_element',
        'results.insights.figures.types',
        'results.insights.figures.view',
        'results.insights.isotope_names',
        'results.insights.panel',
        'results.insights.panel.adding',
        'results.insights.panel.card',
        'results.insights.panel.cards',
        'results.insights.panel.describe',
        'results.insights.panel.evidence_strip',
        'results.insights.panel.main',
        'results.insights.panel.menus',
        'results.insights.panel.placing',
        'results.insights.panel.style',
        'results.insights.panel.toggle',
        'results.insights.panel.widgets',
        'results.insights.quantities',
        'results.insights.replicates',
        'results.insights.robustness',
        'results.insights.scope',
        'results.insights.search',
        'results.insights.searches',
        'results.insights.searches.clusters',
        'results.insights.searches.common',
        'results.insights.searches.company',
        'results.insights.searches.comparison',
        'results.insights.searches.composition',
        'results.insights.searches.correlation',
        'results.insights.searches.differences',
        'results.insights.searches.distribution',
        'results.insights.searches.interference',
        'results.insights.searches.interference_cards',
        'results.insights.searches.isotope_combinations',
        'results.insights.searches.isotope_ratios',
        'results.insights.searches.isotope_saturation',
        'results.insights.searches.isotope_values',
        'results.insights.searches.merge',
        'results.insights.searches.outliers',
        'results.insights.searches.particle_types',
        'results.insights.searches.populations',
        'results.insights.searches.ratio_split',
        'results.insights.searches.replicate_checks',
        'results.insights.searches.signature',
        'results.insights.searches.sizes',
        'results.insights.searches.stoichiometry',
        'results.insights.searches.third_element',
        'results.insights.searches.time',
        'results.insights.series',
        'results.insights.statistics',
        'results.insights.suggestion',
        'results.insights.worker',

        'save_export',
        'save_export.export_utils',
        'save_export.fast_project_io',
        'save_export.project_reader',
        'save_export.zip_copy',
        'core',
        'core.model',
        'core.model.sample',
        'core.model.masses',
        'core.model.plasma_ions',
        'core.detection',
        'core.detection.saturation',
        'app',
        'app.saturation',
        'ui',
        'ui.dialogs',
        'ui.dialogs.saturation',
        'app.isobaric',
        'app.isobaric_equations',
        'app.isotope_masses',
        'ui.dialogs.isobaric',
        'ui.dialogs.isobaric_window',
        'ui.dialogs.isotope_masses',
        'ui.dialogs.batch_settings',
        'ui.dialogs.calibration_info',
        'ui.dialogs.sia',
        'ui.dialogs.sia.window',
        'ui.dialogs.sia.plots',
        'ui.dialogs.sia.history',
        'save_export.ionic_session',
        'save_export.project_manager',
        'save_export.autosave',

        'tools',
        'tools.dilution_utils',
        'tools.parameters_table',
        'tools.theme',
        'tools.particle_filter',
        'tools.element_picker',
        'tools.update_checker',
        'tools.help_dialogs',
        'tools.info_file',
        'tools.logging_utils',
        'tools.memory_probe',
        'tools.mass_fraction_calculator',
        'tools.mass_fraction_calculator_widgets',
        'tools.mass_fraction_table_model',
        'tools.progressive_main_window',
        'ui.dialogs.multi_signal',
        'ui.widgets.breaking_label',
        'tools.splash_screen',
        'tools.tutorial',
        'tools.cli_utils',
        'tools.home_panel',
        'tools.toast',
        'tools.welcome',
        'tools.periodic_table_utils.periodic_table_info',
        'tools.mass_fraction_utils',
        'tools.mass_fraction_utils.compound',
        'tools.mass_fraction_utils.compound_database',
        'tools.mass_fraction_utils.formula_editor',
        'tools.mass_fraction_utils.formula_utils',
        'tools.mass_fraction_utils.mass_fraction_service',

        'utils',
        'utils.app_version',
        'utils.isobaric_correction',
        'utils.contrast',
        'utils.notation',
        'utils.unit',
        'utils.dilution',

        'widget',
        'widget.colors',
        'widget.custom_plot_widget',
        'widget.calibration_plot',
        'widget.exclusion_region',
        'widget.page_window',
        'widget.plot_look',
        'widget.plot_settings',
        'widget.plot_tools',
        'widget.spectrum_plot',
        'widget.drag_table',
        'widget.interference_database',
        'widget.numeric_table',
        'widget.periodic_table_widget',
    ],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[_rth],
    excludes=[
        'PySide6.QtWebEngineWidgets',
        'PySide6.QtWebEngineCore',
        'PySide6.QtWebEngineQuick',
        'PySide6.QtWebChannel',
        'PySide6.QtQuick',
        'PySide6.QtQml',
        'PySide6.QtPositioning',
        'tkinter',
        'turtle',
        'PyQt5',
        'PyQt5.QtCore',
        'PyQt5.QtGui',
        'PyQt5.QtWidgets',
        'PyQt6',
        'PyQt6.QtCore',
        'PyQt6.QtGui',
        'PyQt6.QtWidgets',
        'plotly',
        'pyarrow',
        'xlsxwriter',
        'IPython',
        'ipywidgets',
        'jupyter',
        'notebook',
        'pytest',
        'sphinx',
        'docutils',
        'django',
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name='IsotopeTrack',
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=True,
    target_arch='arm64',
    codesign_identity=None,
    entitlements_file=None,
    icon=os.path.join(ROOT, 'images/isotrack_icon.ico') if os.path.exists(os.path.join(ROOT, 'images/isotrack_icon.ico')) else None,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name='IsotopeTrack',
)

app = BUNDLE(
    coll,
    name='IsotopeTrack.app',
    icon=os.path.join(ROOT, 'images/isotrack_icon.ico') if os.path.exists(os.path.join(ROOT, 'images/isotrack_icon.ico')) else None,
    bundle_identifier='com.isotrack.app',
    info_plist={
        'NSHighResolutionCapable': 'True',
        'CFBundleShortVersionString': '1.16.0',
        'CFBundleVersion': '1.16.0',
        'CFBundleDisplayName': 'IsotopeTrack',
        'CFBundleName': 'IsotopeTrack',
        'NSRequiresAquaSystemAppearance': 'False',
        'NSRemovableVolumesUsageDescription':
            'IsotopeTrack needs access to read data files from external drives.',
        # ── File association ─────────────────────────────────────────────────
        # Register the .itproj project file so double-clicking one in Finder
        # opens it in IsotopeTrack. With argv_emulation=True (set on the EXE
        # above) the launch-time file arrives as a CLI argument and the existing
        # projectfile handling loads it; the QFileOpenEvent handler in Run.py
        # covers the case where the app is already running.
        'CFBundleDocumentTypes': [
            {
                'CFBundleTypeName': 'IsotopeTrack Project',
                'CFBundleTypeRole': 'Editor',
                'LSHandlerRank': 'Owner',
                'LSItemContentTypes': ['com.isotrack.itproj'],
                'CFBundleTypeExtensions': ['itproj'],
                # Dedicated document icon. 'icon-windowed.icns' is the app icon
                # PyInstaller generates, so using it here made .itproj files show
                # the main application logo instead of a project-file icon.
                'CFBundleTypeIconFile': 'isotrack_project.icns',
            },
        ],
        'UTExportedTypeDeclarations': [
            {
                'UTTypeIdentifier': 'com.isotrack.itproj',
                'UTTypeDescription': 'IsotopeTrack Project',
                'UTTypeConformsTo': ['public.data'],
                'UTTypeIconFile': 'isotrack_project.icns',
                'UTTypeTagSpecification': {
                    'public.filename-extension': ['itproj'],
                },
            },
        ],
    },
)

# ── Post-build: guarantee the document icon is a real file in Contents/Resources ─
# PyInstaller stores datas under Contents/Frameworks and symlinks them into
# Resources; LaunchServices does not reliably follow those symlinks when
# resolving CFBundleTypeIconFile, so copy the icns in directly.
import shutil as _shutil
_bundle = os.path.join(DISTPATH, 'IsotopeTrack.app', 'Contents', 'Resources')
_src = os.path.join(ROOT, 'images', 'isotrack_project.icns')
if os.path.isdir(_bundle) and os.path.exists(_src):
    _dst = os.path.join(_bundle, 'isotrack_project.icns')
    if os.path.islink(_dst):
        os.unlink(_dst)
    _shutil.copy2(_src, _dst)
    print("Copied isotrack_project.icns into Contents/Resources")
