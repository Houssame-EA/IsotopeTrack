"""The panels on the page."""

from __future__ import annotations

from results.figure_builder.core import engine as E
from results.figure_builder.core import styles as S
from results.figure_builder.core.recipes import recipe_panel
from results.figure_builder.node import fill_panel_defaults


class PagePart:
    """The panels on the page: add, choose, change, copy and delete them."""

    def _panel(self, pid):
        for p in self.spec['panels']:
            if p['id'] == pid:
                return p
        return None

    def _palette(self):
        return S.palette_colors(self.spec['figure'].get('palette'))

    def _new_panel(self, **kwargs):
        """Create a panel for the sketch, already pointing at real isotopes."""
        return fill_panel_defaults(E.make_panel(**kwargs), self.table)

    def add_panel(self, kind: str, at=None):
        """Add a new panel of ``kind`` (centred on ``at`` when given) and select it."""
        n = len(self.spec['panels'])
        off = 0.04 * (n % 5)
        if at is not None:
            w = h = 0.4
            x = min(1 - w, max(0.0, at[0] - w / 2))
            y = min(1 - h, max(0.0, at[1] - h / 2))
            rect = [round(x, 4), round(y, 4), w, h]
        else:
            rect = [0.25 + off, 0.25 + off, 0.5, 0.5]
        panel = self._kind_defaults(self._new_panel(kind=kind, rect=rect))
        if not self.spec['panels']:
            panel['rect'] = [0.0, 0.0, 1.0, 1.0]
        self.spec['panels'].append(panel)
        self.sketch.set_spec(self.spec)
        self.sketch.select(panel['id'])
        self._on_layout()

    def add_recipe(self, key: str, at=None, replace=None):
        """Add a panel recreating one of the app's nodes (or turn ``replace`` into it)."""
        if replace is not None:
            fresh = recipe_panel(key, self.table, rect=list(replace['rect']))
            keep_id = replace['id']
            replace.clear()
            replace.update(fresh)
            replace['id'] = keep_id
            self.sketch.set_spec(self.spec)
            self.sketch.select(keep_id)
            self._on_select(keep_id)
            self._schedule()
            return replace
        n = len(self.spec['panels'])
        off = 0.04 * (n % 5)
        if at is not None:
            w = h = 0.45
            rect = [round(min(1 - w, max(0.0, at[0] - w / 2)), 4),
                    round(min(1 - h, max(0.0, at[1] - h / 2)), 4), w, h]
        else:
            rect = [0.25 + off, 0.25 + off, 0.5, 0.5]
        if not self.spec['panels']:
            rect = [0.0, 0.0, 1.0, 1.0]
        panel = recipe_panel(key, self.table, rect=rect)
        self.spec['panels'].append(panel)
        self.sketch.set_spec(self.spec)
        self.sketch.select(panel['id'])
        self._on_layout()
        return panel

    def _kind_defaults(self, panel):
        """Settings that suit a chart type the moment it is chosen."""
        if panel is None:
            return panel
        kind = panel.get('kind')
        if kind == 'combinations':
            panel['horizontal'] = True
        if kind == 'treemap':
            panel['legend'] = False
        if kind == 'estimate' and panel.get('group_by', 'none') == 'none' and len(self.table) \
                and len(set(self.table.column('sample'))) > 1:
            panel['group_by'] = 'sample'
        if kind in ('timeline', 'sample_tree', 'enough', 'change') and panel.get('group_by', 'none') == 'none' and len(self.table) \
                and len(set(self.table.column('sample'))) > 1:
            panel['group_by'] = 'sample'
        if kind == 'pairs' and not (panel.get('isotopes') or '').strip() and len(self.table.labels) > 4:
            panel['isotopes'] = ', '.join(self.table.labels[:4])
        return fill_panel_defaults(panel, self.table)

    def _on_editor_kind(self):
        panel = self.editor.panel
        self._kind_defaults(panel)
        self.editor.set_panel(panel)
        self.sketch.update()
        self._schedule()

    def _on_select(self, pid):
        panel = self._panel(pid)
        self.editor.set_panel(panel)
        self.editor.show_error(self._last_report.errors.get(pid) if panel else None)
        self.preview.set_selection(panel['rect'] if panel else None)

    def panel_by_id(self, pid):
        """The panel dict with id ``pid`` (or None)."""
        return self._panel(pid)

    def after_edit(self, changed=True):
        """Refresh the editor and redraw after an edit made from the preview."""
        if not changed:
            return
        self.sketch.update()
        self._on_select(self.sketch.selected)
        self._schedule()

    def show_editor_tab(self, name: str):
        """Open the sidebar on the named tab (Data, Groups, Style, Axes, Stats, Notes)."""
        if not self.left_panel.isVisible():
            self._toggle_sidebar(True)
        tabs = self.editor.tabs
        for i in range(tabs.count()):
            if tabs.tabText(i) == name and tabs.isTabVisible(i):
                tabs.setCurrentIndex(i)
                return

    def set_panel_kind(self, panel, kind: str):
        """Change a panel's chart type and fill sensible defaults."""
        self._on_kind_requested(panel['id'], kind)

    def duplicate_panel(self, panel):
        """Copy a panel, slightly offset, and select the copy."""
        self.sketch.select(panel['id'])
        self.sketch.duplicate_selected()

    def restack_panel(self, panel, front: bool):
        """Draw a panel above (or below) all the others."""
        others = [p for p in self.spec['panels'] if p['id'] != panel['id']]
        self.spec['panels'] = others + [panel] if front else [panel] + others
        self.sketch.set_spec(self.spec)
        self.after_edit(True)

    def delete_panel(self, panel):
        """Remove a panel."""
        self.spec['panels'] = [p for p in self.spec['panels'] if p['id'] != panel['id']]
        self.sketch.set_spec(self.spec)
        self.sketch.select(self.spec['panels'][0]['id'] if self.spec['panels'] else '')
        self.after_edit(True)

    def _on_layout(self):
        self._on_select(self.sketch.selected)
        self._schedule()

    def _on_kind_requested(self, pid, kind):
        panel = self._panel(pid)
        if panel is None:
            return
        panel['kind'] = kind
        if kind == 'code' and not (panel.get('code') or '').strip():
            panel['code'] = E.CODE_EXAMPLE
        self._kind_defaults(panel)
        self._on_select(pid)
        self.sketch.update()
        self._schedule()

    def _clear(self):
        self.spec['panels'] = []
        self.sketch.set_spec(self.spec)
        self.sketch.select('')
        self._on_layout()
