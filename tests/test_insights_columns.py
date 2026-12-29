"""The columns of Insights hold only what was detected, and give the same values as full ones."""
from __future__ import annotations

import numpy as np
import pytest

from core.model import ParticleTable
from results.insights import columns as columns_module
from results.insights.context import AnalysisContext, _build_matrix
from results.insights.searches.comparison import group_rates, sample_hits
from results.insights.scope import AnalysisScope

ISOTOPES = ["27Al", "28Si", "48Ti", "56Fe", "208Pb"]


@pytest.fixture
def context():
    rng = np.random.default_rng(5)
    rows, sample = [], []
    for place in range(400):
        counts = {name: float(rng.lognormal(3, 1)) for name in rng.choice(ISOTOPES[:4], rng.integers(1, 4), False)}
        if place >= 300 and place % 5 == 0:
            counts["208Pb"] = 7.0
        rows.append({"elements": counts, "element_mass_fg": {name: value / 10 for name, value in counts.items()},
                     "start_time": float(place)})
        sample.append(place // 100)
    table = ParticleTable.from_dicts(rows)
    matrix, detected = _build_matrix(table)
    names = ("S0", "S1", "S2", "S3")
    scope = AnalysisScope(sample_names=names, origin="all", counts=(100,) * 4)
    return rows, AnalysisContext(scope=scope, particles=table, matrix=matrix, det_mask=detected,
                                 det_counts={name: matrix.held(name) for name in matrix},
                                 sample_idx=np.array(sample))


def expected(rows, isotope, field="elements"):
    return np.array([row[field].get(isotope, 0.0) for row in rows])


def test_full_columns(context):
    rows, ctx = context
    for isotope in ISOTOPES:
        np.testing.assert_array_equal(ctx.matrix[isotope], expected(rows, isotope))
        np.testing.assert_array_equal(ctx.det_mask[isotope], expected(rows, isotope) > 0)
        assert ctx.det_counts[isotope] == (expected(rows, isotope) > 0).sum()


@pytest.mark.parametrize("field", ["elements", "element_mass_fg"])
def test_a_part_is_the_same_as_its_own_particles(context, field):
    rows, ctx = context
    mask = ctx.sample_idx >= 2
    part = ctx.subset(mask, "late")
    mine = [row for row, kept in zip(rows, mask) if kept]
    own, _ = _build_matrix(ParticleTable.from_dicts(mine), field)
    matrix, detected = part.matrix_for(field)
    assert part.n == len(mine) == len(part.particles)
    if field != "elements":
        assert list(matrix) == list(own)
    for isotope in own:
        np.testing.assert_array_equal(matrix[isotope], own[isotope])
        np.testing.assert_array_equal(detected[isotope], own[isotope] > 0)
    first = ctx.subset(ctx.sample_idx == 0)
    assert "208Pb" not in first.matrix and first.matrix.get("208Pb") is None


def test_few_full_columns_are_kept(context, monkeypatch):
    _, ctx = context
    monkeypatch.setattr(columns_module, "MOST_IN_FULL", 2 * 400 * 8)
    for isotope in ctx.matrix:
        ctx.matrix[isotope]
    assert len(ctx.matrix._full) == 2
    ctx.matrix_for("element_mass_fg")
    ctx.forget()
    assert not ctx.matrix._full and ctx.unit_matrices
    ctx.forget(everything=True)
    assert not ctx.unit_matrices


def test_the_rates_of_a_group(context):
    rows, ctx = context
    mask = ctx.det_mask["56Fe"]
    mean, spread, hits, size = group_rates(ctx, sample_hits(ctx, mask), [1, 3])
    one, other = mask[100:200].mean(), mask[300:].mean()
    assert mean == pytest.approx((one + other) / 2) and spread == pytest.approx(abs(one - other))
    assert (hits, size) == (mask[100:200].sum() + mask[300:].sum(), 200)
