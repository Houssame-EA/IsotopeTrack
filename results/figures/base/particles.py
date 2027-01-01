"""The samples and isotopes among the particles that reach a figure."""

from core.model import isotopes_of
from results import classifier_view
from results.particle_reader import isotope_labels, split_by_sample
from results.utils_sort import sort_elements_by_mass


def is_multi(input_data):
    """Whether the particles are those of several samples."""
    return bool(input_data) and input_data.get("type") == "multiple_sample_data"


def sample_names(input_data):
    """The names of the samples when there are several, else an empty list."""
    return list(input_data.get("sample_names") or []) if is_multi(input_data) else []


def single_sample_name(input_data):
    """The name of the sample when there is only one, else None."""
    return input_data.get("sample_name") if input_data and input_data.get("type") == "sample_data" else None


def by_sample(input_data):
    """The particles of each sample, in the order of the samples.

    Args:
        input_data (dict | None): The particles of one or several samples.

    Returns:
        dict: Name of a sample → its particles, which can be none. An empty
        dictionary without any particles.
    """
    particles = (input_data or {}).get("particle_data")
    if not particles:
        return {}
    if not is_multi(input_data):
        return {input_data.get("sample_name", "Sample"): particles}
    found = split_by_sample(particles)
    return {name: found.get(name, []) for name in sample_names(input_data)}


def isotopes(input_data, raw=False):
    """The chosen isotopes by mass, or without a choice those that the particles hold.

    Args:
        input_data (dict | None): The particles of one or several samples.
        raw (bool): The isotopes from before a classifier, which gives the
            names of its groups in their place.
    """
    input_data = input_data or {}
    if raw:
        chosen = classifier_view.raw_isotope_labels(input_data)
    else:
        chosen = [isotope["label"] for isotope in input_data.get("selected_isotopes") or []]
    return sort_elements_by_mass(chosen or list(isotope_labels(input_data.get("particle_data") or [], raw=raw)))


def is_still_there(input_data, name):
    """Whether a figure can still show an isotope that was chosen in it before, also when no particle holds it now.

    Args:
        input_data (dict | None): The particles of one or several samples.
        name (str): The isotope, or the group of a classifier.

    Returns:
        bool: False when it was taken out of the project, or is not sent to
        the figure any more.
    """
    input_data = input_data or {}
    sent = [isotope["label"] for isotope in input_data.get("selected_isotopes") or []]
    if sent:
        return name in sent
    there = getattr(input_data.get("parent_window"), "selected_isotopes", None)
    return not there or name in {isotope.name for isotope in isotopes_of(there)}


def about_removed(input_data, names):
    """What to write in an empty figure whose isotopes were taken out of the project, or an empty text.

    Args:
        input_data (dict | None): The particles of one or several samples.
        names (Iterable[str]): The isotopes that the figure shows.
    """
    gone = [name for name in dict.fromkeys(names) if name and not is_still_there(input_data, name)]
    if not gone:
        return ""
    return (f"{' and '.join(gone)} {'is' if len(gone) == 1 else 'are'} no longer in the project.\n"
            "Choose other isotopes in Configure plot quantities.")
