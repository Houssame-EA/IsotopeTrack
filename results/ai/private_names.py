"""The data with "Sample 1" in place of the names of the samples, for a model that does not run on this computer.

The code of the model runs on :class:`PrivateDataset`, which never has the real names: not in the table, not in the
raw signals, not in an error. What it gives is sent as it is, and :func:`with_real_names` puts the real names back into
the tables, texts and figures that the user sees.
"""

from __future__ import annotations

import logging
import re
import threading
from copy import copy
from dataclasses import replace

import pandas as pd
from matplotlib.text import Text
from matplotlib.ticker import FixedFormatter

from results.ai.acquisition import Acquisition, quality_frame
from results.ai.check_marks import given_names
from results.ai.data import Dataset
from results.ai.figures import render_png
from results.ai.saved_chats import pack_figure, unpack_figure

_itk_log = logging.getLogger("IsotopeTrack.results.ai.private_names")

HIDDEN = re.compile(r"\bSample (\d+)( run (\d+))?\b")
"""A name that stands for a real one."""

SHORTEST = 3
"""Letters that a real name needs to be looked for in a text; a shorter one could be part of any word."""

KEPT_CONTEXT = ("type", "selected_isotopes", "total_particles")
"""What code may see of the description of the data."""


class Names:
    """Which name stands for which sample. A sample keeps its name when other data is opened."""

    def __init__(self):
        self._hidden = {}
        self._real = {}
        self._samples = 0
        self._runs = {}
        self._lock = threading.Lock()

    def __len__(self):
        return self._samples

    def add(self, pairs):
        """Give names to samples and runs that have none.

        Args:
            pairs (Iterable[tuple[str, str]]): Sample and run, in the order of the samples.
        """
        with self._lock:
            for sample, run in pairs:
                sample, run = str(sample), str(run)
                if ("sample", sample) not in self._hidden:
                    self._samples += 1
                    self._keep("sample", sample, f"Sample {self._samples}")
                hidden = self._hidden["sample", sample]
                if ("run", run) not in self._hidden:
                    if run == sample:
                        self._hidden["run", run] = hidden
                        continue
                    self._runs[hidden] = self._runs.get(hidden, 0) + 1
                    self._keep("run", run, f"{hidden} run {self._runs[hidden]}")

    def _keep(self, kind, real, hidden):
        self._hidden[kind, real] = hidden
        self._real[hidden] = real

    def sample(self, real):
        """The name that stands for a sample."""
        return self._hidden.get(("sample", str(real)), "Sample")

    def run(self, real):
        """The name that stands for a run, or for a sample when it is not a run."""
        return self._hidden.get(("run", str(real))) or self.sample(real)

    def real_run(self, hidden):
        """The run that a name stands for; the name itself when it stands for none."""
        return self._real.get(str(hidden), str(hidden))

    def samples(self) -> list:
        """Each sample as ``(name that stands for it, real name)``."""
        return [(hidden, real) for hidden, real in self._real.items() if " run " not in hidden]

    def show(self, text) -> str:
        """A text for the user, with the real names."""
        return HIDDEN.sub(lambda found: self._real.get(found.group(0)) or self._real_of_part(found), str(text))

    def _real_of_part(self, found):
        """The name for a run that does not exist, such as in "Sample 1 run 9": at least its sample is real."""
        sample = f"Sample {found.group(1)}"
        return self._real.get(sample, sample) + (found.group(2) or "")

    def hide(self, text) -> str:
        """A text for the model, with a real name replaced wherever one still is."""
        names = sorted({real for _kind, real in self._hidden if len(real) >= SHORTEST and not HIDDEN.search(real)}, key=len, reverse=True)
        if not names:
            return str(text)
        found = re.compile(r"(?<!\w)(?:" + "|".join(map(re.escape, names)) + r")(?!\w)")
        return found.sub(lambda one: self._hidden.get(("sample", one.group(0))) or self._hidden["run", one.group(0)], str(text))


class PrivateAcquisition(Acquisition):
    """The raw signals and results of the runs, under the names that stand for them.

    Args:
        source (Acquisition): With the real names.
        names (Names): Which name stands for which.
    """

    def __init__(self, source, names):
        self._source, self._names = source, names
        super().__init__({names.run(run): names.sample(source.sample_of(run)) for run in source.run_names()})

    def run_names(self):
        """Return the runs whose raw signal is available."""
        return [self._names.run(run) for run in self._source.run_names()]

    def labels(self, run):
        """Return the isotope labels recorded for a run."""
        return self._source.labels(self._names.real_run(run))

    def trace(self, run, label):
        """Return ``(time_s, counts)`` arrays of one channel, or ``None``."""
        return self._source.trace(self._names.real_run(run), label)

    def summary(self):
        """Per-run, per-element results."""
        return hide_columns(self._source.summary(), self._names)

    def quality(self):
        """What the checks of the app found."""
        return hide_columns(self._source.quality(), self._names)


def hide_columns(frame, names):
    """A table in which the columns with samples and runs have the names that stand for them.

    Args:
        frame (pandas.DataFrame): With the real names; it is not changed.
        names (Names): Which name stands for which.
    """
    frame = frame.copy(deep=False)
    for column, hidden in (("sample", names.sample), ("run", names.run)):
        if column in frame.columns:
            known = {real: hidden(real) for real in pd.unique(frame[column])}
            frame[column] = frame[column].map(known).astype(object)
    return frame


