"""One object per sample, and views that keep the old per-sample dictionaries working.

Until now the main window kept each piece of a sample's data in its own
dictionary keyed by sample name (``data_by_sample``, ``sample_run_info``,
``sample_detected_peaks``, ...). A :class:`Sample` gathers all of them in
one place, in four parts:

- :class:`SampleInfo`: where the data came from and how it was acquired.
- :class:`SampleSignals`: the time array, the signals, the unselected isotopes
  and the spectrum.
- :class:`SampleDetection`: detection settings and results, exclusion
  regions, interferences, the non-linearity filter.
- :class:`SampleParticles`: the particles.

A :class:`SampleStore` holds the samples in the order they were first seen.

So that existing code keeps working while it moves to the new form, each old
dictionary becomes a :class:`SampleView` on the store: ``view[name]`` reads
or writes one field of one sample, and behaves like the dictionary it
replaces. The old sets of sample names (``needs_initial_detection``, ...)
become :class:`SampleFlagView` objects on a yes/no field. Both turn into a
plain ``dict`` or ``set`` when copied or pickled, so a project file never
holds a view.

A field that was never given a value is :data:`UNSET`: the sample is then
absent from that view, exactly as it was absent from the old dictionary.
``None`` is a value like any other.
"""
from __future__ import annotations

from collections.abc import Iterator, MutableMapping, MutableSet
from dataclasses import dataclass, field, fields
from typing import Any

from core.model.signals import as_signals


class _Unset:
    """Marker for a field that was never given a value."""

    _instance = None

    def __new__(cls):
        if cls._instance is None:
            cls._instance = super().__new__(cls)
        return cls._instance

    def __repr__(self):
        return "UNSET"

    def __bool__(self):
        return False

    def __reduce__(self):
        return (_Unset, ())


UNSET: Any = _Unset()
"""Value of a field that was never set; the sample is absent from its view."""


@dataclass
class SampleInfo:
    """Where a sample's data came from and how it was acquired.

    Attributes:
        source: Run folder or CSV file the data was read from.
        run_info: Run information from the instrument.
        method_info: Acquisition method.
        tuning: Instrument tuning registers at acquisition time.
        masses: Every mass that was measured, selected or not.
        blanking: Masses the instrument blanked, by the method or on its own.
        acquisition: Dwell time, accumulations, cycles and length of the run.
        analysis_date: Date and time of the analysis.
        dwell_time_ms: Dwell time, in milliseconds.
        dilution: Dilution factor.
        setup: How a data file is read, see :mod:`loading.csv.reader`.
        status: Processing status shown for the sample.
        source_checked: What the source tells was looked for in this session.
    """

    source: Any = UNSET
    run_info: Any = UNSET
    method_info: Any = UNSET
    tuning: Any = UNSET
    masses: Any = UNSET
    blanking: Any = UNSET
    acquisition: Any = UNSET
    analysis_date: Any = UNSET
    dwell_time_ms: Any = UNSET
    dilution: Any = UNSET
    setup: Any = UNSET
    status: Any = UNSET
    source_checked: bool = False


SIGNAL_FIELDS = ("channels", "session_reserve", "other_masses", "isobaric_backup")
"""The fields of :class:`SampleSignals` that hold signals by isotope or by mass."""


@dataclass
class SampleSignals:
    """A sample's signals and what belongs to them.

    A dictionary of signals that is given to one of :data:`SIGNAL_FIELDS`
    becomes a :class:`core.model.signals.Signals`, which needs less memory.

    Attributes:
        time: Time array of the signals.
        channels: Signal of each selected isotope, such as ``{"56Fe": [...]}``.
        reserve_masses: Masses of the unselected isotopes kept in the project.
        session_reserve: Signal of each isotope that was taken out in this
            session.
        other_masses: Signals that isotopes had before they took another
            measured mass, by the mass at which they were measured.
        raw_spectrum: Resolved spectrum of the run.
        raw_spectrum_missing: The spectrum could not be found.
        raw_spectrum_on_request: The spectrum is loaded only when asked for.
        mean_signal: Mean signal of each selected isotope.
        isobaric_backup: Signal of each corrected isotope as it was measured,
            before the isobaric correction.
    """

    time: Any = UNSET
    channels: Any = UNSET
    reserve_masses: Any = UNSET
    session_reserve: Any = UNSET
    other_masses: Any = UNSET
    raw_spectrum: Any = UNSET
    raw_spectrum_missing: bool = False
    raw_spectrum_on_request: bool = False
    mean_signal: Any = UNSET
    isobaric_backup: Any = UNSET

    def __setattr__(self, name, value):
        super().__setattr__(name, as_signals(value) if name in SIGNAL_FIELDS else value)


