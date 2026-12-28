"""Images that a panel stores: rows of pixels with a value, as they were copied in another window.

An image is plain JSON-serialisable data, so it is saved with the project::

    {'layers': [{'name': '88Sr', 'values': {...}, 'top': 5000.0, 'color': ''}],
     'width': 1000.0, 'height': 30.0, 'rows': [], 'unit': 'counts/s',
     'x_name': 'Distance along the line (µm)', 'y_name': 'Across the lines (µm)',
     'length_unit': 'µm'}

One layer is drawn with a colour map. Several layers, each with its own color,
are laid over each other. With ``rows`` the lines have names and no height.

A finished picture, such as a figure of the AI assistant, has no layers but its
file and its width and height in inches::

    {'picture': 'iVBORw0KGgo…', 'size': [6.5, 4.2]}
"""

from __future__ import annotations

import base64
import io
import zlib

import numpy as np

LEAST_LOG, MOST_LOG = 10.0, 1000.0
"""The upper end of a log scale is so many times its lower end, unless the lower end is given."""


def pack(values) -> dict:
    """Rows of pixels as short text.

    Args:
        values (np.ndarray): Row and pixel; not a number where nothing was measured.

    Returns:
        dict: For :func:`unpack`.
    """
    values = np.asarray(values, dtype='<f4')
    return {'shape': list(values.shape), 'data': base64.b64encode(zlib.compress(values.tobytes(), 6)).decode('ascii')}


def unpack(packed: dict) -> np.ndarray:
    """The rows of pixels of :func:`pack`."""
    data = zlib.decompress(base64.b64decode(packed['data']))
    return np.frombuffer(data, dtype='<f4').reshape(packed['shape']).astype(float)


def picture_panel(png: bytes, dpi: float) -> dict:
    """The settings of a panel with a finished picture.

    Args:
        png (bytes): The picture, as a PNG file.
        dpi (float): Its pixels per inch.

    Returns:
        dict: For :func:`results.figure_builder.core.spec.make_panel`.
    """
    from PIL import Image
    with Image.open(io.BytesIO(png)) as picture:
        wide, high = picture.size
    return {'kind': 'image', 'no_axes': True,
            'image': {'picture': base64.b64encode(png).decode('ascii'),
                      'size': [round(wide / dpi, 3), round(high / dpi, 3)]}}


def picture_bytes(image: dict) -> bytes:
    """The PNG file of a finished picture."""
    return base64.b64decode(image['picture'])


def picture_shape(panel: dict) -> float | None:
    """Width over height of the finished picture of a panel; None for other panels."""
    size = (panel.get('image') or {}).get('size')
    return float(size[0]) / float(size[1]) if size else None


def limits(values, low=None, top=None, log: bool = False) -> tuple[float, float]:
    """The ends of a colour scale.

    Args:
        values (np.ndarray): The pixels.
        low (float | None): The lower end that the user wants.
        top (float | None): The upper one.
        log (bool): Whether the scale is a log one, which cannot begin at 0.

    Returns:
        tuple[float, float]: The lower end is below the upper one, and above 0 for a log scale.
    """
    seen = np.asarray(values)[np.isfinite(values)]
    if top is None:
        top = float(np.percentile(seen, 99.5)) if seen.size else 1.0
    if log:
        top = top if top > 0 else 1.0
        if low is None or low <= 0:
            above = seen[seen > 0]
            weak = float(np.percentile(above, 1)) if above.size else 0.0
            low = min(max(top / MOST_LOG, weak), top / LEAST_LOG)
    low = 0.0 if low is None else float(low)
    return (low, float(top)) if low < top else ((top / 10, top) if log else (low, low + 1.0))


def levels(values, low: float, top: float, log: bool = False) -> np.ndarray:
    """How far each pixel is from the lower to the upper end of the scale, from 0 to 1.

    Args:
        values (np.ndarray): The pixels.
        low (float): From :func:`limits`.
        top (float): From :func:`limits`.
        log (bool): Whether the scale is a log one.

    Returns:
        np.ndarray: As *values*; not a number stays so.
    """
    if log:
        with np.errstate(invalid='ignore', divide='ignore'):
            part = np.log(np.maximum(values, low) / low) / np.log(top / low)
    else:
        part = (np.asarray(values, dtype=float) - low) / (top - low)
    return np.clip(part, 0, 1)


def mixed(layers) -> np.ndarray:
    """Several images over each other, each in its color.

    They are mixed like light on a screen: red, green and blue are added, and
    colors that share a part, such as yellow and magenta, come close to white
    without losing the differences between the pixels.

    Args:
        layers (Iterable[tuple[np.ndarray, str]]): The levels of each image, and its color.

    Returns:
        np.ndarray: Red, green and blue of each pixel, from 0 to 1; not a
        number where one of the images has no value.
    """
    from matplotlib.colors import to_rgb
    dark = 1.0
    for level, color in layers:
        dark = dark * (1 - level[..., None] * np.array(to_rgb(color)))
    return 1 - dark
