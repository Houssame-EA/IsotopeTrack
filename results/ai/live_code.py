"""Figures of the AI in the Figure Builder that are drawn again when the samples change.

A panel keeps the finished drawing, so that it is there at once and also in an older version of the app, and with it the
code that made it and what data it was made from. With other data, or when the user changes the code, the code runs again:
in the same closed space as in the window of the AI, see :mod:`results.ai.sandbox`. What the user changed on the drawing,
such as a colour or a title, stays.
"""
from __future__ import annotations

import copy
import hashlib
import logging
from collections import OrderedDict

import matplotlib
import numpy as np

_itk_log = logging.getLogger("IsotopeTrack.results.ai.live_code")

LONGEST_RUN = 60.0
"""Seconds after which code is stopped; the Figure Builder waits for it."""

MOST_KEPT = 4
KEYS = ('code', 'code_figure', 'code_plot', 'code_data', 'code_start')
"""What a panel has more than a finished drawing."""


def fingerprint(source):
    """What tells one set of particles from another: the samples, how many there are, and the sum of their signal.

    Args:
        source (dict | None): What a node of the canvas gets.

    Returns:
        str: Empty without particles.
    """
    from results.particle_reader import sum_per_particle
    particles = (source or {}).get('particle_data')
    if particles is None or not len(particles):
        return ''
    names = source.get('sample_names') or [source.get('sample_name')]
    sums = [float(np.nansum(sum_per_particle(particles, field))) for field in ('elements', 'element_mass_fg')]
    text = '|'.join([*map(str, names), str(len(particles)), *(f'{one:.9g}' for one in sums)])
    return hashlib.sha1(text.encode()).hexdigest()[:16]


class CodeRunner:
    """Runs the code of panels on the particles of one Figure Builder."""

    def __init__(self):
        self._source, self._window, self._print, self._dataset = None, None, '', None
        self._kept = OrderedDict()

    def feed(self, source, window):
        """Take the data of the node; nothing is read before there is code.

        Args:
            source (dict | None): What the node gets, in the usual units.
            window (MainWindow | None): Has the detection limits.
        """
        if source is not self._source:
            self._source, self._print, self._dataset = source, '', None
            self._kept.clear()
        self._window = window

    def data(self):
        """str: Which particles there are, see :func:`fingerprint`."""
        if not self._print:
            self._print = fingerprint(self._source)
        return self._print

    def run(self, code, number=0):
        """Run a code.

        Args:
            code (str): The code.
            number (int): Which of its figures.

        Returns:
            tuple[list[dict], str]: The panels of the figure, and why there are none.
        """
        if code not in self._kept:
            self._kept[code] = self._run(code)
            while len(self._kept) > MOST_KEPT:
                self._kept.popitem(last=False)
        figures, problem = self._kept[code]
        return (figures[number], problem) if number < len(figures) else ([], problem or "it draws fewer figures")

    def _run(self, code):
        from results.ai.data import Dataset
        from results.ai.figures import figure_rc
        from results.ai.sandbox import execute
        from results.figure_builder.core.from_matplotlib import panels_of
        if not self.data():
            return [], "no particles"
        try:
            if self._dataset is None:
                self._dataset = Dataset(self._source, self._window)
            result = execute(code, self._dataset, LONGEST_RUN)
            if result.error or not result.figures:
                return [], (result.error or "the code draws nothing").strip().splitlines()[0]
            made = []
            for figure in (one['figure'] for one in result.figures):
                with matplotlib.rc_context(figure_rc(figure)):
                    made.append(panels_of(figure) or [])
            return made, "" if all(made) else "the Figure Builder cannot read this kind of drawing"
        except Exception as problem:
            _itk_log.exception("The code of a panel did not work")
            return [], str(problem)


def _mark(runner, code):
    """What a drawing was made from."""
    return f"{runner.data()}-{hashlib.sha1(code.encode()).hexdigest()[:12]}"


def with_code(panels, code, number, runner):
    """Panels that keep the code that draws them.

    Args:
        panels (list[dict]): The plots of a figure, from :func:`results.figure_builder.core.from_matplotlib.panels_of`.
        code (str): The code.
        number (int): Which of its figures this is.
        runner (CodeRunner): Of the Figure Builder.

    Returns:
        list[dict] | None: None when the code does not draw the same plots there, for example without a column that an
        earlier code had made.
    """
    made, _ = runner.run(code, number)
    if not made or [_shown(panel) for panel in made] != [_shown(panel) for panel in panels]:
        return None
    return [{**panel, 'code': code, 'code_figure': number, 'code_plot': place, 'code_data': _mark(runner, code), 'code_start': _settings(panel)}
            for place, panel in enumerate(panels)]


def _shown(panel):
    """What a drawing shows, without its texts."""
    return [[piece['type'] for piece in entry['pieces']] for entry in (panel.get('drawn') or {}).get('data') or ()]


def _settings(panel):
    """The settings of a drawing that the user can change; its parts and its place are kept apart."""
    return {key: copy.deepcopy(value) for key, value in panel.items() if key not in ('drawn', 'parts', 'rect', 'kind', 'id', *KEYS)}


def draw_again(panel, runner):
    """Run the code of a panel when its drawing is of other data or of another code.

    Args:
        panel (dict): Changed in place. Without a result it keeps its drawing.
        runner (CodeRunner): Of the Figure Builder.

    Returns:
        tuple[bool, str]: Whether there is a new drawing, and what went wrong.
    """
    code = panel.get('code') or ''
    if panel.get('kind') != 'drawn' or not code.strip() or not runner.data() or panel.get('code_data') == _mark(runner, code):
        return False, ''
    made, problem = runner.run(code, int(panel.get('code_figure') or 0))
    place = int(panel.get('code_plot') or 0)
    if place >= len(made):
        return False, f"The code does not work with these samples, the drawing is the one from before: {problem if not made else 'it draws fewer plots'}"
    new, start = copy.deepcopy(made[place]), panel.get('code_start') or {}
    kept = {key: panel[key] for key, value in start.items() if key in panel and panel[key] != value}
    new['parts'] = _with_changes(new, panel)
    panel.update({**new, **kept, 'code_data': _mark(runner, code), 'code_start': _settings(made[place]), **({'rect': panel['rect']} if 'rect' in panel else {})})
    return True, ''


def _with_changes(new, panel):
    """The parts of a new drawing with what the user changed on the parts of the old one, which has the same order."""
    from results.figure_builder.core.drawn import changes
    old = panel.get('drawn') or {}
    before = {part.get('data'): part for part in panel.get('parts') or [] if part.get('data') is not None}
    parts = []
    for part in new.get('parts') or []:
        mine, number = before.get(part.get('data')), part.get('data')
        if mine is not None and 0 <= int(number) < len(old.get('data') or []):
            part = {**part, **changes(mine, old['data'][int(number)]['was'])}
            part.update({'show': False} if not mine.get('show', True) else {})
        parts.append(part)
    return parts
