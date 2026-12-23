"""One native macOS Open panel for every IsotopeTrack import.

On macOS the panel takes Nu folders, run folders, data files and TOFWERK
files together, with several picked at once, and the type of each item is
worked out from what was picked; the "Select Data Source" step is not
needed there. Elsewhere, or when the native panel cannot be shown,
:func:`run_native_import` returns False and the caller keeps its own
dialogs.
"""

import logging
import sys
from pathlib import Path

from PySide6.QtWidgets import QMessageBox

from loading.vitesse_loading import expand_nu_run_folders

_itk_log = logging.getLogger("IsotopeTrack.ui.native_picker")

DATA_FILE_SUFFIXES = ('.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb')
TYPE_NAMES = {'nu': "Nu folders", 'csv': "data files", 'tofwerk': "TOFWERK files"}


def native_panel_available():
    """Whether the native macOS Open panel can be used here.

    Returns:
        bool: True on macOS with PyObjC installed.
    """
    if sys.platform != "darwin":
        return False
    try:
        import AppKit
    except ImportError:
        return False
    return hasattr(AppKit, "NSOpenPanel")


def pick_items(title="Import Data"):
    """Open the native panel with files and folders allowed, several at once.

    Args:
        title (str): Panel title.

    Returns:
        list[str] | None: Picked paths, or None when cancelled.
    """
    from AppKit import NSModalResponseOK, NSOpenPanel
    panel = NSOpenPanel.openPanel()
    panel.setCanChooseFiles_(True)
    panel.setCanChooseDirectories_(True)
    panel.setAllowsMultipleSelection_(True)
    panel.setTreatsFilePackagesAsDirectories_(True)
    panel.setTitle_(title)
    panel.setMessage_("Select Nu sample or run folders, data files (CSV, TXT, Excel) "
                      "or TOFWERK files. ⌘-click to pick several.")
    panel.setPrompt_("Import")
    if panel.runModal() != NSModalResponseOK:
        return None
    return [str(url.path()) for url in panel.URLs()]


def group_by_type(paths):
    """Sort picked items by data type, in the order the types were first picked.

    Folders go through :func:`expand_nu_run_folders`, so a run folder brings
    every sample folder inside it.

    Args:
        paths (list[str]): Picked files and folders.

    Returns:
        tuple[dict, list]: Type (``'nu'``, ``'csv'``, ``'tofwerk'``) -> paths,
        in picking order, and the items that are none of these.
    """
    groups, skipped = {}, []
    for raw in paths:
        p = Path(raw)
        if p.is_dir():
            folders = [f for f in expand_nu_run_folders([raw]) if (Path(f) / "run.info").exists()]
            if folders:
                groups.setdefault('nu', []).extend(folders)
            else:
                skipped.append(raw)
        elif p.suffix.lower() == '.h5':
            groups.setdefault('tofwerk', []).append(raw)
        elif p.suffix.lower() in DATA_FILE_SUFFIXES:
            groups.setdefault('csv', []).append(raw)
        else:
            skipped.append(raw)
    return groups, skipped


def run_native_import(parent, handlers, other_types=None, title="Import Data"):
    """Import through the native panel, when there is one.

    Args:
        parent (QWidget): Window asking for the import.
        handlers (dict): Type -> callable taking the list of paths of that type.
        other_types (callable | None): Called as ``other_types(type, paths)``
            for every type after the first one picked, e.g. to open them in a
            new window. When None, picking several types shows a message and
            loads nothing.
        title (str): Panel title.

    Returns:
        bool: True when the native panel was used (even if cancelled); False
        when the caller should show its own dialogs.
    """
    if not native_panel_available():
        return False
    try:
        picked = pick_items(title)
    except Exception:
        _itk_log.exception("Native Open panel failed; using the Qt dialogs")
        return False
    if not picked:
        return True

    groups, skipped = group_by_type(picked)
    groups = {t: p for t, p in groups.items() if t in handlers}
    if skipped:
        names = "\n".join(Path(s).name for s in skipped[:10])
        more = f"\n… and {len(skipped) - 10} more" if len(skipped) > 10 else ""
        QMessageBox.information(
            parent, "Some items skipped",
            f"These items are not Nu folders, data files or TOFWERK files:\n\n{names}{more}")
    if not groups:
        return True

    if len(groups) > 1 and other_types is None:
        kinds = ", ".join(TYPE_NAMES[t] for t in groups)
        QMessageBox.information(
            parent, "Choose one type of data",
            f"You picked several types of data ({kinds}).\n\n"
            "Please choose one type of data at a time.")
        return True

    types = list(groups)
    try:
        handlers[types[0]](groups[types[0]])
        for other in types[1:]:
            other_types(other, groups[other])
    except Exception as exc:
        _itk_log.exception("Import from the native Open panel failed")
        QMessageBox.critical(parent, "Import Error", f"Error importing data: {exc!s}")
    return True
