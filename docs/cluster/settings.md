# `settings.py`

The window with the settings of the clustering.

---

## Classes

### `ClusteringSettingsDialog` *(extends `QDialog`)*

Full settings dialog opened from right-click → Configure.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, config, parent=None, input_data=None, som_shape=None)` | Initialise the dialog and build the UI from the supplied config. |
| `_build_ui` | `(self)` |  |
| `_build_dr_param_form` | `(self, dim_reduction)` | Rebuild the reduction-parameter rows for ``dim_reduction``. |
| `_collect_dr_params` | `(self)` | Return ``{param: value}`` for the current reduction's widgets. |
| `_sync_som_training` | `(self, *_)` | Enable only the settings the chosen SOM training reads. |
| `_som_is_auto` | `(self)` | Return True when the map size is chosen from the data. |
| `_sync_som_size` | `(self, *_)` | Lock Grid rows and Grid cols while Map size is Auto, and say why. |
| `collect` | `(self) → dict` | Collect all widget values into a configuration dictionary. |
