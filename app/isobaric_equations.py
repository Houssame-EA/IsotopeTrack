"""The equations with which the signals of isotopes are corrected for others of the same mass.

An equation is that of the reference table until the user writes another one.
Those of the user, and which isotopes are not to be corrected, are kept for
every project, see :func:`utils.isobaric_correction.save_overrides`.
"""
from __future__ import annotations

import logging
import re
from dataclasses import dataclass

import utils.isobaric_correction as isobaric
from app.isobaric import measured_masses
from core.model import Isotope

_itk_log = logging.getLogger("IsotopeTrack.app.isobaric_equations")


@dataclass
class Equation:
    """The correction of an isotope.

    Attributes:
        isotope (Isotope): The isotope whose signal is corrected.
        label (str): Its name in the reference table, such as ``"Ti 48"``.
        usual (str): The equation of the reference table.
        text (str): The equation that is used.
        used (bool): Whether the user wants this correction.
        problem (str): Why it cannot be calculated, empty when it can.
    """

    isotope: Isotope
    label: str
    usual: str
    text: str
    used: bool = True
    problem: str = ""

    @property
    def is_own(self):
        """bool: Whether the user wrote it."""
        return self.text.strip() != self.usual.strip()

    @property
    def ready(self):
        """bool: Whether Apply corrects the isotope."""
        return self.used and not self.problem


class Equations:
    """The equations for the isotopes of a project.

    Attributes:
        all (list[Equation]): From the lightest isotope to the heaviest.
    """

    def __init__(self, window):
        """Find the isotopes that need a correction.

        Args:
            window (MainWindow): Window holding the project.
        """
        self._window = window
        self._saved = isobaric.load_overrides()
        self._channels = {round(mass) for mass in measured_masses(window)}
        self.all = [equation for equation in map(self._of, sorted(window.isotopes)) if equation is not None]

    def _of(self, isotope):
        """The equation of an isotope, None when no other one has its mass."""
        terms = isobaric.default_table_terms(isotope.element, isotope.mass)
        if not terms:
            return None
        label, usual = terms[0].analyte_label, isobaric.expression_from_terms(terms)
        saved = self._saved.get(f"eq::{label}") or {}
        text = saved.get("expr")
        if not text and isinstance(saved.get("terms"), list):
            text = isobaric.expression_from_terms([
                isobaric.term_from_dict(isotope.element, isotope.mass, label, term) for term in saved["terms"]])
        equation = Equation(isotope, label, usual, text or usual, not saved.get("off"))
        equation.problem = self.problem_of(equation.text)
        return equation

    def problem_of(self, text):
        """Why an equation cannot be calculated.

        Args:
            text (str): The equation.

        Returns:
            str: The reason, empty when it can be calculated.
        """
        found, reason, _ = isobaric.validate_expression(text, self._channels or None)
        if found:
            return ""
        missing = [isotope.superscript for isotope in self.missing(text)]
        return f"needs {', '.join(missing)}" if missing else reason

    def missing(self, text):
        """The isotopes that an equation needs, and that are not chosen.

        Args:
            text (str): The equation.

        Returns:
            list[Isotope]: From the first one in the equation to the last.
        """
        names = dict.fromkeys(re.findall(r"\b([A-Z][a-z]?)(\d+)\b", text))
        found = []
        for element, number in names:
            if int(number) not in self._channels:
                try:
                    found.append(Isotope.named(number + element))
                except (KeyError, ValueError):
                    _itk_log.debug("No isotope %s%s", number, element)
        return found

    def measured(self, isotopes):
        """Those of some isotopes that were measured, so that they can be added to the project."""
        masses = self._window.all_masses
        return [isotope for isotope in isotopes
                if self._window.mass_rules.measured(isotope.name, isotope.mass, masses) is not None]

    def change(self, equation, text=None, used=None):
        """Change an equation, and keep it for the next time.

        Args:
            equation (Equation): One of :attr:`all`.
            text (str | None): Another equation. One that cannot be calculated
                is not kept.
            used (bool | None): Whether the user wants the correction.
        """
        if text is not None:
            equation.problem = self.problem_of(text)
            if equation.problem and text != equation.usual:
                return
            equation.text = text.strip()
        if used is not None:
            equation.used = used
        saved = {**({"expr": equation.text} if equation.is_own else {}), **({} if equation.used else {"off": True})}
        self._saved.pop(f"eq::{equation.label}", None)
        if saved:
            self._saved[f"eq::{equation.label}"] = saved
        try:
            isobaric.save_overrides(self._saved)
        except OSError:
            _itk_log.exception("Could not keep the equation of %s", equation.label)

    def corrections(self, equations=None):
        """What :meth:`app.isobaric.IsobaricCorrector.apply` needs to use the equations.

        Args:
            equations (Iterable[Equation] | None): Some of them, or None for
                all that are ready.

        Returns:
            list: The corrections.
        """
        found = []
        for equation in (each for each in self.all if each.ready) if equations is None else equations:
            symbol, mass = equation.isotope.element, equation.isotope.mass
            if equation.problem:
                continue
            if equation.is_own:
                found.append(isobaric.EquationCorrection(symbol, mass, equation.label, equation.text))
                continue
            for term in isobaric.default_table_terms(symbol, mass):
                term.enabled = round(term.monitor_mass) in self._channels and term.factor > 0.0
                if term.enabled:
                    found.append(term)
        return found
