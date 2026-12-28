"""The two small menus beside the question: which model answers, and with how much effort."""
from __future__ import annotations

import logging
import threading

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QActionGroup
from PySide6.QtWidgets import QMenu, QToolButton

from results.ai.effort import EFFORTS, effort_of
from results.ai.memory import (
    fmt_gb,
    folder_weight_bytes,
    mlx_model_folder,
    needed_bytes,
)
from results.ai.servers import (
    MLX_BASE,
    discover_local_models,
    fetch_ollama_details,
    fetch_ollama_model_context,
)

_itk_log = logging.getLogger("IsotopeTrack.results.ai.model_menu")

GROUPS = (("ollama", "Ollama"), ("mlx", "MLX"))


def short_name(model):
    """The last part of a model's name or folder."""
    return (model or "").rstrip("/").split("/")[-1]


def find_models(mlx_host):
    """Every model on this computer. Takes some seconds when a server does not answer.

    Args:
        mlx_host (str): Address of the MLX server.

    Returns:
        list[dict]: ``backend``, ``model``, ``bytes`` (0 when not known) and
        ``context`` (0 when not known) of each.
    """
    sizes, found = fetch_ollama_details(), []
    for entry in discover_local_models(mlx_host or MLX_BASE):
        backend, model = entry["backend"], entry["model"]
        if any((backend, model) == (other["backend"], other["model"]) for other in found):
            continue
        if backend == "ollama":
            size, context = (sizes.get(model) or {}).get("bytes", 0), fetch_ollama_model_context(model, timeout=2)
        else:
            folder = mlx_model_folder(model)
            size, context = folder_weight_bytes(folder) if folder else 0, 0
        found.append({"backend": backend, "model": model, "bytes": int(size or 0), "context": int(context or 0)})
    return found


class ModelFinder(QObject):
    """Looks for the models in a thread, so that the window never waits.

    Attributes:
        found (Signal): The models, see :func:`find_models`.
    """

    found = Signal(list)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.models, self._thread = [], None
        self.found.connect(self._keep)

    def _keep(self, models):
        self.models = models

    def look(self, mlx_host):
        """Look for them, unless that is going on already.

        Args:
            mlx_host (str): Address of the MLX server.
        """
        if self._thread is not None and self._thread.is_alive():
            return

        def work():
            try:
                models = find_models(mlx_host)
            except Exception:
                _itk_log.exception("Could not look for the models")
                return
            try:
                self.found.emit(models)
            except RuntimeError:
                _itk_log.debug("The window was closed before the models were found")

        self._thread = threading.Thread(target=work, daemon=True)
        self._thread.start()


class _MenuButton(QToolButton):
    def __init__(self, tip):
        super().__init__()
        self.setObjectName("aiPick")
        self.setToolTip(tip)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextOnly)
        menu = QMenu(self)
        menu.setToolTipsVisible(True)
        self.setMenu(menu)


class ModelButton(_MenuButton):
    """Shows the model and lets the user take another one, also in the middle of a conversation.

    Attributes:
        chosen (Signal): One of the found models.
        settings_wanted (Signal): The user wants the settings.
    """

    chosen = Signal(dict)
    settings_wanted = Signal()

    def __init__(self, finder):
        super().__init__("The model that answers. Another one can be chosen at any time")
        self.finder, self.cfg = finder, {}
        self.menu().aboutToShow.connect(self._open)
        finder.found.connect(lambda _models: self._fill())

    def show_cfg(self, cfg, later=None):
        """Show the model of the settings.

        Args:
            cfg (dict): Settings that are in use.
            later (dict | None): Settings that begin with the next question.
        """
        self.cfg = later or cfg
        name = short_name(self.cfg.get("model") or self.cfg.get("custom_model")) or "Choose a model"
        self.setText(f"{name if len(name) <= 30 else name[:29] + '…'}{'  (next)' if later else ''}  ▾")

    def _open(self):
        self._fill()
        self.finder.look(self.cfg.get("mlx_host"))

    def _fill(self):
        menu, group = self.menu(), None
        menu.clear()
        models = self.finder.models
        for backend, title in GROUPS:
            own = [model for model in models if model["backend"] == backend]
            if not own:
                continue
            if group is not None:
                menu.addSeparator()
            menu.addAction(title).setEnabled(False)
            group = group or QActionGroup(menu)
            for model in own:
                size = f"   ·   ~{fmt_gb(needed_bytes(model['bytes']))}" if model["bytes"] else ""
                action = menu.addAction(short_name(model["model"]) + size)
                action.setToolTip(model["model"])
                action.setCheckable(True)
                action.setChecked((backend, model["model"]) == (self.cfg.get("backend"), self.cfg.get("model")))
                group.addAction(action)
                action.triggered.connect(lambda _checked=False, model=model: self.chosen.emit(model))
        if not models:
            menu.addAction("Looking for models…").setEnabled(False)
        menu.addSeparator()
        menu.addAction("More settings…").triggered.connect(self.settings_wanted)


class EffortButton(_MenuButton):
    """Shows the effort and lets the user take another one.

    Attributes:
        chosen (Signal): Its name.
    """

    chosen = Signal(str)

    def __init__(self):
        super().__init__("Effort: how much the model works on an answer. More effort is slower and needs more memory")
        self._actions, group = {}, QActionGroup(self)
        for name, level in EFFORTS.items():
            action = self.menu().addAction(f"{name}   ·   {level.about}")
            action.setCheckable(True)
            group.addAction(action)
            action.triggered.connect(lambda _checked=False, name=name: self.chosen.emit(name))
            self._actions[name] = action

    def show_cfg(self, cfg):
        """Show the effort of the settings."""
        name = effort_of(cfg).name
        self._actions[name].setChecked(True)
        self.setText(f"{name}  ▾")
