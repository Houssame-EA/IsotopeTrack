"""The limits that samples showed on earlier days, kept in a file for all projects.

Every sample that shows its own limits is added by itself, once they were
looked for. The shape of the mass curve can be fitted again from them, see
:mod:`core.checks.curve_fit`. The shape that the user chose is kept here too, and
is the one of every new project. A project keeps its own, so its results do
not change when another shape is chosen later.
"""
from __future__ import annotations

import json
import logging
import os
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from platformdirs import user_data_dir

from app.spectrum import is_tofwerk_path
from core.checks.curve_fit import Session
from core.checks.mass_curve import BUILT_IN, DATA, NU, TOFWERK, CurveShape
from loading.sample_reader import DATA_FILE_SUFFIXES

_itk_log = logging.getLogger("IsotopeTrack.app.limit_history")

FILE = "saturation_history.json"

INSTRUMENTS = {NU: "Nu Vitesse", TOFWERK: "TOFWERK", DATA: "Data file"}
"""How each instrument is shown. The runs themselves do not tell more than the maker."""

DAY = re.compile(r"(20\d\d-[01]\d-[0-3]\d)(?:_(\d\d)h(\d\d)m(\d\d)s)?")
"""A date in the name of a sample, for runs that do not tell theirs."""


def default_path():
    """str: The file of the user."""
    return os.path.join(user_data_dir("IsotopeTrack", appauthor=False), FILE)


def instrument_of(window, sample):
    """The instrument that measured a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.

    Returns:
        str: One of :data:`INSTRUMENTS`.
    """
    path = str(window.sample_to_folder_map.get(sample) or "")
    return TOFWERK if is_tofwerk_path(path) else DATA if path.lower().endswith(DATA_FILE_SUFFIXES) else NU


def _moment(window, sample):
    """Date and time of a sample, ``"2026-12-11T10:21:00"``, as far as they are known."""
    held = window.samples.get(sample)
    date = getattr(held.info, "analysis_date", None) if held is not None else None
    if isinstance(date, dict) and re.match(r"\d{4}-\d\d-\d\d", str(date.get("date"))):
        return f"{date['date']}T{date.get('time') or '00:00:00'}"
    found = DAY.search(sample)
    return "" if found is None else f"{found[1]}T{':'.join(part or '00' for part in found.groups()[1:])}"


def _project(window, sample):
    """The name of the project, or of the folder with its samples when it was never saved."""
    path = getattr(window, "_project_filepath", None)
    if path:
        return os.path.splitext(os.path.basename(path))[0]
    folder = str(window.sample_to_folder_map.get(sample) or "")
    return os.path.basename(os.path.dirname(folder.rstrip("/\\"))) if folder else ""


def record_of(window, sample, found):
    """What the history keeps of a sample.

    Args:
        window (MainWindow): Window holding the project.
        sample (str): Name of the sample.
        found (dict[str, LinearRange]): The limits that it shows, by element.

    Returns:
        dict: Its record. ``key`` stays the same when the sample is opened again.
    """
    instrument, date = instrument_of(window, sample), _moment(window, sample)
    dwell = round(float(window.sample_dwell_times.get(sample) or 0.0), 4)
    return {
        "key": f"{instrument}|{date}|{sample}|{dwell:g}", "date": date, "sample": sample,
        "project": _project(window, sample), "instrument": instrument, "dwell": dwell,
        "limits": {element: {"mass": round(one.mass, 5), "limit": round(one.net, 1), "error": round(one.error, 4),
                             "particles": one.particles} for element, one in sorted(found.items())},
    }


@dataclass(frozen=True)
class Day:
    """The samples of a project that were measured on the same day with the same dwell time.

    Attributes:
        key (str): What tells it from others.
        date (str): ``"2026-12-11"``, empty when it is not known.
        project (str): Name of the project, or of its folder when it was never saved.
        instrument (str): One of :data:`INSTRUMENTS`.
        dwell (float): Dwell time in ms.
        records (tuple[dict, ...]): Its samples, see :func:`record_of`.
        used (bool): Whether it is ticked for a fit.
    """

    key: str
    date: str
    project: str
    instrument: str
    dwell: float
    records: tuple
    used: bool

    def session(self):
        """core.checks.curve_fit.Session: What a fit needs of it."""
        return Session(self.key, self.dwell, tuple(
            {element: (one["mass"], one["limit"]) for element, one in record["limits"].items()} for record in self.records))

    def elements(self):
        """list[str]: The elements that show a limit, by mass."""
        masses = {element: one["mass"] for record in self.records for element, one in record["limits"].items()}
        return sorted(masses, key=masses.get)


