"""What the app does to a table of particles, done to one dictionary at a time.

The app worked this way before its particles were in tables. The tests compare
the tables with these functions, which are slow and simple.
"""
from __future__ import annotations

import math

from core.calibration.amounts import AMOUNT_FIELDS
from core.model import GROUPED_FIELDS, RAW_KEY
from core.model.grouping import CALCULATED_FIELDS, REPRESENTATIVE_FIELDS
from results import classifier_view as cv
from tools import particle_classifier_relabel as classifier
from utils.unit import PARTICLE_FIELDS, TOTAL_FIELDS


def values(particles, field, raw=False):
    """``{isotope: value}`` of each particle, with *raw* the isotopes behind a group."""
    return [(p[RAW_KEY] if raw and field in p.get(RAW_KEY, {}) else p).get(field) or {}
            for p in particles]


def regrouped(particles, names):
    """Particles under other sample names; the first one they had is kept."""
    out = []
    for p, name in zip(particles, names, strict=True):
        old = p.get("source_sample")
        p = dict(p)
        if old != name:
            if old:
                p.setdefault("original_sample", old)
            p["source_sample"] = name
        out.append(p)
    return out


def keep_isotopes(particles, labels, above_zero=False):
    """Particles with only some isotopes, without those left with no element."""
    fields = ("elements", *PARTICLE_FIELDS)
    out = []
    for p in particles:
        kept = {k: {e: v for e, v in held.items() if e in labels and (v > 0 or not above_zero)}
                if k in fields and k != "mass_fg" else held for k, held in p.items()}
        if kept.get("elements"):
            out.append(kept)
    return out


def in_units(particle, units):
    """A particle with its masses, moles and diameters in other units."""
    out = dict(particle)
    for field, kind in PARTICLE_FIELDS.items():
        if field in particle:
            out[field] = {k: v * units.factor(kind) for k, v in particle[field].items()}
    if RAW_KEY in particle:
        out[RAW_KEY] = in_units(particle[RAW_KEY], units)
    if "totals" in particle:
        out["totals"] = {k: v * units.factor(TOTAL_FIELDS[k]) if k in TOTAL_FIELDS else v
                         for k, v in particle["totals"].items()}
    return out


def _relabeled(particle, group, index):
    """One particle as one group sees it."""
    out = {**particle, classifier.BUCKET_KEY: group.label, classifier.SRC_INDEX_KEY: index,
           RAW_KEY: {k: particle[k] for k in GROUPED_FIELDS if k in particle}}
    if group.label is None:
        return out
    out[classifier.MATCH_ISOTOPES_KEY] = group.isotopes
    for key in GROUPED_FIELDS:
        if key in CALCULATED_FIELDS and not group.keep_calculated:
            out.pop(key, None)
        elif key in particle:
            order = particle["elements"] if key in REPRESENTATIVE_FIELDS else particle[key]
            mine = [particle[key][e] for e in order if e in particle[key] and e in group.isotopes]
            if mine:
                out[key] = {group.label: mine[0] if key in REPRESENTATIVE_FIELDS else sum(mine)}
    return out


def classified(particles, definitions, overlap, unmatched, policies):
    """What the Particle Classifier makes of one sample's particles."""
    out = []
    for i, p in enumerate(particles):
        held = tuple(p.get("elements") or {})
        matched = classifier.classify_particle(p, definitions, overlap)
        groups, = classifier._groups_per_set([held], [matched], definitions, {}, unmatched, policies)
        out += [_relabeled(p, group, i) for group in groups]
    return out


def group_rows(particles, field, scope, denominator):
    """The values of each classifier group, isotope by isotope."""
    groups = {}
    for p in particles:
        label = cv.bucket_of(p)
        if label is None:
            continue
        entry = groups.setdefault(label, [0, []])
        entry[0] += 1
        if field in p[RAW_KEY] and label not in (p.get(field) or {}):
            continue
        shown = cv.scope_isotopes(p, scope)
        entry[1].append({e: v for e, v in cv.composition(p, field, collapsed=False).items()
                         if e in shown})
    out = {}
    for label, (count, members) in groups.items():
        total = {}
        for member in members:
            for e, v in member.items():
                total.setdefault(e, [])
                if denominator == cv.DENOMINATOR_DETECTED_ONLY:
                    total[e].append(v)
        if denominator != cv.DENOMINATOR_DETECTED_ONLY:
            total = {e: [member.get(e, 0.0) for member in members] for e in total}
        out[label] = {"particle_count": count, "total_values": total}
    return out


def _sphere(mass, density):
    """Diameter in nm of a sphere, 0 when the density is not known."""
    return (6 * (mass * 1e-15) / (math.pi * density)) ** (1 / 3) * 1e7 if density else 0.0


def with_amounts(particles, factors):
    """Particles with their mass, moles, diameter, sums and shares."""
    out = []
    for p in particles:
        found = {k: dict(p.get(k) or {}) for k in (
            *AMOUNT_FIELDS, "mass_fractions_used", "densities_used", "molar_masses")}
        sums = dict.fromkeys(("element_mass_fg", "element_moles_fmol", "particle_mass_fg",
                              "particle_moles_fmol"), 0.0)
        for label, counts in p["elements"].items():
            f = factors.get(label)
            if f is None or not counts > 0:
                continue
            new = dict.fromkeys(AMOUNT_FIELDS, 0.0)
            if f.calibrated:
                mass = counts / f.counts_per_fg
                whole = mass / f.mass_fraction
                size = _sphere(mass, f.element_density)
                new = {"element_mass_fg": mass, "element_moles_fmol": mass / f.atomic_mass,
                       "particle_mass_fg": whole, "mass_fg": whole,
                       "particle_moles_fmol": whole / f.molecular_weight
                       if f.molecular_weight else mass / f.atomic_mass,
                       "element_diameter_nm": size,
                       "particle_diameter_nm": _sphere(whole, f.compound_density) or size}
            new.update(mass_fractions_used=f.mass_fraction, molar_masses=f.atomic_mass,
                       densities_used=f.densities)
            for name, value in new.items():
                found[name][label] = value
            for name in sums:
                sums[name] += new[name]
        made = {**p, **found, "totals": {"total_" + k: v for k, v in sums.items()}}
        if sums["element_mass_fg"] > 0:
            for name, of in (("mass_percentages", "element_mass_fg"),
                             ("mole_percentages", "element_moles_fmol")):
                made[name] = {e: made[of][e] / sums[of] * 100 for e in p["elements"]
                              if e in made[of]}
        out.append(made)
    return out
