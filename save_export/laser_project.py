"""Files of the laser window: its images with their numbers, and how they were shown.

A file is a zip archive with ``about.json`` and an array for each image that was worked out, so an image opens again
without its run folders. They are only needed for another pixel or delay, and for the shots.
"""
from __future__ import annotations

import io
import json
import os
import zipfile
from dataclasses import asdict, fields
from pathlib import Path

import numpy as np

from core.laser.image import LaserImage
from core.laser.lines import LaserLine

ENDING = ".itlaser"
FORMAT, VERSION = "IsotopeTrack laser project", 1
ARRAYS = "masses", "net", "blank", "blank_sd"
NUMBERS = "pixel", "dwell", "spectra", "together", "delays", "shots", "lost"
"""What is kept of a :class:`core.laser.image.LaserImage`, besides its name and its lines."""

TUPLES = "cell_gas", "together"
"""Lists of a line in the file that are tuples in the app."""


def save(path, images, made, shown):
    """Write a file. A file that is there already is only replaced when all went well.

    Args:
        path (str | Path): Where to.
        images (list[tuple[str, list[LaserLine]]]): Name and lines of each image.
        made (list[LaserImage | None]): What was worked out for each, None for what was not opened yet.
        shown (dict): How the window shows them, plain values only.
    """
    path = Path(path)
    about = {"format": FORMAT, "version": VERSION, "shown": shown, "images": []}
    part = path.with_name(path.name + ".part")
    try:
        with zipfile.ZipFile(part, "w", zipfile.ZIP_DEFLATED, compresslevel=4) as file:
            for number, ((name, rows), image) in enumerate(zip(images, made)):
                kept = {"name": name, "rows": [asdict(row) for row in rows], "made": None}
                if image is not None:
                    kept["made"] = {**{one: _plain(getattr(image, one)) for one in NUMBERS},
                                    "rows": [asdict(row) for row in image.rows]}
                    for one in ARRAYS:
                        data = io.BytesIO()
                        np.save(data, getattr(image, one), allow_pickle=False)
                        file.writestr(f"{number}/{one}.npy", data.getvalue())
                about["images"].append(kept)
            file.writestr("about.json", json.dumps(about, default=_plain))
        os.replace(part, path)
    except BaseException:
        part.unlink(missing_ok=True)
        raise


def load(path):
    """Read a file of :func:`save`.

    Args:
        path (str | Path): The file.

    Returns:
        tuple[list, list, dict]: The images, what was worked out for each, and how they were shown.

    Raises:
        ValueError: It is no such file, or one of a newer version.
        OSError: It cannot be read.
    """
    try:
        with zipfile.ZipFile(path) as file:
            about = json.loads(file.read("about.json"))
            if about.get("format") != FORMAT:
                raise ValueError("This is not a laser project.")
            if about["version"] > VERSION:
                raise ValueError("This laser project was saved with a newer version of the app.")
            images, made = [], []
            for number, kept in enumerate(about["images"]):
                images.append((kept["name"], [_line(row) for row in kept["rows"]]))
                made.append(None if kept["made"] is None else LaserImage(
                    name=kept["name"], rows=[_line(row) for row in kept["made"]["rows"]],
                    **{one: _numbers(file, f"{number}/{one}.npy") for one in ARRAYS},
                    **{one: kept["made"][one] for one in NUMBERS}))
            return images, made, about["shown"]
    except (zipfile.BadZipFile, KeyError, TypeError, json.JSONDecodeError) as error:
        raise ValueError("This is not a laser project, or the file is damaged.") from error


def _numbers(file, name):
    return np.load(io.BytesIO(file.read(name)), allow_pickle=False)


def _plain(value):
    """A value of NumPy as one that JSON knows."""
    if isinstance(value, (np.generic, np.ndarray)):
        return value.tolist()
    if isinstance(value, (list, tuple)):
        return [_plain(one) for one in value]
    return value


def _line(kept):
    """A line from the file; what a newer version added is left out."""
    known = {one.name for one in fields(LaserLine)}
    return LaserLine(**{name: tuple(value) if name in TUPLES else value for name, value in kept.items() if name in known})
