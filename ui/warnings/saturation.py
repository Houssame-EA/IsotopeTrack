"""The warning about particles that are too high for the detector."""
from __future__ import annotations

import weakref
from collections import Counter

import numpy as np

from app.linear_limits import is_high
from app.saturation import SOURCE_CURVE, SOURCE_TYPED
from core.checks.linear_range import counted, whole_error
from core.model import Isotope
from ui.dialogs import saturation as saturation_ui
from ui.dialogs.saturation_window import parse_limit
from ui.warnings.board import Kind, tick
from ui.warnings.card import Message, some
from ui.warnings.sketch import Line, Sketch

FEWEST = 3
"""Particles without a known limit that have to be very high, to be worth a warning."""

MOST_SPIKES = 160
"""Particles that are drawn, the highest ones."""


def range_sketch(found):
    """Measured against real counts, with the limit.

    Args:
        found (core.checks.linear_range.LinearRange): The linear range.

    Returns:
        tuple[Sketch, tuple[str, str]]: The drawing, and what is at its ends.
    """
    top = 3.3 * found.limit
    real = np.linspace(0, 1, 60)
    curve = counted(np.maximum(real, 1e-6) * top, found.end, found.sharpness) / top
    level = found.limit / top
    dots = tuple((x / top, y / top) for x, y in zip(found.expected, found.measured) if 0 < x < top and y > 0)
    whole = tuple(real.tolist())
    return Sketch(
        lines=(Line(whole, whole, "dashed"), Line((0.0, 1.0), (level, level), "dotted"),
               Line(whole, tuple(curve.tolist()))),
        dots=dots, height=84,
        words=((0.0, level + 0.06, f"limit {found.limit:,.0f}"), (0.5, 0.8, "real counts"))
    ), ("0", f"{top:,.0f} real counts")


def spikes_sketch(places, heights, limit=None):
    """The highest particles over the run.

    Args:
        places (Sequence[float]): When they are, from 0 to 1.
        heights (Sequence[float]): Their highest points, in counts.
        limit (float | None): A limit to draw.

    Returns:
        Sketch: The drawing.
    """
    order = np.argsort(heights)[::-1][:MOST_SPIKES]
    order = order[np.argsort(np.asarray(places)[order])]
    top = max(float(np.max(heights)), limit or 0.0) * 1.05
    xs, ys = [0.0], [0.02]
    for place, height in zip(np.asarray(places)[order], np.asarray(heights)[order]):
        xs += [float(place)] * 3
        ys += [0.02, float(height) / top, 0.02]
    lines = (Line((*xs, 1.0), (*ys, 0.02), "thin"),)
    if not limit:
        return Sketch(lines)
    level = limit / top
    return Sketch((*lines, Line((0.0, 1.0), (level, level), "dotted")),
                  words=((0.0, min(level + 0.06, 0.88), f"limit {limit:,.0f}"),))


