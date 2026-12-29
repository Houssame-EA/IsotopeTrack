"""Layouts, styles and saved designs."""

from __future__ import annotations

import copy
import json

from PySide6.QtCore import QSettings
from PySide6.QtWidgets import QDialog, QFileDialog, QInputDialog, QMessageBox

from results.figure_builder.core import engine as E
from results.figure_builder.core import styles as S
from results.figure_builder.node import fill_panel_defaults
from results.figure_builder.ui import interact, look
from results.figure_builder.ui.figure_settings import FigureSettingsDialog
from results.figure_builder.ui.icons import named_icon
from results.figure_builder.ui.preview import render_to_pixmap
from widget.windows import release_window

SETTINGS = ('IsotopeTrack', 'IsotopeTrack')
DESIGNS_KEY = 'figure_builder/designs'


class DesignsPart:
    """The look of the whole figure: layouts, styles, palettes, the gallery and saved designs."""

    def apply_layout(self, name: str):
        """Re-lay the panels onto a ready-made layout."""
        self._apply_template(name)

    def apply_style(self, name: str):
        """Apply a style preset to the whole figure."""
        self._apply_style(name)

    def open_figure_settings(self):
        """Open the figure settings dialog."""
        self._figure_settings()

    def _apply_template(self, name):
        new = E.apply_template(self.spec, name)
        self.spec['panels'] = [fill_panel_defaults(p, self.table) for p in new['panels']]
        self.sketch.set_spec(self.spec)
        self.sketch.select(self.spec['panels'][0]['id'])
        self._on_layout()

    def _fill_stories_menu(self):
        """List the groups of the Clustering node before this one, and a page about all of them."""
        from results.insights.stories import groups_in
        self._stories_menu.clear()
        self._stories_menu.addAction('All groups', self.tell_story)
        self._stories_menu.addSeparator()
        for name in groups_in(self.table):
            self._stories_menu.addAction(name, lambda group=name: self.tell_story(group))

    def tell_story(self, group=None):
        """Put the panels and the conclusion about all groups, or about one, on the page; undo brings the old page back.

        Args:
            group (str | None): The name of a group.
        """
        from results.insights.stories import page_about
        spec = page_about(self.table, group)
        if spec is not None:
            self._load_spec(spec, keep_selection=False)

    def _apply_style(self, name):
        self._load_spec(S.apply_style_preset(self.spec, name))

    def open_gallery(self):
        """Show every chart type drawn with the current data and add or switch to the one picked."""
        from results.figure_builder.ui.gallery import ChartGallery
        selected = self._panel(self.sketch.selected) if self.sketch.selected else None
        gallery = ChartGallery(self.spec, self.table, render_to_pixmap, self._kind_defaults,
                               selected is not None, self)
        gallery.setStyleSheet(look.window_qss())

        def use(kind, replace):
            if kind.startswith('recipe:'):
                self.add_recipe(kind.split(':', 1)[1], replace=selected if replace else None)
            elif replace and selected is not None:
                self.set_panel_kind(selected, kind)
            else:
                self.add_panel(kind)
        gallery.chosen.connect(use)
        gallery.exec()

    def surprise(self, seed=None):
        """Apply a random style, palette and colour map; undo brings the previous look back."""
        import random
        rng = random.Random(seed)
        figure = self.spec['figure']
        presets = [n for n in S.STYLE_PRESETS if n not in ('Grayscale print', 'Colorblind safe')]
        preset = rng.choice(presets)
        spec = S.apply_style_preset(self.spec, preset)
        dark = bool(spec['figure'].get('ink'))
        palettes = [n for n in S.PALETTES if n != figure.get('palette') and n != 'Grayscale'
                    and (dark or n != 'Neon (for dark)')]
        palette = rng.choice(palettes)
        cmap = rng.choice(['viridis', 'magma', 'plasma', 'cividis', 'turbo', 'YlOrRd', 'Spectral'])
        marker = rng.choice(['o', 'o', 's', 'D', '^', 'h'])
        spec['figure']['palette'] = palette
        for p in spec['panels']:
            p['group_colors'] = {}
            p['colormap'] = cmap
            p['marker'] = marker
            if p.get('group_by', 'none') == 'none':
                p['color'] = S.palette_colors(palette)[0]
        self._status_note = f'Surprise! {preset} · {palette} colours — Ctrl+Z to go back'
        self._load_spec(spec)
        return preset, palette

    def _set_palette(self, name):
        self.spec['figure']['palette'] = name
        for p in self.spec['panels']:
            p['group_colors'] = {}
            if p.get('group_by', 'none') == 'none':
                p['color'] = S.palette_colors(name)[0]
        self.editor.set_table(self.table, self._palette())
        self._on_select(self.sketch.selected)
        self._schedule()

    def _figure_settings(self):
        dlg = FigureSettingsDialog(self.spec['figure'], self)
        result = dlg.exec()
        release_window(dlg)
        if result == QDialog.Accepted:
            old_palette = self.spec['figure'].get('palette')
            self.spec['figure'] = dlg.collect()
            if self.spec['figure'].get('palette') != old_palette:
                self._set_palette(self.spec['figure']['palette'])
            self.sketch.update()
            self._schedule()

    def _panel_text_styles(self):
        from results.figure_builder.core import textstyle as T
        panel = self.editor.panel
        if panel is None:
            return
        elements = T.KIND_ELEMENTS.get(panel['kind'], list(T.PANEL_ELEMENTS))
        self.after_edit(interact.style_dialog(self, panel, elements, 'Text styles — this panel'))

    def _figure_text_styles(self):
        from results.figure_builder.core import textstyle as T
        self.after_edit(interact.style_dialog(self, None, list(T.ALL_ELEMENTS),
                                              'Text styles — whole figure'))

    def _settings(self):
        return QSettings(*SETTINGS)

    def saved_designs(self) -> dict:
        """Designs saved in the application settings, ``{name: spec}``."""
        raw = self._settings().value(DESIGNS_KEY, '{}')
        try:
            data = json.loads(raw) if isinstance(raw, str) else {}
        except ValueError:
            data = {}
        return data if isinstance(data, dict) else {}

    def _store_designs(self, designs: dict):
        self._settings().setValue(DESIGNS_KEY, json.dumps(designs))

    def _fill_designs_menu(self):
        m = self.designs_menu
        m.clear()
        m.addAction(named_icon('fa6s.floppy-disk'), 'Save current design…', self._save_design)
        designs = self.saved_designs()
        if designs:
            m.addSeparator()
            for name in sorted(designs):
                m.addAction(name, lambda n=name: self.apply_design(designs[n]))
            delete = m.addMenu('Delete a saved design')
            for name in sorted(designs):
                delete.addAction(name, lambda n=name: self._delete_design(n))
        m.addSeparator()
        m.addAction('Import design from file…', self._import_design)
        m.addAction('Export design to file…', self._export_design)

    def _save_design(self):
        name, ok = QInputDialog.getText(self, 'Save design', 'Name for this design:')
        if not ok or not name.strip():
            return
        designs = self.saved_designs()
        designs[name.strip()] = E.strip_spec(self.spec)
        self._store_designs(designs)
        self.status.setText(f'Design “{name.strip()}” saved')

    def _delete_design(self, name):
        designs = self.saved_designs()
        designs.pop(name, None)
        self._store_designs(designs)

    def apply_design(self, design: dict):
        """Replace the current figure with a saved design (data stays the same)."""
        spec = E.normalise_spec(copy.deepcopy(design))
        for p in spec['panels']:
            p['id'] = E.new_panel_id()
        self._load_spec(spec, keep_selection=False)

    def _export_design(self):
        path, _ = QFileDialog.getSaveFileName(self, 'Export design', 'figure_design.json',
                                              'Figure design (*.json)')
        if path:
            with open(path, 'w', encoding='utf-8') as fh:
                json.dump(E.strip_spec(self.spec), fh, indent=2)

    def _import_design(self):
        path, _ = QFileDialog.getOpenFileName(self, 'Import design', '', 'Figure design (*.json)')
        if not path:
            return
        try:
            with open(path, encoding='utf-8') as fh:
                design = json.load(fh)
            if not isinstance(design, dict) or 'panels' not in design:
                raise ValueError('not a Figure Builder design')
        except Exception as exc:
            QMessageBox.warning(self, 'Import design', f'Could not read this file: {exc}')
            return
        self.apply_design(design)
