"""The Particle Filter keeps the particles a check of each one would keep."""

import copy

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from core.model import ParticleTable
from results import filter_rules as rules
from results import particle_reader as reader
from tests import one_by_one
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

    return [readable(p) for p in reader.as_dicts(held)]


def send(upstreams, filters, **settings):
    """What the filter node sends, with its particles as dictionaries."""
    node = pf.ParticleFilterNode()
    node._pull_upstream_all = lambda: upstreams
    node.sample_filters = filters
    for name, value in settings.items():
        setattr(node, name, value)
    out = node._get_output_data_impl()
    return {**out, "particle_data": plain(out["particle_data"])}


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


def passing(name, active, filtered=True):
    """The particles of a sample that hold iron at 20 counts or more, or titanium."""
    return [p for p in particles(name, seed="ABC".index(name)) if not (active and filtered)
            or p["elements"].get("56Fe", 0) >= 20 or p["elements"].get("48Ti", 0) > 0]


@pytest.mark.parametrize("make, settings, expected", [
    ([single, "A"], {}, [("A", "A")]),
    ([multi, "AB"], {}, [("A", "A"), ("B", "B")]),
    ([multi, "AB"], {"selected_sources": ["B"]}, [("B", "B")]),
    ([single, "A", "B"], {}, [("A", "Combined"), ("B", "Combined")]),
    ([single, "A", "A"], {"merge_singles": False}, [("A", "A"), ("A", "A (2)")]),
    ([single, "A", "B", "C"], {"merge_singles": False, "sample_groups": {"A": "G", "C": "G"}},
     [("A", "G"), ("C", "G"), ("B", "B")])])
@pytest.mark.parametrize("active", [False, True])
def test_node_sends_the_particles_that_pass(make, settings, expected, active):
    """In order, under the names shown; only a multi-sample input has particles of no sample."""
    kind, *names = make
    filters = {n: config("OR", values={"56Fe": 20}) for n in "ABC"} if active else {}
    sent = send([kind(n, ParticleTable.from_dicts, *(["ABC".index(n)] if kind is single else []))
                 for n in names], filters, **settings)
    wanted = []
    for name, shown in expected:
        for p in passing(name, active, filtered=shown != "A (2)"):
            unnamed = kind is multi and "source_sample" not in p
            if not unnamed or not (active or settings):
                wanted.append((p["start_time"], p["elements"],
                               None if unnamed else f"{shown} (filt x1)"))
    assert [(p["start_time"], p["elements"], p.get("source_sample"))
            for p in sent["particle_data"]] == wanted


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
    new = plain(reader.regrouped(table, names))
    assert new == plain(one_by_one.regrouped(held, names))
    assert new[3]["original_sample"] == "first" and new[1]["original_sample"] == "A"
    assert "source_sample" not in new[4]
    assert table.regrouped(table.values("source_sample")) is table


def test_build_multi_sample_dict_from_tables():
    made = pf.build_multi_sample_dict(pf.normalize_sources(
        [single("A", ParticleTable.from_dicts), single("A", ParticleTable.from_dicts)]))
    assert made["sample_names"] == ["A", "A (2)"]
    held = particles("A") * 2
    assert plain(made["particle_data"]) == plain(one_by_one.regrouped(
        held, ["A"] * 60 + ["A (2)"] * 60))


def test_dialog_preview_counts_the_particles_that_pass():
    store = ParticleTable.from_dicts
    dialog = pf.ParticleFilterDialog(
        None, [single("A", store), single("B", store, 1)],
        {"A": config("OR", values={"56Fe": 20})}, merge_singles=False)
    text = dialog._preview.text()
    dialog.deleteLater()
    assert "particles pass" in text
    assert str(len(passing("A", True))) in text
