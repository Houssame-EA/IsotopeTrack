"""Try the native macOS Open panel for IsotopeTrack imports.

Opens NSOpenPanel with files and folders allowed together and multiple
selection on, then lists what IsotopeTrack would detect for each item:
a Nu sample folder, a run folder holding several samples, a TOFWERK file
or a data file. It needs a Mac and a display, so it is run by hand:

    python3 tests/manual_native_picker.py
"""

import sys
from pathlib import Path

from PySide6.QtWidgets import (QApplication, QLabel, QPushButton, QTextEdit,
                               QVBoxLayout, QWidget)

DATA_FILE_SUFFIXES = {'.csv', '.txt', '.xls', '.xlsx', '.xlsm', '.xlsb'}


def classify(path):
    """What IsotopeTrack would load from one picked item.

    Args:
        path (Path): File or folder picked in the panel.

    Returns:
        str: Description of the detected type.
    """
    if path.is_dir():
        if (path / "run.info").exists():
            return "Nu sample folder"
        samples = [c for c in path.iterdir() if c.is_dir() and (c / "run.info").exists()]
        if samples:
            return f"Nu run folder with {len(samples)} sample(s)"
        return "folder without Nu data (would be skipped)"
    suffix = path.suffix.lower()
    if suffix == '.h5':
        return "TOFWERK file"
    if suffix in DATA_FILE_SUFFIXES:
        return "data file (CSV / text / Excel)"
    return "unsupported file (would be skipped)"


def pick_native():
    """Open the native macOS panel with files and folders, several at once.

    Returns:
        list[Path] | None: Picked items, or None when the panel was cancelled.
    """
    from AppKit import NSModalResponseOK, NSOpenPanel
    panel = NSOpenPanel.openPanel()
    panel.setCanChooseFiles_(True)
    panel.setCanChooseDirectories_(True)
    panel.setAllowsMultipleSelection_(True)
    panel.setTreatsFilePackagesAsDirectories_(True)
    panel.setTitle_("Import Data")
    panel.setMessage_("Select Nu sample or run folders, data files or TOFWERK files "
                      "(⌘-click to pick several)")
    panel.setPrompt_("Import")
    if panel.runModal() != NSModalResponseOK:
        return None
    return [Path(str(url.path())) for url in panel.URLs()]


def main():
    """Show a small window with a button that opens the panel and lists the result."""
    app = QApplication(sys.argv)
    window = QWidget()
    window.setWindowTitle("Native picker test")
    layout = QVBoxLayout(window)
    layout.addWidget(QLabel("Click the button and pick a mix of folders and files."))
    button = QPushButton("Open native panel")
    output = QTextEdit()
    output.setReadOnly(True)
    layout.addWidget(button)
    layout.addWidget(output)

    def on_click():
        try:
            picked = pick_native()
        except ImportError:
            output.setPlainText("pyobjc is missing: pip install pyobjc-framework-Cocoa")
            return
        if picked is None:
            output.setPlainText("Cancelled.")
            return
        lines = [f"{len(picked)} item(s) picked:", ""]
        lines += [f"{p.name}  →  {classify(p)}" for p in picked]
        output.setPlainText("\n".join(lines))

    button.clicked.connect(on_click)
    window.resize(620, 420)
    window.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
