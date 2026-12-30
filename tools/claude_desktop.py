"""The link with Claude Desktop: what the user chose, and how IsotopeTrack gets into Claude Desktop.

There are two ways. "Set up" makes a small extension, an ``.mcpb`` file, and opens it with Claude Desktop, where the user
clicks "Install". The other way is for when that does not work: an entry in ``claude_desktop_config.json``, which Claude
Desktop reads only when it starts. Nothing else in that file is touched, and a copy from before is kept beside it.
"""

from __future__ import annotations

import json
import logging
import os
import shutil
import subprocess
import sys
import tempfile
import zipfile
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QSettings, QUrl
from PySide6.QtGui import QDesktopServices

from tools.claude_bridge import ARGUMENT, TOOLS, link_file, seen_file
from utils.app_version import __version__

_itk_log = logging.getLogger("IsotopeTrack.tools.claude_desktop")

NAME = "IsotopeTrack"
"""How the entry is called in the settings file."""

FILE = "claude_desktop_config.json"
COPY = "claude_desktop_config.before_isotopetrack.json"

READY, INSTALLED, MISSING, OTHER, NO_CLAUDE, BROKEN = "ready", "installed", "missing", "other", "no claude", "broken"
"""The states of :func:`state`."""

ENABLED, PRIVATE, ASK, SHOWN = "claude_link/enabled", "claude_link/private", "claude_link/ask", "claude_link/shown"
DEFAULTS = {ENABLED: False, PRIVATE: True, ASK: True, SHOWN: False}
"""Hidden (see :mod:`ui.claude_entry`), off, and careful when it is on."""


def _settings() -> QSettings:
    """Where the choices are kept."""
    return QSettings("IsotopeTrack", "IsotopeTrack")


def chosen(key) -> bool:
    """What the user chose.

    Args:
        key (str): One of :data:`DEFAULTS`.
    """
    return _settings().value(key, DEFAULTS[key], type=bool)


def choose(key, on):
    """Keep what the user chose, see :func:`chosen`."""
    _settings().setValue(key, bool(on))


def folders() -> list[Path]:
    """The folders where Claude Desktop keeps its settings, when it is on this computer."""
    if sys.platform == "darwin":
        places = [Path.home() / "Library" / "Application Support" / "Claude"]
    elif sys.platform == "win32":
        local = Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local")
        places = [*sorted((local / "Claude-Data").glob("*claude_*")), Path(os.environ.get("APPDATA") or Path.home() / "AppData" / "Roaming") / "Claude"]
    else:
        places = [Path(os.environ.get("XDG_CONFIG_HOME") or Path.home() / ".config") / "Claude"]
    return [place for place in places if place.is_dir()]


def entry() -> dict:
    """What Claude Desktop starts: this app as the small program of :mod:`tools.claude_bridge`."""
    if getattr(sys, "frozen", False):
        return {"command": sys.executable, "args": [ARGUMENT]}
    return {"command": sys.executable, "args": [str(Path(__file__).resolve().parents[1] / "Run.py"), ARGUMENT]}


def _read(folder) -> dict | None:
    """The settings of a folder; None when the file cannot be read as settings."""
    path = folder / FILE
    if not path.exists():
        return {}
    try:
        settings = json.loads(path.read_text("utf-8") or "{}")
    except (OSError, ValueError):
        return None
    return settings if isinstance(settings, dict) and isinstance(settings.get("mcpServers", {}), dict) else None


def state() -> str:
    """Whether Claude Desktop knows IsotopeTrack.

    Returns:
        str: :data:`READY` with an entry in its settings file; :data:`INSTALLED` when it started this IsotopeTrack without
        one, so that it has the extension; :data:`MISSING`; :data:`OTHER` when the entry starts another IsotopeTrack, such as after it was
        moved; :data:`NO_CLAUDE` without Claude Desktop, and :data:`BROKEN` when its file cannot be read.
    """
    there = folders()
    if not there:
        return NO_CLAUDE
    found = [_read(folder) for folder in there]
    if None in found:
        return BROKEN
    entries = [settings.get("mcpServers", {}).get(NAME) for settings in found]
    if None in entries:
        return INSTALLED if _was_started() else MISSING
    return READY if all(one == entry() for one in entries) else OTHER


def _was_started() -> bool:
    """Whether Claude Desktop has started this IsotopeTrack before."""
    try:
        seen = json.loads(seen_file().read_text("utf-8"))
        mine = entry()
        return seen["program"] == mine["command"] and (len(mine["args"]) == 1 or seen["script"] == mine["args"][0])
    except (OSError, ValueError, KeyError, TypeError):
        return False


