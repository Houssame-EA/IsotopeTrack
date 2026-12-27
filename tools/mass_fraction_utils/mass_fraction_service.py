"""
This file contains code that help the Mass Fraction Calculator to share its
data with other parts of the code.
"""
from tools.periodic_table_utils.periodic_table_info import PeriodicTableInfo


def _replace(kept, values, elements):
    """Give some elements new values; one without a new value loses its old one."""
    for element in elements:
        kept.pop(element, None)
    kept.update(values)


class MassFractionService:
    """Is the manager and provider for Mass Fractions data.

    The values of a sample are used before those of all samples. The formulas
    are only kept to show the user which compound the values are from.
    """

    def __init__(self, periodic_table_info: PeriodicTableInfo):
        self.element_mass_fractions = {}
        self.element_densities = {}
        self.element_molecular_weights = {}
        self.element_formulas = {}

        self.sample_mass_fractions = {}
        self.sample_densities = {}
        self.sample_molecular_weights = {}
        self.sample_formulas = {}

        self.periodic_table_info = periodic_table_info

    def set_element_infos(self,
                          mass_fractions: dict,
                          densities: dict,
                          molecular_weights: dict,
                          formulas: dict | None = None) -> None:
        """
        Updates the information of all samples.

        What single samples had for these elements is forgotten; it was used
        instead of the new values.

        Args:
            mass_fractions: Mass fractions at an element level
            densities: Densities at an element level
            molecular_weights: Molecular weights at an element level
            formulas: The compounds that they are from, by element
        """
        for kept, values in ((self.element_mass_fractions, mass_fractions), (self.element_densities, densities),
                             (self.element_molecular_weights, molecular_weights),
                             (self.element_formulas, formulas or {})):
            _replace(kept, values, mass_fractions)
        for by_sample in (self.sample_mass_fractions, self.sample_densities,
                          self.sample_molecular_weights, self.sample_formulas):
            for sample in list(by_sample):
                _replace(by_sample[sample], {}, mass_fractions)
                if not by_sample[sample]:
                    del by_sample[sample]

    def set_sample_infos(self,
                         mass_fractions: dict,
                         densities: dict,
                         molecular_weights: dict,
                         selected_samples: list[str],
                         formulas: dict | None = None) -> None:
        """
        Updates sample level information for selected samples
        Args:
            mass_fractions: Mass fractions at a sample level
            densities: Densities at a sample level
            molecular_weights: Molecular weights at a sample level
            selected_samples: Samples selected for the change.
            formulas: The compounds that they are from, by element
        """
        for sample_name in selected_samples:
            for by_sample, values in ((self.sample_mass_fractions, mass_fractions), (self.sample_densities, densities),
                                      (self.sample_molecular_weights, molecular_weights),
                                      (self.sample_formulas, formulas or {})):
                _replace(by_sample.setdefault(sample_name, {}), values, mass_fractions)

    def get_formula(self, element, sample_name=None):
        """The compound that the values of an element are from.

        Returns:
            str | None: Its formula, the element itself when it is pure, and
            None when the values are from a project that does not tell.
        """
        formula = self.sample_formulas.get(sample_name, {}).get(element) or self.element_formulas.get(element)
        if sample_name in self.sample_mass_fractions and element in self.sample_mass_fractions[sample_name]:
            formula = self.sample_formulas.get(sample_name, {}).get(element)
        return formula or (element if self.get_mass_fraction(element, sample_name) == 1.0 else None)

    def get_mass_fraction(self, element, sample_name=None):
        """Get mass fraction for element in compound.

        Returns:
            float: Mass fraction (0.0-1.0), defaults to 1.0 for pure element
        """
        if sample_name and sample_name in self.sample_mass_fractions:
            fraction = self.sample_mass_fractions[sample_name].get(element)
            if fraction is not None:
                return fraction

        if element in self.element_mass_fractions:
            return self.element_mass_fractions[element]

        return 1.0

    def get_molecular_weight(self,
                             element: str,
                             sample_name: str | None = None) -> float | None:
        """Get molecular weight for element compound.

        Returns:
            float or None: Molecular weight in g/mol
        """
        if sample_name and sample_name in self.sample_molecular_weights:
            molecular_weight = self.sample_molecular_weights[sample_name].get(element)
            if molecular_weight and molecular_weight > 0:
                return molecular_weight

        if element in self.element_molecular_weights:
            molecular_weight = self.element_molecular_weights[element]
            if molecular_weight and molecular_weight > 0:
                return molecular_weight

        return self.periodic_table_info.get_mass_by_element(element)

    def get_element_density(self,
                            element: str,
                            sample_name: str | None = None) -> float | None:
        """Get density for element compound.

        Returns:
            float or None: Density in g/cm³
        """
        if sample_name and sample_name in self.sample_densities:
            density = self.sample_densities[sample_name].get(element)
            if density:
                return density

        if element in self.element_densities:
            return self.element_densities[element]

        return self.periodic_table_info.get_density_by_element(element)

    def reset(self):
        """Resets all data structures of the service."""
        self.element_mass_fractions: dict = {}
        self.element_densities: dict = {}
        self.element_molecular_weights: dict = {}
        self.element_formulas: dict = {}

        self.sample_mass_fractions: dict = {}
        self.sample_densities: dict = {}
        self.sample_molecular_weights: dict = {}
        self.sample_formulas: dict = {}

    def add_fingerprint_to(self, crypto):
        """
        Adds the mass fraction's fingerprint to the updatable hash
        object/algorithm.
        Args:
            crypto: Hash object that needs the mass fraction signature.
        """
        crypto.update(repr(self.element_mass_fractions).encode('utf-8', 'replace'))
        crypto.update(repr(self.element_densities).encode('utf-8', 'replace'))
        crypto.update(repr(self.sample_mass_fractions).encode('utf-8', 'replace'))
        crypto.update(repr(self.sample_densities).encode('utf-8', 'replace'))
