"""The Particle Filter gives the same particles from dictionaries and from a table."""

import copy

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results import filter_rules as rules
from results import particle_reader as reader
from tools import particle_filter as pf

LABELS = ["56Fe", "48Ti", "208Pb"]
MASS = "total_particle_mass_fg"
STORES = [list, ParticleTable.from_dicts]


@pytest.fixture(autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def particles(sample, count=60, seed=0):
    """Particles with one to three isotopes, some of them unusual."""
    rng = np.random.default_rng(seed)
    out = []
    for i in range(count):
        held = [label for label in LABELS if rng.random() < 0.6] or LABELS[:1]
        counts = {label: float(rng.integers(1, 100)) for label in held}
        out.append({"start_time": float(i), "elements": counts,
                    "element_mass_fg": {k: v / 50 for k, v in counts.items()},
                    "totals": {MASS: sum(counts.values()) / 50},
                    "source_sample": sample})
    out[0]["elements"][LABELS[0]] = 0.0
    out[1]["element_mass_fg"] = {}
    out[2]["totals"] = {}
    out[3]["original_sample"] = "first"
    del out[4]["source_sample"]
    out[5]["element_mass_fg"] = {k: float("nan") for k in out[5]["elements"]}
    del out[6]["totals"]
    return out


def single(name, store, seed=0):
    """What a Single Sample node sends."""
    return {"type": "sample_data", "sample_name": name,
            "particle_data": store(particles(name, seed=seed)), "data": {},
            "selected_isotopes": [{"label": k, "symbol": k[2:], "mass": 1} for k in LABELS],
            "concentration_meta": {name: {"volume_ml": 1.0, "dilution_factor": 1.0}},
            "parent_window": None}


def multi(names, store):
    """What a Multi-Sample node sends."""
    joined = [p for i, n in enumerate(names) for p in particles(n, seed=i)]
    return {"type": "multiple_sample_data", "sample_names": list(names),
            "particle_data": store(joined), "data": {n: {} for n in names},
            "selected_isotopes": [{"label": k} for k in LABELS],
            "concentration_meta": {}, "parent_window": None}


def config(mode="AND", labels=LABELS[:2], **limits):
    """A filter on composition, with optional limits per isotope."""
    out = pf.default_filter_config()
    out["composition"].update(enabled=True, mode=mode,
                              isotopes=[{"label": k} for k in labels])
    out["threshold"].update(enabled=bool(limits), **limits)
    return out


def plain(held):
    """The particles as dictionaries, with NaN written as text so it equals itself."""
    def readable(value):
        if isinstance(value, dict):
            return {k: readable(v) for k, v in value.items()}
        return "nan" if value != value else value

    return [readable(p) for p in
            (held.to_dicts() if isinstance(held, ParticleTable) else held)]


def send(upstreams, filters, **settings):
    """What the filter node sends, with its particles as dictionaries."""
    node = pf.ParticleFilterNode()
    node._pull_upstream_all = lambda: upstreams
    node.sample_filters = filters
    for name, value in settings.items():
        setattr(node, name, value)
    out = node._get_output_data_impl()
    held = out["particle_data"]
    kind = type(held)
    return kind, {**out, "particle_data": plain(held)}


@pytest.mark.parametrize("mode", ["AND", "OR", "EXACT", "NOT(AND)", "NOT(OR)", "NOT(EXACT)"])
@pytest.mark.parametrize("limits", [
    {}, {"unit": "elements", "values": {"56Fe": 40}},
    {"unit": "element_mass_fg", "values": {"56Fe": 0.5, "48Ti": 1.0}}])
def test_rules_agree_with_a_particle_by_particle_check(mode, limits):
    held = particles("A")
    cfg = config(mode, **limits)
    unit, values = limits.get("unit", "elements"), limits.get("values", {})

    def expected(p):
        found = {k for k, v in p["elements"].items() if v > 0 and not (
            values.get(k) and not p[unit].get(k, 0) >= values[k])}
        wanted = set(LABELS[:2])
        base = {"AND": wanted <= found, "OR": bool(wanted & found),
                "EXACT": wanted == found}[mode.removeprefix("NOT(").rstrip(")")]
        return base != mode.startswith("NOT")

    for store in STORES:
        rows, stale = pf.passing_rows({"particles": store(held)}, cfg)
        assert rows.tolist() == [expected(p) for p in held]
        assert stale == set()


@pytest.mark.parametrize("field, expected", [
    ({"expr": "at_least", "min": 1.0}, lambda v: v is not None and v >= 1.0),
    ({"expr": "at_most", "max": 1.0}, lambda v: v is not None and v <= 1.0),
    ({"expr": "between", "min": 1.0, "max": 2.0}, lambda v: v is not None and 1.0 <= v <= 2.0)])
def test_a_particle_without_a_known_mass_never_passes_a_mass_range(field, expected):
    held = particles("A")
    for store in STORES:
        rows = rules.passing(store(held), set(), "AND", ranges={"mass": dict(field, enabled=True)})
        assert rows.tolist() == [expected(p.get("totals", {}).get(MASS)) for p in held]


def test_a_known_mass_of_zero_is_not_a_missing_one():
    held = [{"elements": {"56Fe": 1.0}, "totals": {MASS: 0.0}}, {"elements": {"56Fe": 1.0}}]
    for store in STORES:
        rows = rules.passing(store(held), set(), "AND",
                             ranges={"mass": {"enabled": True, "expr": "at_most", "max": 1.0}})
        assert rows.tolist() == [True, False]


@pytest.mark.parametrize("make, settings", [
    (lambda s: [single("A", s)], {}),
    (lambda s: [multi("AB", s)], {}),
    (lambda s: [multi("AB", s)], {"selected_sources": ["B"]}),
    (lambda s: [single("A", s), single("B", s, 1)], {}),
    (lambda s: [single("A", s), single("A", s)], {"merge_singles": False}),
    (lambda s: [single("A", s), single("B", s, 1), single("C", s, 2)],
     {"merge_singles": False, "sample_groups": {"A": "G", "C": "G"}})])
@pytest.mark.parametrize("active", [False, True])
def test_node_sends_the_same_particles(make, settings, active):
    filters = {n: config("OR", values={"56Fe": 20}) for n in "ABC"} if active else {}
    kind, from_dicts = send(make(list), copy.deepcopy(filters), **settings)
    assert kind is list
    kind, from_table = send(make(ParticleTable.from_dicts), copy.deepcopy(filters), **settings)
    assert kind is ParticleTable
    assert from_dicts["particle_data"]
    assert from_table == from_dicts
    assert all("(filt x1)" in p["source_sample"] for p in from_dicts["particle_data"]
               if p.get("source_sample"))


def test_upstream_particles_do_not_change():
    held = single("A", list)
    before = plain(copy.deepcopy(held["particle_data"]))
    send([held], {"A": config()})
    send([held, single("B", list)], {})
    assert plain(held["particle_data"]) == before


def test_regrouped_keeps_the_first_name():
    held = particles("A")
    table = ParticleTable.from_dicts(held)
    names = ["New" if i % 2 else p.get("source_sample") for i, p in enumerate(held)]
    from_dicts = reader.regrouped(held, names)
    assert plain(reader.regrouped(table, names)) == plain(from_dicts)
    assert from_dicts[3]["original_sample"] == "first"
    assert from_dicts[1]["original_sample"] == "A"
    assert "source_sample" not in from_dicts[4]
    assert table.regrouped(table.values("source_sample")) is table


def test_build_multi_sample_dict_from_tables():
    made = [pf.build_multi_sample_dict(pf.normalize_sources(
        [single("A", store), single("A", store)])) for store in STORES]
    assert isinstance(made[1]["particle_data"], ParticleTable)
    assert plain(made[1]["particle_data"]) == plain(made[0]["particle_data"])
    assert made[0]["sample_names"] == ["A", "A (2)"]


def test_dialog_preview_counts_the_same():
    texts = []
    for store in STORES:
        dialog = pf.ParticleFilterDialog(
            None, [single("A", store), single("B", store, 1)],
            {"A": config("OR", values={"56Fe": 20})}, merge_singles=False)
        texts.append(dialog._preview.text())
        dialog.deleteLater()
    assert texts[0] == texts[1]
    assert "particles pass" in texts[0]
