"""The windows of the figures on the results canvas.

A node keeps its figures in ``_figures``, each a :class:`FigureView` with a
window and settings of its own. A node that has only one window, such as the
Figure Builder, keeps it in ``_figure_dialog``.

Closing a window only hides it, so that it opens again as the user left it.
The canvas shows a small picture of every figure while the mouse is on its
node; the last one taken also stands in ``_figure_thumbnail`` of the node.
"""

import base64
import logging

from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg
from PySide6.QtCore import (
    QBuffer,
    QByteArray,
    QEvent,
    QIODevice,
    QObject,
    QSettings,
    Qt,
    QTimer,
)
from PySide6.QtGui import QPixmap
from PySide6.QtWidgets import QCheckBox, QMessageBox

from results import classifier_view
from results.canvas.node import deep_copy_config
from widget.windows import free_plot_menus, is_alive, release_window

_itk_log = logging.getLogger("IsotopeTrack.results.canvas.figure_windows")

PICTURE_WIDTH = 400
"""Width of the small picture of a figure, in pixels."""

QUIET = 450
"""How long a figure has to stay as it is before a picture of it is taken, in milliseconds."""


class KeptWindow(QObject):
    """Hides a figure window when it is closed, and takes a picture of the figure when it changed.

    It belongs to the window and goes away with it.
    """

    def __init__(self, window, node, keep):
        """Keep a window.

        Args:
            window (QDialog): The window.
            node (WorkflowNode): Its node; the figure changes when the node does.
            keep (callable): Gets every new picture, a ``QPixmap``.
        """
        super().__init__(window)
        self._keep = keep
        self.closing = False
        self._timer = QTimer(self)
        self._timer.setSingleShot(True)
        self._timer.setInterval(QUIET)
        self._timer.timeout.connect(self.take_picture)
        node.configuration_changed.connect(self._timer.start)
        window.installEventFilter(self)

    def eventFilter(self, window, event):
        """Hide the window in place of closing it, unless it is closed for good."""
        if event.type() != QEvent.Type.Close or self.closing:
            return False
        self.take_picture()
        event.ignore()
        window.hide()
        return True

    def show(self):
        """Show the window in front of the others."""
        window = self.parent()
        window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, False)
        window.show()
        window.raise_()
        window.activateWindow()
        self._timer.start()

    def take_picture(self):
        """Take a small picture of what is drawn in the window, without its buttons."""
        window = self.parent()
        own = getattr(window, "_drawing", None)
        drawing = own() if own else window.findChild(FigureCanvasQTAgg) or window
        picture = drawing.grab()
        if not picture.isNull():
            self._keep(picture.scaledToWidth(PICTURE_WIDTH, Qt.TransformationMode.SmoothTransformation))


def close_for_good(window):
    """Close a window of a node, and free it.

    Args:
        window (QWidget | None): The window; it can be gone already.
    """
    if not is_alive(window):
        return
    kept = window.findChild(KeptWindow)
    if kept is not None:
        kept.closing = True
    window.hide()
    free_plot_menus(window)
    window.close()
    window.deleteLater()


# ── Nodes with several figures ─────────────────────────────────────────


