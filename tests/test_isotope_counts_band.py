"""Isotope ratios from counts, mass-bias references from co-detected counts, and the counting band."""

from __future__ import annotations

import types

import numpy as np
import pytest

from results.figure_builder.core.isotopes import (
    counting_envelope, counts_for_isotope_ratios, is_count_ratio, particle_sigma, same_element)
from results.figures.isotope_ratio.correction import measured_elsewhere
from results.figures.isotope_ratio.data import ratios_of

TRUE = 1.15
SENS = {"206Pb": 30.0, "207Pb": 30.0 / 1.093 * 0.9}


def particles(n=600, seed=2, sample="S", tl=None):
    """Pb particles in counts and in fg, each isotope with its own counts-per-fg slope."""
    rng = np.random.default_rng(seed)
    out = []
    for _ in range(n):
        lam = rng.lognormal(np.log(250), 0.6)
        c = {"206Pb": float(rng.poisson(lam * TRUE)) + 1, "207Pb": float(rng.poisson(lam)) + 1}
        if tl is not None:
            t = rng.lognormal(np.log(150), 0.3)
            c["205Tl"], c["203Tl"] = t * tl, t
        out.append({"elements": c,
                    "element_mass_fg": {k: v / SENS.get(k, 10.0) for k, v in c.items()},
                    "source_sample": sample, "original_sample": sample})
    return out


def test_same_element_and_count_ratio_rules():
    """Isotopes of one element are recognised; only ratios read in counts count as count ratios."""
    assert same_element("206Pb", "207Pb") and not same_element("28Si", "24Mg")
    assert is_count_ratio("206Pb / 207Pb") and is_count_ratio("counts:206Pb / counts:207Pb")
    assert not is_count_ratio("mass:206Pb / mass:207Pb")
    assert is_count_ratio("(206Pb / 207Pb) * mb_ab12_206Pb207Pb")


def test_figure_in_mass_reads_isotope_ratios_in_counts_and_keeps_x():
    """In mass, 206Pb/207Pb is rewritten to counts; X and element ratios stay in mass."""
    from results.figure_builder.core.expressions import ParticleTable, evaluate
    table = ParticleTable.from_input({"type": "sample_data", "sample_name": "S",
                                      "particle_data": particles()}, "Element Mass (fg)")
    panel = {"x": "207Pb", "y": "206Pb / 207Pb", "value": "28Si / 24Mg"}
    out = counts_for_isotope_ratios(panel, table)
    assert out["y"] == "counts:206Pb / counts:207Pb"
    assert out["x"] == "207Pb" and out["value"] == "28Si / 24Mg"
    y = evaluate(out["y"], table)
    assert np.median(y) == pytest.approx(TRUE, rel=0.03)
    mass_ratio = evaluate("206Pb / 207Pb", table)
    assert np.median(mass_ratio) != pytest.approx(TRUE, rel=0.03)
    assert counts_for_isotope_ratios({"y": "mass:206Pb / mass:207Pb"}, table)["y"] == \
        "mass:206Pb / mass:207Pb"


def test_envelope_is_the_same_on_counts_and_on_mass_axes():
    """With X proportional to N, the band along mass equals the band along counts, point for point."""
    rng = np.random.default_rng(0)
    n = rng.lognormal(np.log(300), 0.8, 2000)
    sens = 25.0
    xs_c, lo_c, hi_c = counting_envelope(n, n, TRUE, 2.0)
    xs_m, lo_m, hi_m = counting_envelope(n / sens, n, TRUE, 2.0)
    assert np.allclose(xs_m * sens, xs_c, rtol=1e-6)
    assert np.allclose(hi_m, hi_c, rtol=0.02)
    assert np.allclose(lo_m, lo_c, rtol=0.02, atol=1e-3)
    assert np.allclose(particle_sigma([100.0], TRUE), np.sqrt(TRUE * (1 + TRUE) / 100.0))


