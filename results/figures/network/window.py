"""The window of the Network figure."""

import math

import numpy as np
from matplotlib.lines import Line2D
from matplotlib.patches import Circle, PathPatch
from matplotlib.path import Path

from results.figures.base.fonts import font_of, font_properties, text_style
from results.figures.base.matplotlib_window import MatplotlibWindow
from results.figures.base.names import (
    count_of,
    get_display_name,
    isotope_name,
    short_number,
)
from results.figures.network import data
from results.figures.network.settings import NetworkSettings
from utils.notation import kind_of_name
from utils.unit import units

TOGGLES = (("show_labels", "Labels Beside Nodes"), ("show_edge_count", "Show Edge Count"),
           ("show_sample_count", "Show Sample Count"), ("show_mean_abs_r", "Show Mean |r|"))

MANY_NODES = 24
"""With more isotopes than this, their names point outwards from the circle."""

FULL_LINES = 2.5
"""How wide a network is, in inches, from which on its lines have their full width."""

SMALLEST_NAME = 4.5
"""The smallest font of a name that can still be read."""

EDGE = 0.55
"""The drawing of a network goes from ``-EDGE`` to ``EDGE`` in both directions."""

BEND = 0.45
"""How far the line between two nodes keeps from the middle of the circle: 1 is straight, 0 goes through it."""


