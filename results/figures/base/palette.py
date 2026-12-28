"""The colours that figures give to isotopes, combinations and samples."""

from results.figures.base.particles import isotopes

COLORS = (
    "#3B82F6", "#10B981", "#F59E0B", "#EF4444", "#8B5CF6",
    "#06B6D4", "#F97316", "#84CC16", "#EC4899", "#6366F1",
    "#0F766E", "#B45309", "#9D174D", "#1E3A8A", "#4D7C0F",
    "#94A3B8", "#A78BFA", "#7C2D12", "#FCD34D", "#67E8F9",
)
"""The colours, in the order in which they are given."""

OTHERS = "#9CA3AF"
"""The colour of what is left, taken together."""


def give_color(item, setting, key=""):
    """Tell where the colour of an item is kept, so that a double-click on it can change the colour.

    Args:
        item (QGraphicsItem): The item, such as bars or dots.
        setting (str): The setting: ``"sample"`` or ``"element"`` for the
            colours of the samples or isotopes, else its name.
        key (str): The sample or the isotope.
    """
    item.colored_by = {"sample": "sample_colors", "element": "element_colors"}.get(setting, setting), key


def color_at(place):
    """The colour of the thing at a place of a list; after the last colour comes the first again."""
    return COLORS[place % len(COLORS)]


def get_sample_color(name, place, config):
    """The colour of a sample: the one that the user chose, or that of its place among all samples.

    Args:
        name (str): The sample.
        place (int): Its place among the samples.
        config (dict): The settings of the figure.
    """
    return (config.get("sample_colors") or {}).get(name) or color_at(place)


def isotope_colors(names, input_data, config, chosen=True):
    """The colour of each isotope, the same in all figures and for all samples.

    The colour that the user chose in the figure comes first, then the one that
    a Particle Classifier gives to its groups, then the one of the isotope's
    place among all isotopes, by mass.

    Args:
        names (Iterable[str]): The isotopes, or the groups of a classifier.
        input_data (dict | None): The particles that reach the figure.
        config (dict): The settings of the figure.
        chosen (bool): Whether the colours that the user chose count.

    Returns:
        dict: Isotope → its colour, in the order of *names*.
    """
    names = list(names)
    given = dict((input_data or {}).get("label_colors") or {})
    if chosen:
        copied = config.get("_seeded_element_colors") or ()
        given.update({name: color for name, color in (config.get("element_colors") or {}).items()
                      if name not in copied or name not in given})
    everything = list(dict.fromkeys([*isotopes(input_data), *names]))
    return {name: given.get(name) or color_at(everything.index(name)) for name in names}
