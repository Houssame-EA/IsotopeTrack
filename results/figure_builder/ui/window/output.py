"""Preview, undo and export."""

from __future__ import annotations

import copy
import html
import io
import json
import logging
import time

from matplotlib.backends.backend_agg import FigureCanvasAgg
from matplotlib.figure import Figure
from PySide6.QtWidgets import QApplication

from results.figure_builder.core import engine as E
from results.figure_builder.ui import interact, look
from results.figure_builder.ui.preview import picture_of, render_to_pixmap

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder")


def stats_html(lines, p) -> str:
    """The statistics of a figure as a table.

    Args:
        lines (list[str]): Such as ``"Blank: slope = 1.02, n = 200"``; one that
            starts with spaces belongs to the line before it.
        p (tools.theme.Palette): Colours of the theme.

    Returns:
        str: Rich text, empty without lines.
    """
    rows = []
    for line in lines:
        name, colon, rest = line.partition(': ')
        if not colon or len(name) > 60 or line.startswith(' '):
            name, rest = '', line.strip()
        rows.append(f'<tr><td style="padding: 3px 14px 3px 4px; white-space: nowrap;">'
                    f'<b>{html.escape(name)}</b></td><td style="padding: 3px 4px; '
                    f'color: {p.text_secondary};">{html.escape(rest)}</td></tr>')
    return f'<table cellspacing="0">{"".join(rows)}</table>' if rows else ''


