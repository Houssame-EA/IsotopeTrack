"""Which measured mass each isotope of a project takes, and changing it.

The rules are in ``window.mass_rules`` (:class:`core.model.MassRules`). The
readers of the runs, the reserve of the project and the calibrations use them,
so that an isotope has the same peak everywhere.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from functools import lru_cache

from app import detection, isotopes
from app.isotopes import SAME_PEAK
from core.model import (
    SAME_MASS,
    Isotope,
    MassRules,
    Signals,
    element_data,
    kept,
    part_of,
)
from core.model.plasma_ions import ion_at

CLOSE_ENOUGH = 0.01
"""A suggested mass that is farther away than this is shown for the user to check, in u."""

SAME_SIGNAL = 1e-6
"""Two masses that are as close as this are one signal, in u."""


@dataclass(frozen=True)
class Row:
    """An isotope with the masses that it can have.

    Attributes:
        isotope (Isotope): The isotope, with its mass in the periodic table.
        suggested (float | None): The closest measured mass.
        near (tuple[float, ...]): Every measured mass less than
            :data:`core.model.SAME_MASS` away, the closest first.
    """

    isotope: Isotope
    suggested: float | None
    near: tuple = field(default=())

    def used(self, rules):
        """The mass that the isotope takes, None when it has no signal."""
        return rules.measured(self.isotope.name, self.isotope.mass, self.near)

    def to_check(self, rules):
        """Whether the user should look at it: nothing was chosen, and what is suggested is far away."""
        return (self.isotope.name not in rules.chosen and self.used(rules) is not None
                and abs(self.suggested - self.isotope.mass) > CLOSE_ENOUGH)


@lru_cache(maxsize=1)
def _all_isotopes():
    """list[Isotope]: Those of the periodic table, from the lightest."""
    return sorted(Isotope(isotope["mass"], element["symbol"])
                  for element in element_data() for isotope in element["isotopes"])


def _peaks(masses):
    """The measured masses, with one for each peak when it differs from run to run."""
    peaks = []
    for mass in sorted(set(masses)):
        if not peaks or mass - peaks[-1] > SAME_PEAK:
            peaks.append(mass)
    return peaks


def rows(masses):
    """The isotopes that can have a signal, with their masses.

    Args:
        masses (Iterable[float]): Everything that was measured.

    Returns:
        list[Row]: From the lightest to the heaviest.
    """
    masses, found = _peaks(masses or ()), []
    for isotope in _all_isotopes():
        near = sorted((mass for mass in masses if abs(mass - isotope.mass) <= SAME_MASS),
                      key=lambda mass: abs(mass - isotope.mass))
        if near:
            found.append(Row(isotope, near[0], tuple(near)))
    return found


def about(row, rules, sharing=()):
    """What there is to know about the mass of an isotope.

    Args:
        row (Row): The isotope.
        rules (MassRules): The rules.
        sharing (Iterable[str]): Chosen isotopes that take the same mass.

    Returns:
        tuple[str, str]: A short text, and ``"check"``, ``"changed"``,
        ``"none"`` or ``""`` for how it is meant.
    """
    used = row.used(rules)
    ion = ion_at(used) if used is not None and abs(used - row.isotope.mass) > CLOSE_ENOUGH else None
    can_be = f", can be {ion}" if ion else ""
    if row.isotope.name in rules.chosen:
        return ("no signal, chosen by you" if used is None else f"changed by you{can_be}"), "changed"
    if used is None:
        return "not measured, too far away", "none"
    if row.to_check(rules):
        return f"far away{can_be}", "check"
    if sharing:
        return f"same signal as {', '.join(sharing)}", ""
    return "", ""


def with_choice(rules, row, mass):
    """The rules after the user chose a mass for an isotope.

    Args:
        rules (MassRules): The rules until now.
        row (Row): The isotope.
        mass (float | None): The mass, None for no signal.

    Returns:
        MassRules: The new rules; what is suggested anyway is not kept.
    """
    chosen = {name: other for name, other in rules.chosen.items() if name != row.isotope.name}
    if mass is None or MassRules(rules.largest, chosen).measured(
            row.isotope.name, row.isotope.mass, row.near) != mass:
        chosen[row.isotope.name] = mass
    return MassRules(rules.largest, chosen)


def changed(window, rules):
    """The chosen isotopes that take another mass with new rules.

    Args:
        window (MainWindow): Window holding the project.
        rules (MassRules): The new rules.

    Returns:
        list[Isotope]: Those whose signal changes in any sample.
    """
    measured = {tuple(sample.info.masses or window.all_masses or ()) for sample in window.samples.values()}
    return [isotope for isotope in window.isotopes
            if any(_moves(window, masses, isotope.name, isotope.mass, rules) for masses in measured)]


def _moves(window, measured, name, mass, rules):
    """Whether an isotope takes another one of the measured masses."""
    before, after = (some.measured(name, mass, measured) for some in (window.mass_rules, rules))
    return (before is None) != (after is None) or before is not None and abs(before - after) > SAME_SIGNAL


class Change:
    """New rules for a project, with what is needed to go back when a run cannot be read."""

    def __init__(self, window, rules):
        """Use new rules, and drop the signals that are no longer right.

        Args:
            window (MainWindow): Window holding the project.
            rules (MassRules): The new rules.
        """
        self._window, self._before = window, window.mass_rules
        self._moved, self._taken = {}, {}
        for sample in window.samples.values():
            held = [store.get(sample.name) or {} for store in (window.data_by_sample, window.session_reserve)]
            names = {isotope.name for isotope in window.isotopes}.union(*held)
            measured = sample.info.masses or window.all_masses
            moved = self._moved[sample.name] = {
                name for name in names if _moves(window, measured, name, Isotope.named(name).mass, rules)}
            self._taken[sample.name] = [part_of(signals, moved & signals.keys()) for signals in held]
            for signals, taken in zip(held, self._taken[sample.name]):
                for name in taken:
                    del signals[name]
        window.mass_rules = rules

    def take_back(self):
        """Put everything back as it was."""
        window = self._window
        window.mass_rules = self._before
        for sample, taken in self._taken.items():
            for store, signals in zip((window.data_by_sample, window.session_reserve), taken):
                held = store.get(sample)
                if held is None:
                    continue
                for name in self._moved[sample] & held.keys():
                    del held[name]
                held.update(signals)

    def lost(self):
        """The samples in which a chosen isotope had a signal, and has none at its new mass.

        Returns:
            dict[str, list[str]]: The isotopes of each sample.
        """
        window, lost = self._window, {}
        for sample, (channels, _others) in self._taken.items():
            measured = window.samples[sample].info.masses or window.all_masses
            for name in channels:
                if (name not in window.data_by_sample[sample]
                        and window.mass_rules.measured(name, Isotope.named(name).mass, measured) is not None):
                    lost.setdefault(sample, []).append(name)
        return lost

    def _remember(self, sample, taken, corrected):
        """Keep the signals from before at their mass, so that going back needs no run.

        Args:
            sample (Sample): The sample.
            taken (list[dict[str, np.ndarray]]): What was taken from it, by isotope.
            corrected (dict[str, np.ndarray]): The measured signals of
                isotopes with an isobaric correction.
        """
        measured = sample.info.masses or self._window.all_masses
        held = Signals(sample.signals.other_masses or {})
        for signals in taken:
            for name in signals:
                mass = self._before.measured(name, Isotope.named(name).mass, measured)
                if mass is not None:
                    held[mass] = kept(corrected if name in corrected else signals, name)
        used, _within = isotopes.used_masses(self._window, sample.name)
        sample.signals.other_masses = part_of(
            held, [mass for mass in held if all(abs(mass - other) > SAME_PEAK for other in used)])

    def keep(self):
        """Forget what was detected in all samples, as after a new import.

        Isobaric corrections are taken back too, they were made with the
        signals until now.

        Returns:
            list[str]: The samples in which something had been detected.
        """
        window, taken, self._taken = self._window, self._taken, {}
        for sample, moved in self._moved.items():
            corrected = window._isobaric_raw_backup.get(sample) or {}
            self._remember(window.samples[sample], taken[sample], corrected)
            for name in moved & corrected.keys():
                del corrected[name]
        window.isobaric_corrector.revert()
        window.unsaved_changes = True
        return detection.clear(window, window.samples)
