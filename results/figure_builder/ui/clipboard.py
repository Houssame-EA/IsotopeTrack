"""Images on the clipboard: as a picture for other programs, and with their numbers for the Figure Builder."""

from __future__ import annotations

import json
import logging

from PySide6.QtCore import QMimeData
from PySide6.QtWidgets import QApplication

from results.figure_builder.core.spec import PANEL_DEFAULTS

_itk_log = logging.getLogger("IsotopeTrack.results.figure_builder")

MIME = 'application/x-isotopetrack-image'


def copy_images(panels: list[dict], picture) -> None:
    """Put images on the clipboard.

    Args:
        panels (list[dict]): The settings of a panel for each image, see
            :mod:`results.figure_builder.core.images`.
        picture (QPixmap): What other programs paste.
    """
    data = QMimeData()
    data.setData(MIME, json.dumps(panels).encode('utf-8'))
    data.setImageData(picture.toImage())
    QApplication.clipboard().setMimeData(data)


def copied_images() -> list[dict]:
    """The panels of :func:`copy_images`; empty when something else was copied last."""
    data = QApplication.clipboard().mimeData()
    if data is None or not data.hasFormat(MIME):
        return []
    try:
        panels = json.loads(bytes(data.data(MIME)).decode('utf-8'))
        return [{key: value for key, value in panel.items() if key in PANEL_DEFAULTS
                 and key != 'id' and (key != 'rect' or panel.get('kind') == 'drawn')}
                for panel in panels if (panel.get('kind') in ('image', 'drawn') and panel.get(panel['kind'])) or panel.get('spectra')]
    except (ValueError, AttributeError, TypeError):
        _itk_log.exception('The copied image could not be read')
        return []
