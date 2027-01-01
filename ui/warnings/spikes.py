"""The warning about a background that goes up or down for a moment."""
from __future__ import annotations

from app import spikes as app_spikes
from app.drift import SampleSignals
from core.checks.spikes import time_between
from core.model import Isotope
from ui.warnings.card import Message, percent
from ui.warnings.drift import and_others
from ui.warnings.runs import RunKind
from ui.warnings.sketch import levels_sketch

SAME_WAY = 3
"""Spikes of an isotope that go the same way, from which it is said when they are regular."""


def spike_message(place, moment, isotopes, lead, **more):
    """What the card says about a moment with spikes.

    Args:
        place (str): Where it is, such as ``"in Sample 1"``.
        moment (core.checks.spikes.Moment): The moment.
        isotopes (list[tuple[str, float]]): The isotopes to name, with how far they go.
        lead (str): The one whose curve is drawn.
        more (object): The other fields of the message.

    Returns:
        ui.warnings.card.Message: The message.
    """
    first, last = moment.view
    length = max(last - first, 1e-9)
    return Message(
        isotope=Isotope.named(lead).superscript, place=place, value=percent(dict(isotopes)[lead]),
        sketch=levels_sketch(moment.curves[lead], ((moment.start - first) / length, (moment.end - first) / length)),
        ends=(f"{first:.0f} s", f"{last:.0f} s"),
        fact=f"at {moment.start:.1f} s, for {moment.end - moment.start:.1f} s{and_others(isotopes)}",
        more="\n".join(f"{name}  {percent(change)}" for name, change in isotopes), **more)


def regular(found, lead, up):
    """What is said when the spikes of an isotope come again and again after the same time.

    Args:
        found (list[tuple[core.checks.spikes.Moment, list]]): All moments of the run.
        lead (str): The isotope.
        up (bool): Whether to look at the spikes that go up, or at those that go down.

    Returns:
        str: A sentence with a space after it, empty when they are not regular.
    """
    starts = [moment.start for moment, isotopes in found
              if lead in dict(isotopes) and (dict(isotopes)[lead] > 0) == up]
    between = time_between(starts) if len(starts) >= SAME_WAY else None
    return f"It comes every {between:.0f} s, so it may come from the instrument. " if between else ""


class SpikeKind(RunKind):
    """Spikes in the open sample of a main window. A short window for the background helps, only there.

    Args:
        window (MainWindow): The window; held weakly.
    """

    title = "Spiked signal"

    def __init__(self, window):
        super().__init__(window, app_spikes.SpikeSearch())

    def signals(self):
        """app.drift.SampleSignals: Those of the project."""
        return SampleSignals(self._window())

    def place(self):
        """str | None: The open sample."""
        return self._window().current_sample

    def messages(self):
        """list[ui.warnings.card.Message]: One for each moment of the open sample. The button is for all of them."""
        window = self._window()
        sample = window.current_sample
        found = app_spikes.measured(window, sample, self.found.get(sample) or ())
        if not found:
            return []
        shown = window.open_isotope.name if window.open_isotope else None
        names = list(dict.fromkeys(name for _, isotopes in found for name, _ in isotopes))
        solved = not app_spikes.not_followed(window, sample, names)
        points, seconds = app_spikes.window_seconds(window, sample)
        size = f"short window of {points:,} points ({seconds:.2g} s)"
        messages = []
        for moment, isotopes in found:
            changes = dict(isotopes)
            lead = shown if shown in changes else isotopes[0][0]
            advice = f"✓ The background follows the spikes, with a {size}." if solved else (
                f"{regular(found, lead, changes[lead] > 0)}Suggestion: a {size}, only in the spikes. "
                "The rest of the run stays as it is.")
            messages.append(spike_message(
                f"in {sample}", moment, isotopes, lead, key=round(moment.start, 1), solved=solved, advice=advice,
                action="Remove window" if solved else "Apply window",
                action_tip=("The background of the run is used in the spikes too." if solved else
                            "Without it, points of a higher background count as particles, and small particles in a "
                            "lower one are missed.\nParticles have to be detected again after that.")
                + f"\nFor every spike of {', '.join(names)}.",
                show=lambda moment=moment, lead=lead: self._show(moment, lead),
                act=lambda _: self._change(sample, names, not solved)))
        return messages

    def _show(self, moment, isotope):
        """Open the isotope and zoom to the moment."""
        window = self._window()
        window.open_isotope_named(isotope)
        window.plot_panel.show_view("time")
        window.plot_widget.show_time(*moment.view, max(moment.curves[isotope]), (moment.start, moment.end))

    def _change(self, sample, names, on):
        """Use the short window in the spikes, or take it away again."""
        window = self._window()
        changed = app_spikes.follow(window, sample, names, on)
        window.detection_panel.refresh()
        window.detection_panel.update_attention()
        window.warnings.refresh()
        text = f"A short window is set for {', '.join(changed)}" if on else "The short window is removed"
        window.notify(f"{text}. Click Detect Peaks again.", "info", 6000)
