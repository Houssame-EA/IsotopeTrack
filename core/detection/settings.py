"""Detection settings of an isotope in a sample.

They are a dictionary, as a project file holds them, and belong to the sample:
the table of the main window only shows those of the open one. Their text tells
whether an isotope has to be detected again, so they are only changed through
:func:`change`.
"""
from __future__ import annotations

import hashlib
from itertools import product

from core.io.isotopes import saved_name

DEFAULT_SIGMA = 0.55
"""Spread of the counts of a single ion while no single-ion distribution is loaded."""

AUTOMATIC = "Automatic"
"""The detection method that chooses its formula and alpha from the signal."""

AUTO_WATERSHED = "Auto Watershed (Dev new)"
"""The way to separate particles that overlap which compares the valley between them with the noise."""

OFTEN_MISSING = {"alpha_user_set": False, "_sigma_from_sia": False, "spike_window": 0}
"""Settings that are off in an isotope that does not have them: the user typed
its alpha, its sigma is its own rather than the one of all isotopes, and its
background follows short spikes with a moving window of so many points."""


def default_settings(sigma=DEFAULT_SIGMA):
    """The settings of an isotope that has none yet.

    Args:
        sigma (float): Spread of the counts of a single ion.

    Returns:
        dict: A new dictionary.
    """
    return {
        "include": True,
        "method": AUTOMATIC,
        "manual_threshold": 10.0,
        "min_continuous": 1,
        "alpha": 0.000001,
        "integration_method": "Background",
        "iterative": True,
        "max_iterations": 4,
        "sigma": sigma,
        "use_window_size": False,
        "window_size": 5000,
        "split_method": AUTO_WATERSHED,
        "valley_ratio": 0.50,
        "share_split_counts": True,
    }


def _written_like(value, old):
    """A number in the type of the one it replaces, 3.0 as 3, when it is the same number."""
    if type(old) in (int, float) and type(value) in (int, float) and type(old)(value) == value:
        return type(old)(value)
    return value


def change(settings, values):
    """Change some settings, and leave the text of the others as it is.

    Args:
        settings (dict): Settings of an isotope, changed in place.
        values (dict): New values by name. One that equals the value it would
            replace is not written.

    Returns:
        bool: Whether a setting is another one now.
    """
    before = {**OFTEN_MISSING, **settings}
    changed = {name: _written_like(value, before.get(name)) for name, value in values.items()
               if name not in before or before[name] != value}
    settings.update(changed)
    return bool(changed)


def alpha_is_automatic(settings):
    """Whether the detection chooses alpha from the signal.

    Args:
        settings (dict): Settings of an isotope.

    Returns:
        bool: False with another method, or when the user typed an alpha.
    """
    return settings.get("method") == AUTOMATIC and not settings.get("alpha_user_set")


def settings_hash(settings, regions):
    """A short text that is another one when an isotope has to be detected again.

    It is saved in the project and compared when the project is opened, also by
    version 1.15. What is hashed must therefore stay the same, with the isotope
    of a region under its name in project files.

    Args:
        settings (dict): Settings of the isotope.
        regions (list[dict]): The exclusion regions that count for it.

    Returns:
        str: MD5 of the settings and the regions.
    """
    written = [(region.get("scope"), saved_name(region.get("element_key")),
                tuple(round(float(bound), 6) for bound in region["bounds"]))
               for region in regions]
    text = str(sorted((name, value) for name, value in settings.items() if value or name != "spike_window")) + str(sorted(written, key=str))
    return hashlib.md5(text.encode()).hexdigest()


def is_hash_of(known, settings, regions, automatic_alphas=()):
    """Whether a hash was made from the same settings, maybe written in another way.

    Up to version 1.15, opening a sample wrote down flags that were off and a 1
    as 1.0, and put in the alpha of the automatic method. None of this changes
    what is detected.

    Args:
        known (str): A hash from a project.
        settings (dict): Settings of the isotope in this project.
        regions (list[dict]): The exclusion regions that count for it.
        automatic_alphas (Iterable[float]): What the automatic method can
            choose as alpha.

    Returns:
        bool: True when the isotope does not have to be detected again.
    """
    alpha, points = settings.get("alpha"), settings.get("min_continuous", 1)
    written = {
        "alpha": [alpha, *automatic_alphas] if alpha_is_automatic(settings) else [alpha],
        "min_continuous": [int(points), float(points)],
        "alpha_user_set": [True] if settings.get("alpha_user_set") else [None, False],
        "_sigma_from_sia": [None, True, False],
    }
    for values in product(*written.values()):
        form = {**settings, **dict(zip(written, values))}
        form = {name: value for name, value in form.items() if value is not None}
        if settings_hash(form, regions) == known:
            return True
    return False
