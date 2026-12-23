"""The Particle Classifier gives the same particles from dictionaries and from a table."""

import pickle
import random

import pytest
from PySide6.QtWidgets import QApplication

from core.model import GROUPED_FIELDS, RAW_KEY, ParticleTable
from results import classifier_view as cv
from results import particle_reader as reader
from results.detected import detected_for_role, labels_for_role
from results.results_heatmap import HeatmapPlotNode
from results.results_matrix import CorrelationMatrixNode
from tools import particle_classifier_relabel as relabel
from tools import particle_classifier_rules as rules
from tools.particle_classifier_node import ParticleClassifierNode
from tools.particle_filter import ParticleFilterNode
from utils.unit import ExportUnits, convert_particle, convert_table

LABELS = ["56Fe", "48Ti", "208Pb", "107Ag"]
STORES = [list, ParticleTable.from_dicts]
RULES = ["56Fe", "48Ti+208Pb", "[56Fe,107Ag]", "!(56Fe)", "{48Ti;208Pb}"]


@pytest.fixture(autouse=True)
def app():
    return QApplication.instance() or QApplication([])


def particles(sample, count=150, seed=0):
    """Particles with none to four isotopes; values add up exactly."""
    r = random.Random(seed)
    out = []
    for i in range(count):
        held = r.sample(LABELS, r.randint(0, 4))
        p = {"start_time": float(i), "source_sample": sample,
             "densities_used": {k: {"element_density": float(k[:-2])} for k in sorted(held)}}
        for field in (*GROUPED_FIELDS, "element_diameter_nm"):
            if field != "densities_used":
                p[field] = {k: r.randint(1, 80) / 8 for k in held}
        if held:
            p["elements"][held[0]] = r.choice([0.0, 12.0])
        if i % 7 == 0:
            del p["particle_mass_fg"]
        out.append(p)
    return out


def classifier(store, overlap="double_count", unmatched="unclassified", policies=None,
               group="G"):
    """A classifier node fed by two samples, and what it sends."""
    held = particles("A") + particles("B", seed=1)
    node = ParticleClassifierNode()
    node._pull_upstream_all = lambda: [{
        "type": "multiple_sample_data", "sample_names": ["A", "B"],
        "particle_data": store(held), "data": {}, "parent_window": None,
        "selected_isotopes": [{"label": k, "symbol": k[-2:], "mass": 1} for k in LABELS]}]
    node.definitions = [
        {"id": f"{s}{i}", "target_sample": s, "expression_text": text, "color": "#111111",
         "match_mode": "partial", "group_name": group if i < 2 else None}
        for s in "AB" for i, text in enumerate(RULES[:4 if s == "A" else 5])]
    node.overlap_mode, node.unmatched_mode = overlap, unmatched
    node.group_pooling_policies = policies or {}
    return node, node.get_output_data()


def plain(held):
    """The particles as dictionaries."""
    return held.to_dicts() if isinstance(held, ParticleTable) else held


@pytest.mark.parametrize("overlap", ["double_count", "priority"])
@pytest.mark.parametrize("unmatched", ["unclassified", "discard", "passthrough"])
@pytest.mark.parametrize("policies", [{}, {"G": "keep"}])
def test_classifier_sends_the_same_particles(overlap, unmatched, policies):
    (_, a), (_, b) = (classifier(s, overlap, unmatched, policies) for s in STORES)
    assert isinstance(b["particle_data"], ParticleTable)
    assert a["particle_data"]
    assert plain(b["particle_data"]) == a["particle_data"]
    assert b["selected_isotopes"] == a["selected_isotopes"]
    assert b["filtered_particles"] == a["filtered_particles"]


def test_counts_shown_in_the_window():
    held = particles("A")
    node, _ = classifier(list)
    defs = node.definitions_for_sample("A")
    for overlap in ("double_count", "priority"):
        expected = {d["id"]: 0 for d in defs}
        unmatched = 0
        for p in held:
            matched = relabel.classify_particle(p, defs, overlap)
            unmatched += not matched
            for d in matched:
                expected[d["id"]] += 1
        for store in STORES:
            assert relabel.count_matches_per_definition(store(held), defs, overlap) == expected
            assert rules.sample_summary(store(held), defs, overlap)[1:] == (unmatched, len(held))
    assert rules.combinations(STORES[0](held)) == rules.combinations(STORES[1](held))
    assert sum(n for _, n in rules.combinations(held)) == sum(bool(p["elements"]) for p in held)


def test_a_group_named_like_one_of_its_isotopes():
    (_, a), (_, b) = (classifier(s, policies={"56Fe": "keep"}, group="56Fe") for s in STORES)
    assert plain(b["particle_data"]) == a["particle_data"]
    table = b["particle_data"]
    assert table.column("elements", "56Fe").tolist() == [
        p["elements"].get("56Fe", 0) for p in a["particle_data"]]


