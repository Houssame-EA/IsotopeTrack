"""The ways in which a figure can show several samples."""

OVERLAID = "Overlaid (Different Colors)"
"""All samples in one plot, each in its colour."""

ONE_ROW = "Side by Side Subplots"
"""A plot for each sample, in one row with one y axis."""

SUBPLOTS = "Individual Subplots"
"""A plot for each sample, in as many rows as are needed."""

LAYOUTS = (OVERLAID, ONE_ROW, SUBPLOTS)


def layout_of(config):
    """The way that the user chose, or ``OVERLAID`` for the names that older versions had."""
    chosen = config.get("display_mode")
    return chosen if chosen in LAYOUTS else OVERLAID
