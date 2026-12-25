"""Instrument settings of a sample, whichever instrument it comes from."""
from __future__ import annotations

from loading.nu_tuning import read_nu_tuning
from loading.tofwerk_tuning import read_tofwerk_tuning


def read_tuning(path):
    """Read the instrument settings saved with a sample.

    Args:
        path (str | Path | None): Nu run folder or TOFWERK .h5 file.

    Returns:
        dict | None: Output of :func:`loading.nu_tuning.read_nu_tuning` or
        :func:`loading.tofwerk_tuning.read_tofwerk_tuning`, or None when the
        sample has none.
    """
    if str(path or "").lower().endswith(".h5"):
        return read_tofwerk_tuning(path)
    return read_nu_tuning(path)
