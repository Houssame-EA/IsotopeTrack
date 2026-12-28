"""Saving a figure in a file, and copying it."""

import logging
from dataclasses import dataclass

from pyqtgraph.exporters import Exporter, ImageExporter
from PySide6.QtCore import QMarginsF, QRectF
from PySide6.QtGui import QColor, QPageSize, QPainter, QPdfWriter
from PySide6.QtSvg import QSvgGenerator
from PySide6.QtWidgets import (
    QApplication,
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QLineEdit,
    QMessageBox,
    QSpinBox,
    QVBoxLayout,
)

from results.figures.base.grounds import readable_on
from widget.windows import release_window

_itk_log = logging.getLogger("IsotopeTrack.results.figures.base.export")

PNG, SVG, PDF, EPS, CSV = "PNG", "SVG", "PDF", "EPS", "CSV"
"""The kinds of files."""

AS_SHOWN, WHITE, CLEAR, BLACK = "As in the figure", "White", "Transparent", "Black"
BACKGROUNDS = {AS_SHOWN: None, WHITE: "#FFFFFF", CLEAR: "#00000000", BLACK: "#000000"}

SEPARATORS = {"Comma (,)": ",", "Semicolon (;)": ";", "Tab": "\t"}


@dataclass(frozen=True)
class Export:
    """What the user chose for a file.

    Attributes:
        kind (str): The kind of file.
        name (str): Its name, without its ending.
        dpi (int): Dots per inch of a picture from Matplotlib.
        scale (int): Size of a picture from pyqtgraph, as a multiple of that on the screen.
        size (tuple | None): Its width and height in pixels, instead.
        background (QColor | None): Its background, or None for that of the figure.
        separator (str): What stands between the columns of a table.
        index (bool): Whether the rows of a table are numbered.
        digits (int): Digits after the point in a table.
    """

    kind: str
    name: str
    dpi: int
    scale: int
    size: tuple | None
    background: QColor | None
    separator: str
    index: bool
    digits: int

    @property
    def ending(self):
        """str: The ending of the name of the file."""
        return "tsv" if self.kind == CSV and self.separator == "\t" else self.kind.lower()


