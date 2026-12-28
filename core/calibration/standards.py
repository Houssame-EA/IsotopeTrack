"""The runs of known concentrations that the Sensitivity window calibrates with."""
from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import numpy as np

from core.detection.exclusions import kept_points, regions_of
from core.model import MassRules


@dataclass(eq=False)
class Standard:
    """A run with the signals of all masses that were measured.

    Attributes:
        path (str): Its run folder or file.
        masses (np.ndarray): The measured masses.
        signals (np.ndarray): Counts of each point, with a column for each mass.
        info (dict): What is known about the run, under the names that a Nu
            run uses.
        regions (list[dict]): The time ranges that are left out, see
            :mod:`core.detection.exclusions`.
        rules (MassRules): Which measured mass each isotope takes.
    """

    path: str
    masses: np.ndarray
    signals: np.ndarray
    info: dict
    regions: list = field(default_factory=list)
    rules: MassRules = MassRules()

    @property
    def name(self):
        """str: Name of the sample."""
        return self.info.get("SampleName") or Path(self.path).name

    @property
    def dwell(self):
        """float: Time of one point, in seconds."""
        period = self.info["SegmentInfo"][0]["AcquisitionPeriodNs"] * 1e-9
        return period * self.info["NumAccumulations1"] * self.info["NumAccumulations2"]

    @property
    def time(self):
        """np.ndarray: Time of each point since the start, in seconds."""
        return np.arange(len(self.signals)) * self.dwell

    def measured_mass(self, isotope):
        """The mass that an isotope was measured at.

        Args:
            isotope (Isotope): The isotope.

        Returns:
            float | None: None when the run was not measured with this isotope.
        """
        return self.rules.measured(isotope.name, isotope.mass, self.masses)

    def signal_of(self, isotope):
        """The signal of an isotope.

        Args:
            isotope (Isotope): The isotope.

        Returns:
            np.ndarray | None: Counts of each point, None when the run was not
            measured with this isotope.
        """
        mass = self.measured_mass(isotope)
        return None if mass is None else self.signals[:, int(np.argmin(np.abs(self.masses - mass)))]

    def rate_of(self, isotope):
        """The mean signal of an isotope, and its spread, without the time that is left out.

        Args:
            isotope (Isotope): The isotope.

        Returns:
            tuple[float, float] | None: Mean and standard deviation in counts
            per second, None when no point of the isotope is left, or when the
            run was not measured with it.
        """
        signal, regions = self.signal_of(isotope), regions_of(self.regions, isotope.name)
        if signal is None:
            return None
        kept = signal[kept_points(self.time, regions)] if regions else signal
        if not len(kept):
            return None
        rates = kept / self.dwell
        return float(np.mean(rates)), float(np.std(rates))
