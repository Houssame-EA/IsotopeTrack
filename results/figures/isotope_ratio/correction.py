"""The correction of the ratios for mass bias.

A figure has one setup for all its samples, see :mod:`results.mass_bias`.
Older projects keep the reference in settings of their own, one for all samples
or one for each. They still work, until the user opens the correction settings.
"""

import numpy as np

from results import mass_bias
from results.figure_builder.core.isotopes import exponential_factor
from results.particle_reader import isotope_values
from utils.signal_stats import _BATCH_SUFFIX_RE, mean_signal_ratio

EXPONENTIAL = "Exponential Law (instrumental mass fractionation)"

OLDER = {
    "correction_method": "None",
    "ref_isotope_num": "",
    "ref_isotope_den": "",
    "ref_certified_ratio": 1.0,
    "ref_measured_ratio": 1.0,
    "exp_ref_sample": "(All samples merged)",
}
"""The settings of older projects."""


def settings_for(config, sample=None):
    """The settings with the correction that counts for a sample.

    Args:
        config (dict): The settings of the figure.
        sample (str | None): The sample, or None for all samples together.
    """
    setup = mass_bias.setup_of(config)
    if mass_bias.is_active(setup):
        return {**config, **mass_bias.legacy_config(setup, sample)}
    if not config.get("per_sample_correction", False) or not sample:
        return config
    own = (config.get("sample_correction_configs") or {}).get(sample) or {}
    if not own:
        return {**config, "correction_method": "None"}
    return {**config, **{key: own[key] for key in OLDER if key in own}}


def is_corrected(config, sample=None):
    """Whether the ratios of a sample are corrected."""
    return settings_for(config, sample).get("correction_method", "None") != "None"


def factor_of(settings, measured=None):
    """What the ratio is multiplied by; 1 when it cannot be corrected.

    Args:
        settings (dict): The settings for a sample, see :func:`settings_for`.
        measured (float | None): The measured reference ratio, or None for the
            one in the settings.
    """
    if settings.get("correction_method", "None") != EXPONENTIAL:
        return 1.0
    found = exponential_factor(
        settings.get("element1") or "", settings.get("element2") or "", settings.get("ref_isotope_num") or "",
        settings.get("ref_isotope_den") or "", settings.get("ref_certified_ratio", 1.0),
        measured or settings.get("ref_measured_ratio", 1.0))
    return 1.0 if found is None else found


def factors_for(config, sample, sources, counts_of, elsewhere):
    """What the ratio of each particle is multiplied by.

    Every measured sample has a reference of its own.

    Args:
        config (dict): The settings of the figure.
        sample (str | None): The sample as it is plotted.
        sources (numpy.ndarray): The sample that each particle was measured in.
        counts_of (callable): Gives the counts of an isotope in each particle.
        elsewhere (callable): Gives the measured reference ratio of a sample
            whose particles do not hold it, see :func:`measured_elsewhere`.

    Returns:
        numpy.ndarray: A factor for each particle.
    """
    setup = mass_bias.setup_of(config)
    factors = np.ones(len(sources))
    if mass_bias.is_active(setup):
        for source in set(sources):
            found = mass_bias.factor(setup, config.get("element1"), config.get("element2"),
                                     mass_bias.measured_for(setup, source))
            if found is not None and np.isfinite(found):
                factors[sources == source] = found
        return factors
    settings = settings_for(config, sample)
    several = {source for source in sources if source}
    if not is_corrected(config, sample) or len(several) < 2:
        return factors * factor_of(settings)
    pair = settings.get("ref_isotope_num") or "", settings.get("ref_isotope_den") or ""
    above, below = map(counts_of, pair)
    for source in several:
        mine = sources == source
        measured = _ratio_of_sums(above[mine], below[mine]) or elsewhere(source, *pair)
        factors[mine] = factor_of(settings, measured)
    return factors


def _ratio_of_sums(above, below):
    """The ratio of two isotopes over the particles that hold both, or None without any.

    The mean of each isotope over all its particles would not do: the rarer one
    is found only where it reads high.
    """
    both = (above > 0) & (below > 0)
    return float(above[both].sum() / below[both].sum()) if both.any() else None


def measured_elsewhere(sample, above, below, windows, mean_signals=None):
    """The ratio of two isotopes in the data of a sample that is not in the figure as particles.

    Args:
        sample (str): The sample; one of a Batch Windows node is also found by
            the name that it had before.
        above (str): One isotope.
        below (str): The other one.
        windows (Iterable): The main windows whose samples are looked through.
        mean_signals (dict | None): Sample → isotope → its mean signal.

    Returns:
        float | None: The ratio of the counts in the particles, or else that of
        the mean signals; None when there is neither.
    """
    names = dict.fromkeys((sample, _BATCH_SUFFIX_RE.sub("", sample)))
    for window in windows:
        for name in names:
            particles = (getattr(window, "sample_particle_data", None) or {}).get(name)
            if particles:
                counts = isotope_values(particles, "elements", (above, below))
                found = _ratio_of_sums(counts.column(above), counts.column(below))
                if found is not None:
                    return found
    found = mean_signal_ratio(mean_signals, sample, above, below)
    if found is not None:
        return found
    for window in windows:
        for name in names:
            signals = (getattr(window, "data_by_sample", None) or {}).get(name) or {}
            if above in signals and below in signals and np.mean(signals[below]) > 0:
                return float(np.mean(signals[above]) / np.mean(signals[below]))
    return None
