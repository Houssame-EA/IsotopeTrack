"""The window of a figure."""

import logging

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QHBoxLayout,
    QLabel,
    QMenu,
    QPushButton,
    QVBoxLayout,
)

from results.figures.base.export import copy_figure_to_clipboard
from results.figures.base.missing import missing_amounts
from results.figures.base.names import LABEL_MODES
from results.figures.base.particles import is_multi, sample_names
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.figures.base.window")

FORMAT, QUANTITIES = "format", "quantities"
"""The two halves of the settings of a figure, each with a button of its own."""

MOUSE_MODES = ("Cursor", "Zoom")


class FigureWindow(QDialog):
    """The window of a figure: a line of text, the drawing and four buttons.

    :class:`~results.figures.base.matplotlib_window.MatplotlibWindow` and
    :class:`~results.figures.base.plot_window.PlotWindow` add the drawing area.
    A figure gives its ``TITLE``, and

    - :meth:`_draw` draws the particles with the settings of the figure,
    - :meth:`_settings_window` makes the window with its settings,
    - :meth:`_fill_menu` fills its right-click menu.

    What a figure keeps besides its settings is made in :meth:`_begin`.
    """

    TITLE = ""
    """Title of the window."""

    MIN_SIZE = (1000, 700)
    """Smallest width and height of the window."""

    EXPORT_NAME = "figure"
    """Name that an exported file gets at first."""

    RESET_HINT = ""
    """What "Reset layout" does, shown on the button."""

    MARGIN = 6
    """Room around what is in the window, in pixels."""

    def __init__(self, node, parent_window=None):
        """Build the window and draw the figure.

        Args:
            node: The node of the figure, or one of its figures with settings
                of its own.
            parent_window (QWidget | None): The main window.
        """
        super().__init__(parent_window)
        self.node = node
        self.parent_window = parent_window
        self.setWindowTitle(self.TITLE)
        self.setMinimumSize(*self.MIN_SIZE)
        self._begin()
        self._build()
        self._refresh()
        self.node.configuration_changed.connect(self._refresh)

    def _begin(self):
        """Set what the window keeps, before it is built and drawn."""

    # ── The parts of the window ────────────────────────────────────────

    def _build(self):
        """Put the line of text, the drawing and the buttons below each other.

        The theme gives the line of text its colour, by its name.
        """
        layout = QVBoxLayout(self)
        layout.setContentsMargins(*[self.MARGIN] * 4)
        self.info = QLabel("")
        self.info.setObjectName("figureInfo")
        layout.addWidget(self.info)
        self.missing = QLabel("")
        self.missing.setObjectName("figureMissing")
        self.missing.setTextFormat(Qt.TextFormat.PlainText)
        self.missing.setWordWrap(True)
        self.missing.hide()
        self._missing_of = None
        layout.addWidget(self.missing)
        layout.addWidget(self._build_canvas(), 1)
        layout.addLayout(self._button_row())

    def _build_canvas(self):
        """Make the drawing area.

        Returns:
            QWidget: What stands in the middle of the window.
        """
        raise NotImplementedError

    def _button_row(self):
        """The buttons that every figure has.

        Returns:
            QHBoxLayout: The row with the four buttons.
        """
        row = QHBoxLayout()
        row.setContentsMargins(0, 2, 0, 0)
        for text, hint, action in (
                ("Plot format settings", "", self._open_plot_format_settings),
                ("Configure plot quantities", "", self._open_configure_plot_quantities),
                ("Reset layout", self.RESET_HINT, self._reset_layout),
                ("Export figure", "", self._export_figure)):
            button = QPushButton(text)
            button.setToolTip(hint)
            button.clicked.connect(action)
            row.addWidget(button)
        return row

    # ── The samples ────────────────────────────────────────────────────

    def _is_multi(self):
        """Whether the figure shows several samples."""
        return is_multi(self.node.input_data)

    def _sample_names(self):
        """The names of the samples when there are several, else an empty list."""
        return sample_names(self.node.input_data)

    def _show_info(self, *parts):
        """Write what the figure shows in the line of text.

        Args:
            *parts (str): What to write; they can be HTML, and empty ones are left out.
        """
        self.info.setText(" \u00b7 ".join(part for part in parts if part))

    def _show_missing(self):
        """Say which particles have no value of the kind of data that is shown."""
        stream, kind = self.node.input_data, self._value("data_type_display")
        if not isinstance(kind, str):
            return
        particles = (stream or {}).get("particle_data")
        if self._missing_of is None or self._missing_of[0] is not particles or self._missing_of[1] != kind:
            self._missing_of = (particles, kind)
            text = missing_amounts(stream, kind)
            self.missing.setText(text)
            self.missing.setVisible(bool(text))

    # ── The settings ───────────────────────────────────────────────────

    def _value(self, key):
        """A setting; one that an older project does not have is as in a new figure."""
        return self.node.config.get(key, self.node.DEFAULT_CONFIG.get(key, False))

    def _set(self, key, value):
        """Change a setting and draw the figure again."""
        self.node.config[key] = value
        self._refresh()

    def _toggle(self, key):
        """Turn a setting on or off and draw the figure again."""
        self._set(key, not self._value(key))

    def _settings_window(self, scope):
        """Make the window with the settings of the figure.

        Args:
            scope (str): ``FORMAT`` or ``QUANTITIES``.

        Returns:
            SettingsWindow: The window, not shown yet.
        """
        raise NotImplementedError

    def _open_plot_format_settings(self):
        """Let the user change how the figure looks."""
        self._open_settings(FORMAT)

    def _open_configure_plot_quantities(self):
        """Let the user change what the figure shows."""
        self._open_settings(QUANTITIES)

    def _open_settings(self, scope):
        """Let the user change settings.

        Apply draws the figure with them, Cancel puts back those from before.

        Args:
            scope (str): ``FORMAT`` or ``QUANTITIES``.
        """
        config = self.node.config
        before = dict(config)
        window = self._settings_window(scope)
        window.preview_requested.connect(lambda chosen: self._use(chosen, scope))
        accepted = window.exec() == QDialog.DialogCode.Accepted
        chosen = window.collect() if accepted else None
        release_window(window)
        if accepted:
            self._use(chosen, scope)
        else:
            config.clear()
            config.update(before)
            self._settings_changed()
            self._refresh()

    def _use(self, chosen, scope):
        """Draw the figure with the settings that the user chose."""
        self.node.config.update(chosen)
        self._settings_changed()
        self._refresh()
        self._settings_used(scope)

    def _settings_changed(self):
        """Work out what follows from other settings, before the figure is drawn."""

    def _settings_used(self, scope):
        """Do what has to follow once the figure is drawn with the chosen settings."""

    # ── The right-click menu ───────────────────────────────────────────

    def _ctx_menu(self, place):
        """Open the right-click menu of the figure.

        Args:
            place (QPoint): Where the user clicked in the drawing.
        """
        menu = QMenu(self)
        self._fill_menu(menu, place)
        menu.addSeparator()
        menu.addAction("Copy figure").triggered.connect(self._copy_figure)
        menu.exec(self._drawing().mapToGlobal(place))
        menu.deleteLater()

    def _fill_menu(self, menu, place):
        """Add what the figure has in its right-click menu.

        Args:
            menu (QMenu): The menu.
            place (QPoint): Where the user clicked in the drawing.
        """
        self._add_label_modes(menu)

    def _add_toggles(self, menu, toggles, unavailable=None):
        """Add settings that are on or off.

        Args:
            menu (QMenu): Where they go.
            toggles (tuple): ``(key, label)`` of each setting. A text alone is
                a heading above those that follow.
            unavailable (dict | None): ``{key: (label, reason)}`` of the
                settings that do nothing at the moment.
        """
        for toggle in toggles:
            if isinstance(toggle, str):
                menu.addSeparator()
                menu.addAction(f"-- {toggle} --").setEnabled(False)
                continue
            key, label = toggle
            reason = ""
            if key in (unavailable or {}):
                label, reason = unavailable[key]
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(not reason and bool(self._value(key)))
            if reason:
                self._disable(action, reason)
            else:
                action.triggered.connect(lambda _, key=key: self._toggle(key))

    def _add_choices(self, menu, key, options):
        """Add the values that a setting can have.

        Args:
            menu (QMenu): Where they go.
            key (str): The setting.
            options: The values, or a dictionary of the values and their labels.
        """
        labels = options if isinstance(options, dict) else {value: value for value in options}
        for value, label in labels.items():
            action = menu.addAction(label)
            action.setCheckable(True)
            action.setChecked(self._value(key) == value)
            action.triggered.connect(lambda _, value=value: self._set(key, value))

    def _add_label_modes(self, menu):
        """Add the ways to write the isotopes."""
        self._add_choices(menu.addMenu("Isotope Label"), "label_mode", LABEL_MODES)

    def _add_mouse_modes(self, menu, current):
        """Add what the mouse does in the drawing.

        Args:
            menu (QMenu): Where they go.
            current (str): What it does now.
        """
        modes = menu.addMenu("Mouse mode")
        for mode in MOUSE_MODES:
            action = modes.addAction(mode)
            action.setCheckable(True)
            action.setChecked(mode == current)
            action.triggered.connect(lambda _, mode=mode: self._set_mouse_mode(mode))

    def _add_subplot_export(self, menu, export, hint):
        """Add the export of the one plot that was clicked.

        Args:
            menu (QMenu): Where it goes.
            export (callable | None): What exports the plot, or None when no
                plot of its own was clicked.
            hint (str): What to do to get the export, shown when there is none.
        """
        if export is not None:
            menu.addAction("Export this subplot...").triggered.connect(lambda *_: export())
        else:
            self._disable(menu.addAction("Export this subplot... (unavailable here)"), hint)

    @staticmethod
    def _disable(action, reason):
        """Turn a menu entry off and say why."""
        action.setEnabled(False)
        action.setToolTip(reason)
        action.setStatusTip(reason)

    # ── The drawing ────────────────────────────────────────────────────

    def _drawing(self):
        """The widget that the figure is drawn on."""
        raise NotImplementedError

    def _refresh(self):
        """Draw the figure again, from the particles and the settings as they are now."""
        raise NotImplementedError

    def _draw(self, config):
        """Draw the figure on an empty drawing area.

        Args:
            config (dict): The settings of the figure.
        """
        raise NotImplementedError

    def _set_mouse_mode(self, mode):
        """Let the mouse move the plots ("Cursor") or zoom in ("Zoom")."""
        raise NotImplementedError

    def _reset_layout(self):
        """Put the plots back where they were before the user moved them."""
        raise NotImplementedError

    def _copy_figure(self):
        """Copy the figure as a picture."""
        copy_figure_to_clipboard(self._drawing())

    def _export_figure(self):
        """Save the figure in a file."""
        raise NotImplementedError


def file_name(text, empty="subplot"):
    """A text as part of a file name: letters, digits, ``-`` and ``_`` only.

    Args:
        text: What the file is about, such as the name of a sample.
        empty (str): What to use when nothing is left of it.
    """
    kept = "".join(c if c.isalnum() or c in "_-" else "_" for c in str(text or "").strip())
    return kept.strip("_") or empty
