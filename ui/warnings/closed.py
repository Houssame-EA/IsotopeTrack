"""The warning about masses that the autoblanker closed for a while."""
from __future__ import annotations

import numpy as np

from app import sample_info
from app.closed import ClosedSearch
from app.drift import SampleSignals
from core.detection.exclusions import regions_of
from core.model import Isotope
from ui.warnings.card import Message
from ui.warnings.runs import RunKind
from ui.warnings.sketch import closed_sketch

NOT_USED = "No particles are found there now."
"""What the closed time does to a sample."""


def windows_text(blanking, isotopes):
    """The masses that the autoblanker closed.

    Args:
        blanking (dict | None): What the instrument blanked, see
            :func:`loading.nu_blanking.read_nu_blanking`.
        isotopes (list[Isotope]): The isotopes that were not measured.

    Returns:
        str: Such as ``"m/z 33.0 – 36.5"``; ``"this mass"`` when it is not known.
    """
    for low, high, _ in (blanking or {}).get("auto") or ():
        if any(low <= isotope.mass <= high for isotope in isotopes):
            return f"m/z {low:.1f} – {high:.1f}"
    return "this mass" if len(isotopes) == 1 else "these masses"


class ClosedKind(RunKind):
    """Isotopes that were closed by the autoblanker. Their closed times can be left out.

    They are left out as ordinary time ranges, which the user can also change
    on the plot, and which every version of the app reads in a project.
    """

    title = "Autoblanker"
    not_used = NOT_USED
    scope = "element"
    """Whether a range is for one isotope or for the whole run."""

    def __init__(self, window):
        super().__init__(window, ClosedSearch())

    def runs(self):
        """list: The runs that the messages are about."""
        return list(self.found)

    def name_of(self, run):
        """str: Name of a run."""
        raise NotImplementedError

    def blanking(self, run):
        """dict | None: What the instrument blanked in a run, when it is known."""

    def show(self, run, isotope):
        """Show the signal of an isotope in a run.

        Returns:
            pyqtgraph.PlotWidget: The plot with it.
        """
        raise NotImplementedError

    def keep_regions(self, run, regions):
        """Give a run its time ranges, and use them.

        Args:
            run (object): The run.
            regions (list[dict]): See :mod:`core.detection.exclusions`.
        """
        raise NotImplementedError

    def shown(self):
        """str | None: The isotope that the window shows; the card shows its signal."""

    def messages(self):
        """list[ui.warnings.card.Message]: One for the isotopes that were closed at the same times."""
        signals = self.signals()
        return [self._message(signals, run, closed) for run in self.runs() if run in signals.runs()
                for closed in self.found.get(run, ())]

    def _message(self, signals, run, closed):
        lead = self.shown() if self.shown() in closed.names else closed.names[0]
        isotopes = [Isotope.named(name) for name in closed.names]
        regions, others, times = signals.regions(run), len(isotopes) - 1, len(closed.spans)
        solved = all(closed.is_left_out(regions_of(regions, name)) for name in closed.names)
        first, last = closed.spans[0]
        when = f"{first:.1f} to {last:.1f} s" if times == 1 else f"{times:,} times, first at {first:.1f} s"
        begin, end = closed.run
        what = windows_text(self.blanking(run), isotopes)
        percent = f"{100 * closed.share:.1f}" if closed.share < 0.1 else f"{100 * closed.share:.0f}"
        return Message(
            key=(run, closed.names), isotope=Isotope.named(lead).superscript, place=f"in {self.name_of(run)}",
            value=f"{percent} % closed", sketch=closed_sketch(closed.curves[lead], closed.spans, closed.run),
            ends=(f"{begin:.0f} s", f"{end:.0f} s"),
            fact=when + (f", with {others} more isotope{'s' if others > 1 else ''}" if others else ""),
            more="\n".join(closed.names), solved=solved,
            advice=f"✓ This time is left out for {what}, also from the analysis time." if solved else
            f"The autoblanker closed {what}. {self.not_used} Suggestion: leave out this time.",
            show=lambda: self._show(run, closed, lead),
            action="Take back" if solved else "Leave out",
            action_tip="They are time ranges on the plot. You can move or remove them there.",
            act=lambda _: self._change(run, closed, solved))

    def _show(self, run, closed, isotope):
        """Zoom to a single closed time, or show the whole run when there are more."""
        plot, (first, last) = self.show(run, isotope), closed.run
        if len(closed.spans) == 1:
            start, end = closed.spans[0]
            beside = max(end - start, 2.0)
            first, last = max(first, start - beside), min(last, end + beside)
        plot.setXRange(first, last, padding=0.01)
        plot.setYRange(0, 1.05 * max(float(np.nanmax(closed.curves[isotope], initial=0)), 1.0), padding=0)

    def _change(self, run, closed, take_back):
        """Leave the closed times out, or take these ranges back."""
        names = closed.names if self.scope == "element" else (None,)
        mine = [{"bounds": bounds, "scope": self.scope, "element_key": name}
                for name in names for bounds in closed.ranges()]
        before = list(self.signals().regions(run))
        if take_back:
            regions = [region for region in before if not any(_same(region, own) for own in mine)]
            if len(regions) == len(before):
                regions = [region for region in before if region.get("element_key") not in closed.names]
        else:
            regions = [*before, *(own for own in mine if not any(_same(region, own) for region in before))]
        self.keep_regions(run, regions)


def _same(region, other):
    """Whether two time ranges are the same one, also after a project was saved."""
    return (region.get("scope") == other["scope"] and region.get("element_key") == other["element_key"]
            and np.allclose(sorted(region["bounds"]), other["bounds"], rtol=0, atol=1e-6))


class SampleClosedKind(ClosedKind):
    """The closed times of the open sample of a main window."""

    def signals(self):
        """app.drift.SampleSignals: Those of the project."""
        return SampleSignals(self._window())

    def place(self):
        """str | None: The open sample."""
        return self._window().current_sample

    def runs(self):
        """list[str]: The open sample."""
        return [self._window().current_sample]

    def name_of(self, run):
        """str: Name of a sample."""
        return run

    def blanking(self, run):
        """dict | None: What the sample info says about it."""
        return sample_info.blanking(self._window().samples.get(run))

    def shown(self):
        """str | None: The open isotope."""
        isotope = self._window().open_isotope
        return isotope.name if isotope else None

    def show(self, run, isotope):
        """Open the isotope in the Time view.

        Returns:
            SignalPlot: The plot.
        """
        window = self._window()
        window.open_isotope_named(isotope)
        window.plot_panel.show_view("time")
        window.plot_widget.leave_particle()
        return window.plot_widget

    def keep_regions(self, run, regions):
        """Give a sample its time ranges. The isotopes wait for a new detection."""
        window = self._window()
        window._exclusion_regions_by_sample[run] = regions
        window.unsaved_changes = True
        window.plot_widget.show_regions()
        window.detection_panel.update_attention()
        window.warnings.refresh()
        window.notify("Click Detect Peaks again to use it.", "info", 6000)
