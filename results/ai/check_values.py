"""The values that a figure of the AI is checked against, read from the particles and not from the table of its code."""
from __future__ import annotations

import ast
import re

import numpy as np

from results.ai.data import QUANTITIES, resolve_quantity
from results.detected import detected
from results.particle_reader import particle_totals, particle_values

TOTAL = 'total_mass_fg'
START = 't_start'
SINGLE = {TOTAL: 'total_element_mass_fg', START: 'start_time'}
"""Columns that a particle has once, whatever its isotopes."""

EXPRESSION = 'expr'
"""The quantity of a column that the AI described with a formula, see :func:`results.ai.check_shows.shows`."""

PREFIXES = {'counts': 'counts', 'mass_fg': 'mass', 'moles_fmol': 'moles', 'diameter_nm': 'd', 'particle_mass_fg': 'pmass',
            'particle_diameter_nm': 'pd'}
"""Our names of the quantities, and those in the formulas of the Figure Builder."""

FAMILIES = {'counts': 'counts', 'mass_fg': 'mass', 'particle_mass_fg': 'mass', TOTAL: 'mass', 'moles_fmol': 'moles',
            'diameter_nm': 'size', 'particle_diameter_nm': 'size', 'mass_pct': 'share', 'mole_pct': 'share', START: 'time', EXPRESSION: ''}
NAMES = {'counts': 'signal (counts)', 'mass_fg': 'mass (fg)', 'particle_mass_fg': 'particle mass (fg)', TOTAL: 'Total mass (fg)',
         'moles_fmol': 'moles (fmol)', 'diameter_nm': 'diameter (nm)', 'particle_diameter_nm': 'particle diameter (nm)',
         'mass_pct': 'mass %', 'mole_pct': 'mole %', START: 'Time (s)'}

UNITS = (('size', r'\bnm\b|\b[uµμ]m\b|diameter|\bsize\b'), ('mass', r'\b[afp]g\b'), ('moles', r'\b[fa]mol\b'),
         ('counts', r'\bcounts\b'), ('time', r'\btime\b'))
FACTORS = ((r'\bag\b|\bamol\b', 1000.0), (r'\bpg\b|\b[uµμ]m\b', 0.001))
"""What a text says about the unit, and what the values are multiplied with for it."""

ALSO_WORDS = {'In', 'As', 'At', 'He', 'I', 'No', 'Be', 'W', 'U', 'K', 'V', 'Y', 'P', 'S', 'C', 'N', 'O', 'B', 'F', 'H'}
"""Symbols that a text can hold without meaning the element; they count only with their mass number."""

RAISED = str.maketrans('⁰¹²³⁴⁵⁶⁷⁸⁹', '0123456789')


def flat(text):
    """A text without superscripts and mathematical signs, such as "48Ti" for "$^{48}$Ti"."""
    text = str(text).translate(RAISED)
    text = re.sub(r'\\(?:mathrm|mathbf|text|rm|bf)\b', '', text)
    return re.sub(r'[$^{}\\]', '', text)


def named(label):
    """An isotope for a text in a figure, with its mass number raised."""
    return re.sub(r'^(\d+)', r'$^{\1}$', label)