class PrivateDicts:
    """The particles one by one, as dictionaries without the real names.

    Args:
        particles (Sequence[dict]): With the real names.
        names (Names): Which name stands for which.
    """

    def __init__(self, particles, names):
        self._particles, self._names = particles, names

    def __len__(self):
        return len(self._particles)

    def _hidden(self, particle):
        made = {key: value for key, value in particle.items() if not isinstance(value, str)}
        for key in ("source_sample", "_source_sample"):
            if particle.get(key):
                made[key] = self._names.sample(particle[key])
        if particle.get("original_sample"):
            made["original_sample"] = self._names.run(particle["original_sample"])
        return made

    def __getitem__(self, index):
        found = self._particles[index]
        return [self._hidden(one) for one in found] if isinstance(index, slice) else self._hidden(found)

    def __iter__(self):
        return map(self._hidden, self._particles)


class PrivateDataset(Dataset):
    """A dataset without the names of the samples.

    Args:
        source (Dataset): The data. Its table is used, not copied.
        names (Names): Which name stands for which; names for new samples are added.
    """

    def __init__(self, source, names):
        super().__init__({key: source.data_context[key] for key in KEPT_CONTEXT if key in source.data_context})
        self._source, self._names = source, names
        frame = source.df
        pairs = frame[["sample", "run"]].drop_duplicates() if len(frame) else pd.DataFrame(columns=["sample", "run"])
        order = {name: place for place, name in enumerate(source.samples)}
        names.add(sorted(pairs.itertuples(index=False, name=None), key=lambda pair: order.get(pair[0], len(order))))
        self.particles = PrivateDicts(source.particles, names)
        self._declared_samples = [names.sample(name) for name in source.samples]
        self._df = hide_columns(frame, names)
        self._df.attrs.update(frame.attrs)
        self._limits = {element: {quantity: {names.sample(sample): value for sample, value in each.items()} for quantity, each in found.items()}
                        for element, found in source.limits().items()}
        self._acquisition = PrivateAcquisition(source.acquisition, names) if source.acquisition is not None else None
        self._acquisition_done = True

    def __len__(self):
        return len(self._source)

    @property
    def default_sample(self):
        """Name used for particles that do not carry a sample."""
        return self._declared_samples[0] if self._declared_samples else "Sample"

    def quality(self):
        """What the checks of the app found about the signals."""
        return hide_columns(self._source.quality(), self._names) if len(self._source) else quality_frame([])

    def concentrations_available(self):
        """Whether particle number concentrations can be computed."""
        return self._source.concentrations_available()

    def per_ml_factor(self):
        """Particles-per-mL factor of each sample."""
        return {self._names.sample(sample): factor for sample, factor in self._source.per_ml_factor().items()}


def name_figure(figure, names):
    """Put the real names into a figure.

    Args:
        figure (Figure): It is changed.
        names (Names): Which name stands for which.
    """
    for text in figure.findobj(Text):
        if HIDDEN.search(text.get_text()):
            text.set_text(names.show(text.get_text()))
    for axes in figure.axes:
        for axis in (axes.xaxis, axes.yaxis):
            formatter = axis.get_major_formatter()
            if isinstance(formatter, FixedFormatter):
                formatter.seq = [names.show(entry) for entry in formatter.seq]
            for place, entry in given_names(formatter).items():
                given_names(formatter)[place] = names.show(entry)
            known = getattr(axis.units, "_mapping", None)
            if known:
                named = [(names.show(entry), place) for entry, place in known.items()]
                known.clear()
                known.update(named)


def _name_table(table, names):
    """A table of a result with the real names."""
    return {**table, "title": names.show(table.get("title") or ""), "headers": [names.show(entry) for entry in table.get("headers") or []],
            "rows": [[names.show(cell) if isinstance(cell, str) else cell for cell in row] for row in table.get("rows") or []]}


def _name_all(value, names):
    """Lists and settings with the real names in every text."""
    if isinstance(value, str):
        return names.show(value)
    if isinstance(value, dict):
        return {_name_all(key, names): _name_all(part, names) for key, part in value.items()}
    return [_name_all(part, names) for part in value] if isinstance(value, list) else value


def _name_check(check, names):
    """The check of a figure with the real names."""
    if not check:
        return check
    named = {**check, "words": names.show(check["words"]), **{key: _name_all(check.get(key), names) for key in ("live", "code")}}
    if check.get("figure") is not None:
        name_figure(check["figure"], names)
        named.update(png=render_png(check["figure"]), packed=pack_figure(check["figure"]))
    return named


def with_real_names(result, names):
    """What a code gave, for the user: with the real names.

    Args:
        result (ExecResult): From the :class:`PrivateDataset`; it is not changed.
        names (Names): Which name stands for which.

    Returns:
        ExecResult: A figure that cannot be copied keeps the names that stand for the samples.
    """
    figures = []
    for figure in result.figures:
        named = unpack_figure(figure.get("packed"))
        if named is not None:
            try:
                name_figure(named, names)
                figure = {**figure, "figure": named, "png": render_png(named), "packed": pack_figure(named)}
            except Exception:
                _itk_log.exception("The real names could not be put into a figure")
        figures.append({**figure, "title": names.show(figure.get("title") or ""), "check": _name_check(figure.get("check"), names)})
    return replace(copy(result), text=names.show(result.text), figures=figures, tables=[_name_table(table, names) for table in result.tables],
                   findings=[{**found, "claim": names.show(found.get("claim", ""))} for found in result.findings])