@dataclass
class SampleDetection:
    """Detection settings and results of a sample.

    Attributes:
        parameters: Detection parameters per isotope.
        thresholds: Thresholds and background per isotope.
        limits: Detection limits per isotope.
        peaks: Detected peaks per isotope, such as ``{"56Fe": [...]}``.
        states: Isotopes that wait for a detection although nothing changed.
        hashes: For each isotope, the settings and exclusion regions of its
            last detection, as a short text.
        exclusion_regions: Time ranges left out of the analysis.
        interferences: Interferences found in the spectrum.
        saturation_windows: Time windows removed by the non-linearity filter.
        saturation_filtered_peaks: Peaks removed by that filter.
        saturation_excluded_time_s: Time removed by that filter, in seconds.
        needs_initial_detection: The sample has not been detected yet.
    """

    parameters: Any = UNSET
    thresholds: Any = UNSET
    limits: Any = UNSET
    peaks: Any = UNSET
    states: Any = UNSET
    hashes: Any = UNSET
    exclusion_regions: Any = UNSET
    interferences: Any = UNSET
    saturation_windows: Any = UNSET
    saturation_filtered_peaks: Any = UNSET
    saturation_excluded_time_s: Any = UNSET
    needs_initial_detection: bool = False


@dataclass
class SampleParticles:
    """A sample's particles.

    Attributes:
        particles: The particles found by detection.
    """

    particles: Any = UNSET


@dataclass
class Sample:
    """Everything IsotopeTrack keeps about one sample.

    Attributes:
        name: Sample name, unique in the project.
        info: Source and acquisition information.
        signals: Signals and spectrum.
        detection: Detection settings and results.
        particles: The particles.
    """

    name: str
    info: SampleInfo = field(default_factory=SampleInfo)
    signals: SampleSignals = field(default_factory=SampleSignals)
    detection: SampleDetection = field(default_factory=SampleDetection)
    particles: SampleParticles = field(default_factory=SampleParticles)

    def parts(self):
        """The four parts of the sample.

        Returns:
            tuple: ``(info, signals, detection, particles)``.
        """
        return (self.info, self.signals, self.detection, self.particles)

    def filled_count(self):
        """How many fields of the sample hold something.

        Returns:
            int: Fields with a value, plus flags that are on.
        """
        count = 0
        for part in self.parts():
            for f in fields(part):
                value = getattr(part, f.name)
                if (value is True) if f.default is False else (value is not UNSET):
                    count += 1
        return count

    def is_empty(self):
        """Whether no field of the sample holds anything.

        Returns:
            bool: True when every field is unset and every flag is off.
        """
        for part in self.parts():
            for f in fields(part):
                value = getattr(part, f.name)
                if f.default is False:
                    if value:
                        return False
                elif value is not UNSET:
                    return False
        return True


LEGACY_FIELDS = {
    "sample_to_folder_map": ("info", "source"),
    "sample_run_info": ("info", "run_info"),
    "sample_method_info": ("info", "method_info"),
    "sample_tuning_info": ("info", "tuning"),
    "sample_analysis_dates": ("info", "analysis_date"),
    "sample_dwell_times": ("info", "dwell_time_ms"),
    "sample_dilutions": ("info", "dilution"),
    "sample_status": ("info", "status"),
    "time_array_by_sample": ("signals", "time"),
    "data_by_sample": ("signals", "channels"),
    "sample_reserve_masses": ("signals", "reserve_masses"),
    "session_reserve": ("signals", "session_reserve"),
    "sample_raw_spectrum": ("signals", "raw_spectrum"),
    "_raw_spectrum_missing": ("signals", "raw_spectrum_missing"),
    "_raw_spectrum_on_request": ("signals", "raw_spectrum_on_request"),
    "sample_mean_signal": ("signals", "mean_signal"),
    "_isobaric_raw_backup": ("signals", "isobaric_backup"),
    "sample_parameters": ("detection", "parameters"),
    "element_thresholds": ("detection", "thresholds"),
    "element_limits": ("detection", "limits"),
    "sample_detected_peaks": ("detection", "peaks"),
    "detection_states": ("detection", "states"),
    "element_parameter_hashes": ("detection", "hashes"),
    "_exclusion_regions_by_sample": ("detection", "exclusion_regions"),
    "_interference_by_sample": ("detection", "interferences"),
    "saturation_windows": ("detection", "saturation_windows"),
    "saturation_filtered_peaks": ("detection", "saturation_filtered_peaks"),
    "saturation_excluded_time_s": ("detection", "saturation_excluded_time_s"),
    "needs_initial_detection": ("detection", "needs_initial_detection"),
    "sample_particle_data": ("particles", "particles"),
}
"""Each old per-sample attribute of the main window -> ``(part, field)``.

Fields that are flags (``bool``) replace the old sets of sample names; the
others replace the old dictionaries keyed by sample name.
"""