class Values:
    """The particles of a dataset: a value for each particle and quantity.

    Args:
        ds (Dataset): The data. Without the names of the samples, the names that stand for them are used.

    Attributes:
        labels (list[str]): The isotopes.
        samples (list[str]): The samples, as the figures name them.
        sample (numpy.ndarray): Sample of every particle.
        run (numpy.ndarray): Run of every particle.
        groups (dict[str, tuple[str, ...]]): Groups of samples that the code made, such as "Blanks", with their samples.
    """

    def __init__(self, ds):
        source, names = getattr(ds, '_source', ds), getattr(ds, '_names', None)
        self._particles = source._stream
        default = source.default_sample
        first = particle_values(self._particles, 'source_sample')
        sample = [a or b or default for a, b in zip(first, particle_values(self._particles, '_source_sample'))]
        run = [a or b for a, b in zip(particle_values(self._particles, 'original_sample'), sample)]
        if names is not None:
            sample, run = [names.sample(name) for name in sample], [names.run(name) for name in run]
        self.sample, self.run = np.array(sample, dtype=object), np.array(run, dtype=object)
        self.samples, self.runs = list(dict.fromkeys(sample)), list(dict.fromkeys(run))
        self.per_ml = ds.per_ml_factor()
        self.groups = {}
        self._ds, self._table, self._summary = ds, None, None
        self._read, self._masks = {}, {}
        found = detected(self._particles, QUANTITIES['counts'])
        self.labels = list(found.labels)
        self.number = np.bincount(found.particle, minlength=len(self.sample))
        self._combos, _ = found.names_per_particle()
        self._combos = np.array(self._combos, dtype=object)

    def __len__(self):
        return len(self.sample)

    def _of(self, quantity):
        """The values of a quantity by isotope, as ``(rows, values)``."""
        if quantity not in self._read:
            found = detected(self._particles, QUANTITIES[quantity])
            order = np.argsort(found.isotope, kind='stable')
            ends = np.cumsum(np.bincount(found.isotope, minlength=len(found.labels)))[:-1]
            self._read[quantity] = {label: (found.particle[mine], np.asarray(found.value[mine], dtype=float))
                                    for label, mine in zip(found.labels, np.split(order, ends))} if found.labels else {}
        return self._read[quantity]

    def of(self, column):
        """The particles that have a value, and their values.

        Args:
            column (tuple[str, str]): Quantity and isotope; the isotope is empty for :data:`SINGLE`.

        Returns:
            tuple[numpy.ndarray, numpy.ndarray]: Rows, and values above 0.
        """
        quantity, label = column
        if quantity == EXPRESSION or '/' in label:
            if column not in self._read:
                self._read[column] = self._formula(label) if quantity == EXPRESSION else self._ratio(quantity, label)
            return self._read[column]
        if quantity == START and label:
            rows, times = self.of((START, ''))
            there = self.with_isotope(label)[rows]
            return rows[there], times[there]
        if quantity in SINGLE:
            if quantity not in self._read:
                read = (np.array([np.nan if v is None else float(v) for v in particle_values(self._particles, SINGLE[quantity])])
                        if quantity == START else np.asarray(particle_totals(self._particles, SINGLE[quantity], np.nan), dtype=float))
                rows = np.flatnonzero(np.isfinite(read))
                self._read[quantity] = rows, read[rows]
            return self._read[quantity]
        found = self._of(quantity).get(label)
        if found is None and quantity.startswith('particle_'):
            found = self._of(quantity.removeprefix('particle_')).get(label)
        return found if found is not None else (np.zeros(0, dtype=int), np.zeros(0))

    def _ratio(self, quantity, label):
        """One isotope divided by another, or by the sum of both, in the particles that have both."""
        above, below = label.split('/')
        (rows, over), (others, under) = self.of((quantity, above)), self.of((quantity, isotopes_of((quantity, below))[-1]))
        both, mine, their = np.intersect1d(rows, others, assume_unique=True, return_indices=True)
        return both, over[mine] / (under[their] + (over[mine] if '+' in below else 0.0))

    def expression(self, text, as_mask=False):
        """A formula, worked out by the Figure Builder from the particles.

        Args:
            text (str): Such as ``"mass:Si/mass:Al"``. Names of the columns of the AI are understood too.
            as_mask (bool): Whether it is a condition.

        Returns:
            numpy.ndarray: One value for each particle.
        """
        from results.figure_builder.core.expressions import evaluate
        return evaluate(self.translated(text), self.table(), as_mask)

    def table(self):
        """The particles as the Figure Builder reads them, with the real names of the samples."""
        from results.figure_builder.core.expressions import ParticleTable
        if self._table is None:
            source = getattr(self._ds, '_source', self._ds)
            self._table = ParticleTable.from_input({**source.data_context, 'particle_data': self._particles}, 'Counts')
        return self._table

    def combination_in(self, chosen):
        """The isotopes of particles that are all made of the same ones.

        Args:
            chosen (numpy.ndarray): Which particles.

        Returns:
            list[str] | None: None when they are made of different ones.
        """
        found = set(self._combos[chosen].tolist())
        return [part.strip() for part in str(found.pop()).split('+')] if len(found) == 1 else None

    def translated(self, text):
        """A formula with the names of the Figure Builder."""
        def isotope(name):
            """The isotope that a symbol means: the most frequent one."""
            return name if name in self.labels else next((one for one in self._ds.elements if re.sub(r'^\d+', '', one) == name), name)

        def one(found):
            """A quantity of an isotope."""
            quantity = PREFIXES.get(found.group(1), found.group(1))
            if quantity in ('pmass', 'pd') and not self._of('particle_mass_fg' if quantity == 'pmass' else 'particle_diameter_nm'):
                quantity = quantity[1:]
            return f"{quantity}:{isotope(found.group(2))}"
        text = re.sub(r"col\(\s*['\"](\w+)['\"]\s*,\s*['\"](\w+)['\"]\s*\)", r'\1:\2', str(text))
        known = '|'.join(sorted({*PREFIXES, *PREFIXES.values()}, key=len, reverse=True))
        return re.sub(rf'\b({known})[_:](\d*[A-Z][a-z]?)\b', one, text)

    def _formula(self, text):
        """The values above 0 of a formula, as ``(rows, values)``."""
        found = np.asarray(self.expression(text), dtype=float)
        rows = np.flatnonzero(np.isfinite(found) & (found > 0))
        return rows, found[rows]

    def summary(self):
        """Results of each run and isotope in the main window, as ``{(run, isotope): {column: value}}``."""
        if self._summary is None:
            source = self._ds.acquisition
            frame = source.summary() if source is not None else None
            self._summary = {} if frame is None or not len(frame) else {
                (row['run'], row['element']): row for row in frame.to_dict('records')}
        return self._summary

    def members(self, name):
        """The runs or samples that a name stands for.

        Args:
            name (str | None): A sample, a run or a group; None for all.

        Returns:
            list[str]: The samples of a group, the runs of a sample when it has several, else only itself.
        """
        if name is None:
            return self.samples
        if name in self.groups:
            return list(self.groups[name])
        if name in self.samples:
            runs = list(dict.fromkeys(self.run[self.sample == name].tolist()))
            return runs if len(runs) > 1 else [name]
        return [name]

    def group(self, name):
        """Which particles belong to a sample, a run or a group of samples.

        Args:
            name (str | None): Its name; None for all.

        Returns:
            numpy.ndarray: True for each that does.
        """
        if name in self.groups:
            key = 'group', self.groups[name]
            if key not in self._masks:
                self._masks[key] = np.isin(self.sample.astype(str), list(self.groups[name]))
            return self._masks[key]
        if name not in self._masks:
            self._masks[name] = (np.ones(len(self), dtype=bool) if name is None else
                                 self.sample == name if name in self.samples else self.run == name)
        return self._masks[name]

    def with_isotope(self, label):
        """Which particles have counts of an isotope."""
        key = 'has', label
        if key not in self._masks:
            mask = np.zeros(len(self), dtype=bool)
            mask[self.of(('counts', label))[0]] = True
            self._masks[key] = mask
        return self._masks[key]

    def combo(self, text):
        """Which particles are made of exactly the isotopes of a text such as "48Ti + 56Fe" or "Ti+Fe".

        Args:
            text (str): Names of isotopes, or of elements, with "+" between them.

        Returns:
            numpy.ndarray | None: None when there are no such particles.
        """
        if ('combos',) not in self._masks:
            known = {}
            for combo in dict.fromkeys(self._combos.tolist()):
                parts = [part.strip() for part in str(combo).split('+')]
                known[frozenset(parts)] = combo
                known.setdefault(frozenset(re.sub(r'^\d+', '', part) for part in parts), combo)
            self._masks['combos',] = known
        found = self._masks['combos',].get(frozenset(part.strip() for part in flat(text).split('+')))
        return None if found is None else self._combos == found

    def name_in(self, text):
        """The sample, run or group that a text names, such as the entry of a legend.

        Args:
            text (str): The text; a part of a long name is enough when only one has it.

        Returns:
            str | None: The name.
        """
        text = str(text or '').strip()
        if not text or text.startswith('_'):
            return None
        every = list(dict.fromkeys([*self.samples, *self.runs]))
        there = [name for name in every if re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text)]
        if there:
            return max(there, key=len)
        grouped = [name for name in self.groups if re.search(r'(?<!\w)' + re.escape(name) + r'(?!\w)', text)]
        if grouped:
            return max(grouped, key=len)
        part = re.split(r'\s+\(|…|\.\.\.|\n', text)[0].strip()
        having = [name for name in every if len(part) >= 4 and part in name]
        samples = [name for name in having if name in self.samples]
        return having[0] if len(having) == 1 else samples[0] if len(samples) == 1 else None

    def isotopes_in(self, text):
        """The isotopes that a text names, by isotope or by element."""
        text = flat(text)
        found = []
        for label in self.labels:
            symbol = re.sub(r'^\d+', '', label)
            exact = re.search(rf'(?<![\w]){label}(?![a-z0-9])', text)
            if exact or (symbol not in ALSO_WORDS and re.search(rf'(?<![A-Za-z0-9]){symbol}(?![a-z0-9])', text)):
                found.append(label)
        return found


