import re

def extract_mass_and_element(element_name):
    element_name = element_name.strip()
             
    match = re.match(r'^(\d+)([A-Za-z]+)', element_name)
    if match:
        mass = int(match.group(1))
        element = match.group(2)
        return mass, element
             
    return 999, element_name

def sort_elements_by_mass(elements):
    """
    Sort elements by mass number from low to high.
    
    Sorts a list of element names based on their mass numbers extracted from
    the element name string. Elements without mass numbers are sorted last.
    
    Args:
        elements (list): List of element name strings
    
    Returns:
        list: Sorted list of element name strings ordered by mass number (ascending)
    """
    return sorted(elements, key=isotope_mass_key)

def sort_element_dict_by_mass(element_dict):
    if not element_dict:
        return element_dict
    
    sorted_elements = sort_elements_by_mass(list(element_dict.keys()))
    
    return {element: element_dict[element] for element in sorted_elements}


def element_alphabetical_key(label):
    """Sort key that sorts by chemical symbol, ignoring any leading mass number.

    e.g. '107Ag' and 'Ag' both sort under 'ag', '55Fe' under 'fe'.
    """
    text = str(label).strip()
    match = re.match(r'^\d*([A-Za-z][A-Za-z]?)', text)
    symbol = match.group(1) if match else text
    return symbol.casefold()


_SUPERSCRIPTS = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')
"""Superscript digits read as ordinary ones."""


def isotope_mass_key(label):
    """Sort key putting isotope labels from the lowest mass to the highest.

    Reads the mass number wherever it is written (``107Ag``, ``Ag107``,
    ``Ag-107``, ``¹⁰⁷Ag``); labels without one go last, by name.
    """
    text = str(label)
    match = re.search(r'(\d+)', text.translate(_SUPERSCRIPTS))
    return (0, int(match.group(1)), text.casefold()) if match else (1, 0, text.casefold())


def sort_isotopes_by_mass(labels):
    """Isotope labels from the lowest mass to the highest (see :func:`isotope_mass_key`)."""
    return sorted(labels, key=isotope_mass_key)
