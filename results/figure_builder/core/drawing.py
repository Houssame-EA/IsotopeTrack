"""A figure that is drawn again only where its design changed."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass, field

import matplotlib

from core.sample_names import short_names
from results.figure_builder.core import references, textstyle
from results.figure_builder.core.report import RenderReport
from results.figure_builder.core.spec import normalise_spec
from results.figure_builder.core.styles import font_stack, palette_colors

_LISTS = ('_localaxes', 'artists', 'texts', 'lines', 'patches', 'images', 'legends')
"""Where a figure keeps what is drawn on it."""


@dataclass
class _Part:
    """One panel as it was drawn: its design, what it found, and what stands for it on the figure."""

    design: str
    report: RenderReport
    children: list = field(default_factory=list)


class Drawing:
    """A figure with the panels that are drawn on it.

    A change in one panel draws only that panel again. A change of the whole
    figure, such as its size, font or palette, of the data or of the variables
    draws everything again.
    """

    def __init__(self, fig, draw_panel):
        """Take a figure.

        Args:
            fig (matplotlib.figure.Figure): The figure; what is on it goes.
            draw_panel (callable): Draws one panel:
                ``draw_panel(fig, index, panel, spec, table, report)``.
        """
        self.fig = fig
        self._draw_panel = draw_panel
        self._whole = None
        self._table = None
        self._parts: dict[str, _Part] = {}

    def update(self, spec, table):
        """Draw what is different from the last time.

        Args:
            spec (dict): The design (normalised internally, never modified).
            table (ParticleTable): Particle columns of the stream; the variables
                of the design are installed on it.

        Returns:
            RenderReport: Statistics lines, errors and counts by panel.
        """
        spec = normalise_spec(spec)
        problems = table.set_variables(spec.get('variables'))
        whole = _written([spec['figure'], spec.get('variables'), len(spec['panels']) > 1, references.load_user(),
                          _units().current])
        font_log = logging.getLogger('matplotlib.font_manager')
        before = font_log.level
        font_log.setLevel(logging.ERROR)
        try:
            with matplotlib.rc_context(_look(spec['figure'])):
                if whole != self._whole or table is not self._table:
                    self._begin(spec['figure'])
                self._draw_changed(spec, table)
        except Exception:
            self._whole = None
            raise
        finally:
            font_log.setLevel(before)
        self._whole, self._table = whole, table
        return self._report(spec, problems)

    def _begin(self, settings):
        """Empty the figure and give it its size, colour and title."""
        self._parts = {}
        self.fig.clear()
        self.fig.set_size_inches(float(settings['width']), float(settings['height']), forward=False)
        self.fig.set_facecolor(settings.get('background') or '#ffffff')
        if settings.get('title'):
            title = self.fig.suptitle(settings['title'], fontweight='bold')
            title._fb_element = ('', 'figure_title')
            textstyle.apply(title, textstyle.resolve(settings, None, 'figure_title'))

    def _draw_changed(self, spec, table):
        """Take away the panels that are gone or different, and draw the new ones."""
        designs = {panel['id']: _written([index, panel]) for index, panel in enumerate(spec['panels'])}
        for name, part in list(self._parts.items()):
            if designs.get(name) != part.design:
                for child in part.children:
                    child.remove()
                del self._parts[name]
        colors, names = palette_colors(spec['figure'].get('palette')), sample_names(spec['figure'], table)
        for index, panel in enumerate(spec['panels']):
            if panel['id'] in self._parts:
                continue
            panel['_palette'], panel['_names'] = colors, names
            there, report = set(map(id, self.fig.get_children())), RenderReport()
            self._draw_panel(self.fig, index, panel, spec, table, report)
            children = [child for child in self.fig.get_children() if id(child) not in there]
            show_units(children)
            self._parts[panel['id']] = _Part(designs[panel['id']], report, children)
        self._sort(spec)

    def _sort(self, spec):
        """Put the parts of the panels in the order of the panels, as in a figure that is new.

        What has the same height is drawn in this order.
        """
        order = {id(child): place for place, panel in enumerate(spec['panels'], 1)
                 for child in self._parts[panel['id']].children}
        for name in _LISTS:
            getattr(self.fig, name).sort(key=lambda child: order.get(id(child), 0))

    def _report(self, spec, problems):
        """What all panels found, in their order."""
        report = RenderReport()
        report.variable_errors = problems
        for panel in spec['panels']:
            found = self._parts[panel['id']].report
            report.stats += found.stats
            for name in ('errors', 'counts', 'axes', 'artists'):
                getattr(report, name).update(getattr(found, name))
        return report


def sample_names(settings, table):
    """What is written for the samples whose names are too long.

    Args:
        settings (dict): Settings of the figure. ``sample_names`` are names that came with the design.
        table (ParticleTable): The particles.

    Returns:
        dict[str, str]: Name to short name; empty when the user wants the whole names.
    """
    if not settings.get('short_names', True) or not len(table):
        return {}
    given = settings.get('sample_names') or {}
    return {**short_names(name for name in table.samples() if name not in given), **given}


def _written(design):
    """A design as text, to see whether it changed."""
    return json.dumps(design, sort_keys=True, default=str)


def _units():
    """The units of the app; they need Qt, which drawing a figure does not."""
    from utils.unit import units
    return units


def show_units(children) -> None:
    """Name the app's chosen units in the titles of the axes and colour bars.

    The particles reach the figure in those units, so a title written with a
    base unit, such as ``Particle mass (fg)``, is shown as ``Particle mass (pg)``.
    """
    units = _units()
    for ax in children:
        if not hasattr(ax, 'get_xlabel'):
            continue
        for get, put in ((ax.get_xlabel, ax.set_xlabel), (ax.get_ylabel, ax.set_ylabel)):
            text = get()
            shown = units.relabel(text)
            if shown != text:
                put(shown)


def _look(settings):
    """The settings of a figure in the words of Matplotlib."""
    size = float(settings.get('font_size') or 12)
    fonts, math_set = font_stack(settings.get('font_family'))
    line = float(settings.get('axes_linewidth') or 0.8)
    look = {
        'font.family': fonts,
        'mathtext.fontset': math_set,
        'font.size': size,
        'axes.titlesize': float(settings.get('title_size') or size * 1.05),
        'axes.labelsize': float(settings.get('label_size') or size),
        'xtick.labelsize': float(settings.get('tick_size') or size * 0.9),
        'ytick.labelsize': float(settings.get('tick_size') or size * 0.9),
        'mathtext.default': 'regular',
        'axes.titleweight': 'bold',
        'axes.linewidth': line,
        'xtick.major.width': line,
        'ytick.major.width': line,
        'xtick.minor.width': line * 0.7,
        'ytick.minor.width': line * 0.7,
        'legend.frameon': False,
        'xtick.major.size': 4.5,
        'ytick.major.size': 4.5,
        'xtick.minor.size': 2.5,
        'ytick.minor.size': 2.5,
        'xtick.major.pad': 4,
        'ytick.major.pad': 4,
        'axes.labelpad': 6,
        'axes.titlepad': 8,
        'savefig.facecolor': settings.get('background') or '#ffffff',
        'lines.solid_capstyle': 'round',
    }
    ink = settings.get('ink') or ''
    if ink:
        look.update({'text.color': ink, 'axes.labelcolor': ink, 'xtick.color': ink, 'ytick.color': ink,
                     'axes.edgecolor': ink, 'axes.titlecolor': ink, 'legend.labelcolor': ink})
    if settings.get('sketchy'):
        look['path.sketch'] = (1.1, 90.0, 2.0)
    return look
