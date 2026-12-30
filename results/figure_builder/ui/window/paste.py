"""Images that are pasted in the figure."""

from __future__ import annotations

import math

from results.figure_builder.core import engine as E
from results.figure_builder.core import drawn, images
from results.figure_builder.ui.clipboard import copied_images

WIDE = 1.9
"""A panel that is so many times as wide as high suits an image without a shape of its own."""

STORED_KINDS = ('image', 'spectrum', 'drawn')
"""The kinds that can be pasted."""

HIGHEST = 40.0
"""Largest height of the page, in inches."""

SLACK = 1e-3
"""Parts of the page that do not count as an overlap."""


def image_rects(count: int, room: list[float], page: tuple[float, float], shape: float = WIDE) -> list[list[float]]:
    """Places for images, in as many columns as give each the best shape.

    Args:
        count (int): Number of images.
        room (list[float]): Left, top, width and height of the place for all, as parts of the page.
        page (tuple[float, float]): Width and height of the page.
        shape (float): Width over height that a panel should have.

    Returns:
        list[list[float]]: A place for each image, row by row.
    """
    wide, high = room[2] * page[0], room[3] * page[1]
    best = min(range(1, count + 1), key=lambda columns: abs(math.log(
        (wide / columns) / (high / math.ceil(count / columns)) / shape)))
    return E.facet_rects(room, count, best)


class PastePart:
    """Paste: the images that were copied in another window become panels."""

    def paste_images(self):
        """Add the images on the clipboard to the page."""
        panels = copied_images()
        if panels:
            self.add_images(panels)
        else:
            self.status.setText('There is no copied image to paste')

    def add_images(self, panels: list[dict]):
        """Add images to the page: on the whole of it when it is still empty, else beside or below the last panel.

        Args:
            panels (list[dict]): The settings of a panel for each image. Those with a ``rect`` belong together, as the
                plots of one figure, and keep their places beside each other.
        """
        if not panels:
            return
        made = [E.make_panel(**panel) for panel in panels]
        settings = self.spec['figure']
        together = all('rect' in panel for panel in panels)
        empty = all(set(panel) <= {'id', 'rect', 'kind'} for panel in E.strip_spec(self.spec)['panels'])
        if together:
            self._add_together(made, empty)
        elif empty:
            page = float(settings['width']), float(settings['height'])
            shape = _shape(made[0]) or WIDE
            for panel, rect in zip(made, image_rects(len(made), [0.0, 0.0, 1.0, 1.0], page, shape)):
                panel['rect'] = rect
            self.spec['panels'] = made
        else:
            for panel in made:
                panel['rect'] = self._free_place(_shape(panel))
                self.spec['panels'].append(panel)
        self.sketch.set_spec(self.spec)
        self.sketch.select(made[0]['id'])
        images, several = all(panel['kind'] == 'image' for panel in made), 's' if len(made) > 1 else ''
        self._status_note = f"{len(made)} image{several} pasted" if images else f"{len(made)} panel{several} added"
        self._on_layout()

    def _add_together(self, made: list[dict], empty: bool):
        """Add the plots of one figure, on an empty page or below everything, as wide as the page."""
        if empty:
            self.spec['panels'] = made
            return
        x, y, w, h = self._free_place(_shape(made[0]), 1.0)
        for panel in made:
            left, top, wide, high = panel['rect']
            panel['rect'] = [x + left * w, y + top * h, wide * w, high * h]
            self.spec['panels'].append(panel)

    def _free_place(self, shape: float | None = None, wide: float | None = None) -> list[float]:
        """A place beside the last image, or below all panels; the page gets higher when there is no room.

        Args:
            shape (float | None): Width over height; None for that of the last image.
            wide (float | None): Its width as a part of the page, for a place below everything; None beside the last
                image and as wide as that one.
        """
        settings, panels = self.spec['figure'], self.spec['panels']
        page_width, page_height = float(settings['width']), float(settings['height'])
        x, y, w, h = panels[-1]['rect']
        if wide:
            x, w, h = 0.0, wide, page_width * wide / (shape or WIDE) / page_height
        elif panels[-1]['kind'] not in STORED_KINDS:
            x, w, h = 0.0, 0.5, page_width / 2 / (shape or WIDE) / page_height
        elif x + 2 * w <= 1 + SLACK and not any(_overlap([x + w, y, w, h], panel['rect']) for panel in panels):
            return [x + w, y, w, h]
        elif shape:
            h = w * page_width / shape / page_height
        below = max(panel['rect'][1] + panel['rect'][3] for panel in panels)
        higher = max(1.0, below + h)
        if higher > 1 + SLACK and page_height * higher <= HIGHEST:
            settings['height'] = round(page_height * higher, 3)
            higher = settings['height'] / page_height
            for panel in panels:
                left, top, wide, high = panel['rect']
                panel['rect'] = [left, top / higher, wide, high / higher]
            below, h = below / higher, h / higher
        return [0.0, min(below, 1.0 - h), w, h]


def _shape(panel) -> float | None:
    """Width over height of what a panel shows, None when it has no shape of its own."""
    return drawn.shape_of(panel) or images.picture_shape(panel)


def _overlap(one, other) -> bool:
    """Whether two places have more than an edge in common."""
    return all(one[side] + SLACK < other[side] + other[side + 2] and other[side] + SLACK < one[side] + one[side + 2]
               for side in (0, 1))