def _write(folder, settings):
    """Replace the file at once, so that it is never half written."""
    path = folder / FILE
    if path.exists():
        shutil.copy2(path, folder / COPY)
    number, new = tempfile.mkstemp(dir=folder, prefix=FILE, suffix=".new")
    try:
        with os.fdopen(number, "w", encoding="utf-8") as file:
            json.dump(settings, file, indent=2, ensure_ascii=False)
        os.replace(new, path)
    except OSError:
        Path(new).unlink(missing_ok=True)
        raise


@dataclass(frozen=True)
class Done:
    """How it went.

    Attributes:
        worked (bool): Whether the file was changed.
        words (str): For the user.
    """

    worked: bool
    words: str


def _change(edit, words) -> Done:
    """Change the entry in the files of Claude Desktop."""
    there = folders()
    if not there:
        return Done(False, "Claude Desktop was not found on this computer. Install it and open it once, then try again.")
    found = [_read(folder) for folder in there]
    if None in found:
        return Done(False, f"The settings file of Claude Desktop ({FILE}) could not be read, so it was not changed.")
    try:
        for folder, settings in zip(there, found):
            servers = dict(settings.get("mcpServers", {}))
            edit(servers)
            _write(folder, {**settings, "mcpServers": servers})
    except OSError as problem:
        _itk_log.warning("The settings of Claude Desktop could not be changed: %s", problem)
        return Done(False, f"The settings of Claude Desktop could not be changed: {problem.strerror or problem}.")
    return Done(True, words)


def make_extension(path):
    """Write the extension for Claude Desktop: a description of what it starts, which is this IsotopeTrack.

    Args:
        path (Path): The ``.mcpb`` file.
    """
    systems = {"darwin": "darwin", "win32": "win32"}
    described = {
        "manifest_version": "0.3", "name": "isotopetrack", "display_name": NAME, "version": __version__,
        "description": "Ask questions about the particle data that is open in IsotopeTrack on this computer.",
        "author": {"name": "IsotopeTrack"},
        "server": {"type": "binary", "entry_point": "server/claude_bridge.py", "mcp_config": {**entry(), "env": {}}},
        "tools": [{"name": tool["name"], "description": tool["description"]} for tool in TOOLS],
        "compatibility": {"platforms": [systems.get(sys.platform, "linux")]}}
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as file:
        file.writestr("manifest.json", json.dumps(described, indent=2))
        file.writestr("server/claude_bridge.py", f"# Claude Desktop starts IsotopeTrack itself, with {ARGUMENT}. This file is not used.\n")


def _open_extension(path) -> bool:
    """Open the extension with Claude Desktop."""
    if sys.platform == "darwin":
        return subprocess.run(["open", "-a", "Claude", str(path)], capture_output=True).returncode == 0
    return QDesktopServices.openUrl(QUrl.fromLocalFile(str(path)))


def set_up() -> Done:
    """Give IsotopeTrack to Claude Desktop, which asks the user to install it."""
    now = state()
    if now in (OTHER, NO_CLAUDE, BROKEN):
        return set_up_by_file()
    path = link_file().with_name("IsotopeTrack.mcpb")
    try:
        seen_file().unlink(missing_ok=True)
        make_extension(path)
        opened = _open_extension(path)
    except OSError as problem:
        _itk_log.warning("The extension for Claude Desktop could not be made: %s", problem)
        opened = False
    return Done(True, INSTALL) if opened else set_up_by_file()


INSTALL = "Now click \"Install\" in Claude Desktop. Nothing happens there? Click \"Other way\"."


def set_up_by_file() -> Done:
    """Add IsotopeTrack to the settings file of Claude Desktop."""
    return _change(lambda servers: servers.__setitem__(NAME, entry()), "Done. Now quit Claude Desktop and open it again.")


def take_out() -> Done:
    """Take IsotopeTrack out of the settings file of Claude Desktop."""
    done = _change(lambda servers: servers.pop(NAME, None), "IsotopeTrack was taken out of Claude Desktop.")
    if done.worked:
        seen_file().unlink(missing_ok=True)
    return done


def open_claude() -> bool:
    """Bring Claude Desktop to the front.

    Returns:
        bool: Whether it could be asked to.
    """
    if sys.platform == "darwin":
        return subprocess.run(["open", "-a", "Claude"], capture_output=True).returncode == 0
    return QDesktopServices.openUrl(QUrl("claude://"))
