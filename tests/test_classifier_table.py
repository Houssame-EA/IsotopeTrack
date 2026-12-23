"""The Particle Classifier does to a table what it does to one particle at a time."""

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
from tests import one_by_one
from tools import particle_classifier_relabel as relabel
from tools import particle_classifier_rules as rules
from tools.particle_classifier_node import ParticleClassifierNode
from tools.particle_filter import ParticleFilterNode
from utils.unit import ExportUnits, convert_table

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


def expected(node):
    """What the classifier should send, worked out one particle at a time."""
    return [p for i, sample in enumerate("AB") for p in one_by_one.classified(
        particles(sample, seed=i), node.definitions_for_sample(sample), node.overlap_mode,
        node.unmatched_mode, node.group_pooling_policies)]


@pytest.mark.parametrize("overlap", ["double_count", "priority"])
@pytest.mark.parametrize("unmatched", ["unclassified", "discard", "passthrough"])
@pytest.mark.parametrize("policies", [{}, {"G": "keep"}])
@pytest.mark.parametrize("store", STORES)
def test_classifier_sends_the_same_particles(overlap, unmatched, policies, store):
    node, sent = classifier(store, overlap, unmatched, policies)
    held = expected(node)
    assert held and sent["particle_data"].to_dicts() == held
    assert sent["filtered_particles"] == len(held)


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
    node, sent = classifier(ParticleTable.from_dicts, policies={"56Fe": "keep"}, group="56Fe")
    table, held = sent["particle_data"], expected(node)
    assert table.to_dicts() == held
    assert table.column("elements", "56Fe").tolist() == [
        p["elements"].get("56Fe", 0) for p in held]


@pytest.mark.parametrize("unmatched", ["unclassified", "passthrough"])
def test_reading_classified_particles(unmatched):
    node, sent = classifier(ParticleTable.from_dicts, unmatched=unmatched)
    table, held = sent["particle_data"], expected(node)
    seen = {}
    for p in held:
        seen.setdefault((p["source_sample"], p[relabel.SRC_INDEX_KEY]), p)
    assert cv.dedupe_particles(table).to_dicts() == list(seen.values())
    buckets = {}
    for p in held:
        buckets.setdefault(p[relabel.BUCKET_KEY], []).append(p)
    assert {k: v.to_dicts() for k, v in cv.particles_by_bucket(table).items()} == buckets
    for field in ("elements", "element_mass_fg", "particle_mass_fg", "element_diameter_nm"):
        for raw in (False, True):
            each = one_by_one.values(held, field, raw)
            assert reader.isotope_labels(table, field, raw) == set().union(*each)
            for label in (*LABELS, "G"):
                assert reader.isotope_values(table, field, [label], raw).column(label).tolist() \
                    == [v.get(label, 0) for v in each]
        for scope in (cv.SCOPE_DEFINITION, cv.SCOPE_TOTAL_PARTICLE):
            for role in (cv.ROLE_SERIES, cv.ROLE_OFF):
                pairs = [pair for p, v in zip(held, one_by_one.values(held, field, True))
                         for pair in (v.items() if role == cv.ROLE_OFF else
                                      cv.composition_items_for_role(p, field, role, scope))]
                assert labels_for_role(table, field, role, scope) == {k for k, _ in pairs}
                assert detected_for_role(table, field, role, scope).by_isotope() == {
                    k: [v for label, v in pairs if label == k and v > 0]
                    for k, v in pairs if v > 0}
            for of in (cv.DENOMINATOR_WHOLE_GROUP, cv.DENOMINATOR_DETECTED_ONLY):
                assert cv.group_composition_rows(table, field, scope, of) == \
                    one_by_one.group_rows(held, field, scope, of)


def test_a_figure_without_classifier_support_gets_the_original_particles():
    _, sent = classifier(ParticleTable.from_dicts)
    shown = cv.declassified_stream(sent)["particle_data"].to_dicts()
    originals = particles("A") + particles("B", seed=1)
    assert [{k: v for k, v in p.items() if not k.startswith("_")} for p in shown] == originals


@pytest.mark.parametrize("role", ["series", "facet", "encode", "off"])
@pytest.mark.parametrize("node_class", [HeatmapPlotNode, CorrelationMatrixNode])
def test_figures_read_classified_particles(node_class, role):
    node = node_class()
    node.config = dict(node.config, classifier_role=role, min_particles=5)
    node.process_data(classifier(ParticleTable.from_dicts)[1])
    extract = "extract_panel_data" if role == "facet" else (
        "extract_plot_data" if node_class is HeatmapPlotNode else "extract_matrix_data")
    assert getattr(node, extract)()


def test_filter_after_a_classifier_joins_with_plain_particles():
    node = ParticleFilterNode()
    node.merge_singles = False
    first, sent = classifier(ParticleTable.from_dicts)
    upstreams = [sent, {
        "type": "sample_data", "sample_name": "C", "data": {}, "parent_window": None,
        "particle_data": ParticleTable.from_dicts(particles("C", seed=2)),
        "selected_isotopes": []}]
    node._pull_upstream_all = lambda: upstreams
    table = node._get_output_data_impl()["particle_data"]
    held = particles("C", seed=2) + expected(first)
    held = one_by_one.regrouped(held, [p["source_sample"] + " (filt x1)" for p in held])
    assert table.to_dicts() == held
    assert sum(RAW_KEY not in p for p in held) == 150
    each = one_by_one.values(held, "elements", True)
    for label in LABELS:
        assert reader.isotope_values(table, "elements", [label], True).column(label).tolist() == \
            [v.get(label, 0) for v in each]
    for above_zero in (False, True):
        few = reader.keep_isotopes(table, ["G", "56Fe"], above_zero)
        assert few.to_dicts() == one_by_one.keep_isotopes(held, ["G", "56Fe"], above_zero)


def test_a_table_of_classified_particles_survives_a_round_trip():
    held = expected(classifier(list, unmatched="passthrough")[0])
    table = ParticleTable.from_dicts(held)
    assert table.raw is not None
    assert table.to_dicts() == held
    assert pickle.loads(pickle.dumps(table)).to_dicts() == held
    assert table.to_dicts(["elements", RAW_KEY])[0].keys() <= {"elements", RAW_KEY}


def test_units_also_change_the_isotopes_behind_a_group():
    units = ExportUnits(mass_unit="ag")
    node, sent = classifier(ParticleTable.from_dicts)
    assert convert_table(sent["particle_data"], units).to_dicts() == [
        one_by_one.in_units(p, units) for p in expected(node)]


def test_groups_without_the_quantity_are_still_counted():
    held = [{"elements": {"G": 5.0}, relabel.BUCKET_KEY: "G",
             RAW_KEY: {"elements": {"56Fe": 5.0}}}, {"elements": {"56Fe": 1.0}}]
    assert cv.group_composition_rows(
        ParticleTable.from_dicts(held), "element_mass_fg", cv.SCOPE_TOTAL_PARTICLE,
        cv.DENOMINATOR_WHOLE_GROUP) == {"G": {"particle_count": 1, "total_values": {}}}