class OutputPart:
    """Drawing the preview, undo and redo, copying and exporting."""

    PREVIEW_MAX_PIXELS = 16e6
    """Most pixels the preview is drawn with, however far it is zoomed in."""

    HISTORY_LETTERS = 50_000_000
    """Most letters that the steps for undo take together; a design with large images has fewer steps."""

    CHANGES_WITH_FONTS = 20
    """Drawings after which the fonts are opened again, see
    :func:`~results.figure_builder.core.engine.release_font_memory`."""

    def _push_history(self):
        state = json.dumps(self.spec, sort_keys=True, default=str)
        if self._hindex >= 0 and self._history[self._hindex] == state:
            return
        del self._history[self._hindex + 1:]
        self._history.append(state)
        while len(self._history) > 200 or (len(self._history) > 2 and sum(map(len, self._history)) > self.HISTORY_LETTERS):
            self._history.pop(0)
        self._hindex = len(self._history) - 1
        self._update_undo_buttons()

    def _update_undo_buttons(self):
        self.undo_btn.setEnabled(self._hindex > 0)
        self.redo_btn.setEnabled(self._hindex < len(self._history) - 1)

    def undo(self):
        """Go back one change."""
        if self._hindex <= 0:
            return
        self._hindex -= 1
        self._restore()

    def redo(self):
        """Re-apply an undone change."""
        if self._hindex >= len(self._history) - 1:
            return
        self._hindex += 1
        self._restore()

    def _restore(self):
        self._restoring = True
        try:
            self._load_spec(json.loads(self._history[self._hindex]))
        finally:
            self._restoring = False
        self._update_undo_buttons()

    def _schedule(self):
        self._timer.start()

    def _preview_dpi(self, zoom: float | None = None) -> float:
        """Resolution of the preview: enough to fill the window, more when magnified.

        Args:
            zoom: The magnification; None is the one of the preview now.
        """
        zoom = self.preview.zoom() if zoom is None else zoom
        fig = self.spec['figure']
        dpr = self.preview.devicePixelRatioF()
        w = max(100, self.preview.width()) * dpr
        h = max(100, self.preview.height()) * dpr
        dpi = min(w / float(fig['width']), h / float(fig['height']))
        dpi = float(max(40.0, min(240.0, dpi)))
        if zoom > 1.0:
            area = float(fig['width']) * float(fig['height'])
            dpi = min(dpi * zoom, (self.PREVIEW_MAX_PIXELS / max(area, 1e-6)) ** 0.5)
        return dpi

    def _on_zoom(self, zoom: float):
        """Show the magnification and render sharper for it."""
        self.zoom_label.setText('Fit' if zoom <= 1.0 else f'{zoom * 100:.0f}%')
        self.zoom_out_btn.setEnabled(zoom > self.preview.ZOOM_MIN)
        self.zoom_in_btn.setEnabled(zoom < self.preview.ZOOM_MAX)
        self._schedule()

    def _draw_preview(self):
        """Draw the panels that changed; all of them when the window got another size.

        A magnified preview shows the same drawing with more pixels.

        Returns:
            tuple: The picture, what was found, and the figure.
        """
        dpi = self._preview_dpi(1.0)
        if self._panels_drawn is None or self._drawn_for != dpi or self._drawings >= self.CHANGES_WITH_FONTS:
            E.release_font_memory()
            self._drawings = 0
        if self._panels_drawn is None or self._drawn_for != dpi:
            fig = Figure()
            FigureCanvasAgg(fig)
            self._panels_drawn, self._drawn_for = E.drawing(fig), dpi
        self._drawings += 1
        fig = self._panels_drawn.fig
        fig.set_dpi(dpi)
        report = self._panels_drawn.update(self.spec, self.table)
        return picture_of(fig, self._preview_dpi()), report, fig

    def _redraw_code(self):
        """Draw the figures of the AI again whose code changed, and show their new parts in the settings."""
        if self.sketch.selected not in self.node.redraw_code(self.spec):
            return
        box = self.editor.widgets['code'][1]
        place, typing = box.textCursor().position(), box.hasFocus()
        self.editor.set_panel(self._panel(self.sketch.selected))
        cursor = box.textCursor()
        cursor.setPosition(min(place, len(box.toPlainText())))
        box.setTextCursor(cursor)
        if typing:
            box.setFocus()

    def _render(self):
        t0 = time.perf_counter()
        try:
            self._redraw_code()
            pm, report, fig = self._draw_preview()
            for pid, problem in self.node.code_problems.items():
                report.errors.setdefault(pid, problem)
        except Exception as exc:
            _itk_log.exception('Figure Builder render failed')
            self.status.setText(f'Render failed: {exc}')
            return
        ms = (time.perf_counter() - t0) * 1000
        self._last_report = report
        self.last_fig = fig
        try:
            self._hits = interact.collect_hits(fig, report, self.spec)
        except Exception:
            _itk_log.exception('Figure Builder hit map failed')
            self._hits = []
        self.preview.set_figure_pixmap(pm)
        self.node.keep_picture(pm)
        sel = self._panel(self.sketch.selected)
        self.preview.set_selection(sel['rect'] if sel else None)
        self.sketch.errors = dict(report.errors)
        self.sketch.update()
        self.editor.show_error(report.errors.get(self.sketch.selected))
        self._show_stats()
        self.bottom.setTabText(0, f'Statistics ({len(report.stats)})' if report.stats else 'Statistics')
        if report.variable_errors:
            self.var_status.setText('\n'.join(f'{k}: {v}' for k, v in report.variable_errors.items()))
        n = len(self.table)
        bad, panels = len(report.errors), len(self.spec['panels'])
        self.status.setText(f'{n:,} particles · {panels} panel{"s" if panels != 1 else ""}'
                            + (f' · ⚠ {bad} need attention' if bad else '') + f' · {ms:.0f} ms')
        note = getattr(self, '_status_note', '')
        if note:
            self.status.setText(note)
            self._status_note = ''
        if not self._restoring:
            self._push_history()

    def _show_stats(self):
        """List what the charts worked out, the group of each line in bold."""
        self.stats_box.setHtml(stats_html(self._last_report.stats, look.palette()))

    def _export(self):
        from results.figures.base.export import export_figure
        fig = Figure()
        FigureCanvasAgg(fig)
        E.render(fig, self.spec, self.table)
        csv = self.table.dataframe() if len(self.table) else None
        export_figure(fig, self, 'figure', table=csv)

    def _copy(self):
        dpi = float(self.spec['figure'].get('dpi') or 300)
        pm, _r, _f = render_to_pixmap(self.spec, self.table, min(dpi, 600.0))
        QApplication.clipboard().setPixmap(pm)
        self.status.setText('Figure copied to the clipboard')

    def export_bytes(self, fmt: str = 'png', dpi: float = 150) -> bytes:
        """Render the figure to bytes, used by tests and automation."""
        fig = Figure()
        FigureCanvasAgg(fig)
        E.render(fig, copy.deepcopy(self.spec), self.table)
        buf = io.BytesIO()
        fig.savefig(buf, format=fmt, dpi=dpi, bbox_inches='tight')
        return buf.getvalue()