def test_figure_builder_band_works_with_mass_on_x():
    """A Figure Builder scatter in mass keeps the band and finds about 95% inside ±2σ."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure
    from results.figure_builder.core.engine import render
    from results.figure_builder.core.expressions import ParticleTable
    from results.figure_builder.core.spec import default_spec, make_panel, normalise_spec
    table = ParticleTable.from_input({"type": "sample_data", "sample_name": "S",
                                      "particle_data": particles(1500)}, "Element Mass (fg)")
    spec = default_spec()
    spec["panels"] = [make_panel(rect=[0, 0, 1, 1], kind="scatter", x="207Pb", y="206Pb / 207Pb",
                                 poisson_band=2.0)]
    fig = Figure()
    FigureCanvasAgg(fig)
    rep = render(fig, normalise_spec(spec), table)
    assert not rep.errors
    line = next(l for l in rep.stats if "counting-statistics band" in l and "inside" in l)
    share = float(line.split("; ")[1].split("%")[0])
    assert 90 <= share <= 99
    assert float(line.split("mean ratio ")[1].split(";")[0]) == pytest.approx(TRUE, rel=0.03)


def test_mass_bias_is_not_applied_to_a_mass_ratio():
    """A mass ratio is left uncorrected, with the reason in the notes."""
    from types import SimpleNamespace
    from results.figure_builder.core import massbias as mb
    from results.figure_builder.core.expressions import ParticleTable
    from results.figure_builder.core.spec import make_panel
    table = ParticleTable.from_input({"type": "sample_data", "sample_name": "S",
                                      "particle_data": particles()}, "Element Mass (fg)")
    report = SimpleNamespace(stats=[])
    p = make_panel(kind="scatter", x="207Pb", y="mass:206Pb / mass:207Pb", mb_method="exponential",
                   mb_source="manual", mb_ref="205Tl / 203Tl", mb_certified="2.3871",
                   mb_measured_mode="value", mb_measured="2.33")
    out = mb.prepare(p, table, report)
    assert out["y"] == "mass:206Pb / mass:207Pb"
    assert any("applies to a ratio of counts" in l for l in report.stats)


def table(parts):
    """The particles as the canvas hands them over."""
    from core.model import ParticleTable
    return ParticleTable.from_dicts(parts)


def test_node_ratio_is_from_counts_in_mass_mode():
    """With mass on X, the node's ratio is the count ratio and X is the mass."""
    parts = particles()
    found = ratios_of(table(parts), {"element1": "206Pb", "element2": "207Pb",
                                     "data_type_display": "Element Mass (fg)"})
    assert np.median(found.ratio) == pytest.approx(TRUE, rel=0.03)
    assert found.mean == pytest.approx(np.mean([p["elements"]["206Pb"] / p["elements"]["207Pb"] for p in parts]))
    assert np.median(found.x) < 50
    assert np.allclose(found.counts / SENS["207Pb"], found.x)


def test_node_per_replicate_reference_uses_co_detected_counts():
    """Two replicates with different Tl: each corrected with its own counts-based reference."""
    from results.figure_builder.core.isotopes import exponential_factor
    parts = particles(500, 1, "R1", tl=2.33) + particles(500, 2, "R2", tl=2.352)
    for p in parts:
        p["source_sample"] = "Pooled"
    cfg = {"element1": "206Pb", "element2": "207Pb", "data_type_display": "Element Mass (fg)",
           "correction_method": "Exponential Law (instrumental mass fractionation)",
           "ref_isotope_num": "205Tl", "ref_isotope_den": "203Tl", "ref_certified_ratio": 2.3871,
           "ref_measured_ratio": 2.3}
    found = ratios_of(table(parts), cfg)
    k1 = exponential_factor("206Pb", "207Pb", "205Tl", "203Tl", 2.3871, 2.33)
    k2 = exponential_factor("206Pb", "207Pb", "205Tl", "203Tl", 2.3871, 2.352)
    assert np.allclose(np.unique(np.round(found.factor, 8)), sorted([round(k1, 8), round(k2, 8)]))


def test_node_reference_of_a_dissolved_standard():
    """Without particles of the reference, the mean signals of the sample give the ratio."""
    window = types.SimpleNamespace(sample_particle_data={}, data_by_sample={
        "S": {"205Tl": np.full(4, 7.0), "203Tl": np.full(4, 3.0)}, "T": {"205Tl": np.ones(4)}})
    assert measured_elsewhere("S", "205Tl", "203Tl", [window]) == pytest.approx(7 / 3)
    assert measured_elsewhere("S [W1]", "205Tl", "203Tl", [window]) == pytest.approx(7 / 3)
    assert measured_elsewhere("T", "205Tl", "203Tl", [window]) is None


def test_node_log_x_keeps_all_values_aligned():
    """With log X, particles without a place there are left out of every array."""
    parts = particles(300)
    for p in parts[:5]:
        p["elements"]["207Pb"] = 0.0
    for p in parts[5:9]:
        p["element_mass_fg"]["207Pb"] = 0.0
    found = ratios_of(table(parts), {"element1": "206Pb", "element2": "207Pb", "log_x": True,
                                     "data_type_display": "Element Mass (fg)"})
    assert len(found.x) == len(found.ratio) == len(found.counts) == len(found.rows) == 291
    assert found.rows.min() == 9