def is_flag_field(part, name):
    """Whether a field is a yes/no flag rather than a value.

    Args:
        part (str): ``"info"``, ``"signals"``, ``"detection"`` or ``"particles"``.
        name (str): Field name in that part.

    Returns:
        bool: True for flag fields.
    """
    cls = {"info": SampleInfo, "signals": SampleSignals,
           "detection": SampleDetection, "particles": SampleParticles}[part]
    for f in fields(cls):
        if f.name == name:
            return f.default is False
    raise KeyError(f"{part}.{name}")


class SampleStore:
    """The samples of a project, in the order they were first seen.

    A sample is created the first time any of its fields is given a value,
    and dropped again when none of its fields holds anything, so a view never
    shows a sample that has no data at all.
    """

    def __init__(self):
        self._samples = {}

    def __contains__(self, name):
        return name in self._samples

    def __getitem__(self, name):
        return self._samples[name]

    def __iter__(self):
        return iter(list(self._samples))

    def __len__(self):
        return len(self._samples)

    def get(self, name, default=None):
        """The sample called *name*, or *default*."""
        return self._samples.get(name, default)

    def values(self):
        """All samples, in order, without copying the list."""
        return self._samples.values()

    def names(self):
        """Names of all samples, in order.

        Returns:
            list[str]: Sample names.
        """
        return list(self._samples)

    def ensure(self, name):
        """The sample called *name*, created at the end if it does not exist.

        Args:
            name (str): Sample name.

        Returns:
            Sample: The sample.
        """
        sample = self._samples.get(name)
        if sample is None:
            sample = Sample(name)
            self._samples[name] = sample
        return sample

    def remove(self, name):
        """Drop a sample and everything it holds.

        Args:
            name (str): Sample name; nothing happens if it does not exist.

        Returns:
            Sample | None: The removed sample.
        """
        return self._samples.pop(name, None)

    def clear(self):
        """Drop every sample."""
        self._samples.clear()

    def prune(self, name):
        """Drop *name* if none of its fields holds anything."""
        sample = self._samples.get(name)
        if sample is not None and sample.is_empty():
            del self._samples[name]

    def view(self, legacy_name):
        """A view standing in for one of the main window's old attributes.

        Args:
            legacy_name (str): A key of :data:`LEGACY_FIELDS`.

        Returns:
            SampleView | SampleFlagView: The view.
        """
        part, name = LEGACY_FIELDS[legacy_name]
        if is_flag_field(part, name):
            return SampleFlagView(self, part, name, legacy_name)
        return SampleView(self, part, name, legacy_name)


class SampleView(MutableMapping):
    """One field of every sample, used like a dictionary keyed by sample name.

    ``view[name]`` is the field's value for that sample. Samples whose field
    is unset are absent, as they were absent from the old dictionary. Values
    are the stored objects themselves, so changing ``view[name][key]`` changes
    the sample.
    """

    def __init__(self, store, part, name, legacy_name=None):
        self._store = store
        self._part = part
        self._name = name
        self.legacy_name = legacy_name or f"{part}.{name}"

    def _value(self, sample):
        return getattr(getattr(sample, self._part), self._name)

    def __getitem__(self, key):
        sample = self._store.get(key)
        if sample is None:
            raise KeyError(key)
        value = self._value(sample)
        if value is UNSET:
            raise KeyError(key)
        return value

    def __setitem__(self, key, value):
        if value is UNSET:
            raise ValueError("UNSET cannot be stored; delete the key instead")
        setattr(getattr(self._store.ensure(key), self._part), self._name, value)

    def __delitem__(self, key):
        sample = self._store.get(key)
        if sample is None or self._value(sample) is UNSET:
            raise KeyError(key)
        setattr(getattr(sample, self._part), self._name, UNSET)
        self._store.prune(key)

    def setdefault(self, key, default=None):
        """The value of a sample, or *default* as it is kept from now on."""
        if key not in self:
            self[key] = default
        return self[key]

    def __iter__(self) -> Iterator:
        return iter([n for n in self._store if self._value(self._store[n]) is not UNSET])

    def __len__(self):
        return sum(1 for s in self._store.values() if self._value(s) is not UNSET)

    def __bool__(self):
        return any(self._value(s) is not UNSET for s in self._store.values())

    def __contains__(self, key):
        sample = self._store.get(key)
        return sample is not None and self._value(sample) is not UNSET

    def __repr__(self):
        return f"SampleView({self.legacy_name}: {dict(self.items())!r})"

    def copy(self):
        """A plain ``dict`` with the same content (values not copied)."""
        return dict(self.items())

    def replace(self, mapping):
        """Make the view hold exactly *mapping*, as assigning a new dict did.

        Args:
            mapping (Mapping | None): New content; None empties the view.
        """
        items = list((mapping or {}).items())
        for key in list(self):
            del self[key]
        for key, value in items:
            self[key] = value

    def __reduce__(self):
        return (dict, (list(self.items()),))

    def __copy__(self):
        return self.copy()

    def __deepcopy__(self, memo):
        import copy as _copy
        return _copy.deepcopy(self.copy(), memo)


