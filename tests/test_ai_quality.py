"""What the assistant is told about the quality of the data, and its start page."""
import numpy as np
import pytest

from results.ai.acquisition import WindowAcquisition, quality_frame
from results.ai.benchmark import build_questions, score
from results.ai.data import Dataset
from results.ai.dialog import runs_here
from results.ai.large_table import LargeTable
from results.ai.prompts import (
    build_system_prompt,
    dataset_brief,
    suggest_questions,
)
from results.ai.sandbox import execute
from results.ai.synthetic import make_dataset
from results.ai.training import random_spec
from tests.test_ai_dialog import ScriptedWorker, _pump, dialog  # noqa: F401
from tests.test_saturation_filter import copper, window  # noqa: F401


@pytest.fixture
def data():
    context, truth, limits = make_dataset()
    found = Dataset(context)
    found.set_limits(limits)
    return found, truth, context


def test_the_worst_findings_come_first():
    frame = quality_frame([{"element": "48Ti", "above_limit_pct": 2.0}, {"element": "27Al", "background_change_pct": -35.0},
                           {"element": "56Fe", "above_limit_pct": 12.0}])
    assert list(frame["element"]) == ["27Al", "56Fe", "48Ti"]
    assert quality_frame([]).empty


def test_the_model_is_told_what_the_checks_found(data):
    found, truth, _ = data
    brief = dataset_brief(found)
    assert f"56Fe in {truth.samples[-1]}: 12.0% of the particles are too high" in brief
    assert f"27Al in {truth.samples[0]}: background changes by -35% between 0 and 60 s" in brief
    assert "data_quality()" in build_system_prompt(found) and suggest_questions(found)[0][0] == "Can I trust the data?"
    assert not any("Pb+Pb" in label for label, _ in suggest_questions(found)), "two isotopes of one element"
    found.data_context["quality"] = []
    assert "data_quality()" not in build_system_prompt(found) and "Data quality" not in dataset_brief(found)


def test_the_sandbox_has_the_findings(data):
    result = execute("show_table(data_quality().head(2))", data[0])
    assert not result.error and 12.0 in np.round(result.numbers, 1)


def test_the_questions_have_right_answers(data):
    found, truth, context = data
    for question in (q for q in build_questions("train1", context, truth) if q.category == "quality"):
        result = execute(question.reference, found)
        assert not result.error, result.error
        passed, detail = score(question, [result], question.reference_answer)
        assert passed, (question.qid, detail)
        assert not score(question, [result], "Everything is fine.")[0]


def test_the_training_data_vary_what_is_wrong():
    specs = [random_spec(seed) for seed in range(12)]
    assert len({spec["saturated"][0] for spec in specs}) > 1 and len({spec["drifting"][0] for spec in specs}) > 1


def test_the_findings_of_the_main_window_are_read(copper):  # noqa: F811
    copper.saturation_filter.measured.look(["S"])
    frame = WindowAcquisition(copper).quality()
    row = frame.iloc[0]
    assert row["element"] == "63Cu" and row["limit_from"] == "measured" and not row["removed_by_filter"]
    assert row["above_limit"] == len(copper.saturation_filter.particles_above("S", "63Cu", row["limit_counts"])) > 100
    copper.sample_detected_peaks["S"]["63Cu"] = []
    assert WindowAcquisition(copper).quality().empty


def test_an_empty_conversation_shows_questions(dialog):  # noqa: F811
    dialog._update_sug(dialog.current_data)
    assert dialog._middle.currentWidget() is dialog._start and dialog._sug.isHidden()
    assert "3 samples" in dialog._start.about.text() and len(dialog._start.cards) == 6
    assert not dialog._start.model_button.isVisibleTo(dialog._start)
    ScriptedWorker.script += ["It holds three samples."]
    dialog._start.cards[0].clicked.emit(dialog._start.cards[0].question)
    _pump(dialog)
    assert dialog._middle.currentWidget() is dialog._chat_stack and not dialog._sug.isHidden()
    dialog._clear_chat()
    assert dialog._middle.currentWidget() is dialog._start
    dialog._cfg.update({"backend": "", "model": ""})
    dialog._update_sug(dialog.current_data)
    assert dialog._start.model_button.isVisibleTo(dialog._start) and not dialog._start.cards[0].isEnabled()


def test_only_a_model_on_this_computer_is_called_local():
    assert runs_here({"backend": "ollama"}) and runs_here({"backend": "mlx", "mlx_host": "http://localhost:8080"})
    assert not runs_here({"backend": "custom"}) and not runs_here({"backend": "mlx", "mlx_host": "http://10.0.0.5:8080"})


def test_the_limits_of_a_large_table_do_not_copy_every_column(data, monkeypatch):
    """Copying all columns for every isotope and sample took minutes in a project with 76 isotopes and 18 samples."""
    context = data[2]
    usual = Dataset(context)
    masses = {el: {"mass_fg": dict.fromkeys(usual.samples, 0.02), "diameter_nm": dict.fromkeys(usual.samples, 20.0)}
              for el in usual.elements}
    usual.set_limits({el: dict(entry) for el, entry in masses.items()})
    monkeypatch.setattr("results.ai.data.LARGE", 1)
    large = Dataset(context)
    assert type(large.df).__name__ == "LargeTable"
    taken = []
    get = LargeTable.__getitem__
    monkeypatch.setattr(LargeTable, "__getitem__", lambda self, key: taken.append(key) or get(self, key))
    large.set_limits(masses)
    assert all(isinstance(key, str) or len(key) == 1 for key in taken)
    assert large.limits() == usual.limits()
    for el in usual.elements:
        for sample in usual.samples:
            rows = usual.df[usual.df["sample"] == sample]
            found = (rows[f"particle_mass_fg_{el}"] / rows[f"mass_fg_{el}"]).dropna() \
                if f"particle_mass_fg_{el}" in rows else []
            ratio = float(np.median(found)) if len(found) else 1.0
            assert usual.limits()[el]["particle_mass_fg"][sample] == pytest.approx(0.02 * ratio)
