# `sidebar.py`

The sidebar of the main window: the calibrations, the samples and what is done with them.

The user can close it and drag it wider. Both are remembered for the next start.

---

## Constants

| Name | Value |
|------|-------|
| `SLIDE_MS` | `240` |
| `FRAME_MS` | `16` |
| `CALIBRATION` | `{'Transport Rate': ('fa6s.scale-balanced', lambda window:…` |
| `SAMPLES` | `{'Import Data': ('fa6s.file-import', lambda window: windo…` |

## Classes

### `Sidebar` *(extends `QWidget`)*

The buttons of the calibration and of the samples, and the list of the samples.

Attributes:
    body (QWidget): The part that slides in and out.
    samples (SampleList): The samples of the project.
    buttons (dict[str, QPushButton]): The buttons, by their text.
    toggle_button (QPushButton): Closes the sidebar and opens it again.
    is_open (bool): False once the user closed the sidebar.
    open_width (int): Its width while it is open.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self, window)` | Build the sidebar, open and as wide as the last time. |
| `_build_body` | `(self, window)` |  |
| `_build_header` | `(self)` |  |
| `_build_group` | `(self, title, entries, margins)` |  |
| `apply_theme` | `(self, glass=False)` | Use the colours of the current theme. |
| `_color_toggle` | `(self)` | Keep the button readable, which lies on the page when it is in the title bar and the sidebar closed. |
| `mark_results` | `(self, waiting)` | Let the Results button stand out while new results wait to be opened. |
| `toggle` | `(self)` | Close the sidebar, or open it again. |
| `_set_width` | `(self, width)` | One step of the way. |
| `_slid` | `(self)` | Take the closed sidebar away, once it is as narrow as it can be. |
| `close_as_last_time` | `(self)` | Close the sidebar when it was closed at the end of the last session. |
| `_drag_to` | `(self, x)` | Make the sidebar as wide as the mouse wants, within limits. |
| `_remember_width` | `(self)` |  |
| `join_title_bar` | `(self, height)` | Let the sidebar run up under the title bar, where macOS merges the two. |

### `_Strip` *(extends `QWidget`)*

What is left of the closed sidebar. A click on it opens the sidebar.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `mousePressEvent` | `(self, _event)` | Open the sidebar. |

### `_Grip` *(extends `QWidget`)*

The edge of the open sidebar, which the user drags to make it wider or narrower.

The width follows the mouse once per picture. With each step of the mouse
the window would be laid out, and the plot drawn, more often than anybody
can see.

| Method | Signature | Description |
|--------|-----------|-------------|
| `__init__` | `(self)` |  |
| `_follow_mouse` | `(self)` |  |
| `mouseMoveEvent` | `(self, event)` | Follow the mouse while its left button is down. |
| `mouseReleaseEvent` | `(self, _event)` | Stop exactly where the mouse was let go. |

## Functions

| Function | Signature | Description |
|----------|-----------|-------------|
| `_settings` | `()` |  |
| `_within_limits` | `(width)` |  |
| `_last_width` | `()` | The width that the user gave the sidebar, in this or an earlier session. |
