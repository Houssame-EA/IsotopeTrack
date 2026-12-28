"""The data behind the figure."""

from __future__ import annotations

from results.figure_builder.core import engine as E


class DataPart:
    """The particles of the figure: the quantity, the variables, and new data from the canvas."""

    def _on_data_type(self, _i):
        self.spec['data_type'] = self.data_type.currentData()
        self._reload_table()

    def _on_variables(self):
        self.spec['variables'] = [r for r in self.var_table.rows()
                                  if (r.get('name') or '').strip() or (r.get('expr') or '').strip()]
        problems = self.table.set_variables(self.spec['variables'])
        self.var_status.setText('\n'.join(f'{k}: {v}' for k, v in problems.items()))
        self.editor.set_table(self.table, self._palette())
        self.data_view.set_table(self.table)
        self._schedule()

    def _on_node_data(self):
        if self.node.config is not self.spec:
            self._load_spec(self.node.config)
        self._reload_table()
        self._on_select(self.sketch.selected)

    def _table_of(self):
        """What the table is made from: the particles and the quantity."""
        return id(self.node.input_data), self.spec.get('data_type', 'Counts')

    def _read_table(self):
        """Make the table of the particles."""
        self.table, self._read_from = self.node.build_table(), self._table_of()

    def _reload_table(self):
        self._read_table()
        problems = self.table.set_variables(self.spec.get('variables'))
        self.var_status.setText('\n'.join(f'{k}: {v}' for k, v in problems.items()))
        self.var_table.set_table_source(self.table)
        self.editor.set_table(self.table, self._palette())
        self.data_view.set_table(self.table)
        self._schedule()

    def _load_spec(self, spec: dict, keep_selection: bool = True):
        """Replace the whole design (undo, redo, designs) and refresh every view."""
        selected = self.sketch.selected
        self.spec = E.normalise_spec(spec)
        self.node.config = self.spec
        self.sketch.set_spec(self.spec)
        self.var_table.set_rows(self.spec.get('variables'))
        self.data_type.blockSignals(True)
        self.data_type.setCurrentIndex(max(0, self.data_type.findData(self.spec.get('data_type', 'Counts'))))
        self.data_type.blockSignals(False)
        if self._table_of() != self._read_from:
            self._read_table()
        else:
            self.table.set_variables(self.spec.get('variables'))
        self.var_table.set_table_source(self.table)
        self.editor.set_table(self.table, self._palette())
        self.data_view.set_table(self.table)
        ids = [p['id'] for p in self.spec['panels']]
        pid = selected if (keep_selection and selected in ids) else (ids[0] if ids else '')
        self.sketch.selected = ''
        self.sketch.select(pid)
        self._on_select(pid)
        self._schedule()
