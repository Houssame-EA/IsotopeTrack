"""The signals of a sample, kept in memory without their zeros.

Most points of a run are zero, because no ion arrived in such a short time. A
long signal is kept as the values that are not zero, and one bit per point that
tells where they are. It comes back exactly as it was, bit for bit, whenever it
is asked for, in about one millisecond for 800,000 points.

:class:`Signals` is used like the dictionary it stands for, such as
``signals["56Fe"]``. Two things are different. A signal that nobody uses any
more is not in memory as an array, so asking for it again can give another
array with the same values: compare what :func:`kept` gives instead. And
changing the values of such an array does not change the sample: give the
sample the new array.
"""
from __future__ import annotations

import weakref
from collections.abc import Mapping, MutableMapping

import numpy as np

LEAST_POINTS = 10_000
"""Shorter signals stay as they are, there is nothing to gain."""

WORTH_IT = 0.8
"""A signal is only kept without its zeros when it then needs less than this part of its memory."""


class PackedSignal:
    """A signal without its zeros. It is never changed.

    Attributes:
        digest (str | None): Checksum of the signal, kept by the one who worked
            it out, so that a project is saved without reading it again.
    """

    __slots__ = ("__weakref__", "_array", "_kind", "_places", "_points", "_values", "digest")

    def __init__(self, places, values, points, kind):
        """Store the parts, see :func:`packed`.

        Args:
            places (np.ndarray): One bit per point, 1 where it is not zero.
            values (np.ndarray): These points, as whole numbers of the same size.
            points (int): Number of points.
            kind (np.dtype): Type of the signal.
        """
        self._places, self._values, self._points, self._kind = places, values, points, kind
        self._array = self.digest = None

    def __len__(self):
        return self._points

    def __reduce__(self):
        return PackedSignal, (self._places, self._values, self._points, self._kind)

    @property
    def nbytes(self):
        """int: The memory it needs."""
        return self._places.nbytes + self._values.nbytes

    def array(self):
        """The signal.

        Returns:
            np.ndarray: The same array for all who use it at the same time.
        """
        array = self._array() if self._array is not None else None
        if array is None:
            array = self._opened(self._places, self._values, self._points)
            self._array = weakref.ref(array)
        return array

    def start(self, points):
        """The first points of the signal, without working out the rest.

        Args:
            points (int): How many.

        Returns:
            np.ndarray: Fewer when the signal is shorter.
        """
        points = min(points, self._points)
        places = self._places[:-(-points // 8)]
        return self._opened(places, self._values[:int(np.bitwise_count(places).sum())], 8 * len(places))[:points]

    def _opened(self, places, values, points):
        opened = np.zeros(points, values.dtype)
        opened[np.unpackbits(places, count=min(points, self._points)).view(bool).nonzero()[0]] = values
        return opened.view(self._kind)


def packed(signal):
    """A signal the way it needs the least memory.

    Args:
        signal (np.ndarray | PackedSignal): The signal.

    Returns:
        PackedSignal | np.ndarray: The array itself when it is short or has few
        zeros. An array that is only a part of a larger one is copied, so that
        the larger one is not kept for it.
    """
    if not isinstance(signal, np.ndarray) or signal.ndim != 1 or len(signal) < LEAST_POINTS \
            or signal.dtype.kind not in "fiu":
        return signal
    bits = np.ascontiguousarray(signal).view(f"u{signal.itemsize}")
    filled = bits != 0
    size = len(signal) / 8 + int(np.count_nonzero(filled)) * signal.itemsize
    if size < WORTH_IT * signal.nbytes:
        return PackedSignal(np.packbits(filled), bits[filled], len(signal), signal.dtype)
    return signal.copy() if _holds_more(signal) else signal


def _holds_more(signal):
    """Whether an array keeps another one in memory that is larger than itself."""
    owner = signal.base
    while isinstance(owner, np.ndarray) and owner.base is not None:
        owner = owner.base
    return isinstance(owner, np.ndarray) and owner.nbytes > signal.nbytes


class Signals(MutableMapping):
    """The signal of each isotope, or of each mass, of a sample.

    Args:
        signals (Mapping): What to start with.
    """

    __slots__ = ("__weakref__", "_kept")

    def __init__(self, signals=()):
        self._kept = {}
        self.update(signals)

    def __getitem__(self, name):
        signal = self._kept[name]
        return signal.array() if isinstance(signal, PackedSignal) else signal

    def __setitem__(self, name, signal):
        self._kept[name] = packed(signal)

    def __delitem__(self, name):
        del self._kept[name]

    def __iter__(self):
        return iter(self._kept)

    def __len__(self):
        return len(self._kept)

    def __contains__(self, name):
        return name in self._kept

    def __repr__(self):
        return f"Signals({', '.join(map(str, self._kept))})"

    def __reduce__(self):
        return Signals, (self._kept,)

    def update(self, other=(), /, **more):
        """Add signals, or replace them, like :meth:`dict.update`.

        Args:
            other (Mapping | Iterable[tuple]): The signals.
            more: More of them, by name.
        """
        super().update(other._kept if isinstance(other, Signals) else other, **more)

    def kept(self, name):
        """How a signal is kept, see :func:`kept`."""
        return self._kept[name]

    @property
    def nbytes(self):
        """int: The memory of all signals; one with two names counts once."""
        return sum(signal.nbytes for signal in {id(one): one for one in self._kept.values()}.values()
                   if isinstance(signal, (PackedSignal, np.ndarray)))


def kept(signals, name):
    """How a signal is kept, to see whether it is still the same, or to give it to another :class:`Signals`.

    Nothing is worked out for it, and the signal is not in memory twice.

    Args:
        signals (Mapping): The signals of a sample.
        name (str | float): The isotope, or the mass.

    Returns:
        PackedSignal | np.ndarray | None: None when there is no such signal.
    """
    if name not in signals:
        return None
    return signals.kept(name) if isinstance(signals, Signals) else signals[name]


def start_of(signals, name, points):
    """The first points of a signal, without working out the rest.

    Args:
        signals (Mapping): The signals of a sample.
        name (str | float): The isotope, or the mass.
        points (int): How many.

    Returns:
        np.ndarray: Fewer when the signal is shorter.
    """
    signal = kept(signals, name)
    return signal.start(points) if isinstance(signal, PackedSignal) else signal[:points]


def renamed(signals, names):
    """Some signals under other names.

    Args:
        signals (Mapping): The signals of a sample.
        names (Iterable[tuple]): The name of each one, and its new name.

    Returns:
        Signals | dict: A dictionary when *signals* is one.
    """
    found = {new: kept(signals, name) for name, new in names}
    return Signals(found) if isinstance(signals, Signals) else found


def part_of(signals, names):
    """Some of the signals, under the same names.

    Args:
        signals (Mapping): The signals of a sample.
        names (Iterable[str | float]): Which ones.

    Returns:
        Signals | dict: See :func:`renamed`.
    """
    return renamed(signals, ((name, name) for name in names))


def as_signals(value):
    """A dictionary of signals as :class:`Signals`; what is no dictionary stays as it is."""
    return Signals(value) if isinstance(value, Mapping) and not isinstance(value, Signals) else value