class SampleFlagView(MutableSet):
    """One yes/no field of every sample, used like a set of sample names.

    ``name in view`` is true when the flag is on for that sample; ``add`` and
    ``discard`` turn it on and off.
    """

    def __init__(self, store, part, name, legacy_name=None):
        self._store = store
        self._part = part
        self._name = name
        self.legacy_name = legacy_name or f"{part}.{name}"

    def _flag(self, sample):
        return getattr(getattr(sample, self._part), self._name)

    def __contains__(self, key):
        sample = self._store.get(key)
        return sample is not None and bool(self._flag(sample))

    def __iter__(self):
        return iter([n for n in self._store if self._flag(self._store[n])])

    def __len__(self):
        return sum(1 for s in self._store.values() if self._flag(s))

    def __bool__(self):
        return any(self._flag(s) for s in self._store.values())

    def add(self, key):
        """Turn the flag on for *key*, creating the sample if needed."""
        setattr(getattr(self._store.ensure(key), self._part), self._name, True)

    def discard(self, key):
        """Turn the flag off for *key*; nothing happens if it was off."""
        sample = self._store.get(key)
        if sample is None:
            return
        setattr(getattr(sample, self._part), self._name, False)
        self._store.prune(key)

    def remove(self, key):
        """Turn the flag off for *key*, raising KeyError if it was off."""
        if key not in self:
            raise KeyError(key)
        self.discard(key)

    def update(self, *iterables):
        """Turn the flag on for every name in *iterables*."""
        for it in iterables:
            for key in it:
                self.add(key)

    def __repr__(self):
        return f"SampleFlagView({self.legacy_name}: {set(self)!r})"

    def copy(self):
        """A plain ``set`` with the same names."""
        return set(self)

    def replace(self, names):
        """Make the view hold exactly *names*, as assigning a new set did.

        Args:
            names (Iterable | None): New content; None empties the view.
        """
        names = list(names or ())
        for key in list(self):
            self.discard(key)
        self.update(names)

    def __reduce__(self):
        return (set, (list(self),))

    def __copy__(self):
        return self.copy()

    def __deepcopy__(self, memo):
        return self.copy()


def _store_of(obj):
    store = obj.__dict__.get("_sample_store")
    if store is None:
        store = SampleStore()
        obj.__dict__["_sample_store"] = store
        obj.__dict__["_sample_views"] = {}
    return store


def _legacy_property(legacy_name):
    part, name = LEGACY_FIELDS[legacy_name]

    def fget(obj):
        store = _store_of(obj)
        views = obj.__dict__["_sample_views"]
        view = views.get(legacy_name)
        if view is None:
            view = store.view(legacy_name)
            views[legacy_name] = view
        return view

    def fset(obj, value):
        fget(obj).replace(value)

    kind = "set of sample names" if is_flag_field(part, name) else "dict keyed by sample name"
    return property(fget, fset, doc=(
        f"``samples[name].{part}.{name}`` of every sample, as a {kind}. "
        "Assigning a new dict or set replaces the content."))


def install_legacy_attributes(cls):
    """Class decorator: give *cls* a sample store and its old per-sample attributes.

    Every name in :data:`LEGACY_FIELDS` becomes a property returning the view
    on one field of the store, and ``samples`` returns the store itself. Each
    instance gets its own store, created on first use. Assigning to an old
    attribute (``self.data_by_sample = {}``) replaces the view's content, as
    assigning a new dict did before.

    Args:
        cls (type): The class to extend, such as the main window.

    Returns:
        type: *cls*.
    """
    for legacy_name in LEGACY_FIELDS:
        setattr(cls, legacy_name, _legacy_property(legacy_name))
    cls.samples = property(_store_of, doc="The project's samples, as a :class:`SampleStore`.")
    return cls
