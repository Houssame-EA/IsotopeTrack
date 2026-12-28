"""The acquisition method saved in a Nu run folder.

Nu Instruments software puts a copy of the method into every run folder, a
JSON file that ends in ``.method``: the mass range, the settings of the
hexapole, the quadrupole and the autoblanking, and the masses that are skipped.
"""
from __future__ import annotations

import json
import logging
from pathlib import Path, PureWindowsPath

from loading.vitesse_loading import read_run_info

_itk_log = logging.getLogger("IsotopeTrack.loading.nu_method")


def read_nu_method(folder):
    """Read the method a Nu run was measured with.

    Args:
        folder (str | Path): Nu run folder.

    Returns:
        dict | None: Content of the method file, None without one. When the
        folder holds several, it is the one named in ``run.info``.
    """
    folder = Path(folder)
    files = sorted(f for f in folder.glob("*.method") if not f.name.startswith("._"))
    if not files:
        return None
    if len(files) > 1:
        used = PureWindowsPath((read_run_info(folder) or {}).get("MethodFile") or "").name
        files.sort(key=lambda f: f.name != used)
    try:
        with open(files[0], encoding="utf-8", errors="replace") as fp:
            method = json.load(fp)
    except (OSError, ValueError):
        _itk_log.exception("Could not read %s", files[0])
        return None
    return method if isinstance(method, dict) else None
