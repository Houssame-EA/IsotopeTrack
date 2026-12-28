# `share.py`

Laser images for other places: the clipboard, the Figure Builder and files.

---

## Constants

| Name | Value |
|------|-------|
| `COPY_DPI` | `300` |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `image_panel` | `(shown)` | An image as a panel of the Figure Builder, where its colours and texts can still be changed. |
| `profile_panel` | `(shown, region)` | The curves of a profile as a panel of the Figure Builder. |
| `shots_panel` | `(view)` | The curves of the shots that are in view, with a line at each shot, as a panel of the Figure Builder. |
| `table_of_shots` | `(view)` | The numbers of the curves in view. |
| `_shape` | `(panel)` | Width over height of a panel in which an image has its real shape; None for others. |
| `page_of` | `(panels)` | A page with the panels in rows, as high as they need. |
| `_no_particles` | `()` |  |
| `copy` | `(panels)` | Put images on the clipboard: for the Figure Builder, and as a picture for other programs. |
| `save` | `(parent, name, panels, table)` | Save images as PNG, SVG, PDF or EPS, or their numbers as CSV. |
| `table_of` | `(shown_images, heights)` | The numbers of images: a row for each line and a column for each pixel. |
| `new_builder` | `(parent, design=None)` | A Figure Builder that belongs to a window, without a sample. |