def _day_key(record):
    return f"{record['instrument']}|{record['date'][:10]}|{record['project']}|{record['dwell']:.2g}"


class LimitHistory:
    """The records of the file, and the shapes that the user chose.

    The file is read again before each change, because another window of the
    app can have changed it.

    Args:
        path (str | None): The file; None for the one of the user.
    """

    def __init__(self, path=None):
        self.path = path or default_path()

    def _load(self):
        try:
            with open(self.path, encoding="utf-8") as file:
                kept = json.load(file)
        except FileNotFoundError:
            kept = {}
        except (OSError, ValueError):
            _itk_log.exception("Could not read the saturation history in %s", self.path)
            return None
        kept = kept if isinstance(kept, dict) else {}
        records = [record for record in kept.get("samples") or [] if isinstance(record, dict) and "key" in record]
        return {"version": 1, "samples": records, "left_out": list(kept.get("left_out") or []),
                "shapes": dict(kept.get("shapes") or {})}

    def _save(self, kept):
        try:
            os.makedirs(os.path.dirname(self.path) or ".", exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as file:
                json.dump(kept, file)
            os.replace(self.path + ".tmp", self.path)
        except OSError:
            _itk_log.exception("Could not save the saturation history in %s", self.path)

    def register(self, records, without=()):
        """Keep what samples showed. A sample that is there already is replaced.

        Args:
            records (Iterable[dict]): From :func:`record_of`.
            without (Iterable[str]): Keys of samples that show no limit any more.
        """
        kept = self._load()
        if kept is None:
            return
        new = {record["key"]: record for record in records}
        there = {record["key"]: record for record in kept["samples"]}
        changed = {key: record for key, record in new.items() if there.get(key) != record}
        gone = set(without) & set(there)
        if changed or gone:
            kept["samples"] = [record for key, record in {**there, **changed}.items() if key not in gone]
            self._save(kept)

    def days(self):
        """list[Day]: The sessions, the latest first."""
        kept = self._load() or {"samples": [], "left_out": []}
        groups = {}
        for record in kept["samples"]:
            if record.get("limits"):
                groups.setdefault(_day_key(record), []).append(record)
        days = [Day(key, one[0]["date"][:10], one[0]["project"], one[0]["instrument"], one[0]["dwell"], tuple(one),
                    key not in kept["left_out"]) for key, one in groups.items()]
        return sorted(days, key=lambda day: (day.date, day.project, day.dwell), reverse=True)

    def use_day(self, key, on):
        """Tick a session for the fit, or take the tick away.

        Args:
            key (str): Its :attr:`Day.key`.
            on (bool): With a tick.
        """
        kept = self._load()
        if kept is not None:
            kept["left_out"] = [other for other in kept["left_out"] if other != key] + ([] if on else [key])
            self._save(kept)

    def remove(self, keys):
        """Take sessions out.

        Args:
            keys (Iterable[str]): Their :attr:`Day.key`.
        """
        kept, keys = self._load(), set(keys)
        if kept is not None:
            kept["samples"] = [record for record in kept["samples"] if _day_key(record) not in keys]
            kept["left_out"] = [key for key in kept["left_out"] if key not in keys]
            self._save(kept)

    def shapes(self):
        """dict[str, dict]: The shape for new projects by instrument, without those of the app."""
        return (self._load() or {"shapes": {}})["shapes"]

    def choose(self, instrument, form):
        """Use a shape in new projects.

        Args:
            instrument (str): One of :data:`INSTRUMENTS`.
            form (CurveShape | None): The shape; None for the one of the app.
        """
        kept = self._load()
        if kept is not None:
            kept["shapes"].pop(instrument, None)
            if form is not None:
                kept["shapes"][instrument] = form.as_dict()
            self._save(kept)


@lru_cache(maxsize=1)
def history():
    """LimitHistory: The one of the user."""
    return LimitHistory()


def shape_for(shapes, instrument):
    """The shape of an instrument.

    Args:
        shapes (dict[str, dict] | None): Those that a project uses, by instrument.
        instrument (str): One of :data:`INSTRUMENTS`.

    Returns:
        CurveShape | None: The one of the app when the project has none; None
        when the app has none for this instrument either. Data files get
        the one of a Nu Vitesse.
    """
    kept = (shapes or {}).get(instrument)
    form = CurveShape.from_dict(kept) if kept else None
    return form or (None if instrument == TOFWERK else BUILT_IN)


def most_used(days):
    """The instrument with the most sessions.

    Args:
        days (Iterable[Day]): The sessions.

    Returns:
        str: One of :data:`INSTRUMENTS`.
    """
    counted = Counter(day.instrument for day in days)
    return counted.most_common(1)[0][0] if counted else NU
