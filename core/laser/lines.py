"""The lines of a laser, and which of them make one image."""
from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass

import numpy as np

SAME_PLACE = 0.6
"""How much of a spot, or of the usual distance, two lines of an image may be out of place."""

RIGHT, LEFT, DOWN, UP, SPOT = range(5)
"""How the laser goes, with the numbers of a ``laser.info``."""

WIDEST = 3.0
"""An even image is at most so many times as wide as its longest line."""

EVENLY = 3
"""An even image has at least this many lines."""


@dataclass(frozen=True)
class LaserLine:
    """A line that the laser drew, and where its run is.

    Attributes:
        path (str): The run folder.
        number (int): Its number in the plan of the laser.
        name (str): What the user called it.
        image (str): The image that the plan puts it in, often empty.
        run (str): Name of the measurement.
        x, y, z (float): Where it begins on the stage, in µm.
        step (float): Distance between two shots, in µm.
        spot (float): Width of the laser spot, in µm.
        shots (int): Number of shots.
        rate (float): Shots per s, 0 when it is not known.
        fluence (float): In J/cm², 0 when it is not known.
        time (str): When it was measured, such as ``"12:37"``; empty when it is not known.
        direction (int): :data:`RIGHT`, :data:`LEFT`, :data:`DOWN` or :data:`UP`, or :data:`SPOT`
            when the laser stays at one place. The step of a spot is one shot.
        transit (float | None): Time from a shot to its signal in s, as it is in the file of the run.
        part (int): Its place among the lines of its run.
        changes (bool): Whether the file says that this time changes during the run ("Non-uniform" in Codaq).
        cell_gas (tuple[float]): Flows of the gases in the reaction cell in mL/min; empty when they are not known.
        together (tuple[int]): Planned shots of all lines of its run, empty when it is the only one.
    """

    path: str
    number: int
    name: str
    image: str
    run: str
    x: float
    y: float
    z: float
    step: float
    spot: float
    shots: int
    rate: float
    fluence: float
    time: str = ""
    direction: int = RIGHT
    transit: float | None = None
    changes: bool = False
    cell_gas: tuple = ()
    part: int = 0
    together: tuple = ()

    @property
    def key(self):
        """tuple[str, int]: Which line it is, among all runs."""
        return self.path, self.part

    @property
    def settings(self):
        """tuple: What all lines of an image have in common: step, spot, rate, and how they lie."""
        return self.step, self.spot, self.rate, self.is_vertical, self.is_spot

    @property
    def is_spot(self):
        """bool: Whether the laser stays at one place."""
        return self.direction == SPOT

    @property
    def is_vertical(self):
        """bool: Whether it goes down or up."""
        return self.direction in (DOWN, UP)

    @property
    def is_backwards(self):
        """bool: Whether it goes to the left or up, so that its first shot is at its far end."""
        return self.direction in (LEFT, UP)

    @property
    def along(self):
        """float: Where its near end is, in the direction of the line, in µm."""
        begin = self.y if self.is_vertical else self.x
        return begin - self.length if self.is_backwards else begin

    @property
    def across(self):
        """float: Where it is in the other direction, in µm."""
        return self.x if self.is_vertical else self.y

    @property
    def length(self):
        """float: Length of the line in µm."""
        return self.shots * self.step

    @property
    def speed(self):
        """float: How fast the spot moves, in µm/s."""
        return self.step * self.rate


def _begin(name):
    """A name without the number of the line at its end."""
    return re.sub(r"[\s_\-#]*\d+\s*$", "", name).strip()


def images_of(lines):
    """Put the lines together that are the rows of one image.

    Lines with the same image name in the plan of the laser belong together,
    also from several runs, when their step, spot and rate are the same. Other lines are rows of an image when they have the
    same name, apart from a number at the end, and lie below each other.

    Args:
        lines (Iterable[LaserLine]): The lines, in the order of the laser.

    Returns:
        list[tuple[str, list[LaserLine]]]: Name and lines of each image, from
        the top to the bottom of the stage. No two images have the same name.
    """
    images, named = [], {}
    for line in lines:
        name = line.image or _begin(line.name) or line.name
        if line.image:
            same = name, line.settings
            if same not in named:
                named[same] = []
                images.append((name, named[same]))
            named[same].append(line)
        elif images and images[-1][0] == name and _goes_on(images[-1][1], line):
            images[-1][1].append(line)
        else:
            images.append((name, [line]))
    return list(zip(_told_apart(images), [sorted(rows, key=lambda row: (row.across, row.time)) for _, rows in images]))


def _told_apart(images):
    """A name for each image that no other one has."""
    names = [name for name, _ in images]
    for tell in (lambda name, line: f"{name}, {line.spot:g} µm, {line.rate:g} Hz" if line.image else line.name,
                 lambda name, line: f"{name}, {line.time}" if line.time else name):
        often = Counter(names)
        names = [tell(name, rows[0]) if often[name] > 1 else name for name, (_, rows) in zip(names, images)]
    often, seen = Counter(names), Counter()
    for place, name in enumerate(names):
        seen[name] += 1
        if often[name] > 1:
            names[place] = f"{name} ({seen[name]})"
    return names


def row_names(rows):
    """What the lines of an image are called: by their names, or by the time when names are repeated.

    Args:
        rows (list[LaserLine]): The lines.

    Returns:
        list[str]: A text for each line.
    """
    names, times = [row.name for row in rows], [row.time for row in rows]
    if len(set(names)) == len(rows) or not all(times):
        return names
    return times if len(set(times)) == len(rows) else [f"{name}, {time}" for name, time in zip(names, times)]


def _goes_on(rows, line):
    """Whether a line is the next row of an image."""
    last = rows[-1]
    if line.settings != last.settings:
        return False
    if line.is_spot:
        return False
    if abs(line.along - last.along) > max(line.spot, 0.05 * line.length) or abs(line.shots - last.shots) > 0.05 * last.shots:
        return False
    down = line.across - last.across
    if len(rows) == 1:
        return 0 < abs(down) <= 20 * line.spot
    usual = float(np.median(np.diff([row.across for row in rows])))
    return abs(down - usual) <= SAME_PLACE * abs(usual)


def distance_between(rows):
    """The distance between the lines of an image, in µm; the spot when all are at the same place."""
    steps = np.diff([row.across for row in rows])
    steps = steps[steps > 0]
    return float(np.median(steps)) if len(steps) else rows[0].spot


def is_even(rows):
    """Whether the lines are at the same distance and near each other, as in an image.

    They may begin at different places, as the lines of an image with a free shape do.

    Args:
        rows (list[LaserLine]): The lines, from the top to the bottom.
    """
    if len(rows) < EVENLY or rows[0].is_spot:
        return False
    steps = np.diff([row.across for row in rows])
    usual = float(np.median(steps))
    wide = max(row.along + row.length for row in rows) - min(row.along for row in rows)
    return bool(steps.min() > 0 and np.all(np.abs(steps - usual) <= 0.2 * usual + 0.1)
                and wide <= WIDEST * max(row.length for row in rows))