@pytest.mark.parametrize("unmatched", ["unclassified", "passthrough"])
def test_reading_classified_particles(unmatched):
    (_, a), (_, b) = (classifier(s, unmatched=unmatched) for s in STORES)
    held, table = a["particle_data"], b["particle_data"]
    assert plain(cv.dedupe_particles(table)) == cv.dedupe_particles(held)
    assert {k: plain(v) for k, v in cv.particles_by_bucket(table).items()} == \
        cv.particles_by_bucket(held)
    for field in ("elements", "element_mass_fg", "particle_mass_fg", "element_diameter_nm"):
        for raw in (False, True):
            assert reader.isotope_labels(table, field, raw) == \
                reader.isotope_labels(held, field, raw)
            for label in (*LABELS, "G"):
                assert reader.isotope_values(table, field, [label], raw).column(label).tolist() \
                    == reader.isotope_values(held, field, [label], raw).column(label).tolist()
        for scope in (cv.SCOPE_DEFINITION, cv.SCOPE_TOTAL_PARTICLE):
            for role in (cv.ROLE_SERIES, cv.ROLE_OFF):
                assert detected_for_role(table, field, role, scope).by_isotope() == \
                    detected_for_role(held, field, role, scope).by_isotope()
                assert labels_for_role(table, field, role, scope) == \
                    labels_for_role(held, field, role, scope)
            for of in (cv.DENOMINATOR_WHOLE_GROUP, cv.DENOMINATOR_DETECTED_ONLY):
                assert cv.group_composition_rows(table, field, scope, of) == \
                    cv.group_composition_rows(held, field, scope, of)
        for label in (*cv.bucket_labels(a), *LABELS):
            assert cv.mass_sort_key(b, label, field) == cv.mass_sort_key(a, label, field)


def test_a_figure_without_classifier_support_gets_the_original_particles():
    _, sent = classifier(ParticleTable.from_dicts)
    shown = plain(cv.declassified_stream(sent)["particle_data"])
    originals = particles("A") + particles("B", seed=1)
    assert [{k: v for k, v in p.items() if not k.startswith("_")} for p in shown] == originals


@pytest.mark.parametrize("role", ["series", "facet", "encode", "off"])
@pytest.mark.parametrize("node_class", [HeatmapPlotNode, CorrelationMatrixNode])
def test_figures_read_the_same(node_class, role):
    found = []
    for store in STORES:
        node = node_class()
        node.config = dict(node.config, classifier_role=role, min_particles=5)
        node.process_data(classifier(store)[1])
        extract = "extract_panel_data" if role == "facet" else (
            "extract_plot_data" if node_class is HeatmapPlotNode else "extract_matrix_data")
        found.append(getattr(node, extract)())
    assert found[0]
    assert repr(found[1]) == repr(found[0]) or _same(found[0], found[1])


def _same(a, b):
    """Whether two results are equal, with NaN equal to itself."""
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(_same(a[k], b[k]) for k in a)
    if hasattr(a, "tolist"):
        return str(a.tolist()) == str(b.tolist())
    return a == b


def test_filter_after_a_classifier_joins_with_plain_particles():
    out = []
    for store in STORES:
        node = ParticleFilterNode()
        node.merge_singles = False
        upstreams = [classifier(store)[1], {
            "type": "sample_data", "sample_name": "C", "data": {}, "parent_window": None,
            "particle_data": store(particles("C", seed=2)), "selected_isotopes": []}]
        node._pull_upstream_all = lambda given=upstreams: given
        out.append(node._get_output_data_impl()["particle_data"])
    held, table = out
    assert isinstance(table, ParticleTable)
    assert plain(table) == held
    assert sum(RAW_KEY not in p for p in held) == 150
    for label in LABELS:
        assert reader.isotope_values(table, "elements", [label], True).column(label).tolist() == \
            reader.isotope_values(held, "elements", [label], True).column(label).tolist()
    for above_zero in (False, True):
        few = reader.keep_isotopes(table, ["G", "56Fe"], above_zero)
        assert plain(few) == reader.keep_isotopes(held, ["G", "56Fe"], above_zero)


def test_a_table_of_classified_particles_survives_a_round_trip():
    _, sent = classifier(list, unmatched="passthrough")
    table = ParticleTable.from_dicts(sent["particle_data"])
    assert table.raw is not None
    assert table.to_dicts() == sent["particle_data"]
    assert pickle.loads(pickle.dumps(table)).to_dicts() == sent["particle_data"]
    assert table.to_dicts(["elements", RAW_KEY])[0].keys() <= {"elements", RAW_KEY}


def test_units_also_change_the_isotopes_behind_a_group():
    units = ExportUnits(mass_unit="ag")
    (_, a), (_, b) = (classifier(s) for s in STORES)
    held = [convert_particle(p, units) for p in a["particle_data"]]
    table = convert_table(b["particle_data"], units)
    for before, after in zip(a["particle_data"], held):
        assert cv.composition(after, "element_mass_fg") == {
            k: v * units.factor("mass")
            for k, v in cv.composition(before, "element_mass_fg").items()}
    assert table.to_dicts() == held