def isotopes_of(column):
    """The isotopes of a column: two for a ratio, none for a formula."""
    return [] if column[0] == EXPRESSION else [part.strip('()') for part in re.split(r'[/+]', column[1]) if part]


def is_ratio(column):
    """Whether a column is a quantity of one isotope divided by that of another."""
    return column[0] != EXPRESSION and '/' in column[1]


def family_of(column):
    """The kind of quantity of a column."""
    return 'ratio' if is_ratio(column) else FAMILIES[column[0]]


def families_in(text):
    """The kinds of quantity that a text names, by their units."""
    text = flat(text)
    return {family for family, look in UNITS if re.search(look, text, re.IGNORECASE)}


def factor_in(text):
    """What values are multiplied with for the unit in a text."""
    return next((factor for look, factor in FACTORS if re.search(look, flat(text))), 1.0)


def pretty(column):
    """A column for the axis of a figure."""
    quantity, label = column
    if quantity == EXPRESSION:
        return re.sub(r'(\w+):(\d*[A-Z][a-z]?)', lambda found: f"{found.group(2)} {found.group(1)}", label)
    if is_ratio(column):
        return re.sub(r'\d+[A-Z][a-z]?', lambda found: named(found.group(0)), label) + f" ({NAMES[quantity].split(' (')[0]} ratio)"
    if quantity == START and label:
        return NAMES[START]
    return NAMES[quantity] if quantity in SINGLE else f"{named(label)} {NAMES[quantity]}"


