"""Measured legends, checks and the Figure Builder tools behind the explained figures."""

from __future__ import annotations

import zlib

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from results.insights import evidence as ev
from results.insights.figures.context import context_from


@pytest.fixture(scope="module")
def app():
    """A Qt application for off-screen drawing."""
    return QApplication.instance() or QApplication([])


def lead_particles(seed: int, r76: float, name: str, n: int = 400) -> list[dict]:
    """Pb particles with Poisson-like counts, Fe in some of them, and arrival times."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(n):
        p206 = float(rng.lognormal(4.5, 0.6))
        e = {"206Pb": float(rng.poisson(p206)) or 1.0,
             "207Pb": float(rng.poisson(p206 * r76)) or 1.0,
             "208Pb": float(rng.poisson(p206 * 2.1)) or 1.0}
        if rng.random() < 0.5:
            e["56Fe"] = float(rng.lognormal(3, 0.5))
        out.append({"elements": e,
                    "element_mass_fg": {k: v * 0.01 for k, v in e.items()},
                    "element_moles_fmol": {k: v * 0.0001 for k, v in e.items()},
                    "start_time": i * 0.05, "end_time": i * 0.05 + 0.0005,
                    "source_sample": name})
    return out


@pytest.fixture(scope="module")
def pooled():
    """Two replicated materials, A and B, pooled the way a selector pools them."""
    pool = {}
    for g, r in (("A", 0.84), ("B", 0.88)):
        for k in range(3):
            name = f"{g}_{k + 1}"
            pool[name] = lead_particles(zlib.crc32(name.encode()) % 1000, r, name)
    units = [("A", ("A_1", "A_2", "A_3")), ("B", ("B_1", "B_2", "B_3"))]
    return pool, units, ev.table_from(units, pool)


def test_table_keeps_groups_and_replicates(pooled):
    """Pooled particles carry the group as sample and the replicate as original sample."""
    _pool, _units, table = pooled
    assert table.samples() == ["A", "B"]
    assert sorted(set(table.column("replicate").tolist())) == ["A_1", "A_2", "A_3", "B_1", "B_2", "B_3"]


def test_exponential_law_factor():
    """The exponential law reproduces a certified reference ratio."""
    from results.figure_builder.core.isotopes import exponential_factor, split_factor
    k = exponential_factor("205Tl", "203Tl", "205Tl", "203Tl", 2.3871, 2.31)
    assert 2.31 * k == pytest.approx(2.3871)
    assert exponential_factor("207Pb", "206Pb", "205Tl", "203Tl", 1, 1) == pytest.approx(1.0)
    assert split_factor("(207Pb / 206Pb) * 1.0123") == ("207Pb / 206Pb", 1.0123)
    assert split_factor("207Pb / 206Pb") == ("207Pb / 206Pb", 1.0)


def test_isotope_sources_and_their_ratios():
    """Built-in sources give their ratios; a typed source line is read back."""
    from results.figure_builder.core import references as R
    R.set_user(None)
    r76 = R.source_ratio("Average crust (Stacey & Kramers 1975)", "207Pb", "206Pb")
    assert r76 == pytest.approx(15.628 / 18.700)
    name, comp = R.parse_isotope_source("Horne ore: 206Pb=17.0, 207Pb=15.4, 208Pb=36.9")
    assert name == "Horne ore" and comp["207Pb"] == 15.4
    with pytest.raises(ValueError):
        R.parse_isotope_source("no colon here")


def context(pooled, key, elements, bias=None):
    """A figure context over the pooled table."""
    pool, _units, table = pooled
    parts = [p for v in pool.values() for p in v]
    return context_from(parts, {}, table,
                        mass_bias=bias)


def test_replicate_medians_drawn_and_tested(app, pooled):
    """A box panel marks replicate medians and tests on them when asked."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    _pool, _units, table = pooled
    spec = default_spec()
    spec["panels"] = [make_panel(kind="box", value="207Pb / 206Pb", group_by="sample",
                                 filter="206Pb >= 50", rep_medians=True, test="welch",
                                 test_unit="replicates", rect=[0, 0, 1, 1])]
    spec = normalise_spec(spec)
    fig = Figure()
    FigureCanvasAgg(fig)
    report = render(fig, spec, table)
    assert not report.errors
    assert any("one value per replicate" in line for line in report.stats)
    ax = report.artists[spec["panels"][0]["id"]]["ax"]
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert "Replicate medians" in labels


def test_size_grouping_and_marks_in_legend(app, pooled):
    """Size thirds group a panel; the detection-limit line is named in the legend."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    _pool, _units, table = pooled
    spec = default_spec()
    spec["panels"] = [make_panel(kind="histogram", value="mass:56Fe", log_x=True, group_by="size",
                                 dl_value="0.2", dl_label="MDL", marks_in_legend=True,
                                 rect=[0, 0, 1, 1])]
    spec = normalise_spec(spec)
    fig = Figure()
    FigureCanvasAgg(fig)
    report = render(fig, spec, table)
    assert not report.errors
    ax = report.artists[spec["panels"][0]["id"]]["ax"]
    labels = [t.get_text() for t in ax.get_legend().get_texts()]
    assert any(t.startswith("Small") for t in labels) and any("MDL" in t for t in labels)
    assert not any(t.get_text().strip().startswith("MDL") for t in ax.texts)


def test_isotope_sources_drawn_on_a_three_isotope_plot(app, pooled):
    """Source points join the legend of a ratio-against-ratio plot."""
    from matplotlib.backends.backend_agg import FigureCanvasAgg
    from matplotlib.figure import Figure

    from results.figure_builder.core.engine import render
    from results.figure_builder.core.spec import (
        default_spec,
        make_panel,
        normalise_spec,
    )
    _pool, _units, table = pooled
    spec = default_spec()
    spec["panels"] = [make_panel(kind="scatter", x="207Pb / 206Pb", y="208Pb / 206Pb",
                                 iso_refs="all", rect=[0, 0, 1, 1])]
    spec = normalise_spec(spec)
    fig = Figure()
    FigureCanvasAgg(fig)
    report = render(fig, spec, table)
    assert not report.errors
    assert sum("Isotope source" in line for line in report.stats) == 2


def test_mass_bias_reference_read_from_an_isotopic_ratio_node():
    """The first exponential-law node with a complete reference is used; others are skipped."""
    from types import SimpleNamespace

    from results.figure_builder.core.massbias import EXPONENTIAL_LAW, node_reference
    off = SimpleNamespace(node_type="isotopic_ratio_plot", config={"correction_method": "None"})
    half = SimpleNamespace(node_type="isotopic_ratio_plot",
                           config={"correction_method": EXPONENTIAL_LAW, "ref_isotope_num": "205Tl",
                                   "ref_isotope_den": "", "ref_certified_ratio": 2.3871,
                                   "ref_measured_ratio": 2.31})
    full = SimpleNamespace(node_type="isotopic_ratio_plot",
                           config={"correction_method": EXPONENTIAL_LAW, "ref_isotope_num": "205Tl",
                                   "ref_isotope_den": "203Tl", "ref_certified_ratio": 2.3871,
                                   "ref_measured_ratio": 2.31})
    other = SimpleNamespace(node_type="histogram_plot", config={})
    assert node_reference(SimpleNamespace(workflow_nodes=[other, off, half])) is None
    ref = node_reference(SimpleNamespace(workflow_nodes=[off, half, full]))
    assert ref == {"ref_num": "205Tl", "ref_den": "203Tl", "certified": 2.3871, "measured": 2.31}
