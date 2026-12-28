# `interactive_guide.py`

Interactive user-guide framework.

Renders annotated screenshots of IsotopeTrack windows. Every functional
region of a screenshot is a clickable hotspot: hovering highlights it,
clicking shows a detailed explanation section below the image.

Page content (images, hotspot rectangles, and explanation HTML) lives in
tools/guide_content.py. This module only provides the widgets.

---

## Constants

| Name | Value |
|------|-------|
| `LARGEST` | `0.75` |
| `BESIDE` | `24` |

## Classes

### `HotspotImage` *(extends `QWidget`)*

Paint a screenshot scaled to the widget width and overlay
clickable, hover-highlighted hotspot regions.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, image_path, hotspots, parent=None)` | Initialise the widget with an image and its hotspot list. |
| `_aspect` | `(self)` | Return the height/width ratio of the loaded screenshot. |
| `resizeEvent` | `(self, event)` | Give the widget the height of the image. |
| `_image_height` | `(self)` | int: Height of the image in the width that it has now. |
| `sizeHint` | `(self)` | Return the preferred size of the widget. |
| `_hotspot_rect` | `(self, spot)` | Map a hotspot's normalised rect to widget coordinates. |
| `_spot_at` | `(self, pos)` | Return the hotspot under a mouse position, the smallest one when there are more. |
| `mouseMoveEvent` | `(self, event)` | Track hover state and switch the cursor over hotspots. |
| `leaveEvent` | `(self, event)` | Clear the hover highlight when the mouse leaves the image. |
| `mousePressEvent` | `(self, event)` | Emit hotspotClicked when a hotspot is left-clicked. |
| `set_selected` | `(self, spot_id)` | Mark a hotspot as the current selection and repaint. |
| `_picture` | `(self)` | The screenshot in the size it is shown, made once for each size so that its text stays readable. |
| `paintEvent` | `(self, event)` | Draw the screenshot and the hotspot overlays. |
| `_paint_badges` | `(self, painter, accent)` | Draw a numbered circle badge on each hotspot. |

### `InteractiveImagePage` *(extends `QWidget`)*

Scrollable page: intro text, interactive screenshot, and a
detailed explanation section below the image.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, page, parent=None)` | Build the page from its content definition. |
| `_show_overview` | `(self)` | Show the default detail text listing all clickable regions. |
| `_show_detail` | `(self, spot_id)` | Display the explanation for the clicked hotspot. |
| `show_hotspot` | `(self, spot_id)` | Publicly select a hotspot and show its explanation. |
| `_step` | `(self, delta)` | Step to the previous or next hotspot on this page. |
| `apply_theme` | `(self)` | Apply the currently active theme palette to the page. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `get_resource_path` | `(relative_path)` | Resolve a resource path relative to the app bundle or source root. |
| `build_section_widget` | `(section, parent=None)` | Build the widget for one guide section. |