class NetworkWindow(MatplotlibWindow):
    """The isotopes of every sample on a circle, with a line between those that go together."""

    TITLE = "Element Correlation Network"
    EXPORT_NAME = "network_diagram"

    def _settings_window(self, scope):
        return NetworkSettings(self.node.config, self.node.input_data, self, scope)

    def _fill_menu(self, menu, place):
        self._add_toggles(menu.addMenu("Quick Toggles"), TOGGLES)
        self._add_label_modes(menu)

    def _draw(self, config):
        found = self.node.extract_plot_data()
        if not found:
            return False
        shown = list(found.values()) if self._is_multi() else [found]
        columns = self._columns(len(shown))
        rows = math.ceil(len(shown) / columns)
        self._plots = [self.figure.add_subplot(rows, columns, place + 1) for place in range(len(shown))]
        self._names, self._links = [], []
        for axes, network in zip(self._plots, shown):
            self._draw_network(axes, network, config)
        self._sizes = None
        self._shown = shown
        links = [r for network in shown for *_, r in network["edges"]]
        self._add_legend(links, config)
        what = (count_of(len(shown), "sample") if self._is_multi() else
                f"{len(found['elements'])} elements · {found['n_particles']} particles")
        self.info.setText(f"{what} · {count_of(len(links), 'edge')} · the wider an edge, the larger |r|")
        return True

    def _draw_network(self, axes, network, config):
        """Draw the network of one sample.

        Args:
            axes (matplotlib.axes.Axes): Where it goes.
            network (dict): What :func:`~results.figures.network.data.network` gives.
            config (dict): The settings of the figure.
        """
        elements, text = network["elements"], text_style(config)
        inside = {**text, "fontsize": max(6, text["fontsize"] - 2), "color": "white", "fontweight": "bold"}
        radial = len(elements) > MANY_NODES
        angles = np.pi / 2 - 2 * np.pi * np.arange(len(elements)) / len(elements)
        ways = np.column_stack([np.cos(angles), np.sin(angles)])
        places = ways * self._value("layout_radius_factor")
        for i, j, r in sorted(network["edges"], key=lambda edge: abs(edge[2])):
            path = Path([places[i], (places[i] + places[j]) / 2 * BEND, places[j]],
                        [Path.MOVETO, Path.CURVE3, Path.CURVE3])
            width = max(0.5, abs(r) * self._value("edge_width_factor"))
            self._links.append((axes, width, axes.add_patch(PathPatch(
                path, facecolor="none", edgecolor=config["positive_color" if r > 0 else "negative_color"],
                linewidth=width, alpha=self._value("edge_alpha"), capstyle="round", zorder=1))))
        radii, _ = data.radii(network, config)
        strength = dict.fromkeys(elements, 0.0)
        for i, j, r in network["edges"]:
            strength[elements[i]] += abs(r)
            strength[elements[j]] += abs(r)
        for element, way, place in zip(elements, ways, places):
            axes.add_patch(Circle(place, radii[element], facecolor=self._value("node_color"), edgecolor="white",
                                  linewidth=1.5, zorder=3))
            name = isotope_name(element, config)
            if self._value("show_labels"):
                written = axes.text(*(place + way * (radii[element] + 0.02)), name,
                                    **(_outwards(way) if radial else {"ha": _side(way[0], "left", "right"),
                                                                      "va": _side(way[1], "bottom", "top")}),
                                    zorder=5, **text)
                if radial:
                    self._names.append((axes, written, strength[element], math.hypot(*place)))
            else:
                axes.text(*place, name, ha="center", va="center", zorder=4, **inside)
        axes.set(xlim=(-EDGE, EDGE), ylim=(-EDGE, EDGE), aspect="equal")
        axes.axis("off")
        axes.set_title(self._heading(network, config), pad=6, **text)

    def _heading(self, network, config):
        """What stands above a network: the sample, and how many edges it has."""
        first, second = get_display_name(network["sample_name"], config), []
        if self._value("show_sample_count"):
            first += f" (n={network['n_particles']})"
        strengths = [abs(r) for *_, r in network["edges"]]
        if self._value("show_edge_count"):
            second.append(count_of(len(strengths), "edge"))
        if self._value("show_mean_abs_r") and strengths:
            second.append(f"mean|r|={np.mean(strengths):.2f}")
        return "\n".join(filter(None, (first, "  ·  ".join(second))))

    # ── The legends ────────────────────────────────────────────────────

    def _add_legend(self, links, config):
        """Explain the colours of the edges, below the networks."""
        entries = [Line2D([], [], color=config[color], linewidth=2.5, label=label)
                   for color, label, there in (("positive_color", "r > 0", any(r > 0 for r in links)),
                                               ("negative_color", "r < 0", any(r < 0 for r in links))) if there]
        self._legend = self.figure.legend(
            handles=entries, loc="lower center", ncol=2, frameon=False, prop=font_properties(config),
            labelcolor=text_style(config)["color"]) if entries else None

    def _room(self):
        """Leave room for the legends, below and at the right side."""
        height = self._legend.get_window_extent().height / self.figure.bbox.height if self._legend else 0
        return 0, height, 0.8 if self._value("scale_node_size_by_amount") else 1, 1

    def _lay_out(self):
        """Draw the legend of the node sizes as large as the nodes are."""
        super()._lay_out()
        self._fit_links()
        self._fit_names()
        if self._sizes is not None:
            self._sizes.remove()
            self._sizes = None
        if self._value("scale_node_size_by_amount"):
            self._draw_sizes(self.node.config)

    def _fit_links(self):
        """Draw the lines thinner in small networks, so that they do not fill the circle."""
        for axes in self._plots:
            axes.apply_aspect()
        inches = {axes: axes.get_window_extent().width / self.figure.dpi for axes in self._plots}
        for axes, width, link in self._links:
            link.set_linewidth(max(0.2, width * min(1, inches[axes] / FULL_LINES)))

    def _fit_names(self):
        """Make the names around a circle as small as they need to be, and leave out those that still do not fit.

        The isotopes with the strongest links keep their names.
        """
        by_plot = {}
        for axes, *name in self._names:
            by_plot.setdefault(axes, []).append(name)
        for axes, names in by_plot.items():
            axes.apply_aspect()
            pixels = axes.get_window_extent().width / (2 * EDGE)
            between = 2 * math.pi * names[0][2] * pixels / len(names) * 72 / self.figure.dpi
            size = max(SMALLEST_NAME, min(font_of(self.node.config).size, 0.8 * between))
            apart = max(1, math.ceil(1.05 * size / between)) if between > 0 else len(names)
            shown = set()
            for place in sorted(range(len(names)), key=lambda place: -names[place][1]):
                if all(min(abs(place - other), len(names) - abs(place - other)) >= apart for other in shown):
                    shown.add(place)
            for place, (name, *_) in enumerate(names):
                name.set(fontsize=size, visible=place in shown)

    def _draw_sizes(self, config):
        """Draw three nodes with the amounts that they stand for, on the right side."""
        smallest = data.smallest_amount(self._shown[0])
        if smallest is None:
            return
        text = text_style(config, va="center", ha="left")
        smaller = {**text, "fontsize": max(6, text["fontsize"] - 1)}
        first = self._plots[0]
        first.apply_aspect()
        inch = first.get_window_extent().width / (2 * EDGE) / self.figure.dpi
        base = data.radii(self._shown[0], config)[1] * inch
        width, height = 0.2 * self.figure.get_figwidth(), self.figure.get_figheight()
        axes = self._sizes = self.figure.add_axes((0.8, 0, 0.2, 1))
        axes.set(xlim=(0, width), ylim=(-height / 2, height / 2))
        axes.axis("off")
        largest = data.growth_limit(config)
        scales = (1, 1.5, 2) if largest >= 2 else (1, (1 + largest) / 2, largest)
        kind = units.relabel(self._value("data_type_display"))
        middle, place = base * scales[-1], sum(base * scale for scale in scales) + 0.1 * len(scales)
        axes.text(0, place + 0.45, f"Node size:\n{data.amount_kind(config).lower()} of {kind}", **text)
        for scale in scales:
            place -= base * scale
            axes.add_patch(Circle((middle, place), base * scale, facecolor=self._value("node_color"),
                                  edgecolor="white", linewidth=1.5))
            axes.text(2 * middle + 0.08, place, self._amount_text(smallest, 10 ** (scale - 1)), **smaller)
            place -= base * scale + 0.1
        if len(self._shown) > 1:
            axes.text(0, place - 0.2, "relative to the smallest\namount in each sample", **smaller)

    def _amount_text(self, smallest, times):
        """An amount in the legend of the node sizes: a number, or with several samples a multiple."""
        if len(self._shown) > 1:
            return f"× {times:.2g}"
        return short_number(smallest * times, kind_of_name(self._value("data_type_display")))


def _outwards(way):
    """How a name stands at its node when there are many: it points away from the middle of the circle."""
    angle = math.degrees(math.atan2(way[1], way[0]))
    left = way[0] < 0
    return {"rotation": angle + 180 if left else angle, "rotation_mode": "anchor",
            "ha": "right" if left else "left", "va": "center"}


def _side(way, positive, negative):
    """How a name stands at its node: on the outer side of the circle, or centred at its top and bottom."""
    return positive if way > 0.1 else negative if way < -0.1 else "center"