class ExportDialog(QDialog):
    """Asks for the kind of file that a figure is saved in, and for what counts for that kind."""

    def __init__(self, name, formats, by_dpi=False, config=None, parent=None):
        """Make the window.

        Args:
            name (str): Name of the file at first, without its ending.
            formats (Iterable[str]): The kinds of files to choose from.
            by_dpi (bool): Whether the figure has a size in inches, as with
                Matplotlib. Otherwise its picture is a multiple of what is on
                the screen, or has a size in pixels.
            config (dict | None): The settings of the figure, with the kind of
                file and the dpi to begin with.
            parent (QWidget | None): The window of the figure.
        """
        super().__init__(parent)
        self.setWindowTitle("Export Figure")
        self.setMinimumWidth(380)
        self._by_dpi, config = by_dpi, config or {}
        layout = QVBoxLayout(self)
        form = self._box(layout, "File")
        self.name, self.format = QLineEdit(name), QComboBox()
        self.format.addItems(list(formats))
        self.format.setCurrentText(str(config.get("export_format", "")).upper())
        form.addRow("Filename (no ext):", self.name)
        form.addRow("Format:", self.format)
        self._picture = self._add_picture_box(layout, config)
        self._table = self._add_table_box(layout)
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)
        self.format.currentTextChanged.connect(self._follow)
        self.custom.toggled.connect(self._follow)
        self._follow()

    @staticmethod
    def _box(layout, title):
        """Add an empty box and give the form in it."""
        box = QGroupBox(title)
        layout.addWidget(box)
        return QFormLayout(box)

    def _add_picture_box(self, layout, config):
        """Add the size and the background of a picture."""
        form = self._box(layout, "Size && Background")
        self.dpi = self._number(72, 1200, int(config.get("export_dpi", 300)), " dpi")
        self.scale = self._number(1, 8, 2, "×")
        self.scale.setToolTip("Multiplies the size on the screen: 2× gives twice as many pixels in each direction.")
        self.custom = QCheckBox("Use custom pixel dimensions")
        self.width_px, self.height_px = self._number(400, 8000, 1920, " px"), self._number(300, 6000, 1200, " px")
        self.background = QComboBox()
        self.background.addItems(list(BACKGROUNDS))
        for label, field in (("DPI:", self.dpi), ("Scale factor:", self.scale), ("", self.custom),
                             ("Width:", self.width_px), ("Height:", self.height_px), ("Background:", self.background)):
            form.addRow(label, field)
        return form

    def _add_table_box(self, layout):
        """Add how a table is written."""
        form = self._box(layout, "CSV Options")
        self.separator, self.index = QComboBox(), QCheckBox("Include row index")
        self.separator.addItems(list(SEPARATORS))
        self.digits = self._number(1, 12, 6, " digits")
        for label, field in (("Separator:", self.separator), ("", self.index), ("Decimal precision:", self.digits)):
            form.addRow(label, field)
        return form

    @staticmethod
    def _number(low, high, value, suffix):
        """Make a field for a number."""
        field = QSpinBox()
        field.setRange(low, high)
        field.setValue(value)
        field.setSuffix(suffix)
        return field

    def _follow(self):
        """Show only what counts for the chosen kind of file."""
        kind = self.format.currentText()
        in_pixels, custom = kind == PNG and not self._by_dpi, self.custom.isChecked()
        self._picture.parentWidget().setVisible(kind != CSV)
        self._table.parentWidget().setVisible(kind == CSV)
        for field, shown in ((self.dpi, self._by_dpi), (self.custom, in_pixels), (self.scale, in_pixels and not custom),
                             (self.width_px, in_pixels and custom), (self.height_px, in_pixels and custom)):
            self._picture.setRowVisible(field, shown)

    def collect(self):
        """What the user chose, as an :class:`Export`."""
        background = BACKGROUNDS[self.background.currentText()]
        size = (self.width_px.value(), self.height_px.value()) if self.custom.isChecked() else None
        return Export(
            self.format.currentText(), self.name.text().strip() or "figure", self.dpi.value(), self.scale.value(), size,
            background and QColor(background), SEPARATORS[self.separator.currentText()], self.index.isChecked(),
            self.digits.value())


class _VectorExporter(Exporter):
    """Writes a pyqtgraph figure, or one plot of it, in a PDF or SVG file of its size.

    The SVG writer of pyqtgraph does not know the round marks of the legends.
    """

    def export(self, path, background, kind):
        """Write the file.

        Args:
            path (str): The file.
            background (QColor): Colour behind the figure.
            kind (str): ``PDF`` or ``SVG``.
        """
        area = QRectF(self.getSourceRect())
        page = QRectF(0, 0, area.width(), area.height())
        dots = self.getScene().views()[0].logicalDpiX()
        writer = self._pdf(path, page, dots) if kind == PDF else self._svg(path, page, dots)
        painter = QPainter(writer)
        try:
            if background.alpha():
                painter.fillRect(page, background)
            self.setExportMode(True, {"antialias": True, "background": background, "painter": painter,
                                      "resolutionScale": 1.0})
            self.getScene().render(painter, page, area)
        finally:
            self.setExportMode(False)
            painter.end()

    @staticmethod
    def _pdf(path, page, dots):
        """What writes a PDF file with one page."""
        writer = QPdfWriter(path)
        writer.setResolution(dots)
        writer.setPageSize(QPageSize(page.size() * 72 / dots, QPageSize.Unit.Point, "",
                                     QPageSize.SizeMatchPolicy.ExactMatch))
        writer.setPageMargins(QMarginsF(0, 0, 0, 0))
        return writer

    @staticmethod
    def _svg(path, page, dots):
        """What writes an SVG file."""
        writer = QSvgGenerator()
        writer.setFileName(path)
        writer.setResolution(dots)
        writer.setSize(page.size().toSize())
        writer.setViewBox(page)
        return writer


