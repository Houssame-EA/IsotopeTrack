"""The calibration of a project: transport rate, sensitivity and sample flow rate."""
from __future__ import annotations

from dataclasses import dataclass, field

from core.calibration.sensitivity import SENSITIVITY, counts_per_fg, fit_in_use


@dataclass
class Calibration:
    """What turns the counts of a project into amounts.

    Attributes:
        results: What each calibration found: ``{"transport_rate": µL/s}`` for
            every transport rate method, and under
            :data:`~core.calibration.sensitivity.SENSITIVITY` the fits of every
            isotope, such as ``{"56Fe": {...}}``.
        chosen_fits: Name of the fit chosen for each isotope.
        transport_methods: Transport rate methods that are averaged.
        transport_rate: Their average in µL/s, 0 when there is none.
        flow_rate_ul_s: Sample flow rate in µL/s, None when it is not known.
        flow_rate_unit: Unit in which the user typed the sample flow rate.
    """

    results: dict = field(default_factory=lambda: {SENSITIVITY: {}})
    chosen_fits: dict = field(default_factory=dict)
    transport_methods: list = field(default_factory=list)
    transport_rate: float = 0
    flow_rate_ul_s: float | None = None
    flow_rate_unit: str = "µL/min"

    @property
    def sensitivity(self):
        """The sensitivity results of every isotope, such as ``{"56Fe": {...}}``."""
        return self.results.get(SENSITIVITY) or {}

    def fit(self, isotope):
        """The sensitivity fit in use for an isotope.

        Args:
            isotope (str): Such as ``"56Fe"``.

        Returns:
            tuple[str, dict]: Name and values, see
            :func:`~core.calibration.sensitivity.fit_in_use`.
        """
        return fit_in_use(self.sensitivity.get(isotope), self.chosen_fits.get(isotope))

    def counts_per_fg(self, isotope):
        """Counts given by 1 fg of an isotope.

        Args:
            isotope (str): Such as ``"56Fe"``.

        Returns:
            float | None: None when the isotope is not calibrated.
        """
        return counts_per_fg(self.fit(isotope)[1], self.transport_rate)

    def methods_in_use(self):
        """The chosen transport rate methods that have a result.

        Returns:
            list[str]: Names of the methods.
        """
        return [method for method in self.transport_methods
                if "transport_rate" in (self.results.get(method) or {})]

    def average_transport_rate(self):
        """The mean of the transport rate methods in use.

        Returns:
            float: Transport rate in µL/s, 0 when there is none.
        """
        rates = [self.results[method]["transport_rate"] for method in self.methods_in_use()]
        return sum(rates) / len(rates) if rates else 0
