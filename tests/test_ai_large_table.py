"""The table of the AI for many particles gives the same answers as the usual one."""
from __future__ import annotations

import warnings

import numpy as np
import pandas as pd
import pytest

from core.model import ParticleTable
from results.ai import data
from results.ai.large_table import LargeTable

ISOTOPES = [f"{40 + place}X" for place in range(70)] + ["48Ti", "56Fe"]


@pytest.fixture(scope="module")
def particles():
    rng = np.random.default_rng(3)
    rows = []
    for place in range(1500):
        held = {"48Ti", *rng.choice(ISOTOPES, 2)} if place % 2 else {"56Fe", str(rng.choice(ISOTOPES))}
        counts = {name: float(rng.lognormal(3, 1)) for name in sorted(held)}
        mass = {name: value / 10 for name, value in counts.items()}
        rows.append({"elements": counts, "element_mass_fg": mass, "element_moles_fmol": mass, "mass_fg": mass,
                     "element_diameter_nm": {name: value ** (1 / 3) * 50 for name, value in mass.items()},
                     "particle_mass_fg": mass, "start_time": place * 0.01, "end_time": place * 0.01 + 0.001,
                     "source_sample": "AB"[place % 3 == 0]})
    return ParticleTable.from_dicts(rows)


@pytest.fixture(scope="module")
def tables(particles):
    usual = data.particle_frame(particles)
    before, data.LARGE = data.LARGE, 0
    try:
        large = data.particle_frame(particles)
    finally:
        data.LARGE = before
    return usual, large


TI, FE, D = "mass_fg_48Ti", "mass_fg_56Fe", "diameter_nm_48Ti"
QUESTIONS = {
    "columns": lambda df: list(df.columns),
    "length": lambda df: len(df),
    "shape": lambda df: df.shape,
    "median": lambda df: df[TI].median(),
    "quantiles": lambda df: df[TI].quantile([0.1, 0.5, 0.9]),
    "describe": lambda df: df[TI].describe(),
    "attribute": lambda df: df.mass_fg_48Ti.mean(),
    "dropna": lambda df: df[TI].dropna(),
    "dropna subset": lambda df: len(df.dropna(subset=[TI, FE])),
    "numpy": lambda df: np.log10(df[TI].to_numpy()),
    "log": lambda df: np.log10(df[TI]).mean(),
    "mask": lambda df: df[df[TI] > 2][D].mean(),
    "mask of two": lambda df: df[(df[TI] > 2) & (df["sample"] == "A")][D],
    "loc": lambda df: df.loc[df["sample"] == "B", TI].std(),
    "loc columns": lambda df: df.loc[df["n_elements"] > 1, [TI, FE]].mean(),
    "iloc": lambda df: df.iloc[:5][TI],
    "head": lambda df: df[["sample", TI]].head(),
    "groups": lambda df: df.groupby("sample")[TI].median(),
    "groups agg": lambda df: df.groupby("sample")[TI].agg(["mean", "std", "count"]),
    "groups of columns": lambda df: df.groupby("sample")[[TI, FE]].mean(),
    "groups named": lambda df: df.groupby("sample").agg(m=(TI, "median"), n=(TI, "count")),
    "groups dictionary": lambda df: df.groupby("sample").agg({TI: "median", FE: "max"}),
    "groups size": lambda df: df.groupby("sample").size(),
    "groups loop": lambda df: {name: part[TI].sum() for name, part in df.groupby("sample")},
    "groups apply": lambda df: df.groupby("sample")[TI].apply(lambda x: x.dropna().max()),
    "groups of two": lambda df: df.groupby(["sample", "n_elements"])[TI].mean(),
    "groups get": lambda df: df.groupby("sample").get_group("A")[TI].sum(),
    "groups transform": lambda df: df.groupby("sample")[TI].transform("mean"),
    "groups quantile": lambda df: df.groupby("sample")[TI].quantile(0.9),
    "count": lambda df: df[[c for c in df.columns if c.startswith("counts_")]].notna().sum(),
    "count all": lambda df: df.notna().sum(),
    "filter": lambda df: df.filter(like="mass_fg_4").sum(),
    "correlation": lambda df: df[[TI, FE, D]].corr(),
    "corr of two": lambda df: df[TI].corr(df[D]),
    "ratio": lambda df: (df[TI] / df[D]).median(),
    "fillna": lambda df: df[TI].fillna(0).sum(),
    "fillna columns": lambda df: df[[TI, FE]].fillna(0).sum(axis=1),
    "sort": lambda df: df.sort_values(TI, ascending=False)[TI].head(3),
    "nlargest": lambda df: df.nlargest(4, TI)[["sample", TI]],
    "query": lambda df: df.query(f"`{TI}` > 3")[TI].mean(),
    "new column": lambda df: df.assign(r=df[TI] / df[D])["r"].mean(),
    "copy": lambda df: df.copy()[TI].sum(),
    "value counts": lambda df: df["combo"].value_counts().head(5),
    "pivot": lambda df: df.pivot_table(index="sample", values=TI, aggfunc="median"),
    "melt": lambda df: df[["sample", TI, FE]].melt(id_vars="sample")["value"].sum(),
    "cut": lambda df: pd.cut(df[TI], [0, 1, 2, 5, 1000]).value_counts(),
    "isna": lambda df: df[TI].isna().sum(),
    "where": lambda df: np.where(df[TI] > 1, 1, 0).sum(),
    "histogram": lambda df: np.histogram(df[TI].dropna(), bins=10)[0],
    "max of rows": lambda df: df[[TI, FE]].max(axis=1),
    "mean of numbers": lambda df: df.mean(numeric_only=True),
    "select": lambda df: df.select_dtypes("number").shape[1] > 100,
}


@pytest.mark.parametrize("question", QUESTIONS)
def test_the_same_answer(tables, question):
    usual, large = tables
    assert isinstance(large, LargeTable) and not isinstance(usual, LargeTable)
    with warnings.catch_warnings():
        warnings.simplefilter("ignore")
        expected, got = QUESTIONS[question](usual), QUESTIONS[question](large)
    if isinstance(expected, pd.Series):
        pd.testing.assert_series_equal(pd.Series(got).astype(expected.dtype), expected)
    elif isinstance(expected, pd.DataFrame):
        pd.testing.assert_frame_equal(pd.DataFrame(got), expected, check_dtype=False)
    elif isinstance(expected, dict):
        assert got == pytest.approx(expected)
    elif isinstance(expected, np.ndarray):
        np.testing.assert_allclose(got, expected)
    elif isinstance(expected, float):
        assert got == pytest.approx(expected)
    else:
        assert got == expected


def test_a_new_column_can_be_added(tables):
    large = tables[1].copy()
    large["ratio"] = large[TI] / large[D]
    large.loc[large[TI] > 3, "ratio"] = 0
    assert large["ratio"].notna().sum() == tables[0][TI].notna().sum()


def test_it_needs_much_less_memory(tables):
    usual, large = (table.memory_usage(deep=False).sum() for table in tables)
    assert large < usual / 3


def test_a_usual_project_keeps_the_usual_table(particles):
    assert type(data.particle_frame(particles)) is pd.DataFrame
