"""No window has something of its own under the name of a function of Qt that the app calls."""

import ast
import importlib
from pathlib import Path

from PySide6.QtWidgets import QApplication, QWidget

ROOT = Path(__file__).resolve().parent.parent
CALLED = {"window", "width", "height", "size", "rect", "pos", "font", "event", "eventFilter", "show", "hide", "close",
          "update", "resize", "move", "isVisible", "geometry", "windowTitle", "objectName", "deleteLater"}
"""Functions that are called for any widget, for example by the filters of the whole app."""


def own_names(path):
    """Class, name and line of each ``self.name = …`` with a name of :data:`CALLED`."""
    for cls in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
        if isinstance(cls, ast.ClassDef):
            for node in ast.walk(cls):
                if (isinstance(node, ast.Attribute) and isinstance(node.ctx, ast.Store) and node.attr in CALLED
                        and isinstance(node.value, ast.Name) and node.value.id == "self"):
                    yield cls.name, node.attr, node.lineno


def test_no_function_of_qt_is_covered():
    """``self.window = QCheckBox()`` made every ``widget.window()`` fail, which a filter calls for each event."""
    QApplication.instance() or QApplication([])
    covered = []
    for folder in ("ui", "tools", "widget", "results", "calibration_methods", "loading", "utils"):
        for path in sorted((ROOT / folder).rglob("*.py")):
            for cls, name, line in own_names(path):
                module = ".".join(path.relative_to(ROOT).with_suffix("").parts)
                made = getattr(importlib.import_module(module), cls, None)
                if isinstance(made, type) and issubclass(made, QWidget) and callable(getattr(QWidget, name, None)):
                    covered.append(f"{path.relative_to(ROOT)}:{line} {cls}.{name}")
    assert covered == []
