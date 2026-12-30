"""Figures of the AI in the Figure Builder are drawn from the samples, and follow them."""
import json
from types import SimpleNamespace

import numpy as np
import pytest
from PySide6.QtWidgets import QApplication

from results.ai.check import SAME, check_result
from results.ai.check_view import CheckedFigure
from results.ai.data import Dataset
from results.ai.live_code import CodeRunner, draw_again, fingerprint
from results.ai.live_panels import same_as_checked, shown_numbers, with_live
from results.ai.private_names import Names, PrivateDataset, with_real_names
from results.ai.sandbox import execute
from results.ai.saved_chats import plain, record_check
from results.ai.synthetic import make_dataset
from results.ai.to_builder import from_samples
from results.figure_builder.core.expressions import ParticleTable
from results.figure_builder.core.spec import make_panel, normalise_spec
from results.figure_builder.node import FigureBuilderNode
from tests.test_ai_check import RIGHT, WRONG

LIVE = {"outlines": "histogram", "filled outlines": "histogram", "with the fit": "histogram", "density": "histogram", "numpy and stairs": "histogram",
        "logarithm": "histogram", "attograms": "histogram", "a plot for each sample": "histogram", "only one isotope": "histogram", "boxes": "box",
        "violins": "violin", "points": "scatter", "numbers": "bar", "medians": "bar", "percent": "bar", "groups of bars": "bar"}
TITLE = "\nax.set_title('Mine')"
ODD = ("fig, ax = plt.subplots()\nx = [df.loc[df['sample'] == s, col('mass_fg', 'Ti')].dropna() for s in samples]\n"
       "ax.plot(range(len(samples)), [v.quantile(0.9) / v.quantile(0.1) for v in x], 'o-', label='spread')\nax.set_ylabel('Ratio of the ends')\nax.legend()")


@pytest.fixture(scope="module", autouse=True)
def app():
    return QApplication.instance() or QApplication([])


@pytest.fixture(scope="module")
def stream():
    return make_dataset()[0]


@pytest.fixture(scope="module")
def ds(stream):
    return Dataset(stream)


def checked(code, ds):
    result = execute(code, ds)
    assert not result.error, result.error
    check_result(code, result, ds)
    return result


def fewer(stream, names):
    """The same data without some of its samples."""
    return {**stream, "particle_data": [one for one in stream["particle_data"] if one["source_sample"] in names], "sample_names": list(names)}


def builder(stream):
    node = FigureBuilderNode(None)
    node.process_data(stream)
    return node


@pytest.mark.parametrize("name", LIVE)
def test_a_known_figure_becomes_a_usual_panel(name, ds, stream):
    [figure] = checked(RIGHT[name], ds).figures
    table = ParticleTable.from_input(stream, "Counts")
    assert figure["check"]["live"] and all(live and live["panel"]["kind"] == LIVE[name] and same_as_checked(live, table) for live in figure["check"]["live"])
    json.dumps(figure["check"]["live"])


def test_a_panel_with_other_numbers_is_not_used(ds, stream):
    [live] = checked(RIGHT["medians"], ds).figures[0]["check"]["live"]
    table = ParticleTable.from_input(stream, "Counts")
    wrong = {**live, "panel": {**live["panel"], "agg": "mean"}}
    assert same_as_checked(live, table) and not same_as_checked(wrong, table)
    assert not same_as_checked({**live, "panel": {**live["panel"], "value": "nothing:Xx"}}, table)
    finished = [{"kind": "drawn", "drawn": {"size": [6, 4]}}]
    assert with_live(finished, [wrong], table) == (finished, 0, "")


def test_another_unit_is_the_same_figure(ds, stream):
    [live] = checked(RIGHT["boxes"], ds).figures[0]["check"]["live"]
    table = ParticleTable.from_input(stream, "Counts")
    shown = shown_numbers(make_panel(**live["panel"]), table)
    assert same_as_checked({**live, "numbers": [[count, middle * 1000] for count, middle in shown]}, table)
    assert not same_as_checked({**live, "numbers": [[count, middle * 1.5] for count, middle in shown]}, table)


def test_a_wrong_figure_gives_the_right_panel(ds, stream):
    """The figure of the app shows all particles, also when that of the AI does not."""
    figure = checked(WRONG["small ones left out"][0], ds).figures[0]
    [live] = figure["check"]["live"]
    assert figure["check"]["state"] == "different" and same_as_checked(live, ParticleTable.from_input(stream, "Counts"))
    both = CheckedFigure(figure)
    assert both.ours.code is None and both.theirs.code[0] == WRONG["small ones left out"][0] and not both.theirs.live