def columns_in(code, values):
    """The columns that a code can have used, from the names in it.

    Args:
        code (str): The code. It is read, not run.
        values (Values): The data.

    Returns:
        list[tuple[str, str]]: Quantity and isotope. All isotopes when the code names none.
    """
    try:
        texts = [node.value for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Constant) and isinstance(node.value, str)]
        names = [node.attr for node in ast.walk(ast.parse(code)) if isinstance(node, ast.Attribute)]
    except (SyntaxError, ValueError):
        texts, names = re.findall(r'[\'"]([^\'"\n]*)[\'"]', code), []
    quantities, isotopes, columns = [], [], []
    for text in [*texts, *names]:
        text = text.strip()
        if text in SINGLE:
            columns.append((text, ''))
            continue
        known = re.fullmatch(r'(\w+?)_(\d+[A-Z][a-z]?)?', text)
        if known and known.group(1) in QUANTITIES:
            quantities.append(known.group(1))
            isotopes += [known.group(2)] if known.group(2) in values.labels else []
            continue
        try:
            quantities.append(resolve_quantity(text))
        except (KeyError, ValueError):
            if len(text) <= 60:
                isotopes += [label for part in re.split(r'\s*[+,/]\s*', text)
                             for label in values.labels if part and part in (label, re.sub(r'^\d+', '', label))]
    quantities = list(dict.fromkeys(quantities)) or ['mass_fg']
    isotopes = list(dict.fromkeys(isotopes)) or values.labels
    return [(quantity, label) for quantity in quantities for label in isotopes] + list(dict.fromkeys(columns))
