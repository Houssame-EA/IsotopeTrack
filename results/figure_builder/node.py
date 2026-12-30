"""The Figure Builder node of the results canvas."""

from __future__ import annotations

import json
import logging

from results.canvas.node import WorkflowNode
from results.figure_builder.core import engine as E
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.ui.preview import render_to_pixmap
from utils.unit import units

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder")

THUMBNAIL_WIDTH = 420.0
"""Width of the hover preview on the canvas, in pixels."""


class FigureBuilderNode(WorkflowNode):
    """Canvas node that draws a user-designed, multi-panel figure.

    The whole design lives in ``config`` (see :mod:`results.figure_builder.engine`),
    so it is saved and restored with the project like every other node.
    Classifier streams are kept as they are: classes are a grouping option.
    """

    def __init__(self, parent_window=None):
        super().__init__('Figure Builder', 'figure_builder', has_input=True)
        self.parent_window = parent_window
        self.position = None
        self.config = E.default_spec()
        self.code_problems = {}
        self.input_data = None

    @property
    def input_data(self):
        """dict | None: The data of the figure, in the units of the Settings. Without it nothing else is kept either."""
        return self._input

    @input_data.setter
    def input_data(self, data):
        self._input = data
        if data is None:
            self._source = self._code = None

    def process_data(self, input_data):
        """Receive the upstream stream and fill empty axes with the first isotopes."""
        if not input_data:
            return
        self._source = input_data
        input_data = units.convert_input(input_data)
        self.input_data = input_data
        self.config = E.normalise_spec(self.config)
        table = ParticleTable.from_input(input_data, self.config.get('data_type', 'Counts'))
        for panel in self.config['panels']:
            fill_panel_defaults(panel, table)
        self.configuration_changed.emit()

    def build_table(self) -> ParticleTable:
        """Return the particle table for the current data and quantity."""
        table = ParticleTable.from_input(self.input_data, self.config.get('data_type', 'Counts'))
        table.set_variables(self.config.get('variables'))
        window = self.parent_window or (self.input_data or {}).get('parent_window')
        if window is not None:
            from results.figure_builder.core.limits import attach_limits
            attach_limits(table, window)
        from results.figure_builder.core.massbias import attach
        attach(table, window, getattr(self, 'scene_ref', None))
        self.redraw_code(self.config)
        return table

    @property
    def code(self):
        """results.ai.live_code.CodeRunner: Runs the code of the AI on the particles of this node."""
        if self._code is None:
            from results.ai.live_code import CodeRunner
            self._code = CodeRunner()
        self._code.feed(self._source, self.parent_window or (self._source or {}).get('parent_window'))
        return self._code

    def redraw_code(self, spec):
        """Draw the figures of the AI again whose samples or code changed.

        Args:
            spec (dict): The design; its panels are changed in place. What went wrong is in ``code_problems``, by panel.

        Returns:
            set[str]: The panels with a new drawing.
        """
        coded = [panel for panel in spec.get('panels') or [] if panel.get('kind') == 'drawn' and (panel.get('code') or '').strip()]
        self.code_problems, new = {}, set()
        if coded:
            from results.ai.live_code import draw_again
            for panel in coded:
                changed, problem = draw_again(panel, self.code)
                if changed:
                    new.add(panel['id'])
                if problem:
                    self.code_problems[panel['id']] = problem
        return new

    @property
    def _figure_thumbnail(self):
        """Hover preview for the canvas, rendered straight from the design.

        The canvas shows this when the mouse rests on the node, even before the
        Figure Builder window was ever opened. It is re-rendered only when the
        design or the incoming data changed.
        """
        key = self._design()
        if key is not None and key == getattr(self, '_thumb_key', None):
            return self._thumb
        try:
            width = float(self.config.get('figure', {}).get('width') or 8)
            pm, _report, _fig = render_to_pixmap(self.config, self.build_table(), THUMBNAIL_WIDTH / width)
        except Exception:
            _itk_log.exception('Figure Builder thumbnail failed')
            return None
        self._thumb = pm
        self._thumb_key = key
        return pm

    def _design(self):
        """What the picture of the node shows, to see whether it is still right; None when unknown."""
        try:
            return id(self.input_data), json.dumps(self.config, sort_keys=True, default=str)
        except (TypeError, ValueError):
            return None

    def keep_picture(self, picture):
        """Take what the window has just drawn as the hover preview, so that it is not drawn again.

        Args:
            picture (QPixmap): The figure as it is now.
        """
        from PySide6.QtCore import Qt
        self._thumb = picture.scaledToWidth(int(THUMBNAIL_WIDTH), Qt.TransformationMode.SmoothTransformation)
        self._thumb_key = self._design()

    @_figure_thumbnail.setter
    def _figure_thumbnail(self, _value):
        """Ignore window snapshots: the design is rendered directly instead."""


def fill_panel_defaults(panel: dict | None, table: ParticleTable) -> dict | None:
    """Pre-fill a panel's empty data fields with isotopes from the stream."""
    labs = table.labels
    if not labs or panel is None:
        return panel
    second = labs[1] if len(labs) > 1 else labs[0]
    kind = panel.get('kind')
    if kind in ('scatter', 'density', 'hexbin', 'contour'):
        panel['x'] = panel.get('x') or labs[0]
        panel['y'] = panel.get('y') or second
    elif kind == 'line':
        panel['x'] = panel.get('x') or 'time'
    elif kind in ('histogram', 'box', 'violin', 'bar', 'strip', 'ridgeline', 'ecdf'):
        panel['value'] = panel.get('value') or labs[0]
    elif kind == 'estimate':
        panel['value'] = panel.get('value') or (f'{labs[0]} / {second}' if second != labs[0]
                                                else labs[0])
    elif kind == 'pie' and panel.get('pie_mode') == 'values':
        panel['value'] = panel.get('value') or ', '.join(labs[:6])
    elif kind == 'ternary':
        for key, lab in zip('abc', (labs * 3)[:3]):
            panel[key] = panel.get(key) or lab
    return panel