class SaturationKind(Kind):
    """Particles above the linear range in the open sample of a main window. The filter helps.

    Args:
        window (MainWindow): The window; held weakly.
    """

    title = "Saturation"

    def __init__(self, window):
        self._window = weakref.ref(window)
        self._kept = None

    def clear(self):
        """Forget everything."""
        self._window().saturation_filter.forget_events()
        self._kept = None

    def steps(self):
        """Look for the limits of every sample.

        Returns:
            Iterator: For :class:`ui.warnings.steps.InSteps`.
        """
        self.clear()
        return self._window().saturation_filter.measured.search()

    def take(self, sample):
        """Take note that the limits of a sample are known.

        Args:
            sample (str): The sample.

        Returns:
            str: The same.
        """
        self._window().saturation_filter.forget_events(sample)
        self._kept = None
        return sample

    def end(self):
        """Nothing is left to do after the search."""

    def place(self):
        """str | None: The open sample."""
        return self._window().current_sample

    def button_text(self, messages):
        """str: With the number of events above a limit."""
        window = self._window()
        count = window.saturation_filter.events_above(window.current_sample)
        return f"{tick(messages)}{self.title}{f'  {count:,}' if count else ''}"

    def messages(self):
        """list[ui.warnings.card.Message]: One for each isotope with particles that are too high."""
        window = self._window()
        linear, sample = window.saturation_filter, window.current_sample
        state = (sample, linear.enabled, linear.remove, linear.on_curve, str(linear.overrides),
                 str(linear.sample_overrides.get(sample)))
        if self._kept is None or self._kept[0] != state:
            self._kept = state, self._look(window, linear, sample)
        return self._kept[1]

    def _look(self, window, linear, sample):
        peaks = window.sample_detected_peaks.get(sample)
        time = window.time_array_by_sample.get(sample)
        if not peaks or time is None or len(time) < 2:
            return []
        above = Counter(event[2] for event in linear.trigger_events(sample))
        info = linear.limit_info(sample)
        by_element = {}
        for name in info:
            by_element.setdefault(Isotope.named(name).element, []).append(name)
        known, unknown = [], []
        for names in by_element.values():
            counts = {name: above[name] for name in names if above[name] and info[name]["limit"]}
            typed = [name for name in names if info[name]["source"] == SOURCE_TYPED]
            if counts:
                name = max(counts, key=counts.get)
                known.append((counts[name], self._above(linear, sample, name, counts, info[name], time)))
            elif typed:
                known.append((0, self._typed(linear, sample, typed[0], {typed[0]: 0}, info[typed[0]]["limit"], time)))
            elif info[names[0]]["limit"] is None:
                high = self._very_high(linear, sample, names)
                if high:
                    name = max(high, key=high.get)
                    unknown.append((high[name], self._not_found(linear, sample, name, time)))
        return [message for part in (known, unknown)
                for _, message in sorted(part, key=lambda one: -one[0])]

    @staticmethod
    def _very_high(linear, sample, names):
        """How many particles of the isotopes of an element are about as high as other elements' limits."""
        found = {}
        for name in names:
            isotope = Isotope.named(name)
            particles = linear.particles_of(sample, name)
            if not is_high(particles) or not linear.measured.can_compare(isotope):
                continue
            likely = linear.measured.likely(sample, isotope)
            count = sum(particle["max_height"] > likely for particle in particles if particle)
            if count >= FEWEST:
                found[name] = count
        return found

    def _spikes(self, linear, sample, name, time, limit=None):
        """The particles of an isotope as a drawing, its ends, and the highest one."""
        particles = [particle for particle in linear.particles_of(sample, name) if particle]
        heights = [float(particle.get("max_height", 0.0) or 0.0) for particle in particles] or [0.0]
        places = [particle.get("left_idx", 0) / len(time) for particle in particles] or [0.0]
        return (spikes_sketch(places, heights, limit), (f"{time[0]:.0f} s", f"{time[-1]:.0f} s"), max(heights))

    def _above(self, linear, sample, name, counts, info, time):
        """Particles of an element above a limit that is known; the isotope with the most is named."""
        if info["source"] == SOURCE_TYPED:
            return self._typed(linear, sample, name, counts, info["limit"], time)
        isotope = Isotope.named(name)
        if info["source"] == SOURCE_CURVE:
            sketch, ends, _ = self._spikes(linear, sample, name, time, info["limit"])
            curve = linear.curve.curve(sample)
            why = ("You put all limits on the curve." if linear.measured.known(sample, isotope.element) is not None
                   else f"{isotope.element} does not show its own limit here.")
            return self._message(
                linear, sample, name, counts, info["limit"], sketch=sketch, ends=ends,
                fact=f"above about {info['limit']:,.0f} counts, from the mass curve",
                more=f"Dev new. {why} It follows from the mass, and from {', '.join(curve.elements)} in this sample, "
                     f"within about {100 * curve.error:.0f} %.")
        found, dwell = linear.measured.known(sample, isotope.element), self._window().sample_dwell_times.get(sample)
        sketch, ends = range_sketch(found)
        return self._message(
            linear, sample, name, counts, info["limit"], sketch=sketch, ends=ends,
            fact=f"above {info['limit']:,.0f} counts, measured in this sample",
            more=f"Where 5 % of the counts are lost, ± {100 * whole_error(found, dwell):.0f} %.\n"
                 f"{isotope.element} is compared with its rarer isotopes in the particles of this sample.")

    def _typed(self, linear, sample, name, counts, limit, time):
        """Particles above a limit that the user typed. It can be changed."""
        sketch, ends, _ = self._spikes(linear, sample, name, time, limit)
        return self._message(linear, sample, name, counts, limit, sketch=sketch, ends=ends,
                             fact=f"above {limit:,.0f} counts, the limit that you set",
                             entry="counts", typed=f"{limit:.0f}", calm=True)

    def _message(self, linear, sample, name, counts, limit, more="", **parts):
        count = counts[name]
        others = [f"{other}  {some(number, 'particle')}" for other, number in counts.items() if other != name]
        if not linear.enabled:
            what = "leave these particles out" if linear.remove else "mark these particles"
            advice = (f"Suggestion: {what}. The detector counts too little of them, "
                      "so they look too small.") if count else "No particle is above it."
        elif linear.remove:
            taken = 1000 * linear.excluded_time(sample)
            advice = f"✓ The filter is on. These events are taken out for all isotopes, with their time ({taken:,.0f} ms)."
        else:
            advice = "✓ The filter is on. These particles are only marked, nothing is taken out."
        return Message(
            key=Isotope.named(name).element, isotope=Isotope.named(name).superscript, place=f"in {sample}",
            value=some(count, "particle"), more="\n".join(filter(None, (more, *others))),
            advice=advice, solved=linear.enabled or not count, show=lambda: self._show(name, limit),
            action="Remove filter" if linear.enabled else "Apply filter",
            action_tip="The linear-range filter, for all samples. Its button is above the detection settings.",
            act=lambda text: self._filter(sample, name, text if "entry" in parts else None), **parts)

    def _not_found(self, linear, sample, name, time):
        """Particles that may be too high, of an isotope without a limit."""
        isotope = Isotope.named(name)
        sketch, ends, highest = self._spikes(linear, sample, name, time)
        elsewhere = linear.measured.elsewhere(sample, isotope)
        return Message(
            key=isotope.element, isotope=isotope.superscript, place=f"in {sample}", value="limit not found",
            sketch=sketch, ends=ends, fact=f"highest particle: {highest:,.0f} counts",
            advice=f"{linear.measured.why_not(sample, isotope.element)} Nothing is filtered. You can set a limit"
                   + (f", the other samples give about {elsewhere:,.0f}:" if elsewhere else ":"),
            calm=True, show=lambda: self._show(name, None), entry="counts",
            typed=f"{elsewhere:.0f}" if elsewhere else "", action="Set limit",
            action_tip="Only for this isotope in this sample.",
            act=lambda text: self._set_limit(sample, name, text))

    def _show(self, name, limit):
        """Open the isotope, with the whole run and what is above the limit."""
        window = self._window()
        window.open_isotope_named(name)
        window.plot_panel.show_view("time")
        window.plot_widget.show_heights(limit)

    def _set_limit(self, sample, name, text):
        """Keep the limit that the user typed.

        Returns:
            bool: Whether it is a number, or nothing.
        """
        window = self._window()
        limit = parse_limit(text)
        if limit is None and text.strip():
            window.notify("Type the limit as a number of counts, such as 1500", "warning")
            return False
        window.saturation_filter.set_limit(sample, name, limit)
        window.unsaved_changes = True
        if window.saturation_filter.enabled:
            saturation_ui.apply_again(window)
        window.warnings.refresh()
        return True

    def _filter(self, sample, name, text):
        """Switch the filter on or off, with the limit that stands in the card."""
        window = self._window()
        linear = window.saturation_filter
        if text is not None and parse_limit(text) != linear.limits(sample, [name])[name]:
            if not self._set_limit(sample, name, text) or not text.strip():
                return
            if linear.enabled:
                return
        saturation_ui.on_toggled(window, not linear.enabled)
        saturation_ui.sync_button(window)
        window.warnings.refresh()