def test_the_code_goes_with_any_other_figure(ds, stream):
    both = CheckedFigure(checked(ODD, ds).figures[0])
    node = builder(stream)
    drawn = both.theirs.panels()
    panels, real, _ = from_samples(node, both.theirs, drawn)
    assert real and panels[0]["kind"] == "drawn" and panels[0]["code"] == ODD and panels[0]["drawn"]["data"]
    other = builder(fewer(stream, ds.samples[:2]))
    panels, real, _ = from_samples(other, both.theirs, drawn)
    assert not real and panels == drawn


def test_it_is_drawn_again_with_other_samples_and_keeps_the_changes(ds, stream):
    both = CheckedFigure(checked(ODD, ds).figures[0])
    panels, _, _ = from_samples(builder(stream), both.theirs, both.theirs.panels())
    node, design = builder(stream), json.loads(json.dumps(normalise_spec({"panels": panels})))
    node.config = design
    [panel] = node.config["panels"]
    before = json.dumps(panel["drawn"])
    panel["title"], panel["parts"][0]["color"] = "My title", "#ff00aa"
    node.build_table()
    assert json.dumps(node.config["panels"][0]["drawn"]) == before and node._code._dataset is None
    node.process_data(fewer(stream, ds.samples[:2]))
    node.build_table()
    [panel] = node.config["panels"]
    assert json.dumps(panel["drawn"]) != before and not node.code_problems
    assert panel["title"] == "My title" and panel["parts"][0]["color"] == "#ff00aa" and panel["y_label"] == "Ratio of the ends"
    panel["code"] = ODD.replace("Ratio of the ends", "Another name")
    assert node.redraw_code(node.config) == {panel["id"]} and panel["y_label"] == "Another name" and panel["title"] == "My title"


@pytest.mark.parametrize("code, words", [("fig, ax = plt.subplots()\nax.plot([1", ""), ("x = 1", "draws nothing"), ("import os\nos.remove('x')", "")])
def test_code_that_does_not_work_leaves_the_drawing(code, words, stream):
    runner = CodeRunner()
    runner.feed(stream, None)
    panel = {"kind": "drawn", "drawn": {"data": [1]}, "parts": [], "code": code, "code_data": "older"}
    changed, problem = draw_again(panel, runner)
    assert not changed and "one from before" in problem and words in problem and panel["drawn"] == {"data": [1]}


def test_nothing_runs_without_data():
    runner = CodeRunner()
    runner.feed(None, None)
    assert draw_again({"kind": "drawn", "code": "x"}, runner) == (False, "") and runner.run("x")[0] == []


def test_other_values_are_other_data(stream, ds):
    same = {**stream}
    assert fingerprint(stream) == fingerprint(same) != fingerprint(fewer(stream, ds.samples[:2])) and fingerprint(None) == ""
    changed = {**stream, "particle_data": [dict(one) for one in stream["particle_data"]]}
    first = changed["particle_data"][0]
    first["elements"] = {label: value * 2 for label, value in first["elements"].items()}
    assert fingerprint(changed) != fingerprint(stream)


def test_the_panel_has_the_real_names(stream):
    names = Names()
    private = PrivateDataset(Dataset(stream), names)
    result = with_real_names(checked("t = samples[0]\n" + RIGHT["boxes"] + "\nax.set_title('Sample 1')", private), names)
    check = result.figures[0]["check"]
    assert check["state"] == SAME and "Sample 1" not in json.dumps(check["live"]) + check["code"] and check["data"] == fingerprint(stream)
    assert same_as_checked(check["live"][0], ParticleTable.from_input(stream, "Counts"))


def test_a_saved_conversation_keeps_it(ds):
    check = plain(record_check(checked(RIGHT["boxes"], ds).figures[0]["check"]))
    assert check["live"][0]["panel"]["kind"] == "box" and check["code"] == RIGHT["boxes"] and check["data"]


def test_a_figure_without_a_check_is_sent_as_before(stream):
    bubble = SimpleNamespace(live=[], code=None)
    drawn = [{"kind": "drawn", "drawn": {"size": [6, 4], "heading": "Top"}}]
    assert from_samples(builder(stream), bubble, drawn) == (drawn, False, "Top")


def test_numbers_are_compared_without_the_empty_ones(ds, stream):
    [live] = checked(RIGHT["percent"], ds).figures[0]["check"]["live"]
    assert np.all(np.diff(live["numbers"][0]) >= 0) and 0 not in live["numbers"][0]


def test_a_node_without_data_keeps_nothing(stream):
    node = builder(stream)
    assert node.code.data() and node._source is stream
    node.input_data = None
    assert node._source is None and node._code is None and node.code.data() == ""
