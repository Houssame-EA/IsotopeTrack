# `exclusion_region.py`

A time range on a plot that is left out, which the user moves with the mouse.

---

## Classes

### `ExclusionRegion` *(extends `pg.LinearRegionItem`)*

A vertical shaded band marking an excluded X-range.

Each region carries a ``scope``:
  - ``'element'`` : applies only to the element currently displayed.
                    Drawn with a red dashed outline.
  - ``'sample'``  : applies to every element in the active sample.
                    Drawn with a thicker blue solid outline so it is
                    visually distinct from element-scope bands.

Drag the middle to move, drag the edges to resize. Right-click on
the band for a small menu (Remove / Edit bounds / Change scope /
Clear all). The widget that owns this region is held as ``_owner``
so the region can ask the owner to apply the chosen action.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, values, owner, scope='element')` |  |
| `scope` | `(self)` |  |
| `set_scope` | `(self, scope)` | Change scope in-place (updates the visual styling). |
| `mouseClickEvent` | `(self, ev)` |  |
| `_show_context_menu` | `(self, ev)` |  |
| `_edit_bounds_dialog` | `(self)` | Let the user type where the region starts and ends. |