class FigureView:
    """One figure of a node: settings of its own, and the data of the node.

    The window of the figure gets it in place of the node. The settings that
    the user changes stand in ``config``. They take the place of those of the
    node while a method of the node runs that is named ``extract_…``,
    ``classifier_…`` or ``panel_…``. A method with another name sees the
    settings of the node, which nobody changes: it would answer as in a new
    figure, whatever the user chooses. Everything else is that of the node.

    Attributes:
        node (WorkflowNode): The node.
        config (dict): The settings of the figure.
        dialog (QDialog | None): Its window, once it was opened.
        thumbnail (QPixmap | None): The last picture of it.
    """

    OWN = frozenset({"node", "config", "dialog", "thumbnail", "_window_class", "_main_window"})
    WITH_SETTINGS = ("extract_", "classifier_", "panel_")

    def __init__(self, node, window_class, main_window, config=None):
        """Make a figure, without a window yet.

        Args:
            node (WorkflowNode): The node.
            window_class (type): Its window.
            main_window (QWidget | None): The main window.
            config (dict | None): The settings, or None for those of the node.
        """
        self.node = node
        self._window_class, self._main_window = window_class, main_window
        self.config = deep_copy_config(config if config is not None else getattr(node, "config", None))
        self.dialog = self.thumbnail = None

    def __setattr__(self, name, value):
        """Set what belongs to the figure here, and everything else in the node."""
        if name in self.OWN:
            object.__setattr__(self, name, value)
        else:
            setattr(self.node, name, value)

    def __getattr__(self, name):
        """What the node has, with the settings of the figure where they count."""
        if name in self.OWN:
            raise AttributeError(name)
        found = getattr(self.node, name)
        if callable(found) and name.startswith(self.WITH_SETTINGS) and hasattr(self.node, "config"):
            return self._with_settings(found)
        return found

    def _with_settings(self, method):
        """Let a method of the node run with the settings of the figure."""
        def run(*args, **kwargs):
            node = self.node
            usual, node.config = node.config, self.config
            try:
                return method(*args, **kwargs)
            finally:
                node.config = usual

        return run

    def open(self):
        """Show the window of the figure, which is made the first time.

        Returns:
            QDialog: The window.
        """
        if not is_alive(self.dialog):
            self.dialog = self._window_class(self, self._main_window)
            KeptWindow(self.dialog, self.node, self._keep_picture)
        self.dialog.findChild(KeptWindow).show()
        _tell_about_classifier(self.node, self.dialog)
        return self.dialog

    def _keep_picture(self, picture):
        """Keep a picture of the figure, also as that of the node."""
        self.thumbnail = self.node._figure_thumbnail = picture

    def close(self):
        """Take the figure out of the node and free its window."""
        figures = getattr(self.node, "_figures", None) or []
        if self in figures:
            figures.remove(self)
        close_for_good(self.dialog)
        self.dialog = None
        self.node._figure_thumbnail = figures[-1].thumbnail if figures else None


def add_figure(node, window_class, main_window):
    """Open one more figure of a node, with the settings of the one before it.

    Args:
        node (WorkflowNode): The node.
        window_class (type): The window of its figures.
        main_window (QWidget | None): The main window.

    Returns:
        FigureView: The figure.
    """
    figures = getattr(node, "_figures", None) or []
    figure = FigureView(node, window_class, main_window, figures[-1].config if figures else None)
    node._figures = [*figures, figure]
    _itk_log.info("Figure %d of %s", len(node._figures), type(node).__name__)
    figure.open()
    return figure


def saved_figures(node):
    """What a project keeps of the figures of a node.

    Args:
        node (WorkflowNode): The node.

    Returns:
        list[dict]: For each figure its settings, ``"config"``, and its
        picture, ``"thumb"``, as a PNG in base64 or None.
    """
    return [{"config": dict(figure.config or {}), "thumb": _encoded(figure.thumbnail)}
            for figure in getattr(node, "_figures", None) or []]


def restore_figures(node, window_class, main_window, saved):
    """Bring the figures of a node back from a project, without opening their windows.

    Args:
        node (WorkflowNode): The node.
        window_class (type): The window of its figures.
        main_window (QWidget | None): The main window.
        saved (list[dict]): What :func:`saved_figures` gives. Older projects
            have the settings alone.
    """
    figures = []
    for entry in saved or []:
        known = isinstance(entry, dict) and "config" in entry
        figure = FigureView(node, window_class, main_window, (entry["config"] if known else entry) or {})
        figure.thumbnail = _decoded(entry.get("thumb")) if known else None
        figures.append(figure)
    if figures:
        node._figures = figures
        if figures[-1].thumbnail is not None:
            node._figure_thumbnail = figures[-1].thumbnail


def _encoded(picture):
    """A picture as a PNG in base64, or None."""
    if picture is None or picture.isNull():
        return None
    data = QByteArray()
    buffer = QBuffer(data)
    buffer.open(QIODevice.OpenModeFlag.WriteOnly)
    picture.save(buffer, "PNG")
    buffer.close()
    return base64.b64encode(data.data()).decode("ascii")


