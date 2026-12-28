"""The kinds of data that a figure can show of the particles.

A kind goes by its name in the unit it is stored in, such as
``"Element Mass (fg)"``, which also stands in the project files. The name is
shown in the unit that the user chose with ``units.relabel``.
"""

FIELDS = {
    "Counts": "elements",
    "Element Mass (fg)": "element_mass_fg",
    "Particle Mass (fg)": "particle_mass_fg",
    "Element Moles (fmol)": "element_moles_fmol",
    "Particle Moles (fmol)": "particle_moles_fmol",
    "Element Diameter (nm)": "element_diameter_nm",
    "Particle Diameter (nm)": "particle_diameter_nm",
    "Element Mass %": "element_mass_fg",
    "Particle Mass %": "particle_mass_fg",
    "Element Mole %": "element_moles_fmol",
    "Particle Mole %": "particle_moles_fmol",
}
"""The field of the particles that holds each kind of data."""

AMOUNTS = ("Counts", "Element Mass (fg)", "Particle Mass (fg)", "Element Moles (fmol)", "Particle Moles (fmol)")
"""The kinds that can be added up."""

ABSOLUTE = (*AMOUNTS, "Element Diameter (nm)", "Particle Diameter (nm)")
"""The kinds that are not a share of the particle."""

SHARES = ("Element Mass %", "Particle Mass %", "Element Mole %", "Particle Mole %")
"""The kinds that are a share of the particle."""


def field_of(config):
    """The field of the particles that holds the kind of data chosen for a figure.

    Args:
        config (dict): The settings of the figure.
    """
    return FIELDS.get(config.get("data_type_display"), "elements")


def axis_label(kind):
    """What stands at an axis with a kind of data."""
    return "Intensity (counts)" if kind == "Counts" else kind