def export_plots(canvas, parent, name, table=None, plot=None):
    """Save a pyqtgraph figure, or one plot of it, in a file that the user chooses.

    Args:
        canvas (pg.GraphicsLayoutWidget): The drawing area.
        parent (QWidget): The window of the figure.
        name (str): Name of the file at first, without its ending.
        table (pandas.DataFrame | None): The numbers of the figure, for a CSV file.
        plot (pg.PlotItem | None): The only plot to save.
    """
    place = canvas.plots().index(plot) if plot is not None else None

    def save(chosen, path):
        with readable_on(parent, chosen.background):
            if place is None:
                write(canvas.scene(), chosen, path)
                return
            alone = canvas.plots()[place]
            with alone.getAxis("left").complete(), alone.getAxis("bottom").complete():
                canvas.even_out()
                write(alone, chosen, path)
            canvas.even_out()

    def write(what, chosen, path):
        background = chosen.background or canvas.backgroundBrush().color()
        if chosen.kind in (SVG, PDF):
            _VectorExporter(what).export(path, background, chosen.kind)
        else:
            exporter = ImageExporter(what)
            shown = exporter.getSourceRect().size() * chosen.scale
            width, height = chosen.size or (int(shown.width()), int(shown.height()))
            for key, value in (("width", width), ("height", height), ("background", background)):
                exporter.parameters()[key] = value
            exporter.export(path)

    _export(ExportDialog(name, _formats((PNG, SVG, PDF), table), parent=parent), save, table)


def export_figure(figure, parent, name, table=None, config=None):
    """Save a Matplotlib figure in a file that the user chooses.

    A figure with a size that the user typed is saved in that size; the empty
    edges of others are cut off.

    Args:
        figure (matplotlib.figure.Figure | callable): The figure, or what
            draws it with the settings of its window as they are then.
        parent (QWidget): The window of the figure.
        name (str): Name of the file at first, without its ending.
        table (pandas.DataFrame | None): The numbers of the figure, for a CSV file.
        config (dict | None): The settings of the figure.
    """
    whole = (config or {}).get("use_custom_figsize", False)
    dialog = ExportDialog(name, _formats((PNG, SVG, PDF, EPS), table), True, config, parent)
    if not hasattr(parent, "_view"):
        dialog.background.removeItem(dialog.background.findText(BLACK))

    def save(chosen, path):
        background = chosen.background
        with readable_on(parent, background):
            drawn = figure() if callable(figure) else figure
            drawn.savefig(path, dpi=chosen.dpi, edgecolor="none", bbox_inches=None if whole else "tight",
                          facecolor=background.getRgbF() if background else drawn.get_facecolor())

    _export(dialog, save, table)


def copy_figure_to_clipboard(widget):
    """Copy a figure as a picture, as it is on the screen.

    Args:
        widget (QWidget): What the figure is drawn on.
    """
    QApplication.clipboard().setPixmap(widget.grab())


def _formats(pictures, table):
    """The kinds of files that a figure can be saved in; a table only when it has one."""
    return (*pictures, CSV) if table is not None else pictures


def _export(dialog, save, table):
    """Ask for the kind of file and for its place, save it, and tell the user whether that worked.

    Args:
        dialog (ExportDialog): The window that asks for the kind.
        save (callable): Saves a picture, from what the user chose and the path of the file.
        table (pandas.DataFrame | None): What is saved in a CSV file.
    """
    parent, accepted, chosen = dialog.parent(), dialog.exec() == QDialog.DialogCode.Accepted, dialog.collect()
    release_window(dialog)
    if not accepted:
        return
    path, _ = QFileDialog.getSaveFileName(
        parent, "Export Data" if chosen.kind == CSV else "Save Figure", f"{chosen.name}.{chosen.ending}",
        f"{chosen.kind} Files (*.{chosen.ending});;All Files (*)")
    if not path:
        return
    if not path.lower().endswith(f".{chosen.ending}"):
        path += f".{chosen.ending}"
    try:
        if chosen.kind == CSV:
            table.to_csv(path, sep=chosen.separator, index=chosen.index, float_format=f"%.{chosen.digits}f")
        else:
            save(chosen, path)
    except Exception as problem:
        _itk_log.exception("%s could not be saved", path)
        QMessageBox.critical(parent, "Export Error", f"Failed to export figure:\n{problem}")
    else:
        QMessageBox.information(parent, "Saved", f"Saved to:\n{path}")