def _decoded(text):
    """The picture that :func:`_encoded` wrote, or None when there is none."""
    picture = QPixmap()
    try:
        found = bool(text) and picture.loadFromData(base64.b64decode(text), "PNG")
    except ValueError:
        _itk_log.exception("The picture of a figure in the project cannot be read")
        found = False
    return picture if found else None


# ── Nodes with one window ──────────────────────────────────────────────


def show_only_window(node, make):
    """Show the window of a node that has only one.

    Args:
        node (WorkflowNode): The node.
        make (callable): Makes the window, the first time.

    Returns:
        QDialog: The window.
    """
    if not is_alive(getattr(node, "_figure_dialog", None)):
        node._figure_dialog = make()
        KeptWindow(node._figure_dialog, node, lambda picture: setattr(node, "_figure_thumbnail", picture))
    node._figure_dialog.findChild(KeptWindow).show()
    _tell_about_classifier(node, node._figure_dialog)
    return node._figure_dialog


def take_first_picture(node, make):
    """Take a picture of the figure of a node that has none open.

    Its window is made off the screen, and freed once the picture is there.

    Args:
        node (WorkflowNode): The node.
        make (callable): Makes the window.
    """
    window = make()
    kept = KeptWindow(window, node, lambda picture: setattr(node, "_figure_thumbnail", picture))
    window.setAttribute(Qt.WidgetAttribute.WA_DontShowOnScreen, True)
    window.show()

    def finish():
        kept.take_picture()
        close_for_good(window)

    QTimer.singleShot(300, window, finish)


def free_figures(node):
    """Free all figure windows of a node that is taken from the canvas.

    The undo history keeps the node, and would keep the windows with all that
    they draw. A node that comes back makes its windows again.

    Args:
        node (WorkflowNode): The node.
    """
    close_for_good(getattr(node, "_figure_dialog", None))
    node._figure_dialog = None
    for figure in getattr(node, "_figures", None) or []:
        close_for_good(figure.dialog)
        figure.dialog = None
    node._figures = []


# ── Figures that cannot show the groups of a classifier yet ────────────


def _tell_about_classifier(node, window):
    """Tell the user once for every kind of figure that it leaves out the groups of a Particle Classifier.

    The message comes when the window is on the screen, not before.

    Args:
        node (WorkflowNode): The node of the figure.
        window (QDialog): Its window.
    """
    kind = getattr(node, "node_type", None)
    if (classifier_view.classifier_support_is_wip(kind) and getattr(node, "_classifier_was_stripped", False)
            and not _settings().value(_hidden(kind), False, type=bool)):
        QTimer.singleShot(0, window, lambda: _show_classifier_message(node, window))


def _show_classifier_message(node, window):
    """Say that a figure shows the isotopes as if there were no classifier."""
    kind = node.node_type
    box = QMessageBox(window)
    box.setIcon(QMessageBox.Icon.Information)
    box.setWindowTitle("Classifier not supported by this chart yet")
    box.setText(
        f"<b>{getattr(node, 'title', None) or kind}</b> does not support the Particle Classifier yet.<br><br>"
        "A classifier is connected upstream, but this chart is ignoring it "
        "completely: it is plotting the original isotopes, exactly as if no "
        "classifier were attached. Group names will not appear, and "
        "double-counted particles are counted once.<br><br>"
        "This is deliberate. Reading classifier output without support for "
        "it would show one synthetic \"isotope\" per group and produce "
        "misleading numbers.<br><br>"
        "Charts that <i>do</i> support the classifier today: histogram, "
        "element bar chart, box plot, heatmap, and correlation matrix.")
    never_again = QCheckBox("Don't show this again for this chart type")
    box.setCheckBox(never_again)
    box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
    box.exec()
    if never_again.isChecked():
        _settings().setValue(_hidden(kind), True)
    release_window(box)


def _settings():
    """Where the app keeps what the user does not want to see again."""
    return QSettings("IsotopeTrack", "IsotopeTrack")


def _hidden(kind):
    """The setting for whether the message is hidden for a kind of figure."""
    return f"hide_classifier_wip_notice_{kind}"
