"""The Spectrum view: the resolved spectrum of the open sample at the open isotope."""
from __future__ import annotations

import weakref

from app import spectrum
from loading.spectrum import read_sample_spectrum
from ui.busy_lock import busy
from ui.progress import run_in_background
from widget.spectrum_plot import SpectrumPlotWidget

NO_SPECTRUM = (
    "No resolved spectrum for this sample.\n\nIt needs the .raw snapshot files "
    "written by Nu instruments,\nor the full spectra saved in a TOFWERK file.\n"
    "CSV data do not have them.")


class SpectrumPlot(SpectrumPlotWidget):
    """The peak of the open isotope, its integration window and what interferes with it."""

    def __init__(self, window):
        """Build the plot, still empty.

        Args:
            window (MainWindow): Window that the plot is part of; held weakly.
        """
        super().__init__()
        self._window = weakref.ref(window)

    def refresh(self):
        """Show the open sample, zoomed to the open isotope."""
        window = self._window()
        sample = self.open_sample = window.current_sample
        found = spectrum.spectrum_of(window, sample)
        if found is None:
            if spectrum.waits(window, sample):
                self._offer_to_load(sample)
            else:
                self.show_message(NO_SPECTRUM)
            return
        ions = found.ion_area if found.ion_area and found.ion_area > 0 else None
        self.set_units("ions / bin" if ions else "a.u.")
        self.set_spectrum(found.entry, found.masses, found.signal / ions if ions else found.signal)

        isotopes = window.isotopes
        isotope = window.open_isotope
        if isotope not in isotopes:
            isotope = isotopes[0] if isotopes else None
        if isotope is None:
            self.set_isotope(None, [], [])
            return
        check = spectrum.check_peak(window, sample, found, isotope)
        self.set_isotope(isotope.mass, check.windows, check.rows, check.markers)

    def _offer_to_load(self, sample):
        """Say where the spectrum of a sample can be read from, with a button to do it."""
        path, kind, found = spectrum.folder_of(self._window(), sample)
        text = ("This project was saved without the resolved spectrum.\n\n"
                f"It can be read from the sample's {kind}:\n{path or 'no folder recorded'}")
        if path and not found:
            text += f"\n\nThe {kind} is not reachable now; connect its drive, then try again."
        self.show_message(text, (f"Load spectrum from the {kind}", lambda: self.load(sample)))

    def load(self, sample):
        """Read the spectrum of a sample that waits for it, and show it.

        Args:
            sample (str): Its name.

        Returns:
            bool: Whether it was read.
        """
        window = self._window()
        _, kind, found = spectrum.folder_of(window, sample)
        with busy(window, "Reading the spectrum", text=f"From the {kind} of {sample}", percent=False):
            loaded = spectrum.load(window, sample,
                                   lambda path: run_in_background(read_sample_spectrum, path))
        if loaded:
            text = f"Spectrum of {sample} loaded"
        elif found:
            text = f"No spectrum in the {kind} of {sample}"
        else:
            text = f"{kind.capitalize()} of {sample} not found"
        window.status_label.setText(text)
        self.refresh()
        return loaded
